"""Sanitized local review workflow for persistent synchronization candidates."""

from __future__ import annotations

import hashlib
import json
import uuid
from hashlib import sha256
from dataclasses import replace
from datetime import datetime, timezone

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, selectinload
from stylora_iq.branches import get_branch_config
from stylora_iq.db.fingerprints import FINGERPRINT_VERSION
from stylora_iq.db.models import (
    AuditLog,
    Branch,
    Customer,
    DataQualityIssue,
    PaymentMode,
    SalonSection,
    ServiceAlias,
    Staff,
    SyncReviewCandidate,
    SyncRun,
    Transaction,
    TransactionRevision,
    TransactionService,
)
from stylora_iq.normalize import ParsedTransaction
from stylora_iq.pipeline import (
    PreparedSnapshot,
    _catalogue_maps,
    _fingerprints,
    _validate_snapshot_branch,
    insert_snapshot_rows,
)


class StaleReviewCandidate(RuntimeError):
    pass



def list_candidates(
    session: Session,
    branch_id: str = "PKPLY",
    *,
    pending_only: bool = True,
):
    branch_id = get_branch_config(branch_id).branch_id

    query = select(SyncReviewCandidate).where(
        SyncReviewCandidate.branch_id == branch_id
    )

    if pending_only:
        query = query.where(
            SyncReviewCandidate.status == "pending"
        )

    return list(
        session.scalars(
            query.order_by(
                SyncReviewCandidate.created_at,
                SyncReviewCandidate.candidate_id,
            )
        )
    )



def _matching_row(snapshot: PreparedSnapshot, version: int, digest: str, occurrence: int):
    for row, row_digest, row_occurrence in _fingerprints(snapshot.transactions)[0]:
        if version == FINGERPRINT_VERSION and row_digest == digest and row_occurrence == occurrence:
            return row
    return None


def _service_digest(labels: list[str]) -> str:
    payload = json.dumps(labels, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _aware(value):
    if value is None or value.tzinfo is not None:
        return value
    from zoneinfo import ZoneInfo
    return value.replace(tzinfo=ZoneInfo("Asia/Kolkata"))


def _upsert_identity(session: Session, row: ParsedTransaction) -> None:
    if row.customer_id:
        session.execute(pg_insert(Customer).values(branch_id=row.branch_id, customer_id=row.customer_id).on_conflict_do_nothing(index_elements=["branch_id", "customer_id"]))
    if row.staff_id:
        session.execute(pg_insert(Staff).values(branch_id=row.branch_id, staff_id=row.staff_id).on_conflict_do_nothing(index_elements=["branch_id", "staff_id"]))


def _mapped_ids(session: Session, row: ParsedTransaction):
    service_alias, payment_map, section_map = _catalogue_maps(
    session,
    branch_id=row.branch_id,
)
    payment_aliases = {"cash payment": "cash", "google pay": "gpay", "googlepay": "gpay", "g pay": "gpay"}
    payment_key = (row.payment_mode_source or "").strip().casefold()
    payment_key = payment_aliases.get(payment_key, payment_key)
    section_key = (row.salon_section or "").strip().casefold()
    return service_alias, payment_map.get(payment_key), section_map.get(section_key)


def _resolve_correction(session: Session, candidate: SyncReviewCandidate, transaction: Transaction,
                        row: ParsedTransaction, observed_run: SyncRun, reviewer: str) -> None:
    if not (
    candidate.branch_id
    == transaction.branch_id
    == row.branch_id
    == observed_run.branch_id
    ):
        raise ValueError(
            "Transaction correction branch mismatch."
        )
    _upsert_identity(session, row)
    service_map, payment_id, section_id = _mapped_ids(session, row)
    old_services = [item.source_label for item in sorted(transaction.services, key=lambda item: item.ordinal)]
    new_services = list(row.services)
    service_changed = old_services != new_services
    financial_changed = transaction.transaction_date != row.transaction_date or transaction.bill_amount_inr != row.bill_amount_inr
    classification_changed = any((
        transaction.submitted_at != _aware(row.submitted_at),
        transaction.customer_id != row.customer_id,
        transaction.staff_id != row.staff_id,
        transaction.staff_source != row.staff_name,
        transaction.gender != row.gender,
        transaction.payment_mode_source != row.payment_mode_source,
        transaction.salon_section_source != row.salon_section_source,
        service_changed,
    ))
    changed = []
    for code, different in (
        ("transaction_date", transaction.transaction_date != row.transaction_date),
        ("submitted_at", transaction.submitted_at != _aware(row.submitted_at)),
        ("bill_amount_inr", transaction.bill_amount_inr != row.bill_amount_inr),
        ("customer_id", transaction.customer_id != row.customer_id),
        ("staff", transaction.staff_id != row.staff_id or transaction.staff_source != row.staff_name),
        ("gender", transaction.gender != row.gender),
        ("payment_mode", transaction.payment_mode_source != row.payment_mode_source),
        ("salon_section", transaction.salon_section_source != row.salon_section_source),
        ("services", service_changed),
    ):
        if different:
            changed.append(code)
    if not changed:
        raise StaleReviewCandidate("This candidate no longer represents a change.")
    change_type = "financial_and_classification" if financial_changed and classification_changed else "financial" if financial_changed else "classification"
    revision_number = (session.scalar(select(func.max(TransactionRevision.revision_number)).where(TransactionRevision.transaction_id == transaction.transaction_id)) or 0) + 1
    session.add(TransactionRevision(
        branch_id=row.branch_id,
        transaction_id=transaction.transaction_id,
        revision_number=revision_number,
        change_type=change_type,
        approved_by=reviewer,
        reason_code="approved_source_correction",
        old_transaction_date=transaction.transaction_date,
        new_transaction_date=row.transaction_date,
        old_submitted_at=transaction.submitted_at,
        new_submitted_at=_aware(row.submitted_at),
        old_bill_amount_inr=transaction.bill_amount_inr,
        new_bill_amount_inr=row.bill_amount_inr,
        old_customer_id=transaction.customer_id,
        new_customer_id=row.customer_id,
        old_staff_id=transaction.staff_id,
        new_staff_id=row.staff_id,
        old_staff_source=transaction.staff_source,
        new_staff_source=row.staff_name,
        old_gender=transaction.gender,
        new_gender=row.gender,
        old_payment_mode_id=transaction.payment_mode_id,
        new_payment_mode_id=payment_id,
        old_payment_mode_source=transaction.payment_mode_source,
        new_payment_mode_source=row.payment_mode_source,
        old_salon_section_id=transaction.salon_section_id,
        new_salon_section_id=section_id,
        old_salon_section_source=transaction.salon_section_source,
        new_salon_section_source=row.salon_section_source,
        old_service_fingerprint=_service_digest(old_services),
        new_service_fingerprint=_service_digest(new_services),
        old_service_labels=old_services,
        new_service_labels=new_services,
        changed_fields=changed,
    ))
    transaction.customer_id = row.customer_id
    transaction.staff_id = row.staff_id
    transaction.staff_source = row.staff_name
    transaction.transaction_date = row.transaction_date
    transaction.submitted_at = _aware(row.submitted_at)
    transaction.bill_amount_inr = row.bill_amount_inr
    transaction.gender = row.gender
    transaction.payment_mode_id = payment_id
    transaction.payment_mode_source = row.payment_mode_source
    transaction.salon_section_id = section_id
    transaction.salon_section_source = row.salon_section_source
    transaction.sync_run_id = observed_run.sync_run_id
    transaction.source_fingerprint = candidate.candidate_fingerprint
    transaction.fingerprint_version = candidate.fingerprint_version
    transaction.occurrence_id = candidate.occurrence_id or 1
    transaction.updated_at = datetime.now(timezone.utc)
    transaction.services.clear()
    session.flush()
    for ordinal, label in enumerate(new_services, 1):
        alias_key = " ".join(label.casefold().split())
        transaction.services.append(TransactionService(
            branch_id=row.branch_id,
            ordinal=ordinal,
            source_label=label,
            service_id=service_map.get(alias_key),
        ))


def resolve_candidate(session: Session, candidate_id: uuid.UUID, *, decision: str, reviewer: str,
                      snapshot: PreparedSnapshot) -> str:
    """Resolve a candidate only if the observed snapshot and affected state remain current."""
    if not session.in_transaction():
        raise RuntimeError("Review resolution requires an explicit caller-owned transaction.")
    if decision not in {"approve", "reject"}:
        raise ValueError("Decision must be approve or reject.")
    
    branch_id = _validate_snapshot_branch(snapshot)

    lock_key = int.from_bytes(
        sha256(
            f"stylora:{branch_id}".encode()
        ).digest()[:8],
        "big",
        signed=True,
    )

    session.execute(
        text("SELECT pg_advisory_xact_lock(:key)"),
        {"key": lock_key},
    )

    candidate = session.scalar(
        select(SyncReviewCandidate)
        .where(
            SyncReviewCandidate.candidate_id == candidate_id,
            SyncReviewCandidate.branch_id == branch_id,
        )
        .with_for_update()
    )

    if candidate is None:
        raise ValueError(
            f"Review candidate was not found in "
            f"the {branch_id} branch."
        )

    terminal = "approved" if decision == "approve" else "rejected"
    if candidate.status != "pending":
        if candidate.status == terminal:
            return f"Candidate is already {terminal}; no change was made."
        raise ValueError("Candidate was already resolved with a different decision.")
    
    branch = session.get(Branch, branch_id)

    if branch is None or not branch.is_active:
        raise StaleReviewCandidate(
            "The selected branch is not registered or active."
        )

    if branch.latest_observed_sync_run_id is None:
        raise StaleReviewCandidate(
            "No current observed source snapshot is available."
        )

    observed_run = session.get(
        SyncRun,
        branch.latest_observed_sync_run_id,
    )

    if (
        observed_run is None
        or observed_run.branch_id != branch_id
        or observed_run.snapshot_digest
        != snapshot.snapshot_digest
    ):
        raise StaleReviewCandidate(
            "The source snapshot changed since the last "
            "observation; synchronize before resolving."
        )


    incoming = _matching_row(snapshot, candidate.fingerprint_version, candidate.candidate_fingerprint, candidate.occurrence_id or 1)
    
    transaction = None

    if candidate.transaction_id:

        transaction = session.scalar(
            select(Transaction)
            .where(
                Transaction.transaction_id
                == candidate.transaction_id,
                Transaction.branch_id == branch_id,
            )
            .options(
                selectinload(Transaction.services)
            )
            .with_for_update()
        )

        if transaction is None:
            raise StaleReviewCandidate(
                "The associated branch transaction "
                "is no longer available."
            )

    if candidate.candidate_type == "removal":
        current_count = snapshot.fingerprint_counts.get((candidate.fingerprint_version, candidate.candidate_fingerprint), 0)
        if incoming is not None or current_count >= (candidate.occurrence_id or 1) or transaction is None or not transaction.is_active:
            raise StaleReviewCandidate("The proposed source removal is no longer current.")
    elif candidate.candidate_type == "correction":
        if incoming is None or transaction is None or not transaction.is_active:
            raise StaleReviewCandidate("The proposed correction is no longer present or its prior bill is inactive.")
        if (transaction.fingerprint_version, transaction.source_fingerprint) == (candidate.fingerprint_version, candidate.candidate_fingerprint):
            raise StaleReviewCandidate("The corrected version is already applied.")
        collision = session.scalar(select(Transaction.transaction_id).where(
            Transaction.branch_id == branch_id, Transaction.fingerprint_version == candidate.fingerprint_version,
            Transaction.source_fingerprint == candidate.candidate_fingerprint,
            Transaction.occurrence_id == (candidate.occurrence_id or 1),
            Transaction.transaction_id != transaction.transaction_id,
        ).limit(1))
        if collision:
            raise StaleReviewCandidate("The corrected fingerprint is already assigned to another bill.")
    elif candidate.candidate_type == "possible_duplicate":
        if incoming is None:
            raise StaleReviewCandidate("The possible new bill is no longer present in the source snapshot.")
        collision = session.scalar(select(Transaction.transaction_id).where(
            Transaction.branch_id == branch_id, Transaction.fingerprint_version == candidate.fingerprint_version,
            Transaction.source_fingerprint == candidate.candidate_fingerprint,
            Transaction.occurrence_id == (candidate.occurrence_id or 1),
        ).limit(1))
        if collision:
            raise StaleReviewCandidate(
    "This fingerprint occurrence is already registered."
)

    if decision == "approve":
        observed_run_id = observed_run.sync_run_id
        if candidate.candidate_type == "removal":
            transaction.is_active = False
            transaction.sync_run_id = observed_run_id
            transaction.updated_at = datetime.now(timezone.utc)
            observed_run.rows_applied += 1
        elif candidate.candidate_type == "correction":
            _resolve_correction(session, candidate, transaction, incoming, observed_run, reviewer)
            observed_run.rows_corrected += 1
            observed_run.rows_applied += 1
        else:
            run_snapshot = replace(snapshot, transactions=(incoming,), quarantined=(), rejected=())
            insert_snapshot_rows(
                session, run_snapshot, run_id=observed_run_id, write_diagnostics=False,
                fingerprinted_rows=[(incoming, candidate.candidate_fingerprint, candidate.occurrence_id or 1)],
            )
            observed_run.rows_inserted += 1
            observed_run.rows_applied += 1
            transaction_id = session.scalar(select(Transaction.transaction_id).where(
                Transaction.branch_id == branch_id, Transaction.fingerprint_version == candidate.fingerprint_version,
                Transaction.source_fingerprint == candidate.candidate_fingerprint,
                Transaction.occurrence_id == (candidate.occurrence_id or 1),
            ))
            for code in incoming.quality_flags:
                session.add(DataQualityIssue(branch_id=branch_id, sync_run_id=observed_run_id,
                    transaction_id=transaction_id,
                    severity="informational" if code in {"missing_customer_name", "zero_value_bill"} else "warning",
                    issue_code=code, field_name=code.removeprefix("missing_").removeprefix("invalid_")))
        candidate.resolved_by = reviewer
        candidate.resolved_at = datetime.now(timezone.utc)
    else:
        candidate.resolved_by = reviewer
        candidate.resolved_at = datetime.now(timezone.utc)
    candidate.status = terminal
    session.flush()
    remaining = session.scalar(select(func.count()).select_from(SyncReviewCandidate).where(
        SyncReviewCandidate.branch_id == branch_id, SyncReviewCandidate.status == "pending"
    )) or 0
    observed_run.rows_pending_review = remaining
    session.add(AuditLog(branch_id=branch_id, sync_run_id=observed_run.sync_run_id,
        entity_type="sync_review_candidate", entity_id=candidate.candidate_id,
        action=f"review_{terminal}", changed_fields=[candidate.candidate_type, candidate.reason_code]))
    if remaining == 0:
        branch.latest_applied_sync_run_id = observed_run.sync_run_id
        observed_run.status = "succeeded" if observed_run.rows_applied else "no_change"
    return f"Candidate {terminal}; remaining pending candidates: {remaining}."
