"""Sanitized operator CLI for preview, initial persistence, sync, review, and status."""

from __future__ import annotations

import argparse
import sys
import uuid
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo
from stylora_iq.branches import list_branch_ids
from sqlalchemy import text
from sqlalchemy.orm import Session

from stylora_iq.config import Settings
from stylora_iq.db.connection import create_app_engine
from stylora_iq.db.models import AuditLog, SyncRun
from stylora_iq.branches import (
    get_branch_config,
    list_branch_ids,
)
from stylora_iq.pipeline import (
    prepare_snapshot,
    print_preview,
    reconcile_rows,
    persist_initial_snapshot,
    _validate_snapshot_branch,
)
from stylora_iq.sheets import GoogleSheetsReader
from stylora_iq.review import list_candidates, resolve_candidate
from stylora_iq.scheduler import run_continuously, run_one_time, synchronization_status, log_result
from stylora_iq.sync_engine import SyncFailure, run_once, safe_diagnostic_code


def _read_snapshot(settings: Settings):
    reader = GoogleSheetsReader(
        settings.oauth_client_secrets_path,
        settings.oauth_token_key,
    )

    values = reader.read_values(
        settings.spreadsheet_id,
        settings.worksheet_name,
        cell_range=settings.cell_range,
    )

    return prepare_snapshot(values, settings)




def _print_monthly(reconciliation) -> None:
    for month in sorted(reconciliation.monthly_counts):
        print(f"{month}: {reconciliation.monthly_counts[month]} bills; INR {reconciliation.monthly_amounts[month]:.2f}")



def _record_failed_snapshot(
    snapshot,
    error_code: str,
) -> None:
    """Record a sanitized branch-specific failed attempt."""

    branch_id = _validate_snapshot_branch(snapshot)
    run_id = uuid.uuid4()
    engine = create_app_engine(database_name="stylora_iq")

    try:
        with Session(engine) as session, session.begin():

            run = SyncRun(
                sync_run_id=run_id,
                branch_id=branch_id,
                status="failed",
                snapshot_digest=snapshot.snapshot_digest,
                rows_observed=snapshot.source_rows,
                rows_accepted=len(snapshot.transactions),
                rows_rejected=len(snapshot.rejected),
                rows_quarantined=len(snapshot.quarantined),
                error_code=error_code,
                finished_at=datetime.now(
                    ZoneInfo("Asia/Kolkata")
                ),
            )

            session.add(run)
            session.flush()

            session.add(
                AuditLog(
                    branch_id=branch_id,
                    sync_run_id=run_id,
                    entity_type="sync_run",
                    entity_id=run_id,
                    action="sync_attempt_failed",
                    changed_fields=[error_code],
                )
            )

    except Exception:
        pass

    finally:
        engine.dispose()




def _initial_command(branch_id: str = "PKPLY") -> int:

    settings = Settings.for_branch(branch_id)
    branch_id = settings.branch_id

    if not settings.customer_id_secret:
        raise ValueError(
            "CUSTOMER_ID_SECRET is not configured. "
            "Initial persistence is blocked."
        )

    snapshot = _read_snapshot(settings)

    if _validate_snapshot_branch(snapshot) != branch_id:
        raise ValueError(
            "Initial snapshot branch mismatch."
        )

    reconciliation = reconcile_rows(
        snapshot.transactions
    )

    print_preview(
        snapshot,
        reconciliation,
        branch_id=branch_id,
    )

    _print_monthly(reconciliation)

    if not snapshot.transactions:
        raise ValueError(
            "The validated source snapshot has no "
            "eligible bills; persistence is blocked."
        )

    engine = create_app_engine(
        database_name="stylora_iq"
    )

    try:
        with engine.connect() as connection:

            current = connection.execute(
                text(
                    "SELECT current_database(), "
                    "current_user"
                )
            ).one()

            if current != (
                "stylora_iq",
                "stylora_iq_app",
            ):
                raise RuntimeError(
                    "Application database identity "
                    "check failed."
                )

            branch = connection.execute(
                text("""
                    SELECT
                        is_active,
                        latest_observed_sync_run_id,
                        latest_applied_sync_run_id
                    FROM stylora.branches
                    WHERE branch_id = :branch_id
                """),
                {"branch_id": branch_id},
            ).mappings().one_or_none()

            if branch is None:
                raise RuntimeError(
                    f"Branch {branch_id} is not registered."
                )

            if not branch["is_active"]:
                raise RuntimeError(
                    f"Branch {branch_id} is inactive."
                )

            if (
                branch["latest_observed_sync_run_id"]
                is not None
                or branch["latest_applied_sync_run_id"]
                is not None
            ):
                raise RuntimeError(
                    f"Branch {branch_id} already has "
                    "a synchronization checkpoint."
                )

            counts = connection.execute(
                text("""
                    SELECT
                        (
                            SELECT count(*)
                            FROM stylora.transactions
                            WHERE branch_id = :branch_id
                        ),
                        (
                            SELECT count(*)
                            FROM stylora.sync_runs
                            WHERE branch_id = :branch_id
                              AND status <> 'failed'
                        )
                """),
                {"branch_id": branch_id},
            ).one()

            if tuple(counts) != (0, 0):
                raise RuntimeError(
                    f"Branch {branch_id} already has "
                    "transactions or non-failed sync history."
                )

            markers = connection.execute(
                text("""
                    SELECT
                        (
                            SELECT count(*)
                            FROM information_schema.columns
                            WHERE table_schema = 'stylora'
                              AND table_name = 'transactions'
                              AND column_name = 'staff_source'
                        ),
                        (
                            SELECT count(*)
                            FROM information_schema.columns
                            WHERE table_schema = 'stylora'
                              AND table_name =
                                  'transaction_revisions'
                              AND column_name =
                                  'new_staff_source'
                        )
                """)
            ).one()

            if tuple(markers) != (1, 1):
                raise RuntimeError(
                    "Database schema revision is not "
                    "the expected version."
                )

        with Session(engine) as session:

            try:
                with session.begin():

                    run_id, actual = (
                        persist_initial_snapshot(
                            session,
                            snapshot,
                        )
                    )

            except Exception:

                session.rollback()

                _record_failed_snapshot(
                    snapshot,
                    "initial_persistence_failed",
                )

                raise

        print(f"Branch: {branch_id}")

        print(
            "Initial snapshot committed atomically "
            "after the source preview passed."
        )

        print(f"Sync run: {run_id}")

        print(
            f"Reconciled bills: "
            f"{actual.transaction_count}; "
            f"revenue: INR {actual.revenue:.2f}"
        )

        print(
            f"Rejected: {len(snapshot.rejected)}; "
            f"quarantined: {len(snapshot.quarantined)}"
        )

        print(
            "Customer names, mobile numbers, raw rows, "
            "OAuth data, and secrets were not displayed."
        )

    finally:
        engine.dispose()

    return 0




def _preview_command(args) -> int:

    branch_ids = (
        list_branch_ids()
        if args.all
        else (args.branch or "PKPLY",)
    )

    successful_branches = []
    failed_branches = []

    for branch_id in branch_ids:

        try:
            settings = Settings.for_branch(branch_id)

            if not settings.customer_id_secret:
                raise ValueError(
                    "CUSTOMER_ID_SECRET is not configured."
                )

            snapshot = _read_snapshot(settings)

            totals = reconcile_rows(
                snapshot.transactions
            )

            print_preview(
                snapshot,
                totals,
                branch_id=settings.branch_id,
            )

            successful_branches.append(branch_id)

        except Exception as exc:

            diagnostic = safe_diagnostic_code(
                "cli",
                type(exc).__name__,
                "cli_error",
            )

            print(
                f"Preview failed for {branch_id}: "
                f"{diagnostic}",
                file=sys.stderr,
            )

            failed_branches.append(branch_id)

    print("\n" + "=" * 55)
    print("PREVIEW EXECUTION SUMMARY")
    print("=" * 55)

    print(f"Branches requested: {len(branch_ids)}")
    print(f"Successful previews: {len(successful_branches)}")
    print(f"Failed previews: {len(failed_branches)}")

    if successful_branches:
        print(
            "Successful branches: "
            + ", ".join(successful_branches)
        )

    if failed_branches:
        print(
            "Failed branches: "
            + ", ".join(failed_branches)
        )

    print("No database writes performed.")

    return 1 if failed_branches else 0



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

    settings = Settings.for_branch(
        args.branch or "PKPLY"
    )

    branch_id = settings.branch_id

    engine = create_app_engine(
        database_name="stylora_iq"
    )

    try:
        if args.review_action == "list":

            print(f"Branch: {branch_id}")

            with Session(engine) as session:

                candidates = list_candidates(
                    session,
                    branch_id,
                    pending_only=not args.all,
                )

                for candidate in candidates:

                    print(
                        f"{candidate.candidate_id} | "
                        f"{candidate.candidate_type} | "
                        f"{candidate.status} | "
                        f"{candidate.reason_code} | "
                        f"occurrence "
                        f"{candidate.occurrence_id or '-'}"
                    )

                print(
                    f"Candidates found: {len(candidates)}"
                )

            print(
                "Candidate fingerprints and source/customer "
                "values are not displayed."
            )

            return 0

        candidate_id = uuid.UUID(args.candidate_id)

        if not settings.customer_id_secret:
            raise ValueError(
                "CUSTOMER_ID_SECRET is not configured."
            )

        snapshot = _read_snapshot(settings)

        if _validate_snapshot_branch(snapshot) != branch_id:
            raise ValueError(
                "Review snapshot branch mismatch."
            )

        with Session(engine) as session:

            with session.begin():

                message = resolve_candidate(
                    session,
                    candidate_id,
                    decision=args.decision,
                    reviewer=args.reviewer,
                    snapshot=snapshot,
                )

        print(f"Branch: {branch_id}")
        print(message)

        print(
            "No customer names, mobile numbers, raw rows, "
            "tokens, or credentials were displayed."
        )

        return 0

    finally:
        engine.dispose()



def _financial_state(branch_id: str = "PKPLY"):

    branch_id = get_branch_config(branch_id).branch_id

    engine = create_app_engine(
        database_name="stylora_iq"
    )

    try:
        with engine.connect() as connection:

            row = connection.execute(
                text("""
                    SELECT
                        count(*),
                        coalesce(sum(bill_amount_inr), 0)
                    FROM stylora.transactions
                    WHERE branch_id = :branch_id
                      AND is_active = true
                """),
                {"branch_id": branch_id},
            ).one()

            pending = connection.execute(
                text("""
                    SELECT count(*)
                    FROM stylora.sync_review_candidates
                    WHERE branch_id = :branch_id
                      AND status = 'pending'
                """),
                {"branch_id": branch_id},
            ).scalar_one()

            return (
                int(row[0]),
                Decimal(row[1]),
                int(pending),
            )

    finally:
        engine.dispose()




def _idempotence_command(
    branch_id: str = "PKPLY",
) -> int:

    settings = Settings.for_branch(branch_id)
    branch_id = settings.branch_id

    if not settings.customer_id_secret:
        raise ValueError(
            "CUSTOMER_ID_SECRET is not configured."
        )

    snapshot = _read_snapshot(settings)

    if _validate_snapshot_branch(snapshot) != branch_id:
        raise ValueError(
            "Idempotence snapshot branch mismatch."
        )

    source = reconcile_rows(snapshot.transactions)

    print_preview(
        snapshot,
        source,
        branch_id=branch_id,
    )

    before = _financial_state(branch_id)

    fetch_same_capture = lambda: snapshot

    first = run_once(
        settings,
        snapshot_fetcher=fetch_same_capture,
        api_calls_per_read=0,
    )

    after_first = _financial_state(branch_id)

    if (
        first.status in {"succeeded", "no_change"}
        and after_first[2] == 0
    ):

        from stylora_iq.pipeline import reconcile_database

        engine = create_app_engine(
            database_name="stylora_iq"
        )

        try:
            with Session(engine) as session:

                with session.begin():

                    reconcile_database(
                        session,
                        source,
                        branch_id=branch_id,
                    )

        finally:
            engine.dispose()

    second = run_once(
        settings,
        snapshot_fetcher=fetch_same_capture,
        api_calls_per_read=0,
    )

    after_second = _financial_state(branch_id)

    if (
        second.inserted != 0
        or after_second[:2] != after_first[:2]
    ):
        raise RuntimeError(
            "Repeated-snapshot idempotence check failed."
        )

    if (
        first.status not in {"succeeded", "no_change"}
        or second.status != "no_change"
        or after_second[2] != 0
    ):
        raise RuntimeError(
            "Idempotence verification is inconclusive "
            "because synchronization requires review "
            "or did not complete successfully."
        )

    print(f"Branch: {branch_id}")

    print(
        "Same captured source snapshot "
        "was synchronized twice."
    )

    print(
        f"Source snapshot reads: 1; "
        f"first run inserted {first.inserted}; "
        f"second run inserted {second.inserted}."
    )

    print(
        f"Active {branch_id} bills/revenue before: "
        f"{before[0]} / INR {before[1]:.2f}."
    )

    print(
        f"Active {branch_id} bills/revenue after first: "
        f"{after_first[0]} / INR {after_first[1]:.2f}."
    )

    print(
        f"Active {branch_id} bills/revenue after second: "
        f"{after_second[0]} / INR {after_second[1]:.2f}."
    )

    print("Idempotence verification passed.")

    print(
        "No customer names, mobile numbers, raw rows, "
        "OAuth data, or secrets were displayed."
    )

    return 0

def _add_branch_arguments(parser, allow_all=False):

    scope = parser.add_mutually_exclusive_group()

    scope.add_argument(
        "--branch",
        type=str.upper,
        choices=list_branch_ids(),
        help="select a specific branch",
    )

    if allow_all:
        scope.add_argument(
            "--all",
            action="store_true",
            help="select all configured branches",
        )

def _once_command(args) -> int:

    branch_ids = (
        list_branch_ids()
        if args.all
        else (args.branch or "PKPLY",)
    )

    successful = []
    failed = []
    skipped = []

    for branch_id in branch_ids:

        print(f"\nSynchronizing branch: {branch_id}")

        try:
            settings = Settings.for_branch(branch_id)

            status = synchronization_status(settings)

            if not status["latest_applied_sync_run_id"]:

                print(
                    f"Skipping {branch_id}: "
                    "initial ingestion is not completed."
                )

                skipped.append(branch_id)
                continue

            result = run_one_time(
                settings,
                interactive_auth=True,
            )

            print(
                f"Branch: {branch_id}; "
                f"status: {result.status}; "
                f"accepted: {result.accepted}; "
                f"inserted: {result.inserted}; "
                f"unchanged: {result.unchanged}; "
                f"pending review: {result.pending_review}; "
                f"rejected: {result.rejected}; "
                f"quarantined: {result.quarantined}"
            )

            if result.status in {
                "succeeded",
                "no_change",
                "review_required",
            }:
                successful.append(branch_id)
            else:
                failed.append(branch_id)

        except SyncFailure as exc:

            failed.append(branch_id)

            print(
                f"Synchronization failed for {branch_id}: "
                f"{exc.category}",
                file=sys.stderr,
            )

            if exc.category == "reauthorization_required":
                print(
                    "OAuth reauthorization is required. "
                    "Remaining branches were not attempted."
                )
                break

        except Exception as exc:

            failed.append(branch_id)

            diagnostic = safe_diagnostic_code(
                "cli",
                type(exc).__name__,
                "sync_operation_failed",
            )

            print(
                f"Synchronization failed for {branch_id}: "
                f"{diagnostic}",
                file=sys.stderr,
            )

    print("\n" + "=" * 55)
    print("SYNCHRONIZATION SUMMARY")
    print("=" * 55)

    print(f"Requested: {len(branch_ids)}")
    print(f"Successful: {len(successful)}")
    print(f"Failed: {len(failed)}")
    print(f"Skipped: {len(skipped)}")

    not_attempted = (
        len(branch_ids)
        - len(successful)
        - len(failed)
        - len(skipped)
    )

    print(f"Not attempted: {not_attempted}")

    if successful:
        print("Successful branches: " + ", ".join(successful))

    if failed:
        print("Failed branches: " + ", ".join(failed))

    if skipped:
        print("Skipped branches: " + ", ".join(skipped))

    return 1 if failed or not successful else 0

def _status_scope_command(args) -> int:

    branch_ids = (
        list_branch_ids()
        if args.all
        else (args.branch or "PKPLY",)
    )

    failed = []

    for branch_id in branch_ids:

        print("\n" + "=" * 55)

        try:
            settings = Settings.for_branch(branch_id)

            _status_command(settings)

        except Exception as exc:

            failed.append(branch_id)

            diagnostic = safe_diagnostic_code(
                "cli",
                type(exc).__name__,
                "cli_error",
            )

            print(
                f"Status unavailable for {branch_id}: "
                f"{diagnostic}",
                file=sys.stderr,
            )

    return 1 if failed else 0


def main() -> int:

    parser = argparse.ArgumentParser(
        prog="stylora-sync",
        description="STYLORA IQ local synchronization operations",
    )

    sub = parser.add_subparsers(
        dest="command",
        required=True,
    )

    # Preview
    preview = sub.add_parser(
        "preview",
        help="read and reconcile snapshots without database writes",
    )

    _add_branch_arguments(preview, allow_all=True)

    # Initial ingestion
    initial = sub.add_parser(
        "initial",
        help="atomically persist the initial branch snapshot",
    )

    _add_branch_arguments(initial)

    # One-time synchronization
    once = sub.add_parser(
        "once",
        help="run full-snapshot synchronization",
    )

    _add_branch_arguments(once, allow_all=True)

    # Idempotence verification
    idempotence = sub.add_parser(
        "verify-idempotence",
        help="synchronize the same captured snapshot twice",
    )

    _add_branch_arguments(idempotence)

    # Continuous synchronization
    sub.add_parser(
        "daemon",
        help="start continuous synchronization for all branches",
    )

    # Synchronization status
    status = sub.add_parser(
        "status",
        help="show sanitized synchronization status",
    )

    _add_branch_arguments(status, allow_all=True)

    # Review commands
    review = sub.add_parser(
        "review",
        help="list or resolve review candidates",
    )

    review_sub = review.add_subparsers(
        dest="review_action",
        required=True,
    )

    review_list = review_sub.add_parser(
        "list",
        help="list review candidates",
    )

    _add_branch_arguments(review_list)

    review_list.add_argument(
        "--all",
        action="store_true",
        help="include resolved candidates",
    )

    resolve = review_sub.add_parser(
        "resolve",
        help="authorize one candidate decision",
    )

    _add_branch_arguments(resolve)

    resolve.add_argument("candidate_id")

    resolve.add_argument(
        "--decision",
        choices=("approve", "reject"),
        required=True,
    )

    resolve.add_argument(
        "--reviewer",
        default="local_operator",
    )

    args = parser.parse_args()

    try:

        if args.command == "preview":
            return _preview_command(args)

        if args.command == "initial":
            return _initial_command(
                args.branch or "PKPLY"
            )

        if args.command == "once":
            return _once_command(args)

        if args.command == "verify-idempotence":
            return _idempotence_command(
                args.branch or "PKPLY"
            )

        if args.command == "daemon":

            import logging

            logging.basicConfig(
                level=logging.INFO,
                format="%(message)s",
            )

            run_continuously(
                Settings.for_branch("PKPLY")
            )

            return 0

        if args.command == "status":
            return _status_scope_command(args)

        if args.command == "review":
            return _review_command(args)

        return 2

    except SyncFailure as exc:

        print(
            f"Synchronization stopped: "
            f"stage={exc.stage}; "
            f"exception_class={exc.exception_class}; "
            f"safe_error_code={exc.category}; "
            f"retries={exc.retry_count}.",
            file=sys.stderr,
        )

        if exc.category == "reauthorization_required":

            print(
                "Run stylora-sync preview interactively "
                "to reauthorize OAuth.",
                file=sys.stderr,
            )

        return 1

    except (ValueError, RuntimeError, FileNotFoundError) as exc:

        diagnostic = safe_diagnostic_code(
            "cli",
            type(exc).__name__,
            "cli_error",
        )

        print(
            f"Synchronization operation stopped: "
            f"{diagnostic}",
            file=sys.stderr,
        )

        return 1

    except Exception as exc:

        diagnostic = safe_diagnostic_code(
            "cli",
            type(exc).__name__,
            "sync_operation_failed",
        )

        print(
            f"Synchronization operation failed: "
            f"{diagnostic}",
            file=sys.stderr,
        )

        return 1


if __name__ == "__main__":
    raise SystemExit(main())
