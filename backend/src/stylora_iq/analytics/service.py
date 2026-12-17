"""Read-only analytics service bound to a single applied database snapshot."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterator

from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import SQLAlchemyError

from stylora_iq.analytics.config import AnalyticsConfig
from stylora_iq.analytics.customer import build_customer_analytics
from stylora_iq.analytics.dimensions import (
    build_payment_analytics,
    build_service_analytics,
    build_staff_analytics,
)
from stylora_iq.analytics.errors import AnalyticsQueryFailed
from stylora_iq.analytics.filters import (
    AnalyticsFilters,
    BranchAnalyticsFilters,
    DateRange,
    Granularity,
)
from stylora_iq.analytics.metrics import revenue_growth, rounded_ratio
from stylora_iq.analytics.periods import (
    month_to_date_period,
    previous_comparable_period,
    PeriodWindow,
    year_to_date_period,
)
from stylora_iq.analytics.repository import AnalyticsRepository
from stylora_iq.analytics.rfm import build_rfm_analytics
from stylora_iq.analytics.trends import build_trend_analytics
from stylora_iq.analytics.schemas import (
    AnalyticsResponse,
    AnalyticsTotals,
    BranchComparisonAnalytics,
    BranchContribution,
    BranchSummary,
    BranchSummaryOption,
    ConsolidatedBranchAnalytics,
    CustomerAnalytics,
    DataQualityAnalytics,
    DataQualityCoverage,
    PaymentAnalytics,
    DataFreshness,
    RevenueAnalytics,
    RevenueBreakdown,
    RevenueComparison,
    RFMAnalytics,
    ServiceAnalytics,
    StaffAnalytics,
    SyncMonitoringStatus,
    SynchronizationQualityStatus,
    TrendAnalytics,
)
from stylora_iq.db.connection import create_app_engine


@contextmanager
def read_only_connection(engine: Engine) -> Iterator[Connection]:
    """Open a repeatable, transaction-level read-only PostgreSQL snapshot."""
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as connection:
        with connection.begin():
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            yield connection


def _percentage(numerator: Decimal, denominator: Decimal) -> Decimal:
    if denominator == Decimal("0"):
        return Decimal("0.00")
    return (
        numerator / denominator * Decimal("100")
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class AnalyticsService:
    def __init__(
        self,
        config: AnalyticsConfig | None = None,
        repository: AnalyticsRepository | None = None,
        connection_provider=None,
        *,
        database_name: str | None = None,
    ):
        self.config = config or AnalyticsConfig.from_environment()
        self.repository = repository or AnalyticsRepository()
        self.connection_provider = connection_provider or (
            lambda: read_only_connection(create_app_engine(database_name=database_name))
        )

    @staticmethod
    def _build_freshness(snapshot, now: datetime) -> DataFreshness:
        status_ok = snapshot.run_status in {"succeeded", "no_change"} and snapshot.finished_at is not None
        if not snapshot.run_id or not status_ok:
            return DataFreshness(
                False,
                "applied_checkpoint_unavailable",
                snapshot.run_id,
                snapshot.run_status,
                snapshot.finished_at,
                None,
            )
        applied = snapshot.finished_at
        if applied.tzinfo is None:
            applied = applied.replace(tzinfo=timezone.utc)
        age = max(0, int((now - applied.astimezone(timezone.utc)).total_seconds()))
        return DataFreshness(True, None, snapshot.run_id, snapshot.run_status, applied, age)

    def list_branches(self) -> tuple[BranchSummaryOption, ...]:
        try:
            with self.connection_provider() as connection:
                return self.repository.list_active_branches(connection)
        except SQLAlchemyError:
            raise AnalyticsQueryFailed() from None

    def get_freshness(self, branch_id: str) -> DataFreshness:
        AnalyticsFilters(branch_id, DateRange(self.config.data_start_date, self.config.data_start_date))
        try:
            with self.connection_provider() as connection:
                snapshot = self.repository.get_branch_snapshot(connection, branch_id)
                return self._build_freshness(snapshot, datetime.now(timezone.utc))
        except SQLAlchemyError:
            raise AnalyticsQueryFailed() from None

    def get_sync_monitoring_status(self, branch_id: str) -> SyncMonitoringStatus:
        AnalyticsFilters(branch_id, DateRange(self.config.data_start_date, self.config.data_start_date))
        try:
            with self.connection_provider() as connection:
                return self.repository.sync_monitoring_status(connection, branch_id)
        except SQLAlchemyError:
            raise AnalyticsQueryFailed() from None

    def _run_report(
        self,
        filters: AnalyticsFilters,
        *,
        include_buckets: bool = True,
        include_revenue: bool = False,
        include_customers: bool = False,
        include_services: bool = False,
        include_payments: bool = False,
        include_staff: bool = False,
        include_rfm: bool = False,
        include_trends: bool = False,
    ) -> AnalyticsResponse:
        filters.validate(self.config)
        try:
            with self.connection_provider() as connection:
                snapshot = self.repository.get_branch_snapshot(connection, filters.branch_id)
                now = datetime.now(timezone.utc)
                freshness = self._build_freshness(snapshot, now)
                if not freshness.available:
                    return AnalyticsResponse(
                        filters.branch_id,
                        snapshot.currency_code,
                        snapshot.timezone,
                        filters.granularity,
                        filters.date_range.start_date,
                        filters.date_range.end_date,
                        now,
                        freshness,
                        None,
                        (),
                    )
                if include_buckets:
                    totals, buckets = self.repository.aggregate(connection, filters)
                else:
                    totals = self.repository.aggregate_totals(connection, filters)
                    buckets = ()

                previous_totals: AnalyticsTotals | None = None
                if include_revenue or include_trends:
                    previous_period = previous_comparable_period(filters.date_range)
                    previous_filters = AnalyticsFilters(
                        filters.branch_id,
                        DateRange(previous_period.start_date, previous_period.end_date_exclusive - timedelta(days=1)),
                        filters.granularity,
                    )
                    previous_totals = self.repository.aggregate_totals(connection, previous_filters)

                revenue = (
                    self._build_revenue_analytics(connection, filters, totals, previous_totals=previous_totals)
                    if include_revenue
                    else None
                )
                customers = self._build_customer_analytics(connection, filters, totals) if include_customers else None
                services = self._build_service_analytics(connection, filters, totals) if include_services else None
                payments = (
                    self._build_payment_analytics(
                        connection,
                        filters,
                        payment_breakdown=revenue.payment_breakdown if revenue is not None else None,
                    )
                    if include_payments
                    else None
                )
                staff = self._build_staff_analytics(connection, filters, totals) if include_staff else None
                rfm = self._build_rfm_analytics(connection, filters) if include_rfm else None
                trends = (
                    self._build_trend_analytics(connection, filters, totals, previous_totals=previous_totals)
                    if include_trends
                    else None
                )
                return AnalyticsResponse(
                    filters.branch_id,
                    snapshot.currency_code,
                    snapshot.timezone,
                    filters.granularity,
                    filters.date_range.start_date,
                    filters.date_range.end_date,
                    now,
                    freshness,
                    totals,
                    buckets,
                    revenue,
                    customers,
                    services,
                    payments,
                    staff,
                    rfm,
                    trends,
                )
        except SQLAlchemyError:
            raise AnalyticsQueryFailed() from None

    def get_report(self, filters: AnalyticsFilters) -> AnalyticsResponse:
        return self._run_report(
            filters,
            include_buckets=True,
            include_revenue=True,
            include_customers=True,
            include_services=True,
            include_payments=True,
            include_staff=True,
            include_rfm=True,
            include_trends=True,
        )

    def get_overview_report(self, filters: AnalyticsFilters) -> AnalyticsResponse:
        return self._run_report(
            filters,
            include_buckets=True,
            include_revenue=True,
            include_customers=True,
            include_services=True,
            include_trends=True,
        )

    def get_revenue_report(self, filters: AnalyticsFilters) -> AnalyticsResponse:
        return self._run_report(filters, include_buckets=True, include_revenue=True)

    def get_customer_report(self, filters: AnalyticsFilters) -> AnalyticsResponse:
        return self._run_report(filters, include_buckets=False, include_customers=True)

    def get_rfm_report(self, filters: AnalyticsFilters) -> AnalyticsResponse:
        return self._run_report(filters, include_buckets=False, include_rfm=True)

    def get_service_report(self, filters: AnalyticsFilters) -> AnalyticsResponse:
        return self._run_report(filters, include_buckets=False, include_services=True)

    def get_payment_report(self, filters: AnalyticsFilters) -> AnalyticsResponse:
        return self._run_report(filters, include_buckets=False, include_payments=True)

    def get_staff_report(self, filters: AnalyticsFilters) -> AnalyticsResponse:
        return self._run_report(filters, include_buckets=False, include_staff=True)

    def get_trend_report(self, filters: AnalyticsFilters) -> AnalyticsResponse:
        return self._run_report(filters, include_buckets=False, include_trends=True)

    def get_data_quality(
        self,
        branch_id: str,
        start_date: date,
        end_date: date,
    ) -> DataQualityAnalytics:
        filters = AnalyticsFilters(
            branch_id,
            DateRange(start_date, end_date),
            Granularity.MONTHLY,
        )
        filters.validate(self.config)
        try:
            with self.connection_provider() as connection:
                snapshot = self.repository.get_branch_snapshot(connection, branch_id)
                observed_run_id, observed_status, observed_finished_at = (
                    self.repository.get_observed_snapshot(connection, branch_id)
                )
                observed_snapshot = self.repository.run_snapshot(
                    connection,
                    branch_id,
                    "current_observed_snapshot",
                    observed_run_id,
                )
                applied_snapshot = self.repository.run_snapshot(
                    connection,
                    branch_id,
                    "applied_business_checkpoint",
                    snapshot.run_id,
                )
                applied_valid = (
                    snapshot.run_id is not None
                    and snapshot.run_status in {"succeeded", "no_change"}
                    and snapshot.finished_at is not None
                )
                if applied_valid:
                    applied_snapshot = self.repository.run_snapshot(
                        connection,
                        branch_id,
                        "applied_business_checkpoint",
                        snapshot.run_id,
                    )
                    coverage = self.repository.quality_coverage(
                        connection,
                        filters,
                        snapshot.run_id,
                    )
                else:
                    applied_snapshot = self.repository.run_snapshot(
                        connection,
                        branch_id,
                        "applied_business_checkpoint",
                        snapshot.run_id,
                    )
                    coverage = DataQualityCoverage(
                        available=False,
                        reason_code="applied_checkpoint_unavailable",
                        eligible_transaction_count=0,
                        affected_transaction_count=0,
                        affected_percentage=None,
                        identified_customer_bill_count=0,
                        identified_customer_coverage_percent=None,
                        missing_section_count=0,
                        missing_section_coverage_percent=None,
                        missing_staff_count=0,
                        missing_staff_coverage_percent=None,
                        missing_service_bill_count=0,
                        missing_service_coverage_percent=None,
                        unmapped_section_count=0,
                        unmapped_payment_count=0,
                        unmapped_service_count=0,
                        unmapped_staff_count=0,
                        zero_value_bill_count=0,
                    )
                issue_categories = self.repository.issue_categories(
                    connection,
                    branch_id,
                    observed_run_id,
                )
                historical_issues, historical_rejected = (
                    self.repository.historical_diagnostic_counts(
                        connection,
                        branch_id,
                    )
                )
                latest_success, latest_failed, pending = (
                    self.repository.synchronization_status_rows(
                        connection,
                        branch_id,
                    )
                )
                synchronization = SynchronizationQualityStatus(
                    latest_successful_sync_run_id=latest_success.sync_run_id if latest_success else None,
                    latest_successful_status=latest_success.status if latest_success else None,
                    latest_successful_finished_at=latest_success.finished_at if latest_success else None,
                    latest_failed_sync_run_id=latest_failed.sync_run_id if latest_failed else None,
                    latest_failed_status=latest_failed.status if latest_failed else None,
                    latest_failed_finished_at=latest_failed.finished_at if latest_failed else None,
                    latest_observed_sync_run_id=observed_run_id,
                    latest_applied_sync_run_id=snapshot.run_id,
                    latest_observed_status=observed_status,
                    latest_applied_status=snapshot.run_status,
                    latest_observed_finished_at=observed_finished_at,
                    latest_applied_finished_at=snapshot.finished_at,
                    freshness_available=applied_valid,
                    freshness_reason_code=None if applied_valid else "applied_checkpoint_unavailable",
                    pending_reconciliation_review_count=pending,
                )
                return DataQualityAnalytics(
                    branch_id=branch_id,
                    requested_start_date=start_date,
                    requested_end_date=end_date,
                    observed_snapshot=observed_snapshot,
                    applied_snapshot=applied_snapshot,
                    historical_issue_observation_count=historical_issues,
                    historical_rejected_row_observation_count=historical_rejected,
                    issue_categories=issue_categories,
                    coverage=coverage,
                    synchronization=synchronization,
                )
        except SQLAlchemyError:
            raise AnalyticsQueryFailed() from None

    def get_branch_comparison(
        self,
        filters: BranchAnalyticsFilters,
    ) -> BranchComparisonAnalytics:
        filters.validate(self.config)
        try:
            with self.connection_provider() as connection:
                now = datetime.now(timezone.utc)
                summaries = tuple(
                    self._build_branch_summary(
                        connection,
                        branch_id,
                        filters,
                        now,
                    )
                    for branch_id in filters.branch_ids
                )
                available = tuple(
                    summary for summary in summaries if summary.totals is not None
                )
                total_revenue = sum(
                    (summary.totals.recorded_revenue for summary in available),
                    Decimal("0.00"),
                )
                total_bill_count = sum(
                    summary.totals.bill_count for summary in available
                )
                total_identified = sum(
                    summary.totals.identified_customer_bill_count
                    for summary in available
                )
                contributions = tuple(
                    BranchContribution(
                        branch_id=summary.branch_id,
                        bill_count=summary.totals.bill_count,
                        recorded_revenue=summary.totals.recorded_revenue,
                        contribution_percent=_percentage(
                            summary.totals.recorded_revenue,
                            total_revenue,
                        ),
                    )
                    for summary in available
                )
                updated_summaries = tuple(
                    BranchSummary(
                        branch_id=summary.branch_id,
                        currency_code=summary.currency_code,
                        business_timezone=summary.business_timezone,
                        freshness=summary.freshness,
                        totals=summary.totals,
                        customers=summary.customers,
                        services=summary.services,
                        previous_period_revenue=summary.previous_period_revenue,
                        absolute_growth=summary.absolute_growth,
                        percentage_growth=summary.percentage_growth,
                        contribution_percent=next(
                            (
                                row.contribution_percent
                                for row in contributions
                                if row.branch_id == summary.branch_id
                            ),
                            None,
                        ),
                    )
                    for summary in summaries
                )
                consolidated = ConsolidatedBranchAnalytics(
                    selected_branch_count=len(filters.branch_ids),
                    available_branch_count=len(available),
                    bill_count=total_bill_count,
                    recorded_revenue=total_revenue,
                    average_bill_value=rounded_ratio(
                        total_revenue,
                        total_bill_count,
                    ) if total_bill_count else None,
                    identified_bill_count=total_identified,
                    identified_customer_coverage_percent=_percentage(
                        Decimal(total_identified),
                        Decimal(total_bill_count),
                    ) if total_bill_count else None,
                    distinct_customer_count_available=False,
                    distinct_customer_count_reason="branch_scoped_customer_ids_not_global",
                    contributions=contributions,
                )
                return BranchComparisonAnalytics(
                    selected_branch_ids=filters.branch_ids,
                    branches=updated_summaries,
                    consolidated=consolidated,
                )
        except SQLAlchemyError:
            raise AnalyticsQueryFailed() from None

    def _build_branch_summary(
        self,
        connection: Connection,
        branch_id: str,
        filters: BranchAnalyticsFilters,
        now: datetime,
    ) -> BranchSummary:
        snapshot = self.repository.get_branch_snapshot(connection, branch_id)
        status_ok = (
            snapshot.run_status in {"succeeded", "no_change"}
            and snapshot.finished_at is not None
        )
        if not snapshot.run_id or not status_ok:
            freshness = DataFreshness(
                False,
                "applied_checkpoint_unavailable",
                snapshot.run_id,
                snapshot.run_status,
                snapshot.finished_at,
                None,
            )
            return BranchSummary(
                branch_id=branch_id,
                currency_code=snapshot.currency_code,
                business_timezone=snapshot.timezone,
                freshness=freshness,
                totals=None,
                customers=None,
                services=None,
                previous_period_revenue=None,
                absolute_growth=None,
                percentage_growth=None,
                contribution_percent=None,
            )
        branch_filters = AnalyticsFilters(
            branch_id,
            filters.date_range,
            filters.granularity,
        )
        totals, _ = self.repository.aggregate(connection, branch_filters)
        customer_rows = self.repository.customer_activity_rows(
            connection,
            branch_id=branch_id,
            start_date=self.config.data_start_date,
            end_date=filters.date_range.end_date,
        )
        customers = build_customer_analytics(
            customer_rows,
            totals,
            branch_filters,
            self.config,
        )
        services = build_service_analytics(
            self.repository.service_occurrence_rows(connection, branch_filters),
            total_bill_count=totals.bill_count,
            filters=branch_filters,
        )
        previous_period = previous_comparable_period(filters.date_range)
        previous_filters = AnalyticsFilters(
            branch_id,
            DateRange(
                previous_period.start_date,
                previous_period.end_date_exclusive - timedelta(days=1),
            ),
            filters.granularity,
        )
        previous_totals = self.repository.aggregate_totals(connection, previous_filters)
        absolute_growth, percentage_growth = revenue_growth(
            totals.recorded_revenue,
            previous_totals.recorded_revenue,
        )
        applied = snapshot.finished_at
        if applied.tzinfo is None:
            applied = applied.replace(tzinfo=timezone.utc)
        age = max(0, int((now - applied.astimezone(timezone.utc)).total_seconds()))
        freshness = DataFreshness(
            True,
            None,
            snapshot.run_id,
            snapshot.run_status,
            applied,
            age,
        )
        return BranchSummary(
            branch_id=branch_id,
            currency_code=snapshot.currency_code,
            business_timezone=snapshot.timezone,
            freshness=freshness,
            totals=totals,
            customers=customers,
            services=services,
            previous_period_revenue=previous_totals.recorded_revenue,
            absolute_growth=absolute_growth,
            percentage_growth=percentage_growth,
            contribution_percent=None,
        )

    def _build_revenue_analytics(
        self,
        connection: Connection,
        filters: AnalyticsFilters,
        totals: AnalyticsTotals,
        *,
        previous_totals: AnalyticsTotals | None = None,
    ) -> RevenueAnalytics:
        mtd_period = month_to_date_period(filters.date_range.end_date)
        ytd_period = year_to_date_period(filters.date_range.end_date)
        mtd_totals = self.repository.aggregate_totals(
            connection,
            AnalyticsFilters(
                filters.branch_id,
                DateRange(mtd_period.start_date, mtd_period.end_date_exclusive - timedelta(days=1)),
                filters.granularity,
            ),
        )
        ytd_totals = self.repository.aggregate_totals(
            connection,
            AnalyticsFilters(
                filters.branch_id,
                DateRange(ytd_period.start_date, ytd_period.end_date_exclusive - timedelta(days=1)),
                filters.granularity,
            ),
        )

        previous_period = previous_comparable_period(filters.date_range)
        if previous_totals is None:
            previous_filters = AnalyticsFilters(
                filters.branch_id,
                DateRange(previous_period.start_date, previous_period.end_date_exclusive - timedelta(days=1)),
                filters.granularity,
            )
            previous_totals = self.repository.aggregate_totals(connection, previous_filters)
        absolute_growth, percentage_growth = revenue_growth(
            totals.recorded_revenue,
            previous_totals.recorded_revenue,
        )
        current_period = PeriodWindow(
            filters.date_range.start_date,
            filters.date_range.end_date + timedelta(days=1),
        )
        comparison = RevenueComparison(
            current_period=current_period,
            previous_period=previous_period,
            current_revenue=totals.recorded_revenue,
            previous_revenue=previous_totals.recorded_revenue,
            absolute_growth=absolute_growth,
            percentage_growth=percentage_growth,
        )

        daily_rows = self.repository.daily_revenue(connection, filters)
        best_day = sorted(daily_rows, key=lambda row: (-row.recorded_revenue, row.transaction_date))[0] if daily_rows else None
        worst_day = sorted(daily_rows, key=lambda row: (row.recorded_revenue, row.transaction_date))[0] if daily_rows else None
        calendar_days = (filters.date_range.end_date - filters.date_range.start_date).days + 1
        average_daily = rounded_ratio(totals.recorded_revenue, calendar_days)

        return RevenueAnalytics(
            mtd_revenue=mtd_totals.recorded_revenue,
            ytd_revenue=ytd_totals.recorded_revenue,
            comparison=comparison,
            average_daily_revenue=average_daily,
            best_reporting_day=best_day,
            worst_reporting_day=worst_day,
            section_breakdown=self.repository.section_breakdown(connection, filters),
            payment_breakdown=self.repository.payment_breakdown(connection, filters),
        )

    def _build_customer_analytics(
        self,
        connection: Connection,
        filters: AnalyticsFilters,
        totals: AnalyticsTotals,
    ) -> CustomerAnalytics:
        rows = self.repository.customer_activity_rows(
            connection,
            branch_id=filters.branch_id,
            start_date=self.config.data_start_date,
            end_date=filters.date_range.end_date,
        )
        return build_customer_analytics(rows, totals, filters, self.config)

    def _build_service_analytics(
        self,
        connection: Connection,
        filters: AnalyticsFilters,
        totals: AnalyticsTotals,
    ) -> ServiceAnalytics:
        rows = self.repository.service_occurrence_rows(connection, filters)
        return build_service_analytics(
            rows,
            total_bill_count=totals.bill_count,
            filters=filters,
        )

    def _build_payment_analytics(
        self,
        connection: Connection,
        filters: AnalyticsFilters,
        *,
        payment_breakdown: tuple[RevenueBreakdown, ...] | None = None,
    ) -> PaymentAnalytics:
        rows = self.repository.payment_activity_rows(connection, filters)
        period_aggregates = self.repository.payment_period_aggregates(connection, filters)
        return build_payment_analytics(
            rows,
            breakdown=payment_breakdown if payment_breakdown is not None else self.repository.payment_breakdown(connection, filters),
            period_aggregates=period_aggregates,
            filters=filters,
        )

    def _build_staff_analytics(
        self,
        connection: Connection,
        filters: AnalyticsFilters,
        totals: AnalyticsTotals,
    ) -> StaffAnalytics:
        rows = self.repository.staff_activity_rows(connection, filters)
        service_rows = self.repository.staff_service_occurrence_rows(connection, filters)
        period_aggregates = self.repository.staff_period_aggregates(connection, filters)
        return build_staff_analytics(
            rows,
            service_rows=service_rows,
            period_aggregates=period_aggregates,
            total_bill_count=totals.bill_count,
            filters=filters,
        )

    def _build_rfm_analytics(
        self,
        connection: Connection,
        filters: AnalyticsFilters,
    ) -> RFMAnalytics:
        rows = self.repository.rfm_customer_rows(connection, filters)
        return build_rfm_analytics(rows, filters)

    def _build_trend_analytics(
        self,
        connection: Connection,
        filters: AnalyticsFilters,
        totals: AnalyticsTotals,
        *,
        previous_totals: AnalyticsTotals | None = None,
    ) -> TrendAnalytics:
        daily_rows = self.repository.trend_rows(
            connection,
            filters,
            Granularity.DAILY,
        )
        weekly_rows = self.repository.trend_rows(
            connection,
            filters,
            Granularity.WEEKLY,
        )
        monthly_rows = self.repository.trend_rows(
            connection,
            filters,
            Granularity.MONTHLY,
        )
        service_rows = self.repository.service_trend_rows(
            connection,
            filters,
            filters.granularity,
        )
        hourly_rows = self.repository.hourly_activity_rows(connection, filters)
        if previous_totals is None:
            previous_period = previous_comparable_period(filters.date_range)
            previous_filters = AnalyticsFilters(
                filters.branch_id,
                DateRange(
                    previous_period.start_date,
                    previous_period.end_date_exclusive - timedelta(days=1),
                ),
                filters.granularity,
            )
            previous_totals = self.repository.aggregate_totals(connection, previous_filters)
        return build_trend_analytics(
            daily_rows,
            weekly_rows,
            monthly_rows,
            service_rows,
            hourly_rows,
            current_totals=totals,
            previous_totals=previous_totals,
            filters=filters,
            config=self.config,
        )
