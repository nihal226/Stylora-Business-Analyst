"""Deterministic snapshot preparation, preview, persistence, and reconciliation."""

from __future__ import annotations

import hashlib
import json
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Iterable
from zoneinfo import ZoneInfo
from stylora_iq.branches import get_branch_config

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from stylora_iq.db.fingerprints import FINGERPRINT_VERSION, transaction_fingerprint
from stylora_iq.db.models import (
    AuditLog,
    Branch,
    Customer,
    DataQualityIssue,
    PaymentMode,
    RejectedRow,
    SalonSection,
    Service,
    ServiceAlias,
    Staff,
    SyncRun,
    Transaction,
    TransactionService,
)
from stylora_iq.normalize import ParseSummary, ParsedTransaction, parse_transactions, validate_headers


SCHEMA = "stylora"
BATCH_SIZE = 1000


@dataclass(frozen=True)
class PreparedSnapshot:
    source_rows: int
    transactions: tuple[ParsedTransaction, ...]
    quarantined: tuple
    rejected: tuple
    snapshot_digest: str
    fingerprint_counts: Counter[tuple[int, str]]
    parse_summary: ParseSummary
    branch_id: str = "PKPLY"

def _validate_snapshot_branch(
    snapshot: PreparedSnapshot,
) -> str:

    config = get_branch_config(snapshot.branch_id)
    branch_id = config.branch_id

    if snapshot.branch_id != branch_id:
        raise ValueError(
            "Snapshot branch identifier is not canonical."
        )

    if any(
        row.branch_id != branch_id
        for row in snapshot.transactions
    ):
        raise ValueError(
            "Snapshot contains transactions from another branch."
        )

    return branch_id

@dataclass(frozen=True)
class Reconciliation:
    transaction_count: int
    revenue: Decimal
    monthly_counts: dict[str, int]
    monthly_amounts: dict[str, Decimal]
    payment_counts: dict[str, int]
    payment_amounts: dict[str, Decimal]
    section_counts: dict[str, int]
    section_amounts: dict[str, Decimal]
    identified_customers: int
    distinct_customers: int


def _fingerprints(transactions: Iterable[ParsedTransaction]) -> tuple[list[tuple[ParsedTransaction, str, int]], Counter[tuple[int, str]]]:
    counts: Counter[tuple[int, str]] = Counter()
    result: list[tuple[ParsedTransaction, str, int]] = []
    for row in transactions:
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
        key = (fp.version, fp.digest)
        counts[key] += 1
        result.append((row, fp.digest, counts[key]))
    return result, counts



def prepare_snapshot(
    values: list[list[object]],
    settings,
    *,
    as_of_date: date | None = None,
) -> PreparedSnapshot:

    config = get_branch_config(settings.branch_id)

    if not values:
        raise ValueError(
            "The configured worksheet returned no header or rows."
        )

    # Validate the branch-specific worksheet structure.
    validate_headers(
        values[0],
        branch_id=config.branch_id,
    )

    raw_rows = values[1:]

    # Normalize using branch-specific configuration.
    parsed = parse_transactions(
        raw_rows,
        start_date=settings.data_start_date,
        branch_id=config.branch_id,
        customer_id_secret=settings.customer_id_secret,
        date_locale=settings.spreadsheet_locale,
        business_timezone=settings.business_timezone,
        as_of_date=as_of_date,
        first_source_row_number=config.first_source_row_number,
    )

    # Preserve existing fingerprint behavior.
    _, counts = _fingerprints(parsed.transactions)

    future_counts: Counter[str] = Counter()

    for item in parsed.quarantined_transactions:
        serial = (
            f"future|{item.transaction_date.isoformat()}|"
            f"{item.bill_amount_inr:.2f}"
        )

        future_counts[
            hashlib.sha256(serial.encode()).hexdigest()
        ] += 1

    rejected_counts = Counter(
        code
        for item in parsed.rejected_transactions
        for code in item.reason_codes
    )

    # Preserve the existing snapshot digest format.
    safe_manifest = {
        "fingerprint_version": FINGERPRINT_VERSION,
        "transactions": sorted([
            [version, digest, count]
            for (version, digest), count in counts.items()
        ]),
        "future": sorted(future_counts.items()),
        "rejected_reason_counts": sorted(
            rejected_counts.items()
        ),
        "source_rows": len(raw_rows),
    }

    digest = hashlib.sha256(
        json.dumps(
            safe_manifest,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()

    return PreparedSnapshot(
    source_rows=len(raw_rows),
    transactions=parsed.transactions,
    quarantined=parsed.quarantined_transactions,
    rejected=parsed.rejected_transactions,
    snapshot_digest=digest,
    fingerprint_counts=counts,
    parse_summary=parsed,
    branch_id=config.branch_id,
)



def _payment_group(label: str | None) -> str:
    normalized = (label or "").strip().casefold()
    if not normalized:
        return "missing"
    if normalized in {"cash", "cash payment"}:
        return "cash"
    if normalized in {"gpay", "google pay", "googlepay", "g pay"}:
        return "gpay"
    return "unmapped"


def _section_group(label: str | None) -> str:
    normalized = (label or "").strip().casefold()
    if not normalized:
        return "missing"
    if normalized in {"stylora gents", "gents", "stylora gents section"}:
        return "gents"
    if normalized in {"stylora womens", "stylora women's", "womens", "women's", "stylora womens section", "ladies"}:
        return "womens"
    return "unmapped"


def reconcile_rows(rows: Iterable[ParsedTransaction]) -> Reconciliation:
    items = tuple(rows)
    revenue = sum((item.bill_amount_inr for item in items), Decimal("0.00"))
    monthly_counts: Counter[str] = Counter()
    monthly_amounts: defaultdict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    payment_counts: Counter[str] = Counter()
    payment_amounts: defaultdict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    section_counts: Counter[str] = Counter()
    section_amounts: defaultdict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    customers = {item.customer_id for item in items if item.customer_id}
    for item in items:
        month = item.transaction_date.strftime("%Y-%m")
        payment = _payment_group(item.payment_mode_source)
        section = _section_group(item.salon_section_source)
        monthly_counts[month] += 1
        monthly_amounts[month] += item.bill_amount_inr
        payment_counts[payment] += 1
        payment_amounts[payment] += item.bill_amount_inr
        section_counts[section] += 1
        section_amounts[section] += item.bill_amount_inr
    if sum(monthly_counts.values()) != len(items):
        raise RuntimeError("Monthly bill-count reconciliation failed.")
    if sum(monthly_amounts.values(), Decimal("0.00")) != revenue:
        raise RuntimeError("Monthly revenue reconciliation failed.")
    if sum(payment_counts.values()) != len(items) or sum(payment_amounts.values(), Decimal("0.00")) != revenue:
        raise RuntimeError("Payment reconciliation failed.")
    if sum(section_counts.values()) != len(items) or sum(section_amounts.values(), Decimal("0.00")) != revenue:
        raise RuntimeError("Section reconciliation failed.")
    return Reconciliation(
        transaction_count=len(items),
        revenue=revenue,
        monthly_counts=dict(monthly_counts),
        monthly_amounts=dict(monthly_amounts),
        payment_counts=dict(payment_counts),
        payment_amounts=dict(payment_amounts),
        section_counts=dict(section_counts),
        section_amounts=dict(section_amounts),
        identified_customers=sum(1 for item in items if item.customer_id),
        distinct_customers=len(customers),
    )



def print_preview(
    snapshot: PreparedSnapshot,
    reconciliation: Reconciliation,
    branch_id: str = "PKPLY",
) -> None:

    config = get_branch_config(branch_id)
    summary = snapshot.parse_summary

    if _validate_snapshot_branch(snapshot) != config.branch_id:
        raise ValueError("Snapshot branch mismatch.")

    eligible = reconciliation.transaction_count
    historical = summary.ignored_before_start_date
    rejected = len(snapshot.rejected)
    quarantined = len(snapshot.quarantined)

    accounted_rows = (
        eligible + historical + rejected + quarantined
    )

    if accounted_rows != snapshot.source_rows:
        raise RuntimeError(
            "Source row count reconciliation failed."
        )

    dates = [
        row.transaction_date
        for row in snapshot.transactions
    ]

    affected_bills = sum(
        1
        for row in snapshot.transactions
        if row.quality_flags
    )

    identity_coverage = (
        Decimal(reconciliation.identified_customers)
        / Decimal(eligible)
        * 100
        if eligible
        else Decimal("0.00")
    )

    print("\n" + "=" * 55)
    print(f"READ-ONLY PREVIEW: {config.branch_id}")
    print("=" * 55)

    print(f"Worksheet: {config.worksheet_name}")
    print(f"Source range: {config.cell_range}")

    print("\n--- Row reconciliation ---")

    print(f"Source rows scanned: {snapshot.source_rows}")
    print(f"Eligible bills: {eligible}")
    print(f"Historical rows excluded: {historical}")
    print(f"Rejected rows: {rejected}")
    print(f"Future-dated rows quarantined: {quarantined}")
    print(f"Accounted source rows: {accounted_rows}")

    print("\n--- Financial summary ---")

    print(
        f"Eligible recorded revenue: "
        f"INR {reconciliation.revenue:.2f}"
    )

    average_bill = (
        reconciliation.revenue / eligible
        if eligible
        else Decimal("0.00")
    )

    print(f"Average bill value: INR {average_bill:.2f}")

    print("\n--- Eligible date coverage ---")

    print(f"Earliest eligible date: {min(dates) if dates else 'N/A'}")
    print(f"Latest eligible date: {max(dates) if dates else 'N/A'}")

    print("\n--- Customer summary ---")

    print(
        f"Identified customer bills: "
        f"{reconciliation.identified_customers}"
    )

    print(
        f"Distinct pseudonymous customers: "
        f"{reconciliation.distinct_customers}"
    )

    print(f"Customer identity coverage: {identity_coverage:.2f}%")

    print("\n--- Data quality ---")

    print(
        f"Quality issue flags: "
        f"{summary.quality_issue_count}"
    )

    print(f"Bills affected by quality flags: {affected_bills}")

    if config.columns.salon_section is None:
        print("Salon section: Not available in source")

    print("\n--- Monthly breakdown ---")

    for month in sorted(reconciliation.monthly_counts):
        count = reconciliation.monthly_counts[month]
        revenue = reconciliation.monthly_amounts[month]

        print(
            f"{month} | Bills: {count} | "
            f"Revenue: INR {revenue:.2f}"
        )

    print("\n--- Validation ---")

    print("Source row counts reconciled.")
    print("Monthly, payment and section totals reconciled.")
    print("No database writes performed by this preview.")
    print("No customer identities or credentials displayed.")


def _batches(items: list[dict], size: int = BATCH_SIZE):
    for position in range(0, len(items), size):
        yield items[position:position + size]


def _insert_ignore(session: Session, model, rows: list[dict], conflict_columns: list[str]) -> None:
    for batch in _batches(rows):
        if not batch:
            continue
        statement = pg_insert(model).values(batch).on_conflict_do_nothing(index_elements=conflict_columns)
        session.execute(statement)



def _catalogue_maps(
    session: Session,
    branch_id: str = "PKPLY",
):

    branch_id = get_branch_config(branch_id).branch_id

    services = {
        row.normalized_alias: row.service_id
        for row in session.scalars(
            select(ServiceAlias).where(
                ServiceAlias.branch_id == branch_id,
                ServiceAlias.approved_by.is_not(None),
                ServiceAlias.approved_at.is_not(None),
            )
        )
    }

    payment = {
        row.canonical_label.strip().casefold():
        row.payment_mode_id
        for row in session.scalars(
            select(PaymentMode).where(
                PaymentMode.is_approved.is_(True)
            )
        )
    }

    sections = {
        row.canonical_label.strip().casefold():
        row.section_id
        for row in session.scalars(
            select(SalonSection).where(
                SalonSection.is_approved.is_(True)
            )
        )
    }

    return services, payment, sections



def insert_snapshot_rows(
    session: Session,
    snapshot: PreparedSnapshot,
    *,
    run_id: uuid.UUID,
    require_empty: bool = False,
    write_diagnostics: bool = True,
    fingerprinted_rows: list[tuple[ParsedTransaction, str, int]] | None = None,
) -> int:
    """Insert accepted transaction rows in the caller's atomic transaction."""
    
    branch_id = _validate_snapshot_branch(snapshot)

    if not session.in_transaction():
        raise RuntimeError(
            "Snapshot insertion requires an active transaction."
        )

    branch = session.get(Branch, branch_id)

    if branch is None:
        raise RuntimeError(
            f"The approved {branch_id} branch seed is missing."
        )

    if not branch.is_active:
        raise RuntimeError(
            f"Branch {branch_id} is inactive."
        )

    run = session.get(SyncRun, run_id)

    if run is None or run.branch_id != branch_id:
        raise RuntimeError(
            "Synchronization run branch mismatch."
        )

    if fingerprinted_rows is not None:
        if any(
            row.branch_id != branch_id
            for row, _, _ in fingerprinted_rows
        ):
            raise ValueError(
                "Fingerprinted transaction branch mismatch."
            )

    existing_count = session.scalar(
        select(func.count())
        .select_from(Transaction)
        .where(Transaction.branch_id == branch_id)
    )

    if require_empty and existing_count:
        raise RuntimeError(
            f"Initial import requires an empty "
            f"{branch_id} transaction population."
        )


    staff_rows = sorted({(row.branch_id, row.staff_id) for row in snapshot.transactions if row.staff_id})
    customer_rows = sorted({(row.branch_id, row.customer_id) for row in snapshot.transactions if row.customer_id})
    _insert_ignore(session, Staff, [dict(branch_id=b, staff_id=s) for b, s in staff_rows], ["branch_id", "staff_id"])
    _insert_ignore(session, Customer, [dict(branch_id=b, customer_id=c) for b, c in customer_rows], ["branch_id", "customer_id"])

    service_map, payment_map, section_map = _catalogue_maps(
    session,
    branch_id=branch_id,
)
    payment_aliases = {"cash payment": "cash", "google pay": "gpay", "googlepay": "gpay", "g pay": "gpay"}
    service_rows: list[dict] = []
    transaction_rows: list[dict] = []
    if fingerprinted_rows is None:
        fingerprinted_rows, _ = _fingerprints(snapshot.transactions)
    occurrence_counts: Counter[tuple[int, str]] = Counter()
    for row, digest, occurrence_id in fingerprinted_rows:
        fp_version = FINGERPRINT_VERSION
        key = (fp_version, digest)
        occurrence_counts[key] = max(occurrence_counts[key], occurrence_id)
        transaction_id = uuid.uuid4()
        timestamp = row.submitted_at
        if timestamp is not None and timestamp.tzinfo is None:
            timestamp = timestamp.replace(
                tzinfo=ZoneInfo(branch.business_timezone)
            )
        payment_key = (row.payment_mode_source or "").strip().casefold()
        payment_key = payment_aliases.get(payment_key, payment_key)
        section_key = (row.salon_section or "").strip().casefold()
        transaction_rows.append({
            "transaction_id": transaction_id,
            "branch_id": branch_id,
            "customer_id": row.customer_id,
            "staff_id": row.staff_id,
            "staff_source": row.staff_name,
            "transaction_date": row.transaction_date,
            "submitted_at": timestamp,
            "bill_amount_inr": row.bill_amount_inr,
            "gender": row.gender,
            "payment_mode_id": payment_map.get(payment_key),
            "payment_mode_source": row.payment_mode_source,
            "salon_section_id": section_map.get(section_key),
            "salon_section_source": row.salon_section_source,
            "sync_run_id": run_id,
            "source_fingerprint": digest,
            "fingerprint_version": fp_version,
            "occurrence_id": occurrence_id,
            "source_row_number": row.source_row_number,
        })
        for ordinal, label in enumerate(row.services, 1):
            alias_key = " ".join(label.casefold().split())
            service_rows.append({
                "branch_id": branch_id,
                "transaction_id": transaction_id,
                "ordinal": ordinal,
                "source_label": label,
                "service_id": service_map.get(alias_key),
            })

    _insert_ignore(session, Transaction, transaction_rows, ["branch_id", "fingerprint_version", "source_fingerprint", "occurrence_id"])
    _insert_ignore(session, TransactionService, service_rows, ["transaction_id", "ordinal"])

    if write_diagnostics:
        issues: list[dict] = []
        for (row, _digest, _occurrence), dbrow in zip(fingerprinted_rows, transaction_rows, strict=True):
            for code in row.quality_flags:
                severity = "informational" if code in {"missing_customer_name", "zero_value_bill"} else "warning"
                issues.append({"branch_id": branch_id, "sync_run_id": run_id, "transaction_id": dbrow["transaction_id"], "severity": severity, "issue_code": code, "field_name": code.removeprefix("missing_").removeprefix("invalid_")})
        for item in snapshot.quarantined:
            issues.append({"branch_id": branch_id, "sync_run_id": run_id, "transaction_id": None, "severity": "warning", "issue_code": item.reason_code, "field_name": "transaction_date"})
        for row in snapshot.rejected:
            for code in row.reason_codes:
                issues.append({"branch_id": branch_id, "sync_run_id": run_id, "transaction_id": None, "severity": "critical", "issue_code": code, "field_name": code.removeprefix("missing_").removeprefix("invalid_")})
        for batch in _batches(issues):
            if batch:
                session.execute(pg_insert(DataQualityIssue).values(batch))
        rejected = [
            {"branch_id": branch_id, "sync_run_id": run_id, "reason_code": "+".join(item.reason_codes), "source_row_number": item.source_row_number}
            for item in snapshot.rejected
        ]
        for batch in _batches(rejected):
            if batch:
                session.execute(pg_insert(RejectedRow).values(batch))

    return len(transaction_rows)


def reconcile_database(
    session: Session,
    expected: Reconciliation,
    branch_id: str = "PKPLY",
) -> Reconciliation:

    """Independent branch-level reconciliation."""

    branch_id = get_branch_config(branch_id).branch_id

    rows = session.execute(
        text("""
            SELECT transaction_date,
                   bill_amount_inr,
                   payment_mode_source,
                   salon_section_source,
                   customer_id
            FROM stylora.transactions
            WHERE branch_id = :branch_id
              AND is_active = true
            ORDER BY transaction_date, transaction_id
        """),
        {"branch_id": branch_id},
    ).all()

    
    # Reconcile in Python with Decimal, without joining one-to-many service rows.
    values = [
        (row.transaction_date, Decimal(row.bill_amount_inr), row.payment_mode_source,
         row.salon_section_source, row.customer_id)
        for row in rows
    ]
    amount = sum((row[1] for row in values), Decimal("0.00"))
    month_counts: Counter[str] = Counter()
    month_amounts: defaultdict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    payment_counts: Counter[str] = Counter()
    payment_amounts: defaultdict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    section_counts: Counter[str] = Counter()
    section_amounts: defaultdict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    for tx_date, bill, payment, section, _customer in values:
        month = tx_date.strftime("%Y-%m")
        pg, sg = _payment_group(payment), _section_group(section)
        month_counts[month] += 1; month_amounts[month] += bill
        payment_counts[pg] += 1; payment_amounts[pg] += bill
        section_counts[sg] += 1; section_amounts[sg] += bill
    actual = Reconciliation(
        len(values), amount, dict(month_counts), dict(month_amounts),
        dict(payment_counts), dict(payment_amounts), dict(section_counts), dict(section_amounts),
        sum(1 for row in values if row[4]), len({row[4] for row in values if row[4]}),
    )
    if actual != expected:
        raise RuntimeError("Source-to-database reconciliation failed; database transaction was rolled back.")
    return actual



def persist_initial_snapshot(
    session: Session,
    snapshot: PreparedSnapshot,
) -> tuple[uuid.UUID, Reconciliation]:

    """Persist an initial branch snapshot atomically."""

    if not session.in_transaction():
        raise RuntimeError(
            "Initial persistence requires an explicit "
            "caller-owned database transaction."
        )

    branch_id = _validate_snapshot_branch(snapshot)

    if not snapshot.transactions:
        raise RuntimeError(
            "Initial snapshot contains no eligible transactions."
        )

    # Branch-specific synchronization lock.
    lock_key = int.from_bytes(
        hashlib.sha256(
            f"stylora:{branch_id}".encode()
        ).digest()[:8],
        "big",
        signed=True,
    )

    if not session.scalar(
        text("SELECT pg_try_advisory_xact_lock(:key)"),
        {"key": lock_key},
    ):
        raise RuntimeError(
            f"A synchronization is already active for {branch_id}."
        )

    branch = session.get(Branch, branch_id)

    if branch is None:
        raise RuntimeError(
            f"Branch {branch_id} is not registered."
        )

    if not branch.is_active:
        raise RuntimeError(
            f"Branch {branch_id} is inactive."
        )

    if (
        branch.latest_observed_sync_run_id is not None
        or branch.latest_applied_sync_run_id is not None
    ):
        raise RuntimeError(
            f"Branch {branch_id} already has a synchronization checkpoint."
        )

    expected = reconcile_rows(snapshot.transactions)

    run_id = uuid.uuid4()

    run = SyncRun(
        sync_run_id=run_id,
        branch_id=branch_id,
        status="started",
        snapshot_digest=snapshot.snapshot_digest,
        fingerprint_version=FINGERPRINT_VERSION,
        rows_observed=snapshot.source_rows,
        rows_accepted=len(snapshot.transactions),
        rows_applied=len(snapshot.transactions),
        rows_inserted=len(snapshot.transactions),
        rows_rejected=len(snapshot.rejected),
        rows_quarantined=len(snapshot.quarantined),
    )

    session.add(run)
    session.flush()

    inserted = insert_snapshot_rows(
        session,
        snapshot,
        run_id=run_id,
        require_empty=True,
    )

    actual = reconcile_database(
        session,
        expected,
        branch_id=branch_id,
    )

    if inserted != expected.transaction_count:
        raise RuntimeError(
            "Initial insert count reconciliation failed."
        )

    session.execute(
        text("""
            UPDATE stylora.branches
            SET latest_observed_sync_run_id = :run_id,
                latest_applied_sync_run_id = :run_id
            WHERE branch_id = :branch_id
        """),
        {
            "run_id": run_id,
            "branch_id": branch_id,
        },
    )

    run.status = "succeeded"
    run.finished_at = func.now()

    session.add(
        AuditLog(
            branch_id=branch_id,
            sync_run_id=run_id,
            entity_type="sync_run",
            entity_id=run_id,
            action="initial_snapshot_persisted",
            changed_fields=[
                "transactions",
                "quality_issues",
                "rejected_rows",
            ],
        )
    )

    return run_id, actual
