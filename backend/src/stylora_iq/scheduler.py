"""Opt-in, lightweight continuous synchronization scheduler."""

from __future__ import annotations

import json
import logging
import signal
import threading

from collections.abc import Callable

from sqlalchemy import text

from stylora_iq.branches import list_branch_ids
from stylora_iq.config import Settings
from stylora_iq.db.connection import create_app_engine
from stylora_iq.oauth import WindowsCredentialStore
from stylora_iq.pipeline import prepare_snapshot
from stylora_iq.sync_engine import SyncResult, run_once
from stylora_iq.sheets import GoogleSheetsReader



def _reader_fetcher(
    settings: Settings,
    *,
    interactive_auth: bool,
) -> Callable:

    def fetch():

        reader = GoogleSheetsReader(
            settings.oauth_client_secrets_path,
            settings.oauth_token_key,
            allow_interactive_auth=interactive_auth,
            request_timeout_seconds=30,
        )

        values = reader.read_values(
            settings.spreadsheet_id,
            settings.worksheet_name,
            cell_range=settings.cell_range,
        )

        return prepare_snapshot(values, settings)

    return fetch



def run_one_time(settings: Settings, *, interactive_auth: bool = True) -> SyncResult:
    return run_once(settings, snapshot_fetcher=_reader_fetcher(settings, interactive_auth=interactive_auth))


def synchronization_status(settings: Settings) -> dict:
    engine = create_app_engine(database_name="stylora_iq")
    try:
        with engine.connect() as connection:
            row = connection.execute(text("""
                SELECT b.latest_observed_sync_run_id, b.latest_applied_sync_run_id,
                       o.status AS observed_status, o.finished_at AS observed_at,
                       p.status AS applied_status, p.finished_at AS applied_at,
                       a.sync_run_id AS last_attempt_id, a.status AS attempt_status,
                       a.started_at AS attempt_started_at, a.finished_at AS attempt_finished_at,
                       CASE WHEN EXISTS (
                           SELECT 1 FROM stylora.audit_logs initial_event
                           WHERE initial_event.sync_run_id=a.sync_run_id
                             AND initial_event.action='initial_snapshot_persisted'
                       ) THEN 'initial_ingestion' ELSE 'full_snapshot_sync' END AS operation_type,
                       a.rows_observed, a.rows_accepted, a.rows_inserted, a.rows_unchanged,
                       a.rows_corrected, a.rows_pending_review, a.rows_rejected, a.rows_quarantined,
                       a.retry_count, a.error_code
                FROM stylora.branches b
                LEFT JOIN stylora.sync_runs o
                  ON o.branch_id=b.branch_id AND o.sync_run_id=b.latest_observed_sync_run_id
                LEFT JOIN stylora.sync_runs p
                  ON p.branch_id=b.branch_id AND p.sync_run_id=b.latest_applied_sync_run_id
                LEFT JOIN LATERAL (
                    SELECT * FROM stylora.sync_runs
                    WHERE branch_id=b.branch_id ORDER BY started_at DESC LIMIT 1
                ) a ON true
                WHERE b.branch_id=:branch_id
            """), {"branch_id": settings.branch_id}).mappings().one()
            pending = connection.execute(text("SELECT count(*) FROM stylora.sync_review_candidates WHERE branch_id=:branch AND status='pending'"), {"branch": settings.branch_id}).scalar_one()
        return {**dict(row), "pending_candidates": pending}
    finally:
        engine.dispose()


def log_result(result: SyncResult) -> None:
    payload = {
        "event": "stylora.sync.completed",
        "sync_run_id": str(result.sync_run_id),
        "branch_id": result.branch_id,
        "outcome": result.status,
        "duration_seconds": round(result.duration_seconds, 3),
        "source_rows_scanned": result.source_rows,
        "accepted_transactions": result.accepted,
        "newly_inserted": result.inserted,
        "unchanged": result.unchanged,
        "approved_corrections": result.corrected,
        "pending_review_candidates": result.pending_review,
        "rejected": result.rejected,
        "quarantined": result.quarantined,
        "retry_count": result.retry_count,
        "sheets_api_calls": result.api_calls,
        "peak_python_memory_mb": result.peak_memory_mb,
    }
    logging.info(json.dumps(payload, sort_keys=True, separators=(",", ":")))


def _oauth_token_present(settings: Settings) -> bool:
    try:
        return WindowsCredentialStore().get(settings.oauth_token_key) is not None
    except Exception:
        return False


def run_sync_cycle(
    settings_list: tuple[Settings, ...],
    *,
    stop_event: threading.Event,
    run_function=run_one_time,
) -> bool:
    """Synchronize configured branches sequentially."""

    logging.info(json.dumps({
        "event": "stylora.scheduler.cycle_started",
        "branch_count": len(settings_list),
    }))

    successful = 0
    failed = 0

    for settings in settings_list:

        if stop_event.is_set():
            return False

        try:
            result = run_function(
                settings,
                interactive_auth=False,
            )

            log_result(result)
            successful += 1

        except Exception as exc:

            category = str(exc)

            if category not in {
                "reauthorization_required",
                "permission_or_scope_error",
                "network_timeout",
                "rate_limited",
                "upstream_unavailable",
                "sync_operation_failed",
            }:
                category = "sync_operation_failed"

            failed += 1

            logging.error(json.dumps({
                "event": "stylora.scheduler.run_failed",
                "branch_id": settings.branch_id,
                "error_category": category,
            }))

            if category == "reauthorization_required":
                logging.error(
                    "Shared OAuth authorization requires repair."
                )
                return False

    logging.info(json.dumps({
        "event": "stylora.scheduler.cycle_completed",
        "successful_branches": successful,
        "failed_branches": failed,
    }))

    return not stop_event.is_set()


def run_continuously(
    settings: Settings,
    *,
    stop_event: threading.Event | None = None,
    run_function=run_one_time,
) -> None:
    """Synchronize all configured branches continuously."""

    settings_list = tuple(
        Settings.for_branch(branch_id)
        for branch_id in list_branch_ids()
    )

    if not _oauth_token_present(settings):
        raise RuntimeError(
            "Interactive OAuth authorization is required. "
            "Run `stylora-sync preview` once."
        )

    stop_event = stop_event or threading.Event()
    old_handlers = {}

    def request_stop(signum, frame):
        stop_event.set()

    signals = [signal.SIGINT, signal.SIGTERM]

    if hasattr(signal, "SIGBREAK"):
        signals.append(signal.SIGBREAK)

    for sig in signals:
        try:
            old_handlers[sig] = signal.getsignal(sig)
            signal.signal(sig, request_stop)
        except (ValueError, OSError):
            pass

    logging.info(json.dumps({
        "event": "stylora.scheduler.started",
        "branches": [
            item.branch_id for item in settings_list
        ],
        "interval_seconds": settings.sync_interval_seconds,
    }))

    try:
        while not stop_event.is_set():

            continue_running = run_sync_cycle(
                settings_list,
                stop_event=stop_event,
                run_function=run_function,
            )

            if not continue_running:
                break

            stop_event.wait(
                settings.sync_interval_seconds
            )

    finally:
        for sig, handler in old_handlers.items():
            try:
                signal.signal(sig, handler)
            except (ValueError, OSError):
                pass

        logging.info(json.dumps({
            "event": "stylora.scheduler.stopped",
        }))
