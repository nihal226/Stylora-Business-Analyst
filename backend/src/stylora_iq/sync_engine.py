"""Full-snapshot synchronization with conservative matching and atomic changes."""

from __future__ import annotations

import hashlib
import re
import time
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from typing import Callable
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, selectinload
from stylora_iq.branches import get_branch_config
from stylora_iq.config import Settings
from stylora_iq.db.connection import create_app_engine
from stylora_iq.db.fingerprints import FINGERPRINT_VERSION, transaction_fingerprint
from stylora_iq.db.models import (
    AuditLog,
    Branch,
    DataQualityIssue,
    RejectedRow,
    SyncReviewCandidate,
    SyncRun,
    Transaction,
    TransactionRevision,
    TransactionService,
)
from stylora_iq.normalize import ParsedTransaction
from stylora_iq.pipeline import (
    PreparedSnapshot,
    _payment_group,
    _section_group,
    _fingerprints,
    _validate_snapshot_branch,
    insert_snapshot_rows,
    reconcile_database,
    reconcile_rows,
)


@dataclass(frozen=True)
class SyncResult:
    sync_run_id: uuid.UUID
    status: str
    source_rows: int
    accepted: int
    inserted: int
    unchanged: int
    corrected: int
    pending_review: int
    rejected: int
    quarantined: int
    retry_count: int
    duration_seconds: float
    api_calls: int
    peak_memory_mb: float
    branch_id: str = "PKPLY"


class SyncFailure(RuntimeError):
    def __init__(self, category: str, retry_count: int = 0, *, stage: str = "source_fetch", exception_class: str = "Exception"):
        self.category = category
        self.retry_count = retry_count
        self.stage = stage
        self.exception_class = _safe_exception_class(exception_class)
        super().__init__(category)


def _safe_exception_class(value: str) -> str:
    """Permit only a short class identifier; never use exception text in diagnostics."""
    if re.fullmatch(r"[A-Za-z][A-Za-z0-9]{0,23}", value or ""):
        return value
    return "Exception"


def safe_diagnostic_code(stage: str, exception_class: str, category: str) -> str:
    allowed_stages = {
        "lock_acquisition", "attempt_initialization", "source_fetch", "snapshot_reconciliation",
        "load_active_transactions", "compare_snapshot_fingerprints", "persist_review_candidates",
        "check_snapshot_completeness", "persist_diagnostics", "insert_transactions",
        "financial_reconciliation", "update_checkpoints", "failure_recording", "cli",
    }
    safe_stage = stage if stage in allowed_stages else "cli"
    safe_class = _safe_exception_class(exception_class)
    allowed_categories = {
        "reauthorization_required", "permission_or_scope_error", "network_timeout", "rate_limited",
        "upstream_unavailable", "database_integrity_error", "database_operational_error", "database_error",
        "sync_operation_failed", "cli_error",
    }
    safe_category = category if category in allowed_categories else "sync_operation_failed"
    return f"{safe_stage}:{safe_class}:{safe_category}"


def _anchor(date_value, submitted_at, customer_id):
    if submitted_at is None:
        timestamp = None
    else:
        aware = submitted_at.replace(tzinfo=ZoneInfo("Asia/Kolkata")) if submitted_at.tzinfo is None else submitted_at
        timestamp = aware.astimezone(ZoneInfo("UTC")).isoformat(timespec="microseconds")
    return date_value, timestamp, customer_id


def _fingerprint_row(row: ParsedTransaction) -> tuple[int, str]:
    fp = transaction_fingerprint(
        branch_id=row.branch_id,
        transaction_date=row.transaction_date,
        submitted_at=row.submitted_at,
        bill_amount_inr=row.bill_amount_inr,
        staff_id=row.staff_id,
        staff_source=row.staff_name,
        service_labels=row.services,
        payment_mode_source=row.payment_mode_source,
        salon_section_source=row.salon_section_source,
    )
    return fp.version, fp.digest


def _insert_candidate(session: Session, *, run_id, branch_id, transaction_id, candidate_type, version, fingerprint, occurrence, reason) -> bool:
    existing = session.scalar(select(SyncReviewCandidate.candidate_id).where(
        SyncReviewCandidate.branch_id == branch_id,
        SyncReviewCandidate.candidate_type == candidate_type,
        SyncReviewCandidate.status == "pending",
        SyncReviewCandidate.transaction_id == transaction_id,
        SyncReviewCandidate.fingerprint_version == version,
        SyncReviewCandidate.candidate_fingerprint == fingerprint,
        SyncReviewCandidate.occurrence_id == occurrence,
    ).limit(1))
    if existing:
        return False
    session.add(SyncReviewCandidate(
        branch_id=branch_id,
        sync_run_id=run_id,
        transaction_id=transaction_id,
        candidate_type=candidate_type,
        fingerprint_version=version,
        candidate_fingerprint=fingerprint,
        occurrence_id=occurrence,
        reason_code=reason,
    ))
    return True



def _store_diagnostics(
    session: Session,
    snapshot: PreparedSnapshot,
    run_id,
    transaction_lookup: dict[tuple[int, str, int], uuid.UUID],
) -> None:

    branch_id = _validate_snapshot_branch(snapshot)

    run = session.get(SyncRun, run_id)

    if run is None or run.branch_id != branch_id:
        raise RuntimeError(
            "Diagnostic synchronization branch mismatch."
        )

    issues: list[dict] = []

    fingerprint_rows, _ = _fingerprints(
        snapshot.transactions
    )

    for row, digest, occurrence in fingerprint_rows:

        transaction_id = transaction_lookup.get(
            (FINGERPRINT_VERSION, digest, occurrence)
        )

        for code in row.quality_flags:

            severity = (
                "informational"
                if code in {
                    "missing_customer_name",
                    "zero_value_bill",
                }
                else "warning"
            )

            issues.append({
                "branch_id": branch_id,
                "sync_run_id": run_id,
                "transaction_id": transaction_id,
                "severity": severity,
                "issue_code": code,
                "field_name": (
                    code.removeprefix("missing_")
                    .removeprefix("invalid_")
                ),
            })

    for item in snapshot.quarantined:

        issues.append({
            "branch_id": branch_id,
            "sync_run_id": run_id,
            "transaction_id": None,
            "severity": "warning",
            "issue_code": item.reason_code,
            "field_name": "transaction_date",
        })

    for item in snapshot.rejected:

        for code in item.reason_codes:

            issues.append({
                "branch_id": branch_id,
                "sync_run_id": run_id,
                "transaction_id": None,
                "severity": "critical",
                "issue_code": code,
                "field_name": (
                    code.removeprefix("missing_")
                    .removeprefix("invalid_")
                ),
            })

    for position in range(0, len(issues), 1000):

        session.execute(
            pg_insert(DataQualityIssue).values(
                issues[position:position + 1000]
            )
        )

    rejects = [
        {
            "branch_id": branch_id,
            "sync_run_id": run_id,
            "reason_code": "+".join(item.reason_codes),
            "source_row_number": item.source_row_number,
        }
        for item in snapshot.rejected
    ]

    for position in range(0, len(rejects), 1000):

        session.execute(
            pg_insert(RejectedRow).values(
                rejects[position:position + 1000]
            )
        )



def _detect_incomplete(session: Session, snapshot: PreparedSnapshot, settings: Settings) -> bool:
    active_count = session.scalar(select(func.count()).select_from(Transaction).where(
        Transaction.branch_id == settings.branch_id, Transaction.is_active.is_(True)
    )) or 0
    if active_count and not snapshot.source_rows:
        return True
    if active_count and len(snapshot.transactions) < active_count * (1 - settings.max_snapshot_reduction_fraction):
        return True
    return False


def recover_interrupted_runs(session: Session, branch_id: str = "PKPLY") -> int:
    """Close abandoned started attempts after the per-branch lock is acquired."""
    abandoned = session.execute(text("""
        UPDATE stylora.sync_runs
        SET status='failed', error_code='interrupted_run_recovered', finished_at=now()
        WHERE branch_id=:branch AND status='started'
          AND started_at < now() - interval '10 minutes'
        RETURNING sync_run_id
    """), {"branch": branch_id}).scalars().all()
    for abandoned_id in abandoned:
        session.add(AuditLog(branch_id=branch_id, sync_run_id=abandoned_id,
            entity_type="sync_run", entity_id=abandoned_id,
            action="interrupted_sync_marked_failed", changed_fields=["interrupted_run_recovered"]))
    return len(abandoned)


def reconcile_snapshot_in_transaction(session: Session, snapshot: PreparedSnapshot, *, run: SyncRun, settings: Settings,
                                      stage_callback: Callable[[str], None] | None = None) -> SyncResult:
    """Apply only unambiguous additions. Caller owns transaction and branch lock."""
    def mark(stage_name: str) -> None:
        if stage_callback is not None:
            stage_callback(stage_name)

    branch_id = get_branch_config(
    settings.branch_id
    ).branch_id

    if settings.branch_id != branch_id:
        raise ValueError(
            "Synchronization branch is not canonical."
        )

    if _validate_snapshot_branch(snapshot) != branch_id:
        raise ValueError(
            "Snapshot and settings branch mismatch."
        )

    if run.branch_id != branch_id:
        raise ValueError(
            "Synchronization run branch mismatch."
        )

    if not session.in_transaction():
        raise RuntimeError(
            "Snapshot reconciliation requires an active transaction."
        )

    branch = session.get(Branch, branch_id)

    if branch is None or not branch.is_active:
        raise RuntimeError(
            f"Branch {branch_id} is not registered or active."
        )

    started = time.monotonic()
    mark("compare_snapshot_fingerprints")
    incoming_rows, incoming_counts = _fingerprints(snapshot.transactions)
    mark("load_active_transactions")
    active = list(session.scalars(
        select(Transaction).where(Transaction.branch_id == branch_id, Transaction.is_active.is_(True)).options(selectinload(Transaction.services))
    ))
    old_groups: defaultdict[tuple[int, str], list[Transaction]] = defaultdict(list)
    for row in active:
        old_groups[(row.fingerprint_version, row.source_fingerprint)].append(row)
    for group in old_groups.values():
        group.sort(key=lambda tx: tx.occurrence_id)

    incoming_by_key: defaultdict[tuple[int, str], list[tuple[ParsedTransaction, str, int]]] = defaultdict(list)
    for row, digest, occurrence in incoming_rows:
        incoming_by_key[(FINGERPRINT_VERSION, digest)].append((row, digest, occurrence))

    additions: list[tuple[ParsedTransaction, str, int]] = []
    removals: list[Transaction] = []
    unchanged = 0
    mark("compare_snapshot_fingerprints")
    for key in set(old_groups) | set(incoming_by_key):
        old = old_groups.get(key, [])
        new = incoming_by_key.get(key, [])
        unchanged += min(len(old), len(new))
        if len(new) > len(old):
            additions.extend(new[len(old):])
        elif len(old) > len(new):
            removals.extend(old[len(new):])

    # Terminal review decisions are durable: accepted/rejected proposals are not
    # recreated on every identical full snapshot.
    resolved = list(session.scalars(select(SyncReviewCandidate).where(
        SyncReviewCandidate.branch_id == branch_id,
        SyncReviewCandidate.status.in_(("approved", "rejected")),
    )))
    ignored_old: set[uuid.UUID] = set()
    ignored_new: set[tuple[str, int]] = set()
    has_review_exemptions = False
    for candidate in resolved:
        if candidate.status == "rejected" and candidate.candidate_type in {"removal", "correction"} and candidate.transaction_id:
            ignored_old.add(candidate.transaction_id)
            has_review_exemptions = True
        if candidate.status == "rejected" and candidate.candidate_type in {"correction", "possible_duplicate"}:
            ignored_new.add((candidate.candidate_fingerprint, candidate.occurrence_id or 1))
            has_review_exemptions = True
    removals = [row for row in removals if row.transaction_id not in ignored_old]
    additions = [item for item in additions if (item[1], item[2]) not in ignored_new]

    # Pair only a unique same-day, same-submission-time, same-customer candidate.
    # Everything else in a changed snapshot remains pending rather than inflating revenue.
    old_anchor: defaultdict[tuple, list[Transaction]] = defaultdict(list)
    new_anchor: defaultdict[tuple, list[tuple[ParsedTransaction, str, int]]] = defaultdict(list)
    for old in removals:
        old_anchor[_anchor(old.transaction_date, old.submitted_at, old.customer_id)].append(old)
    for item in additions:
        new_anchor[_anchor(item[0].transaction_date, item[0].submitted_at, item[0].customer_id)].append(item)
    paired_old: set[uuid.UUID] = set()
    paired_new: set[tuple[str, int]] = set()
    candidates_added = 0
    mark("persist_review_candidates")
    for anchor in set(old_anchor) & set(new_anchor):
        old_list, new_list = old_anchor[anchor], new_anchor[anchor]
        if len(old_list) == len(new_list) == 1:
            old, new_item = old_list[0], new_list[0]
            _, digest, occurrence = new_item
            candidates_added += _insert_candidate(
                session, run_id=run.sync_run_id, branch_id=branch_id,
                transaction_id=old.transaction_id, candidate_type="correction",
                version=FINGERPRINT_VERSION, fingerprint=digest, occurrence=occurrence,
                reason="unique_anchor_changed_fingerprint",
            )
            paired_old.add(old.transaction_id)
            paired_new.add((digest, occurrence))
    for old in removals:
        if old.transaction_id in paired_old:
            continue
        candidates_added += _insert_candidate(
            session, run_id=run.sync_run_id, branch_id=branch_id,
            transaction_id=old.transaction_id, candidate_type="removal",
            version=old.fingerprint_version, fingerprint=old.source_fingerprint,
            occurrence=old.occurrence_id, reason="source_occurrence_missing",
        )
    for row, digest, occurrence in additions:
        if (digest, occurrence) in paired_new:
            continue
        if removals:
            candidates_added += _insert_candidate(
                session, run_id=run.sync_run_id, branch_id=branch_id,
                transaction_id=None, candidate_type="possible_duplicate",
                version=FINGERPRINT_VERSION, fingerprint=digest, occurrence=occurrence,
                reason="snapshot_additions_and_removals_require_review",
            )

    pending_count = session.scalar(select(func.count()).select_from(SyncReviewCandidate).where(
        SyncReviewCandidate.branch_id == branch_id, SyncReviewCandidate.status == "pending"
    )) or 0
    mark("check_snapshot_completeness")
    incomplete = False if has_review_exemptions else _detect_incomplete(session, snapshot, settings)
    run.snapshot_digest = snapshot.snapshot_digest
    run.fingerprint_version = FINGERPRINT_VERSION
    run.rows_observed = snapshot.source_rows
    run.rows_accepted = len(snapshot.transactions)
    run.rows_rejected = len(snapshot.rejected)
    run.rows_quarantined = len(snapshot.quarantined)
    run.rows_pending_review = pending_count
    run.rows_unchanged = unchanged

    if incomplete:
        session.add(DataQualityIssue(branch_id=branch_id, sync_run_id=run.sync_run_id,
            severity="critical", issue_code="snapshot_suspiciously_incomplete", field_name="source_snapshot"))
        status = "review_required"
        inserted = 0
    else:
        # Rejected/quarantine and quality diagnostics are safe per-run operational evidence.
        # Accepted rows are inserted only when no unresolved ambiguity could duplicate a bill.
        if pending_count:
            mark("persist_diagnostics")
            _store_diagnostics(session, snapshot, run.sync_run_id, {})
            status = "review_required"
            inserted = 0
        else:
            mark("insert_transactions")
            add_snapshot = PreparedSnapshot(
    source_rows=snapshot.source_rows,
    transactions=tuple(
        item[0] for item in additions
    ),
    quarantined=snapshot.quarantined,
    rejected=snapshot.rejected,
    snapshot_digest=snapshot.snapshot_digest,
    fingerprint_counts=Counter(incoming_counts),
    parse_summary=snapshot.parse_summary,
    branch_id=branch_id,
)
            inserted = insert_snapshot_rows(
                session, add_snapshot, run_id=run.sync_run_id, write_diagnostics=False,
                fingerprinted_rows=additions,
            )
            mark("persist_diagnostics")
            rows, _ = _fingerprints(snapshot.transactions)
            lookup_rows = session.execute(text("""
                SELECT transaction_id, fingerprint_version, source_fingerprint, occurrence_id
                FROM stylora.transactions WHERE branch_id=:branch_id AND is_active=true
            """), {"branch_id": branch_id}).all()
            lookup = {(row.fingerprint_version, row.source_fingerprint, row.occurrence_id): row.transaction_id for row in lookup_rows}
            _store_diagnostics(session, snapshot, run.sync_run_id, lookup)
            # Independent Decimal reconciliation includes exactly one row per active bill.
            expected_rows = [row for row, _, _ in rows if row.transaction_date >= settings.data_start_date]
            expected = reconcile_rows(expected_rows)
            mark("financial_reconciliation")
            actual_rows = session.execute(text("""
                SELECT transaction_date, bill_amount_inr, payment_mode_source, salon_section_source, customer_id
                FROM stylora.transactions WHERE branch_id=:branch_id AND is_active=true
            """), {"branch_id": branch_id}).all()
            # For non-initial sync, database may contain only current source snapshot after safe changes.
            actual_revenue = sum((Decimal(row.bill_amount_inr) for row in actual_rows), Decimal("0.00"))
            actual_count = len(actual_rows)
            if has_review_exemptions:
                pass  # Explicit human decisions may intentionally keep business state unlike the current source.
            elif not removals and not pending_count and actual_count == expected.transaction_count and actual_revenue == expected.revenue:
                pass
            elif not pending_count and not incomplete:
                # Deletions are never applied automatically; this branch is only defensive.
                raise RuntimeError("Active transaction state failed snapshot reconciliation.")
            run.rows_applied = inserted
            run.rows_inserted = inserted
            status = "no_change" if inserted == 0 and unchanged == len(snapshot.transactions) else "succeeded"
    run.status = status
    run.finished_at = func.now()
    mark("update_checkpoints")
    session.execute(text("UPDATE stylora.branches SET latest_observed_sync_run_id=:run_id WHERE branch_id=:branch_id"), {"run_id": run.sync_run_id, "branch_id": branch_id})
    if status in {"succeeded", "no_change"}:
        session.execute(text("UPDATE stylora.branches SET latest_applied_sync_run_id=:run_id WHERE branch_id=:branch_id"), {"run_id": run.sync_run_id, "branch_id": branch_id})
    session.add(AuditLog(branch_id=branch_id, sync_run_id=run.sync_run_id,
        entity_type="sync_run", entity_id=run.sync_run_id,
        action=f"sync_{status}", changed_fields=["snapshot_observed", "business_state_applied" if status in {"succeeded", "no_change"} else "business_state_unchanged"]))
    return SyncResult(
    sync_run_id=run.sync_run_id,
    status=status,
    source_rows=snapshot.source_rows,
    accepted=len(snapshot.transactions),
    inserted=inserted,
    unchanged=unchanged,
    corrected=0,
    pending_review=pending_count,
    rejected=len(snapshot.rejected),
    quarantined=len(snapshot.quarantined),
    retry_count=run.retry_count,
    duration_seconds=time.monotonic() - started,
    api_calls=1,
    peak_memory_mb=0.0,
    branch_id=branch_id,
)


def _error_category(exc: Exception) -> str:
    from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
    if isinstance(exc, IntegrityError):
        return "database_integrity_error"
    if isinstance(exc, OperationalError):
        return "database_operational_error"
    if isinstance(exc, SQLAlchemyError):
        return "database_error"
    message = str(exc).casefold()
    if "401" in message or "oauth" in message or "refresh" in message or "reauthor" in message:
        return "reauthorization_required"
    if "403" in message:
        return "permission_or_scope_error"
    if "timeout" in message or "timed out" in message:
        return "network_timeout"
    if "429" in message:
        return "rate_limited"
    if re.search(r"\b5\d\d\b", message):
        return "upstream_unavailable"
    return "sync_operation_failed"


def read_with_retries(fetch: Callable, settings: Settings, *, sleep=time.sleep, jitter=None):
    import random
    jitter = jitter or random.uniform
    retries = 0
    while True:
        try:
            return fetch(), retries
        except Exception as exc:
            category = _error_category(exc)
            transient = category in {"network_timeout", "rate_limited", "upstream_unavailable"}
            if not transient or retries >= settings.max_sync_retries:
                raise SyncFailure(category, retries, stage="source_fetch", exception_class=type(exc).__name__) from None
            delay = min(60.0, 1.0 * (2 ** retries)) + jitter(0, 0.5)
            sleep(delay)
            retries += 1


def run_once(settings: Settings, *, snapshot_fetcher: Callable[[], PreparedSnapshot],
             api_calls_per_read: int = 1) -> SyncResult:
    """Fetch and synchronize one complete snapshot under a session-level branch lock."""
    branch_id = get_branch_config(
    settings.branch_id
    ).branch_id

    if settings.branch_id != branch_id:
        raise ValueError(
            "Synchronization branch is not canonical."
        )
    engine = create_app_engine(database_name="stylora_iq")
    connection = engine.connect()
    lock_key = int.from_bytes(hashlib.sha256(f"stylora:{settings.branch_id}".encode()).digest()[:8], "big", signed=True)
    run_id = uuid.uuid4()
    acquired = False
    session = Session(bind=connection, expire_on_commit=False)
    started = time.monotonic()
    import tracemalloc
    was_tracing = tracemalloc.is_tracing()
    if not was_tracing:
        tracemalloc.start()
    tracemalloc.reset_peak()
    snapshot = None
    retries = 0
    stage = "lock_acquisition"
    try:
        acquired = bool(connection.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": lock_key}).scalar_one())
        connection.commit()
        if not acquired:
            raise RuntimeError(
                f"A {branch_id} synchronization is already running."
            )
        
        stage = "attempt_initialization"

        with session.begin():

            branch = session.get(Branch, branch_id)

            if branch is None:
                raise RuntimeError(
                    f"Branch {branch_id} is not registered."
                )

            if not branch.is_active:
                raise RuntimeError(
                    f"Branch {branch_id} is inactive."
                )

            if branch.latest_applied_sync_run_id is None:
                raise RuntimeError(
                    f"Branch {branch_id} requires initial ingestion."
                )

            recover_interrupted_runs(
                session,
                branch_id,
            )

            session.add(
                SyncRun(
                    sync_run_id=run_id,
                    branch_id=branch_id,
                    status="started",
                )
            )

        stage = "source_fetch"
        try:
            snapshot, retries = read_with_retries(snapshot_fetcher, settings)
        except Exception as exc:
            retries = getattr(exc, "retry_count", retries)
            error_class = getattr(exc, "exception_class", type(exc).__name__)
            category = getattr(exc, "category", _error_category(exc))
            diagnostic = safe_diagnostic_code("source_fetch", error_class, category)
            with session.begin():
                run = session.get(SyncRun, run_id)
                run.status = "failed"
                run.error_code = diagnostic
                run.retry_count = retries
                run.finished_at = func.now()
                session.add(AuditLog(branch_id=settings.branch_id, sync_run_id=run_id, entity_type="sync_run", entity_id=run_id,
                    action="sync_failed", changed_fields=[run.error_code]))
            raise SyncFailure(category, retries, stage="source_fetch", exception_class=error_class) from None
        stage = "snapshot_reconciliation"
        def set_reconciliation_stage(stage_name: str) -> None:
            nonlocal stage
            stage = stage_name
        with session.begin():
            run = session.get(SyncRun, run_id)
            run.retry_count = retries
            result = reconcile_snapshot_in_transaction(session, snapshot, run=run, settings=settings,
                                                       stage_callback=set_reconciliation_stage)
            _, peak_memory = tracemalloc.get_traced_memory()
            return replace(result, retry_count=retries, duration_seconds=time.monotonic() - started,
                           api_calls=retries + api_calls_per_read, peak_memory_mb=round(peak_memory / 1024 / 1024, 2))
    except Exception as exc:
        if session.in_transaction():
            session.rollback()
        failure_stage = getattr(exc, "stage", stage)
        exception_class = getattr(exc, "exception_class", type(exc).__name__)
        category = getattr(exc, "category", _error_category(exc))
        # Preserve a sanitized failed attempt after a transactional rollback.
        try:
            with session.begin():
                run = session.get(SyncRun, run_id)
                if run is not None and run.status == "started":
                    run.status = "failed"
                    run.error_code = safe_diagnostic_code(failure_stage, exception_class, category)
                    run.retry_count = retries
                    run.finished_at = func.now()
                    session.add(AuditLog(branch_id=settings.branch_id, sync_run_id=run_id, entity_type="sync_run", entity_id=run_id,
                        action="sync_failed", changed_fields=[run.error_code]))
        except Exception:
            pass
        if isinstance(exc, SyncFailure):
            raise
        raise SyncFailure(category, retries, stage=failure_stage, exception_class=exception_class) from None
    finally:
        session.close()
        if acquired:
            try:
                connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": lock_key})
                connection.commit()
            except Exception:
                connection.rollback()
        connection.close()
        engine.dispose()
        if not was_tracing:
            tracemalloc.stop()
