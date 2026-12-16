"""Sanitized operator CLI for preview, initial persistence, sync, review, and status."""

from __future__ import annotations

import argparse
import sys
import uuid
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

from stylora_iq.config import Settings
from stylora_iq.db.connection import create_app_engine
from stylora_iq.db.models import AuditLog, SyncRun
from stylora_iq.pipeline import prepare_snapshot, print_preview, reconcile_rows, persist_initial_snapshot
from stylora_iq.sheets import GoogleSheetsReader
from stylora_iq.review import list_candidates, resolve_candidate
from stylora_iq.scheduler import run_continuously, run_one_time, synchronization_status, log_result
from stylora_iq.sync_engine import SyncFailure, run_once, safe_diagnostic_code
from stylora_iq.db.models import SyncRun


def _read_snapshot(settings: Settings):
    reader = GoogleSheetsReader(settings.oauth_client_secrets_path, settings.oauth_token_key)
    values = reader.read_values(settings.spreadsheet_id, settings.worksheet_name)
    return prepare_snapshot(values, settings)


def _require_pkply(settings: Settings) -> None:
    if settings.branch_id != "PKPLY" or settings.worksheet_name != "Income":
        raise ValueError("This pilot CLI is restricted to branch PKPLY and the Income worksheet.")


def _print_monthly(reconciliation) -> None:
    for month in sorted(reconciliation.monthly_counts):
        print(f"{month}: {reconciliation.monthly_counts[month]} bills; INR {reconciliation.monthly_amounts[month]:.2f}")


def _record_failed_snapshot(snapshot, error_code: str) -> None:
    """Best-effort sanitized failed run record after the business transaction rolls back."""
    run_id = uuid.uuid4()
    engine = create_app_engine(database_name="stylora_iq")
    try:
        with Session(engine) as session, session.begin():
            run = SyncRun(
                sync_run_id=run_id, branch_id="PKPLY", status="failed",
                snapshot_digest=snapshot.snapshot_digest if snapshot else None,
                rows_observed=snapshot.source_rows if snapshot else 0,
                rows_accepted=len(snapshot.transactions) if snapshot else 0,
                rows_rejected=len(snapshot.rejected) if snapshot else 0,
                rows_quarantined=len(snapshot.quarantined) if snapshot else 0,
                error_code=error_code,
                finished_at=datetime.now(ZoneInfo("Asia/Kolkata")),
            )
            session.add(run)
            session.flush()
            session.add(AuditLog(
                branch_id="PKPLY", sync_run_id=run_id, entity_type="sync_run",
                entity_id=run_id, action="sync_attempt_failed", changed_fields=[error_code],
            ))
    except Exception:
        pass
    finally:
        engine.dispose()


def _initial_command() -> int:
    settings = Settings.from_environment()
    _require_pkply(settings)
    if not settings.customer_id_secret:
        raise ValueError("CUSTOMER_ID_SECRET is not configured in the ignored local .env; initial persistence is blocked.")
    snapshot = _read_snapshot(settings)
    reconciliation = reconcile_rows(snapshot.transactions)
    # Source-only checks before any write to the main database.
    print_preview(snapshot, reconciliation)
    _print_monthly(reconciliation)
    if not snapshot.transactions:
        raise ValueError("The validated source snapshot has no eligible bills; persistence is blocked.")
    engine = create_app_engine(database_name="stylora_iq")
    try:
        with engine.connect() as connection:
            current = connection.execute(text("SELECT current_database(), current_user")).one()
            if current != ("stylora_iq", "stylora_iq_app"):
                raise RuntimeError("Application database identity check failed.")
            counts = connection.execute(text("""
                SELECT (SELECT count(*) FROM stylora.transactions WHERE branch_id='PKPLY'),
                       (SELECT count(*) FROM stylora.sync_runs WHERE branch_id='PKPLY')
            """)).one()
            if tuple(counts) != (0, 0):
                raise RuntimeError("Initial persistence is allowed only before any PKPLY sync history or transaction exists.")
            # Runtime roles intentionally cannot read Alembic's migration table.
            # Verify required schema markers through catalog metadata instead.
            markers = connection.execute(text("""
                SELECT
                  (SELECT count(*) FROM information_schema.columns
                   WHERE table_schema='stylora' AND table_name='transactions' AND column_name='staff_source'),
                  (SELECT count(*) FROM information_schema.columns
                   WHERE table_schema='stylora' AND table_name='transaction_revisions' AND column_name='new_staff_source')
            """)).one()
            if tuple(markers) != (1, 1):
                raise RuntimeError("Database schema revision is not the expected Phase 2C version.")
        with Session(engine) as session:
            try:
                with session.begin():
                    run_id, actual = persist_initial_snapshot(session, snapshot)
            except Exception:
                session.rollback()
                _record_failed_snapshot(snapshot, "initial_persistence_failed")
                raise
        print("Initial snapshot committed atomically after the source preview passed.")
        print(f"Sync run: {run_id}")
        print(f"Reconciled bills: {actual.transaction_count}; revenue: INR {actual.revenue:.2f}")
        print(f"Rejected: {len(snapshot.rejected)}; quarantined: {len(snapshot.quarantined)}")
        print("Customer names, mobile numbers, raw rows, OAuth data, and secrets were not displayed.")
    finally:
        engine.dispose()
    return 0


def _preview_command() -> int:
    settings = Settings.from_environment()
    _require_pkply(settings)
    snapshot = _read_snapshot(settings)
    totals = reconcile_rows(snapshot.transactions)
    print_preview(snapshot, totals)
    _print_monthly(totals)
    return 0


def _status_command(settings: Settings) -> int:
    status = synchronization_status(settings)
    print(f"Branch: {settings.branch_id}")
    print(f"Latest observed source snapshot: {status['latest_observed_sync_run_id'] or 'none'}; status={status['observed_status'] or 'none'}; completed={status['observed_at'] or 'none'}")
    print(f"Applied business checkpoint: {status['latest_applied_sync_run_id'] or 'none'}; status={status['applied_status'] or 'none'}; completed={status['applied_at'] or 'none'}")
    print(f"Latest attempt: {status['last_attempt_id'] or 'none'}; operation={status['operation_type'] or 'none'}; status={status['attempt_status'] or 'none'}")
    print(f"Attempt started/completed: {status['attempt_started_at'] or 'none'} / {status['attempt_finished_at'] or 'none'}")
    print(f"Observed source rows: {status['rows_observed'] or 0}; accepted: {status['rows_accepted'] or 0}")
    print(f"Inserted: {status['rows_inserted'] or 0}; unchanged: {status['rows_unchanged'] or 0}; approved corrections: {status['rows_corrected'] or 0}")
    print(f"Rejected: {status['rows_rejected'] or 0}; quarantined: {status['rows_quarantined'] or 0}; pending review: {status['pending_candidates']}")
    diagnostic_parts = (status['error_code'] or '').split(":", 2)
    if len(diagnostic_parts) == 3:
        print(f"Failure diagnostics: stage={diagnostic_parts[0]}; exception_class={diagnostic_parts[1]}; safe_error_code={diagnostic_parts[2]}")
    else:
        print(f"Failure diagnostics: stage=unknown; exception_class=unknown; safe_error_code={status['error_code'] or 'none'}")
    print(f"Retries: {status['retry_count'] or 0}")
    print("Only sanitized operational metadata is shown.")
    return 0


def _review_command(args) -> int:
    settings = Settings.from_environment()
    _require_pkply(settings)
    engine = create_app_engine(database_name="stylora_iq")
    try:
        if args.review_action == "list":
            with Session(engine) as session:
                for candidate in list_candidates(session, "PKPLY", pending_only=not args.all):
                    print(f"{candidate.candidate_id} | {candidate.candidate_type} | {candidate.status} | {candidate.reason_code} | occurrence {candidate.occurrence_id or '-'}")
            print("Candidate fingerprints and source/customer values are not displayed.")
            return 0
        candidate_id = uuid.UUID(args.candidate_id)
        snapshot = _read_snapshot(settings)
        with Session(engine) as session:
            with session.begin():
                message = resolve_candidate(session, candidate_id, decision=args.decision, reviewer=args.reviewer, snapshot=snapshot)
        print(message)
        print("No customer names, mobile numbers, raw rows, tokens, or credentials were displayed.")
        return 0
    finally:
        engine.dispose()


def _financial_state():
    engine = create_app_engine(database_name="stylora_iq")
    try:
        with engine.connect() as connection:
            row = connection.execute(text("""
                SELECT count(*), coalesce(sum(bill_amount_inr),0)
                FROM stylora.transactions WHERE branch_id='PKPLY' AND is_active=true
            """)).one()
            pending = connection.execute(text("SELECT count(*) FROM stylora.sync_review_candidates WHERE branch_id='PKPLY' AND status='pending'")).scalar_one()
            return int(row[0]), Decimal(row[1]), int(pending)
    finally:
        engine.dispose()


def _idempotence_command() -> int:
    settings = Settings.from_environment()
    _require_pkply(settings)
    snapshot = _read_snapshot(settings)
    source = reconcile_rows(snapshot.transactions)
    print_preview(snapshot, source)
    before = _financial_state()
    fetch_same_capture = lambda: snapshot
    first = run_once(settings, snapshot_fetcher=fetch_same_capture, api_calls_per_read=0)
    after_first = _financial_state()
    if first.status in {"succeeded", "no_change"} and after_first[2] == 0:
        from sqlalchemy.orm import Session
        from stylora_iq.pipeline import reconcile_database
        from stylora_iq.db.connection import create_app_engine as engine_factory
        engine = engine_factory(database_name="stylora_iq")
        try:
            with Session(engine) as session:
                with session.begin():
                    reconcile_database(session, source)
        finally:
            engine.dispose()
    second = run_once(settings, snapshot_fetcher=fetch_same_capture, api_calls_per_read=0)
    after_second = _financial_state()
    if second.inserted != 0 or after_second[:2] != after_first[:2]:
        raise RuntimeError("Repeated-snapshot idempotence check failed; database financial state changed on the second run.")
    print("Same captured source snapshot was synchronized twice.")
    print(f"Source API calls: 1; first run inserted {first.inserted}; second run inserted {second.inserted}.")
    print(f"Active PKPLY bills/revenue before: {before[0]} / INR {before[1]:.2f}.")
    print(f"Active PKPLY bills/revenue after first: {after_first[0]} / INR {after_first[1]:.2f}.")
    print(f"Active PKPLY bills/revenue after second: {after_second[0]} / INR {after_second[1]:.2f}.")
    print("No customer names, mobile numbers, raw rows, OAuth data, or secrets were displayed.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="stylora-sync", description="STYLORA IQ local synchronization operations")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("preview", help="read and reconcile a sanitized source snapshot without database writes")
    sub.add_parser("initial", help="preview, reconcile, and atomically persist the initial PKPLY snapshot")
    sub.add_parser("once", help="run one full-snapshot synchronization")
    sub.add_parser("verify-idempotence", help="capture one read-only snapshot and sync that same snapshot twice")
    sub.add_parser("daemon", help="start opt-in continuous synchronization; Ctrl+C stops gracefully")
    sub.add_parser("status", help="show latest sanitized synchronization status")
    review = sub.add_parser("review", help="list or resolve sanitized sync review candidates")
    review_sub = review.add_subparsers(dest="review_action", required=True)
    review_list = review_sub.add_parser("list", help="list pending candidates")
    review_list.add_argument("--all", action="store_true", help="include resolved candidates")
    resolve = review_sub.add_parser("resolve", help="authorize one current candidate decision")
    resolve.add_argument("candidate_id")
    resolve.add_argument("--decision", choices=("approve", "reject"), required=True)
    resolve.add_argument("--reviewer", default="local_operator")
    args = parser.parse_args()
    try:
        if args.command == "preview":
            return _preview_command()
        if args.command == "initial":
            return _initial_command()
        if args.command == "once":
            settings = Settings.from_environment()
            result = run_one_time(settings, interactive_auth=True)
            log_result(result)
            print(f"Synchronization finished: {result.status}; accepted {result.accepted}; inserted {result.inserted}; unchanged {result.unchanged}; pending review {result.pending_review}; rejected {result.rejected}; quarantined {result.quarantined}.")
            return 0
        if args.command == "verify-idempotence":
            return _idempotence_command()
        if args.command == "daemon":
            import logging
            logging.basicConfig(level=logging.INFO, format="%(message)s")
            run_continuously(Settings.from_environment())
            return 0
        if args.command == "status":
            return _status_command(Settings.from_environment())
        if args.command == "review":
            return _review_command(args)
        return 2
    except SyncFailure as exc:
        print(f"Synchronization stopped: stage={exc.stage}; exception_class={exc.exception_class}; safe_error_code={exc.category}; retries={exc.retry_count}.", file=sys.stderr)
        if exc.category == "reauthorization_required":
            print("Run `stylora-sync preview` interactively to reauthorize OAuth; no repeated browser launch was attempted.", file=sys.stderr)
        return 1
    except (ValueError, RuntimeError, FileNotFoundError) as exc:
        diagnostic = safe_diagnostic_code("cli", type(exc).__name__, "cli_error")
        _stage, safe_class, safe_code = diagnostic.split(":", 2)
        print(f"Synchronization operation stopped: stage=cli; exception_class={safe_class}; safe_error_code={safe_code}.", file=sys.stderr)
        return 1
    except Exception as exc:
        diagnostic = safe_diagnostic_code("cli", type(exc).__name__, "sync_operation_failed")
        _stage, safe_class, safe_code = diagnostic.split(":", 2)
        print(f"Synchronization operation failed: stage=cli; exception_class={safe_class}; safe_error_code={safe_code}.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
