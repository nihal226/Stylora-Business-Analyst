"""Read-only SQLAlchemy queries over the applied branch snapshot."""

from __future__ import annotations
from collections import defaultdict
from stylora_iq.normalize import _payment, _section

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import DateTime, and_, case, cast, distinct, func, literal, select, text
from sqlalchemy import exists
from sqlalchemy.engine import Connection

from stylora_iq.analytics.errors import AnalyticsBranchInactive, AnalyticsBranchNotFound
from stylora_iq.analytics.customer import CustomerActivityRow
from stylora_iq.analytics.rfm import RFMCustomerRow
from stylora_iq.analytics.trends import (
    HourlyActivityRow,
    ServiceTrendRow,
    TrendRow,
)
from stylora_iq.analytics.dimensions import (
    PaymentActivityRow,
    PaymentPeriodAggregate,
    ServiceOccurrenceRow,
    StaffActivityRow,
    StaffPeriodAggregate,
    StaffServiceOccurrenceRow,
)
from stylora_iq.analytics.filters import AnalyticsFilters, Granularity
from stylora_iq.analytics.periods import PeriodWindow
from stylora_iq.analytics.metrics import rounded_ratio
from stylora_iq.analytics.schemas import (
    AnalyticsBucket,
    AnalyticsTotals,
    BranchSummaryOption,
    DataQualityCategory,
    DataQualityCoverage,
    DataQualityRunSnapshot,
    RevenueBreakdown,
    RevenueDay,
    SyncMonitoringStatus,
)
from stylora_iq.db.models import (
    Branch,
    PaymentMode,
    SalonSection,
    Service,
    SyncRun,
    Transaction,
    DataQualityIssue,
    RejectedRow,
    SyncReviewCandidate,
    TransactionService,
)


@dataclass(frozen=True)
class AppliedBranchSnapshot:
    branch_id: str
    timezone: str
    currency_code: str
    run_id: UUID | None
    run_status: str | None
    finished_at: datetime | None


class AnalyticsRepository:
    """Repository methods accept an existing connection so a caller can hold one snapshot."""

    def get_branch_snapshot(self, connection: Connection, branch_id: str) -> AppliedBranchSnapshot:
        stmt = (
            select(
                Branch.branch_id,
                Branch.business_timezone,
                Branch.currency_code,
                Branch.is_active,
                Branch.latest_applied_sync_run_id,
                SyncRun.status,
                SyncRun.finished_at,
            )
            .select_from(Branch)
            .outerjoin(
                SyncRun,
                and_(
                    SyncRun.branch_id == Branch.branch_id,
                    SyncRun.sync_run_id == Branch.latest_applied_sync_run_id,
                ),
            )
            .where(Branch.branch_id == branch_id)
        )
        row = connection.execute(stmt).one_or_none()
        if row is None:
            raise AnalyticsBranchNotFound()
        if not row.is_active:
            raise AnalyticsBranchInactive()
        return AppliedBranchSnapshot(
            branch_id=row.branch_id,
            timezone=row.business_timezone,
            currency_code=row.currency_code,
            run_id=row.latest_applied_sync_run_id,
            run_status=row.status,
            finished_at=row.finished_at,
        )

    def get_observed_snapshot(
        self,
        connection: Connection,
        branch_id: str,
    ) -> tuple[UUID | None, str | None, datetime | None]:
        row = connection.execute(
            select(
                Branch.latest_observed_sync_run_id,
                SyncRun.status,
                SyncRun.finished_at,
            )
            .select_from(Branch)
            .outerjoin(
                SyncRun,
                and_(
                    SyncRun.branch_id == Branch.branch_id,
                    SyncRun.sync_run_id == Branch.latest_observed_sync_run_id,
                ),
            )
            .where(Branch.branch_id == branch_id)
        ).one_or_none()
        if row is None:
            return None, None, None
        return row.latest_observed_sync_run_id, row.status, row.finished_at

    def list_active_branches(self, connection: Connection) -> tuple[BranchSummaryOption, ...]:
        rows = connection.execute(
            select(
                Branch.branch_id,
                Branch.branch_code,
                Branch.branch_name,
                Branch.business_timezone,
                Branch.currency_code,
                Branch.latest_observed_sync_run_id,
                Branch.latest_applied_sync_run_id,
                SyncRun.status,
                SyncRun.finished_at,
            )
            .select_from(Branch)
            .outerjoin(
                SyncRun,
                and_(
                    SyncRun.branch_id == Branch.branch_id,
                    SyncRun.sync_run_id == Branch.latest_applied_sync_run_id,
                ),
            )
            .where(Branch.is_active.is_(True))
            .order_by(Branch.branch_id)
        ).all()
        return tuple(
            BranchSummaryOption(
                branch_id=row.branch_id,
                branch_code=row.branch_code,
                branch_name=row.branch_name,
                business_timezone=row.business_timezone,
                currency_code=row.currency_code,
                latest_observed_sync_run_id=row.latest_observed_sync_run_id,
                latest_applied_sync_run_id=row.latest_applied_sync_run_id,
                applied_status=row.status,
                applied_at=row.finished_at,
            )
            for row in rows
        )

    def sync_monitoring_status(
        self,
        connection: Connection,
        branch_id: str,
    ) -> SyncMonitoringStatus:
        self.get_branch_snapshot(connection, branch_id)
        row = connection.execute(
            text("""
                SELECT b.branch_id,
                       b.latest_observed_sync_run_id,
                       o.status AS observed_status,
                       o.finished_at AS observed_at,
                       b.latest_applied_sync_run_id,
                       p.status AS applied_status,
                       p.finished_at AS applied_at,
                       a.sync_run_id AS last_attempt_id,
                       a.status AS attempt_status,
                       a.started_at AS attempt_started_at,
                       a.finished_at AS attempt_finished_at,
                       CASE
                           WHEN a.sync_run_id IS NULL THEN NULL
                           WHEN EXISTS (
                               SELECT 1 FROM stylora.audit_logs initial_event
                               WHERE initial_event.sync_run_id = a.sync_run_id
                                 AND initial_event.action = 'initial_snapshot_persisted'
                           ) THEN 'initial_ingestion'
                           ELSE 'full_snapshot_sync'
                       END AS operation_type,
                       COALESCE(a.rows_observed, 0) AS rows_observed,
                       COALESCE(a.rows_accepted, 0) AS rows_accepted,
                       COALESCE(a.rows_inserted, 0) AS rows_inserted,
                       COALESCE(a.rows_unchanged, 0) AS rows_unchanged,
                       COALESCE(a.rows_corrected, 0) AS rows_corrected,
                       COALESCE(a.rows_pending_review, 0) AS rows_pending_review,
                       COALESCE(a.rows_rejected, 0) AS rows_rejected,
                       COALESCE(a.rows_quarantined, 0) AS rows_quarantined,
                       COALESCE(a.retry_count, 0) AS retry_count,
                       a.error_code
                FROM stylora.branches b
                LEFT JOIN stylora.sync_runs o
                  ON o.branch_id = b.branch_id AND o.sync_run_id = b.latest_observed_sync_run_id
                LEFT JOIN stylora.sync_runs p
                  ON p.branch_id = b.branch_id AND p.sync_run_id = b.latest_applied_sync_run_id
                LEFT JOIN LATERAL (
                    SELECT * FROM stylora.sync_runs
                    WHERE branch_id = b.branch_id
                    ORDER BY started_at DESC
                    LIMIT 1
                ) a ON true
                WHERE b.branch_id = :branch_id
            """),
            {"branch_id": branch_id},
        ).mappings().one()
        pending = connection.execute(
            select(func.count(SyncReviewCandidate.candidate_id)).where(
                SyncReviewCandidate.branch_id == branch_id,
                SyncReviewCandidate.status == "pending",
            )
        ).scalar_one()
        return SyncMonitoringStatus(
            branch_id=row["branch_id"],
            latest_observed_sync_run_id=row["latest_observed_sync_run_id"],
            observed_status=row["observed_status"],
            observed_finished_at=row["observed_at"],
            latest_applied_sync_run_id=row["latest_applied_sync_run_id"],
            applied_status=row["applied_status"],
            applied_finished_at=row["applied_at"],
            last_attempt_id=row["last_attempt_id"],
            operation_type=row["operation_type"],
            attempt_status=row["attempt_status"],
            attempt_started_at=row["attempt_started_at"],
            attempt_finished_at=row["attempt_finished_at"],
            rows_observed=int(row["rows_observed"]),
            rows_accepted=int(row["rows_accepted"]),
            rows_inserted=int(row["rows_inserted"]),
            rows_unchanged=int(row["rows_unchanged"]),
            rows_corrected=int(row["rows_corrected"]),
            rows_pending_review=int(row["rows_pending_review"]),
            rows_rejected=int(row["rows_rejected"]),
            rows_quarantined=int(row["rows_quarantined"]),
            retry_count=int(row["retry_count"]),
            error_code=row["error_code"],
            pending_candidates=int(pending),
            scheduler_enabled=False,
        )

    def aggregate(self, connection: Connection, filters: AnalyticsFilters) -> tuple[AnalyticsTotals, tuple[AnalyticsBucket, ...]]:
        totals = self.aggregate_totals(connection, filters)
        conditions = _conditions(filters)

        bucket_expr = func.date_trunc(
            literal(filters.granularity.value),
            cast(Transaction.transaction_date, DateTime(timezone=False)),
        ).label("bucket_start")
        bucket_rows = connection.execute(
            select(
                bucket_expr,
                func.count(Transaction.transaction_id),
                func.coalesce(func.sum(Transaction.bill_amount_inr), literal(Decimal("0.00"))),
                func.count(Transaction.customer_id),
                func.count(distinct(Transaction.customer_id)),
                func.coalesce(
                    func.sum(
                        case(
                            (Transaction.customer_id.is_not(None), Transaction.bill_amount_inr),
                            else_=Decimal("0.00"),
                        )
                    ),
                    literal(Decimal("0.00")),
                ),
            )
            .where(*conditions)
            .group_by(bucket_expr)
            .order_by(bucket_expr)
        ).all()
        buckets = tuple(
            AnalyticsBucket(
                period=_period_window(row.bucket_start.date(), filters.granularity),
                totals=_make_totals(row[1:]),
            )
            for row in bucket_rows
        )
        return totals, buckets

    def aggregate_totals(self, connection: Connection, filters: AnalyticsFilters) -> AnalyticsTotals:
        conditions = _conditions(filters)
        total_row = connection.execute(
            select(
                func.count(Transaction.transaction_id),
                func.coalesce(func.sum(Transaction.bill_amount_inr), literal(Decimal("0.00"))),
                func.count(Transaction.customer_id),
                func.count(distinct(Transaction.customer_id)),
                func.coalesce(
                    func.sum(
                        case(
                            (Transaction.customer_id.is_not(None), Transaction.bill_amount_inr),
                            else_=Decimal("0.00"),
                        )
                    ),
                    literal(Decimal("0.00")),
                ),
            ).where(*conditions)
        ).one()
        return _make_totals(total_row)

    def customer_activity_rows(
        self,
        connection: Connection,
        *,
        branch_id: str,
        start_date: date,
        end_date: date,
    ) -> tuple[CustomerActivityRow, ...]:
        rows = connection.execute(
            select(
                Transaction.customer_id,
                Transaction.transaction_date,
                Transaction.bill_amount_inr,
            )
            .where(
                Transaction.branch_id == branch_id,
                Transaction.is_active.is_(True),
                Transaction.customer_id.is_not(None),
                Transaction.transaction_date >= start_date,
                Transaction.transaction_date <= end_date,
            )
            .order_by(
                Transaction.customer_id,
                Transaction.transaction_date,
                Transaction.transaction_id,
            )
        ).all()
        return tuple(
            CustomerActivityRow(
                customer_id=row.customer_id,
                transaction_date=row.transaction_date,
                bill_amount=Decimal(row.bill_amount_inr),
            )
            for row in rows
        )

    def rfm_customer_rows(
        self,
        connection: Connection,
        filters: AnalyticsFilters,
    ) -> tuple[RFMCustomerRow, ...]:
        rows = connection.execute(
            select(
                Transaction.customer_id,
                Transaction.transaction_date,
                Transaction.bill_amount_inr,
            )
            .where(
                Transaction.branch_id == filters.branch_id,
                Transaction.is_active.is_(True),
                Transaction.customer_id.is_not(None),
                Transaction.transaction_date >= filters.date_range.start_date,
                Transaction.transaction_date <= filters.date_range.end_date,
            )
            .order_by(
                Transaction.customer_id,
                Transaction.transaction_date,
                Transaction.transaction_id,
            )
        ).all()
        return tuple(
            RFMCustomerRow(
                customer_id=row.customer_id,
                transaction_date=row.transaction_date,
                bill_amount=Decimal(row.bill_amount_inr),
            )
            for row in rows
        )

    def daily_revenue(self, connection: Connection, filters: AnalyticsFilters) -> tuple[RevenueDay, ...]:
        rows = connection.execute(
            select(
                Transaction.transaction_date,
                func.count(Transaction.transaction_id),
                func.coalesce(func.sum(Transaction.bill_amount_inr), literal(Decimal("0.00"))),
            )
            .where(*_conditions(filters))
            .group_by(Transaction.transaction_date)
            .order_by(Transaction.transaction_date)
        ).all()
        return tuple(
            RevenueDay(
                transaction_date=row.transaction_date,
                bill_count=int(row[1]),
                recorded_revenue=Decimal(row[2]),
                average_bill_value=rounded_ratio(Decimal(row[2]), int(row[1])) if row[1] else None,
            )
            for row in rows
        )


    def aggregate_by_dimension(
        self,
        connection: Connection,
        filters: AnalyticsFilters,
        *,
        join_target,
        join_condition,
        category_column,
        unmapped_label: str,
        source_column=None,
        normalizer=None,
    ) -> tuple[RevenueBreakdown, ...]:

        source_expr = (
            source_column
            if source_column is not None
            else literal(None)
        )

        rows = connection.execute(
            select(
                category_column,
                source_expr,
                func.count(Transaction.transaction_id),
                func.coalesce(
                    func.sum(Transaction.bill_amount_inr),
                    literal(Decimal("0.00")),
                ),
            )
            .select_from(Transaction)
            .outerjoin(join_target, join_condition)
            .where(*_conditions(filters))
            .group_by(category_column, source_expr)
        ).all()

        grouped = defaultdict(
            lambda: [0, Decimal("0.00")]
        )

        for canonical, source, count, revenue in rows:

            category = canonical

            if not category and normalizer is not None:
                category = normalizer(source or "")

            category = category or unmapped_label

            grouped[category][0] += int(count)
            grouped[category][1] += Decimal(revenue)

        return tuple(
            RevenueBreakdown(
                category=category,
                bill_count=count,
                recorded_revenue=revenue,
                average_bill_value=(
                    rounded_ratio(revenue, count)
                    if count else None
                ),
            )
            for category, (count, revenue)
            in sorted(grouped.items())
        )



    def section_breakdown(
        self,
        connection: Connection,
        filters: AnalyticsFilters,
    ) -> tuple[RevenueBreakdown, ...]:

        return self.aggregate_by_dimension(
            connection,
            filters,
            join_target=SalonSection,
            join_condition=(
                Transaction.salon_section_id
                == SalonSection.section_id
            ),
            category_column=SalonSection.canonical_label,
            unmapped_label="Unmapped",
            source_column=Transaction.salon_section_source,
            normalizer=_section,
        )



    def payment_breakdown(
        self,
        connection: Connection,
        filters: AnalyticsFilters,
    ) -> tuple[RevenueBreakdown, ...]:

        return self.aggregate_by_dimension(
            connection,
            filters,
            join_target=PaymentMode,
            join_condition=(
                Transaction.payment_mode_id
                == PaymentMode.payment_mode_id
            ),
            category_column=PaymentMode.canonical_label,
            unmapped_label="Unmapped",
            source_column=Transaction.payment_mode_source,
            normalizer=_payment,
        )


    def service_occurrence_rows(
        self,
        connection: Connection,
        filters: AnalyticsFilters,
    ) -> tuple[ServiceOccurrenceRow, ...]:
        rows = connection.execute(
            select(
                Transaction.transaction_id,
                Transaction.transaction_date,
                SalonSection.canonical_label,
                Service.canonical_name,
            )
            .select_from(Transaction)
            .join(
                TransactionService,
                and_(
                    TransactionService.branch_id == Transaction.branch_id,
                    TransactionService.transaction_id == Transaction.transaction_id,
                ),
            )
            .outerjoin(
                SalonSection,
                Transaction.salon_section_id == SalonSection.section_id,
            )
            .outerjoin(
                Service,
                TransactionService.service_id == Service.service_id,
            )
            .where(*_conditions(filters))
            .order_by(
                Transaction.transaction_id,
                TransactionService.ordinal,
            )
        ).all()
        return tuple(
            ServiceOccurrenceRow(
                transaction_id=row.transaction_id,
                transaction_date=row.transaction_date,
                section_label=row.canonical_label,
                service_label=row.canonical_name,
            )
            for row in rows
        )

    def payment_activity_rows(
        self,
        connection: Connection,
        filters: AnalyticsFilters,
    ) -> tuple[PaymentActivityRow, ...]:
        rows = connection.execute(
            select(
                Transaction.transaction_id,
                Transaction.transaction_date,
                Transaction.bill_amount_inr,
                PaymentMode.canonical_label,
                Transaction.payment_mode_source,
            )
            .select_from(Transaction)
            .outerjoin(
                PaymentMode,
                Transaction.payment_mode_id == PaymentMode.payment_mode_id,
            )
            .where(*_conditions(filters))
            .order_by(Transaction.transaction_date, Transaction.transaction_id)
        ).all()
        return tuple(
            PaymentActivityRow(
                transaction_id=row.transaction_id,
                transaction_date=row.transaction_date,
                bill_amount=Decimal(row.bill_amount_inr),
                category=(
                    row.canonical_label
                    or _payment(row.payment_mode_source or "")
                ),
                source=row.payment_mode_source,
            )
            for row in rows
        )


    def payment_period_aggregates(
        self,
        connection: Connection,
        filters: AnalyticsFilters,
    ) -> tuple[PaymentPeriodAggregate, ...]:

        period_expr = func.date_trunc(
            literal(filters.granularity.value),
            cast(
                Transaction.transaction_date,
                DateTime(timezone=False),
            ),
        ).label("period_start")

        rows = connection.execute(
            select(
                period_expr,
                PaymentMode.canonical_label,
                Transaction.payment_mode_source,
                func.count(Transaction.transaction_id),
                func.coalesce(
                    func.sum(Transaction.bill_amount_inr),
                    literal(Decimal("0.00")),
                ),
            )
            .select_from(Transaction)
            .outerjoin(
                PaymentMode,
                Transaction.payment_mode_id
                == PaymentMode.payment_mode_id,
            )
            .where(*_conditions(filters))
            .group_by(
                period_expr,
                PaymentMode.canonical_label,
                Transaction.payment_mode_source,
            )
        ).all()

        grouped = defaultdict(
            lambda: [0, Decimal("0.00")]
        )

        for period, canonical, source, count, revenue in rows:

            category = (
                canonical
                or _payment(source or "")
                or "Unmapped"
            )

            key = (period.date(), category)

            grouped[key][0] += int(count)
            grouped[key][1] += Decimal(revenue)

        return tuple(
            PaymentPeriodAggregate(
                period_start=period,
                category=category,
                bill_count=count,
                recorded_revenue=revenue,
            )
            for (period, category), (count, revenue)
            in sorted(grouped.items())
        )


    def staff_activity_rows(
        self,
        connection: Connection,
        filters: AnalyticsFilters,
    ) -> tuple[StaffActivityRow, ...]:
        rows = connection.execute(
            select(
                Transaction.transaction_id,
                Transaction.transaction_date,
                Transaction.bill_amount_inr,
                Transaction.staff_id,
                Transaction.staff_source,
                Transaction.customer_id,
            )
            .where(*_conditions(filters))
            .order_by(Transaction.transaction_date, Transaction.transaction_id)
        ).all()
        return tuple(
            StaffActivityRow(
                transaction_id=row.transaction_id,
                transaction_date=row.transaction_date,
                bill_amount=Decimal(row.bill_amount_inr),
                staff_id=row.staff_id,
                staff_source=row.staff_source,
                customer_id=row.customer_id,
            )
            for row in rows
        )

    def staff_service_occurrence_rows(
        self,
        connection: Connection,
        filters: AnalyticsFilters,
    ) -> tuple[StaffServiceOccurrenceRow, ...]:
        rows = connection.execute(
            select(
                Transaction.transaction_id,
                Transaction.transaction_date,
                Transaction.staff_id,
                Service.canonical_name,
            )
            .select_from(Transaction)
            .join(
                TransactionService,
                and_(
                    TransactionService.branch_id == Transaction.branch_id,
                    TransactionService.transaction_id == Transaction.transaction_id,
                ),
            )
            .outerjoin(
                Service,
                TransactionService.service_id == Service.service_id,
            )
            .where(
                *_conditions(filters),
                Transaction.staff_id.is_not(None),
            )
            .order_by(
                Transaction.staff_id,
                Transaction.transaction_id,
                TransactionService.ordinal,
            )
        ).all()
        return tuple(
            StaffServiceOccurrenceRow(
                transaction_id=row.transaction_id,
                transaction_date=row.transaction_date,
                staff_id=row.staff_id,
                service_label=row.canonical_name,
            )
            for row in rows
        )

    def staff_period_aggregates(
        self,
        connection: Connection,
        filters: AnalyticsFilters,
    ) -> tuple[StaffPeriodAggregate, ...]:
        period_expr = func.date_trunc(
            literal(filters.granularity.value),
            cast(Transaction.transaction_date, DateTime(timezone=False)),
        ).label("period_start")
        rows = connection.execute(
            select(
                period_expr,
                Transaction.staff_id,
                func.count(Transaction.transaction_id),
                func.coalesce(func.sum(Transaction.bill_amount_inr), literal(Decimal("0.00"))),
            )
            .where(
                *_conditions(filters),
                Transaction.staff_id.is_not(None),
            )
            .group_by(period_expr, Transaction.staff_id)
            .order_by(period_expr, Transaction.staff_id)
        ).all()
        return tuple(
            StaffPeriodAggregate(
                period_start=row.period_start.date(),
                staff_id=row.staff_id,
                bill_count=int(row[2]),
                recorded_revenue=Decimal(row[3]),
            )
            for row in rows
        )

    def run_snapshot(
        self,
        connection: Connection,
        branch_id: str,
        population: str,
        run_id: UUID | None,
    ) -> DataQualityRunSnapshot:
        if run_id is None:
            return DataQualityRunSnapshot(
                population,
                None,
                None,
                None,
                None,
                0,
                0,
                0,
                0,
            )
        run = connection.execute(
            select(
                SyncRun.sync_run_id,
                SyncRun.status,
                SyncRun.started_at,
                SyncRun.finished_at,
                SyncRun.rows_quarantined,
            ).where(
                SyncRun.branch_id == branch_id,
                SyncRun.sync_run_id == run_id,
            )
        ).one_or_none()
        if run is None:
            return DataQualityRunSnapshot(
                population,
                run_id,
                None,
                None,
                None,
                0,
                0,
                0,
                0,
            )
        issue_row = connection.execute(
            select(
                func.count(DataQualityIssue.issue_id),
                func.count(distinct(DataQualityIssue.transaction_id)),
            ).where(
                DataQualityIssue.branch_id == branch_id,
                DataQualityIssue.sync_run_id == run_id,
            )
        ).one()
        rejected_count = connection.execute(
            select(func.count(RejectedRow.rejected_row_id)).where(
                RejectedRow.branch_id == branch_id,
                RejectedRow.sync_run_id == run_id,
            )
        ).scalar_one()
        return DataQualityRunSnapshot(
            population=population,
            sync_run_id=run.sync_run_id,
            status=run.status,
            started_at=run.started_at,
            finished_at=run.finished_at,
            issue_count=int(issue_row[0]),
            affected_transaction_count=int(issue_row[1]),
            rejected_row_count=int(rejected_count),
            quarantined_row_count=int(run.rows_quarantined),
        )

    def issue_categories(
        self,
        connection: Connection,
        branch_id: str,
        run_id: UUID | None,
    ) -> tuple[DataQualityCategory, ...]:
        if run_id is None:
            return ()
        rows = connection.execute(
            select(
                DataQualityIssue.issue_code,
                func.count(DataQualityIssue.issue_id),
                func.count(distinct(DataQualityIssue.transaction_id)),
            )
            .where(
                DataQualityIssue.branch_id == branch_id,
                DataQualityIssue.sync_run_id == run_id,
            )
            .group_by(DataQualityIssue.issue_code)
            .order_by(DataQualityIssue.issue_code)
        ).all()
        return tuple(
            DataQualityCategory(
                category=row.issue_code,
                issue_count=int(row[1]),
                affected_transaction_count=int(row[2]),
            )
            for row in rows
        )

    def historical_diagnostic_counts(
        self,
        connection: Connection,
        branch_id: str,
    ) -> tuple[int, int]:
        issue_count = connection.execute(
            select(func.count(DataQualityIssue.issue_id)).where(
                DataQualityIssue.branch_id == branch_id,
            )
        ).scalar_one()
        rejected_count = connection.execute(
            select(func.count(RejectedRow.rejected_row_id)).where(
                RejectedRow.branch_id == branch_id,
            )
        ).scalar_one()
        return int(issue_count), int(rejected_count)

    def synchronization_status_rows(
        self,
        connection: Connection,
        branch_id: str,
    ) -> tuple[object | None, object | None, int]:
        latest_success = connection.execute(
            select(
                SyncRun.sync_run_id,
                SyncRun.status,
                SyncRun.started_at,
                SyncRun.finished_at,
            )
            .where(
                SyncRun.branch_id == branch_id,
                SyncRun.status.in_(("succeeded", "no_change")),
            )
            .order_by(SyncRun.started_at.desc())
            .limit(1)
        ).one_or_none()
        latest_failed = connection.execute(
            select(
                SyncRun.sync_run_id,
                SyncRun.status,
                SyncRun.started_at,
                SyncRun.finished_at,
            )
            .where(
                SyncRun.branch_id == branch_id,
                SyncRun.status == "failed",
            )
            .order_by(SyncRun.started_at.desc())
            .limit(1)
        ).one_or_none()
        pending = connection.execute(
            select(func.count(SyncReviewCandidate.candidate_id)).where(
                SyncReviewCandidate.branch_id == branch_id,
                SyncReviewCandidate.status == "pending",
            )
        ).scalar_one()
        return latest_success, latest_failed, int(pending)

    def quality_coverage(
        self,
        connection: Connection,
        filters: AnalyticsFilters,
        applied_run_id: UUID | None,
    ) -> DataQualityCoverage:
        conditions = _conditions(filters)
        eligible = connection.execute(
            select(func.count(Transaction.transaction_id)).where(*conditions)
        ).scalar_one()
        identified = connection.execute(
            select(func.count(Transaction.transaction_id)).where(
                *_conditions(filters),
                Transaction.customer_id.is_not(None),
            )
        ).scalar_one()
        missing_section = connection.execute(
            select(func.count(Transaction.transaction_id)).where(
                *_conditions(filters),
                Transaction.salon_section_id.is_(None),
                Transaction.salon_section_source.is_(None),
            )
        ).scalar_one()
        missing_staff = connection.execute(
            select(func.count(Transaction.transaction_id)).where(
                *_conditions(filters),
                Transaction.staff_id.is_(None),
                Transaction.staff_source.is_(None),
            )
        ).scalar_one()
        missing_service = connection.execute(
            select(func.count(Transaction.transaction_id)).where(
                *_conditions(filters),
                ~exists().where(
                    and_(
                        TransactionService.branch_id == Transaction.branch_id,
                        TransactionService.transaction_id == Transaction.transaction_id,
                    )
                ),
            )
        ).scalar_one()
        section_source_rows = connection.execute(
            select(
                Transaction.salon_section_source,
                func.count(Transaction.transaction_id),
            )
            .where(
                *_conditions(filters),
                Transaction.salon_section_source.is_not(None),
            )
            .group_by(Transaction.salon_section_source)
        ).all()
        payment_source_rows = connection.execute(
            select(
                Transaction.payment_mode_source,
                func.count(Transaction.transaction_id),
            )
            .where(
                *_conditions(filters),
                Transaction.payment_mode_source.is_not(None),
            )
            .group_by(Transaction.payment_mode_source)
        ).all()
        from stylora_iq.normalize import _payment, _section

        unmapped_section = sum(
            int(row[1])
            for row in section_source_rows
            if _section(row[0] or "") is None
        )
        unmapped_payment = sum(
            int(row[1])
            for row in payment_source_rows
            if _payment(row[0] or "") is None
        )
        unmapped_service = connection.execute(
            select(func.count(distinct(Transaction.transaction_id))).select_from(
                Transaction
            ).join(
                TransactionService,
                and_(
                    TransactionService.branch_id == Transaction.branch_id,
                    TransactionService.transaction_id == Transaction.transaction_id,
                ),
            ).where(
                *_conditions(filters),
                TransactionService.service_id.is_(None),
            )
        ).scalar_one()
        unmapped_staff = connection.execute(
            select(func.count(Transaction.transaction_id)).where(
                *_conditions(filters),
                Transaction.staff_id.is_(None),
                Transaction.staff_source.is_not(None),
            )
        ).scalar_one()
        zero_value = connection.execute(
            select(func.count(Transaction.transaction_id)).where(
                *_conditions(filters),
                Transaction.bill_amount_inr == Decimal("0.00"),
            )
        ).scalar_one()
        affected = 0
        if applied_run_id is not None:
            affected = connection.execute(
                select(func.count(distinct(DataQualityIssue.transaction_id)))
                .select_from(DataQualityIssue)
                .join(
                    Transaction,
                    and_(
                        Transaction.branch_id == DataQualityIssue.branch_id,
                        Transaction.transaction_id == DataQualityIssue.transaction_id,
                    ),
                )
                .where(
                    DataQualityIssue.branch_id == filters.branch_id,
                    DataQualityIssue.sync_run_id == applied_run_id,
                    DataQualityIssue.transaction_id.is_not(None),
                    Transaction.is_active.is_(True),
                    Transaction.transaction_date >= filters.date_range.start_date,
                    Transaction.transaction_date <= filters.date_range.end_date,
                )
            ).scalar_one()
        eligible_count = int(eligible)
        identified_count = int(identified)
        affected_count = int(affected)
        return DataQualityCoverage(
            available=applied_run_id is not None,
            reason_code=None if applied_run_id is not None else "applied_checkpoint_unavailable",
            eligible_transaction_count=eligible_count,
            affected_transaction_count=affected_count,
            affected_percentage=_coverage_percentage(affected_count, eligible_count),
            identified_customer_bill_count=identified_count,
            identified_customer_coverage_percent=_coverage_percentage(identified_count, eligible_count),
            missing_section_count=int(missing_section),
            missing_section_coverage_percent=_coverage_percentage(int(missing_section), eligible_count),
            missing_staff_count=int(missing_staff),
            missing_staff_coverage_percent=_coverage_percentage(int(missing_staff), eligible_count),
            missing_service_bill_count=int(missing_service),
            missing_service_coverage_percent=_coverage_percentage(int(missing_service), eligible_count),
            unmapped_section_count=int(unmapped_section),
            unmapped_payment_count=int(unmapped_payment),
            unmapped_service_count=int(unmapped_service),
            unmapped_staff_count=int(unmapped_staff),
            zero_value_bill_count=int(zero_value),
        )

    def trend_rows(
        self,
        connection: Connection,
        filters: AnalyticsFilters,
        granularity: Granularity,
    ) -> tuple[TrendRow, ...]:
        period_expr = func.date_trunc(
            literal(granularity.value),
            cast(Transaction.transaction_date, DateTime(timezone=False)),
        ).label("period_start")
        rows = connection.execute(
            select(
                period_expr,
                func.count(Transaction.transaction_id),
                func.coalesce(func.sum(Transaction.bill_amount_inr), literal(Decimal("0.00"))),
                func.count(distinct(Transaction.customer_id)),
            )
            .where(*_conditions(filters))
            .group_by(period_expr)
            .order_by(period_expr)
        ).all()
        return tuple(
            TrendRow(
                period_start=row.period_start.date(),
                bill_count=int(row[1]),
                recorded_revenue=Decimal(row[2]),
                distinct_customer_count=int(row[3]),
            )
            for row in rows
        )

    def service_trend_rows(
        self,
        connection: Connection,
        filters: AnalyticsFilters,
        granularity: Granularity,
    ) -> tuple[ServiceTrendRow, ...]:
        period_expr = func.date_trunc(
            literal(granularity.value),
            cast(Transaction.transaction_date, DateTime(timezone=False)),
        ).label("period_start")
        service_expr = func.coalesce(
            Service.canonical_name,
            literal("Unmapped"),
        ).label("service")
        rows = connection.execute(
            select(
                period_expr,
                service_expr,
                func.count(TransactionService.transaction_id),
                func.count(distinct(Transaction.transaction_id)),
            )
            .select_from(Transaction)
            .join(
                TransactionService,
                and_(
                    TransactionService.branch_id == Transaction.branch_id,
                    TransactionService.transaction_id == Transaction.transaction_id,
                ),
            )
            .outerjoin(
                Service,
                TransactionService.service_id == Service.service_id,
            )
            .where(*_conditions(filters))
            .group_by(period_expr, service_expr)
            .order_by(period_expr, service_expr)
        ).all()
        return tuple(
            ServiceTrendRow(
                period_start=row.period_start.date(),
                service=str(row.service),
                occurrence_count=int(row[2]),
                distinct_bill_count=int(row[3]),
            )
            for row in rows
        )

    def hourly_activity_rows(
        self,
        connection: Connection,
        filters: AnalyticsFilters,
    ) -> tuple[HourlyActivityRow, ...]:
        rows = connection.execute(
            select(
                Transaction.submitted_at,
                Transaction.bill_amount_inr,
            )
            .where(
                *_conditions(filters),
                Transaction.submitted_at.is_not(None),
            )
            .order_by(Transaction.submitted_at)
        ).all()
        return tuple(
            HourlyActivityRow(
                submitted_at=row.submitted_at,
                bill_amount=Decimal(row.bill_amount_inr),
            )
            for row in rows
        )


def _make_totals(row) -> AnalyticsTotals:
    bill_count = int(row[0])
    revenue = Decimal(row[1])
    identified = int(row[2])
    distinct_customers = int(row[3])
    identified_revenue = Decimal(row[4])
    average = _rounded_ratio(revenue, bill_count) if bill_count else None
    coverage = _rounded_ratio(Decimal(identified) * Decimal("100"), bill_count) if bill_count else None
    identified_average = _rounded_ratio(identified_revenue, identified) if identified else None
    return AnalyticsTotals(
        bill_count=bill_count,
        recorded_revenue=revenue,
        average_bill_value=average,
        identified_customer_bill_count=identified,
        distinct_pseudonymous_customer_count=distinct_customers,
        customer_identity_coverage_percent=coverage,
        identified_customer_revenue=identified_revenue,
        identified_customer_average_spending=identified_average,
    )


def _rounded_ratio(numerator: Decimal, denominator: int) -> Decimal:
    return rounded_ratio(numerator, denominator)


def _conditions(filters: AnalyticsFilters) -> tuple:
    return (
        Transaction.branch_id == filters.branch_id,
        Transaction.is_active.is_(True),
        Transaction.transaction_date >= filters.date_range.start_date,
        Transaction.transaction_date <= filters.date_range.end_date,
    )


def _period_window(bucket_start: date, granularity: Granularity) -> PeriodWindow:
    from stylora_iq.analytics.periods import period_for

    return period_for(bucket_start, granularity)


def _coverage_percentage(numerator: int, denominator: int) -> Decimal | None:
    if denominator == 0:
        return None
    from stylora_iq.analytics.metrics import rounded_ratio

    return rounded_ratio(Decimal(numerator) * Decimal("100"), denominator)
