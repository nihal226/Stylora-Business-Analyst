"""Sixteen logical PostgreSQL tables for the approved STYLORA IQ design."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from stylora_iq.db.base import Base

SCHEMA = "stylora"
JSON_DOCUMENT = JSON().with_variant(JSONB, "postgresql")


def new_id() -> uuid.UUID:
    return uuid.uuid4()


class Branch(Base):
    __tablename__ = "branches"
    __table_args__ = (
        CheckConstraint("length(trim(branch_id)) > 0", name="branch_id_nonempty"),
        CheckConstraint("length(trim(branch_code)) > 0", name="branch_code_nonempty"),
        ForeignKeyConstraint(
            ["branch_id", "latest_observed_sync_run_id"],
            [f"{SCHEMA}.sync_runs.branch_id", f"{SCHEMA}.sync_runs.sync_run_id"],
            name="fk_branches_latest_observed_run",
            use_alter=True,
        ),
        ForeignKeyConstraint(
            ["branch_id", "latest_applied_sync_run_id"],
            [f"{SCHEMA}.sync_runs.branch_id", f"{SCHEMA}.sync_runs.sync_run_id"],
            name="fk_branches_latest_applied_run",
            use_alter=True,
        ),
        {"schema": SCHEMA},
    )

    branch_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    branch_code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    branch_name: Mapped[str] = mapped_column(String(120), nullable=False)
    business_timezone: Mapped[str] = mapped_column(String(64), nullable=False, server_default="Asia/Kolkata")
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, server_default="INR")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    latest_observed_sync_run_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    latest_applied_sync_run_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    customers: Mapped[list[Customer]] = relationship(back_populates="branch")
    staff: Mapped[list[Staff]] = relationship(back_populates="branch")
    staff_aliases: Mapped[list[StaffAlias]] = relationship(back_populates="branch", overlaps="staff,aliases")
    service_aliases: Mapped[list[ServiceAlias]] = relationship(back_populates="branch")
    transactions: Mapped[list[Transaction]] = relationship(back_populates="branch", foreign_keys="Transaction.branch_id", overlaps="customer,staff,transactions")
    sync_runs: Mapped[list[SyncRun]] = relationship(back_populates="branch", foreign_keys="SyncRun.branch_id")


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (
        CheckConstraint("customer_id ~ '^cust_[0-9a-f]{64}$'", name="customer_hmac_shape"),
        ForeignKeyConstraint(["branch_id"], [f"{SCHEMA}.branches.branch_id"], ondelete="RESTRICT"),
        {"schema": SCHEMA},
    )

    branch_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    customer_id: Mapped[str] = mapped_column(String(69), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    branch: Mapped[Branch] = relationship(back_populates="customers")
    transactions: Mapped[list[Transaction]] = relationship(back_populates="customer", overlaps="branch,staff,transactions")


class Staff(Base):
    __tablename__ = "staff"
    __table_args__ = (
        CheckConstraint("length(trim(staff_id)) > 0", name="staff_id_nonempty"),
        ForeignKeyConstraint(["branch_id"], [f"{SCHEMA}.branches.branch_id"], ondelete="RESTRICT"),
        {"schema": SCHEMA},
    )

    branch_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    staff_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    is_active: Mapped[bool | None] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    branch: Mapped[Branch] = relationship(back_populates="staff")
    aliases: Mapped[list[StaffAlias]] = relationship(back_populates="staff")
    transactions: Mapped[list[Transaction]] = relationship(back_populates="staff", overlaps="branch,customer,transactions")


class StaffAlias(Base):
    __tablename__ = "staff_aliases"
    __table_args__ = (
        CheckConstraint("length(trim(normalized_alias)) > 0", name="staff_alias_nonempty"),
        ForeignKeyConstraint(["branch_id"], [f"{SCHEMA}.branches.branch_id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["branch_id", "staff_id"], [f"{SCHEMA}.staff.branch_id", f"{SCHEMA}.staff.staff_id"], ondelete="RESTRICT"),
        {"schema": SCHEMA},
    )

    branch_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    normalized_alias: Mapped[str] = mapped_column(String(200), primary_key=True)
    staff_id: Mapped[str] = mapped_column(String(80), nullable=False)
    source_label: Mapped[str] = mapped_column(String(200), nullable=False)
    approved_by: Mapped[str | None] = mapped_column(String(120))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    staff: Mapped[Staff] = relationship(back_populates="aliases")
    branch: Mapped[Branch] = relationship(back_populates="staff_aliases", overlaps="staff,aliases")


class Service(Base):
    __tablename__ = "services"
    __table_args__ = (
        CheckConstraint("length(trim(canonical_name)) > 0", name="service_name_nonempty"),
        CheckConstraint("length(trim(canonical_key)) > 0", name="service_key_nonempty"),
        {"schema": SCHEMA},
    )

    service_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=new_id)
    canonical_name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    canonical_key: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    is_approved: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    approved_by: Mapped[str | None] = mapped_column(String(120))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    aliases: Mapped[list[ServiceAlias]] = relationship(back_populates="service")
    transaction_services: Mapped[list[TransactionService]] = relationship(back_populates="service")


class ServiceAlias(Base):
    __tablename__ = "service_aliases"
    __table_args__ = (
        CheckConstraint("length(trim(normalized_alias)) > 0", name="service_alias_nonempty"),
        ForeignKeyConstraint(["branch_id"], [f"{SCHEMA}.branches.branch_id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["service_id"], [f"{SCHEMA}.services.service_id"], ondelete="RESTRICT"),
        UniqueConstraint("branch_id", "normalized_alias", name="uq_service_alias_branch_key"),
        {"schema": SCHEMA},
    )

    service_alias_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=new_id)
    branch_id: Mapped[str] = mapped_column(String(32), nullable=False)
    normalized_alias: Mapped[str] = mapped_column(String(200), nullable=False)
    source_label: Mapped[str] = mapped_column(String(200), nullable=False)
    service_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    approved_by: Mapped[str | None] = mapped_column(String(120))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    service: Mapped[Service] = relationship(back_populates="aliases")
    branch: Mapped[Branch] = relationship(back_populates="service_aliases")


class PaymentMode(Base):
    __tablename__ = "payment_modes"
    __table_args__ = (
        CheckConstraint("length(trim(canonical_label)) > 0", name="payment_label_nonempty"),
        {"schema": SCHEMA},
    )

    payment_mode_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=new_id)
    canonical_label: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    is_approved: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    approved_by: Mapped[str | None] = mapped_column(String(120))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    transactions: Mapped[list[Transaction]] = relationship(back_populates="payment_mode")


class SalonSection(Base):
    __tablename__ = "salon_sections"
    __table_args__ = (
        CheckConstraint("length(trim(canonical_label)) > 0", name="section_label_nonempty"),
        {"schema": SCHEMA},
    )

    section_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=new_id)
    canonical_label: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    is_approved: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    approved_by: Mapped[str | None] = mapped_column(String(120))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    transactions: Mapped[list[Transaction]] = relationship(back_populates="salon_section")


class SyncRun(Base):
    __tablename__ = "sync_runs"
    __table_args__ = (
        CheckConstraint("status IN ('started','succeeded','failed','no_change','review_required')", name="sync_status"),
        CheckConstraint("rows_observed >= 0 AND rows_accepted >= 0 AND rows_applied >= 0 AND rows_inserted >= 0 AND rows_unchanged >= 0 AND rows_corrected >= 0 AND rows_pending_review >= 0 AND rows_rejected >= 0 AND rows_quarantined >= 0 AND retry_count >= 0", name="sync_counts_nonnegative"),
        ForeignKeyConstraint(["branch_id"], [f"{SCHEMA}.branches.branch_id"], ondelete="RESTRICT"),
        UniqueConstraint("branch_id", "sync_run_id", name="uq_sync_run_branch_id"),
        Index("ix_sync_runs_branch_started", "branch_id", "started_at"),
        Index("ix_sync_runs_branch_status", "branch_id", "status"),
        {"schema": SCHEMA},
    )

    sync_run_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=new_id)
    branch_id: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, server_default="started")
    snapshot_digest: Mapped[str | None] = mapped_column(String(64))
    fingerprint_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    rows_observed: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    rows_accepted: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    rows_applied: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    rows_inserted: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    rows_unchanged: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    rows_corrected: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    rows_pending_review: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    rows_rejected: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    rows_quarantined: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    error_code: Mapped[str | None] = mapped_column(String(80))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    branch: Mapped[Branch] = relationship(back_populates="sync_runs", foreign_keys=[branch_id])
    transactions: Mapped[list[Transaction]] = relationship(back_populates="sync_run", foreign_keys="Transaction.sync_run_id")
    review_candidates: Mapped[list[SyncReviewCandidate]] = relationship(back_populates="sync_run")
    quality_issues: Mapped[list[DataQualityIssue]] = relationship(back_populates="sync_run")
    rejected_rows: Mapped[list[RejectedRow]] = relationship(back_populates="sync_run")
    audit_logs: Mapped[list[AuditLog]] = relationship(back_populates="sync_run")


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint("bill_amount_inr >= 0", name="amount_nonnegative"),
        CheckConstraint("occurrence_id > 0", name="occurrence_positive"),
        CheckConstraint("length(source_fingerprint) = 64", name="fingerprint_sha256_length"),
        ForeignKeyConstraint(["branch_id"], [f"{SCHEMA}.branches.branch_id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["branch_id", "customer_id"], [f"{SCHEMA}.customers.branch_id", f"{SCHEMA}.customers.customer_id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["branch_id", "staff_id"], [f"{SCHEMA}.staff.branch_id", f"{SCHEMA}.staff.staff_id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["payment_mode_id"], [f"{SCHEMA}.payment_modes.payment_mode_id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["salon_section_id"], [f"{SCHEMA}.salon_sections.section_id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["branch_id", "sync_run_id"], [f"{SCHEMA}.sync_runs.branch_id", f"{SCHEMA}.sync_runs.sync_run_id"], ondelete="RESTRICT"),
        UniqueConstraint("branch_id", "transaction_id", name="uq_transactions_branch_transaction"),
        UniqueConstraint("branch_id", "fingerprint_version", "source_fingerprint", "occurrence_id", name="uq_transactions_fingerprint_occurrence"),
        Index("ix_transactions_branch_date", "branch_id", "transaction_date"),
        Index("ix_transactions_branch_customer_date", "branch_id", "customer_id", "transaction_date"),
        Index("ix_transactions_branch_staff_date", "branch_id", "staff_id", "transaction_date"),
        Index("ix_transactions_sync_run", "sync_run_id"),
        {"schema": SCHEMA},
    )

    transaction_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=new_id)
    branch_id: Mapped[str] = mapped_column(String(32), nullable=False)
    customer_id: Mapped[str | None] = mapped_column(String(69))
    staff_id: Mapped[str | None] = mapped_column(String(80))
    staff_source: Mapped[str | None] = mapped_column(String(200))
    transaction_date: Mapped[date] = mapped_column(Date, nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    bill_amount_inr: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    gender: Mapped[str | None] = mapped_column(String(40))
    payment_mode_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    payment_mode_source: Mapped[str | None] = mapped_column(String(200))
    salon_section_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    salon_section_source: Mapped[str | None] = mapped_column(String(200))
    sync_run_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    source_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    fingerprint_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    occurrence_id: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    source_row_number: Mapped[int | None] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())

    branch: Mapped[Branch] = relationship(back_populates="transactions", foreign_keys=[branch_id], overlaps="customer,staff,transactions")
    customer: Mapped[Customer | None] = relationship(back_populates="transactions", overlaps="branch,staff,transactions")
    staff: Mapped[Staff | None] = relationship(back_populates="transactions", overlaps="branch,customer,transactions")
    payment_mode: Mapped[PaymentMode | None] = relationship(back_populates="transactions")
    salon_section: Mapped[SalonSection | None] = relationship(back_populates="transactions")
    sync_run: Mapped[SyncRun] = relationship(back_populates="transactions", foreign_keys=[sync_run_id])
    services: Mapped[list[TransactionService]] = relationship(back_populates="transaction", cascade="all, delete-orphan")
    revisions: Mapped[list[TransactionRevision]] = relationship(back_populates="transaction")
    review_candidates: Mapped[list[SyncReviewCandidate]] = relationship(back_populates="transaction", overlaps="sync_run,review_candidates")
    quality_issues: Mapped[list[DataQualityIssue]] = relationship(back_populates="transaction", overlaps="sync_run,quality_issues")


class TransactionService(Base):
    __tablename__ = "transaction_services"
    __table_args__ = (
        CheckConstraint("ordinal > 0", name="service_ordinal_positive"),
        ForeignKeyConstraint(["branch_id", "transaction_id"], [f"{SCHEMA}.transactions.branch_id", f"{SCHEMA}.transactions.transaction_id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["service_id"], [f"{SCHEMA}.services.service_id"], ondelete="RESTRICT"),
        Index("ix_transaction_services_service", "service_id"),
        {"schema": SCHEMA},
    )

    branch_id: Mapped[str] = mapped_column(String(32), nullable=False)
    transaction_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    ordinal: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_label: Mapped[str] = mapped_column(String(300), nullable=False)
    service_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))

    transaction: Mapped[Transaction] = relationship(back_populates="services")
    service: Mapped[Service | None] = relationship(back_populates="transaction_services")


class TransactionRevision(Base):
    __tablename__ = "transaction_revisions"
    __table_args__ = (
        CheckConstraint("revision_number > 0", name="revision_number_positive"),
        CheckConstraint("change_type IN ('financial','classification','financial_and_classification')", name="revision_change_type"),
        ForeignKeyConstraint(["branch_id", "transaction_id"], [f"{SCHEMA}.transactions.branch_id", f"{SCHEMA}.transactions.transaction_id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["branch_id", "old_staff_id"], [f"{SCHEMA}.staff.branch_id", f"{SCHEMA}.staff.staff_id"], name="fk_revision_old_staff", ondelete="RESTRICT"),
        ForeignKeyConstraint(["branch_id", "new_staff_id"], [f"{SCHEMA}.staff.branch_id", f"{SCHEMA}.staff.staff_id"], name="fk_revision_new_staff", ondelete="RESTRICT"),
        ForeignKeyConstraint(["old_payment_mode_id"], [f"{SCHEMA}.payment_modes.payment_mode_id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["new_payment_mode_id"], [f"{SCHEMA}.payment_modes.payment_mode_id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["old_salon_section_id"], [f"{SCHEMA}.salon_sections.section_id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["new_salon_section_id"], [f"{SCHEMA}.salon_sections.section_id"], ondelete="RESTRICT"),
        UniqueConstraint("transaction_id", "revision_number", name="uq_transaction_revision_number"),
        Index("ix_transaction_revisions_transaction_created", "transaction_id", "created_at"),
        {"schema": SCHEMA},
    )

    revision_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=new_id)
    branch_id: Mapped[str] = mapped_column(String(32), nullable=False)
    transaction_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    change_type: Mapped[str] = mapped_column(String(40), nullable=False)
    approved_by: Mapped[str] = mapped_column(String(120), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(80), nullable=False)
    old_transaction_date: Mapped[date | None] = mapped_column(Date)
    new_transaction_date: Mapped[date | None] = mapped_column(Date)
    old_submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    new_submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    old_bill_amount_inr: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    new_bill_amount_inr: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    old_customer_id: Mapped[str | None] = mapped_column(String(69))
    new_customer_id: Mapped[str | None] = mapped_column(String(69))
    old_staff_id: Mapped[str | None] = mapped_column(String(80))
    new_staff_id: Mapped[str | None] = mapped_column(String(80))
    old_staff_source: Mapped[str | None] = mapped_column(String(200))
    new_staff_source: Mapped[str | None] = mapped_column(String(200))
    old_gender: Mapped[str | None] = mapped_column(String(40))
    new_gender: Mapped[str | None] = mapped_column(String(40))
    old_payment_mode_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    new_payment_mode_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    old_payment_mode_source: Mapped[str | None] = mapped_column(String(200))
    new_payment_mode_source: Mapped[str | None] = mapped_column(String(200))
    old_salon_section_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    new_salon_section_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    old_salon_section_source: Mapped[str | None] = mapped_column(String(200))
    new_salon_section_source: Mapped[str | None] = mapped_column(String(200))
    old_service_labels: Mapped[list[str] | None] = mapped_column(JSON_DOCUMENT)
    new_service_labels: Mapped[list[str] | None] = mapped_column(JSON_DOCUMENT)
    old_service_fingerprint: Mapped[str | None] = mapped_column(String(64))
    new_service_fingerprint: Mapped[str | None] = mapped_column(String(64))
    changed_fields: Mapped[list[str]] = mapped_column(JSON_DOCUMENT, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    transaction: Mapped[Transaction] = relationship(back_populates="revisions")


class SyncReviewCandidate(Base):
    __tablename__ = "sync_review_candidates"
    __table_args__ = (
        CheckConstraint("candidate_type IN ('correction','removal','possible_duplicate')", name="review_candidate_type"),
        CheckConstraint("status IN ('pending','approved','rejected')", name="review_candidate_status"),
        CheckConstraint("occurrence_id IS NULL OR occurrence_id > 0", name="review_occurrence_positive"),
        ForeignKeyConstraint(["branch_id", "sync_run_id"], [f"{SCHEMA}.sync_runs.branch_id", f"{SCHEMA}.sync_runs.sync_run_id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["branch_id", "transaction_id"], [f"{SCHEMA}.transactions.branch_id", f"{SCHEMA}.transactions.transaction_id"], ondelete="RESTRICT"),
        Index("ix_sync_review_branch_status_created", "branch_id", "status", "created_at"),
        Index("ix_sync_review_transaction_status", "transaction_id", "status"),
        {"schema": SCHEMA},
    )

    candidate_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=new_id)
    branch_id: Mapped[str] = mapped_column(String(32), nullable=False)
    sync_run_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    candidate_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="pending")
    fingerprint_version: Mapped[int] = mapped_column(Integer, nullable=False)
    candidate_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    occurrence_id: Mapped[int | None] = mapped_column(Integer)
    reason_code: Mapped[str] = mapped_column(String(80), nullable=False)
    resolved_by: Mapped[str | None] = mapped_column(String(120))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    sync_run: Mapped[SyncRun] = relationship(back_populates="review_candidates", overlaps="transaction,review_candidates")
    transaction: Mapped[Transaction | None] = relationship(back_populates="review_candidates", overlaps="sync_run,review_candidates")


class DataQualityIssue(Base):
    __tablename__ = "data_quality_issues"
    __table_args__ = (
        CheckConstraint("severity IN ('critical','warning','informational')", name="quality_issue_severity"),
        ForeignKeyConstraint(["branch_id", "sync_run_id"], [f"{SCHEMA}.sync_runs.branch_id", f"{SCHEMA}.sync_runs.sync_run_id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["branch_id", "transaction_id"], [f"{SCHEMA}.transactions.branch_id", f"{SCHEMA}.transactions.transaction_id"], ondelete="RESTRICT"),
        Index("ix_data_quality_run_severity_code", "sync_run_id", "severity", "issue_code"),
        Index("ix_data_quality_transaction_code", "transaction_id", "issue_code"),
        {"schema": SCHEMA},
    )

    issue_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=new_id)
    branch_id: Mapped[str] = mapped_column(String(32), nullable=False)
    sync_run_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    issue_code: Mapped[str] = mapped_column(String(80), nullable=False)
    field_name: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    sync_run: Mapped[SyncRun] = relationship(back_populates="quality_issues", overlaps="transaction,quality_issues")
    transaction: Mapped[Transaction | None] = relationship(back_populates="quality_issues", overlaps="sync_run,quality_issues")


class RejectedRow(Base):
    __tablename__ = "rejected_rows"
    __table_args__ = (
        ForeignKeyConstraint(["branch_id"], [f"{SCHEMA}.branches.branch_id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["branch_id", "sync_run_id"], [f"{SCHEMA}.sync_runs.branch_id", f"{SCHEMA}.sync_runs.sync_run_id"], ondelete="RESTRICT"),
        Index("ix_rejected_rows_run_reason", "sync_run_id", "reason_code"),
        {"schema": SCHEMA},
    )

    rejected_row_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=new_id)
    branch_id: Mapped[str] = mapped_column(String(32), nullable=False)
    sync_run_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    source_fingerprint: Mapped[str | None] = mapped_column(String(64))
    source_row_number: Mapped[int | None] = mapped_column(Integer)
    reason_code: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    branch: Mapped[Branch] = relationship(foreign_keys=[branch_id], overlaps="sync_run,rejected_rows")
    sync_run: Mapped[SyncRun] = relationship(back_populates="rejected_rows", overlaps="branch")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        ForeignKeyConstraint(["branch_id"], [f"{SCHEMA}.branches.branch_id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["branch_id", "sync_run_id"], [f"{SCHEMA}.sync_runs.branch_id", f"{SCHEMA}.sync_runs.sync_run_id"], ondelete="RESTRICT"),
        Index("ix_audit_logs_entity_created", "entity_type", "entity_id", "created_at"),
        Index("ix_audit_logs_sync_run", "sync_run_id"),
        {"schema": SCHEMA},
    )

    audit_log_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=new_id)
    branch_id: Mapped[str] = mapped_column(String(32), nullable=False)
    sync_run_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    changed_fields: Mapped[list[str]] = mapped_column(JSON_DOCUMENT, nullable=False, default=list)
    actor_id: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    branch: Mapped[Branch] = relationship(foreign_keys=[branch_id], overlaps="sync_run,audit_logs")
    sync_run: Mapped[SyncRun] = relationship(back_populates="audit_logs", overlaps="branch")
