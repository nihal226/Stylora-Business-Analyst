"""Synthetic analytics fixtures for Streamlit AppTest and export unit tests."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from stylora_iq.analytics.filters import AnalyticsFilters

from stylora_iq.analytics.periods import PeriodWindow
from stylora_iq.analytics.schemas import (
    AnalyticsBucket,
    AnalyticsResponse,
    AnalyticsTotals,
    Anomaly,
    AnomalyStatus,
    BranchComparisonAnalytics,
    BranchContribution,
    BranchSummary,
    BranchSummaryOption,
    ConsolidatedBranchAnalytics,
    CustomerActivity,
    CustomerActivityThresholds,
    CustomerAnalytics,
    CustomerCategory,
    CustomerClassification,
    CustomerClassificationCounts,
    CustomerCohort,
    CustomerCohortCell,
    CustomerFrequency,
    CustomerFrequencyBucket,
    CustomerOverview,
    CustomerRetention,
    DataFreshness,
    DataQualityAnalytics,
    DataQualityCategory,
    DataQualityCoverage,
    DataQualityRunSnapshot,
    HourlyActivity,
    HourlyAnalytics,
    MonthlyContribution,
    PaymentAnalytics,
    PaymentPeriodTrend,
    PaymentStatusBreakdown,
    PeakAnalytics,
    RFMAnalytics,
    RFMScoringMetadata,
    RFMSegmentSummary,
    RevenueAnalytics,
    RevenueBreakdown,
    RevenueComparison,
    RevenueDay,
    ServiceAnalytics,
    ServiceBillProfile,
    ServiceCombination,
    ServicePeriodDemand,
    ServicePopularity,
    ServiceSectionDemand,
    ServiceTrendPoint,
    StaffAnalytics,
    StaffPeriodTrend,
    StaffServiceDemand,
    StaffStatusBreakdown,
    StaffSummary,
    SyncMonitoringStatus,
    SynchronizationQualityStatus,
    TrendAnalytics,
    TrendPeriodChange,
    TrendPoint,
    WeekdayPattern,
)


SYNTHETIC_RUN_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")


def synthetic_freshness(*, available: bool = True) -> DataFreshness:
    if not available:
        return DataFreshness(False, "applied_checkpoint_unavailable", None, None, None, None)
    return DataFreshness(
        available=True,
        reason_code=None,
        applied_sync_run_id=SYNTHETIC_RUN_ID,
        applied_status="no_change",
        applied_at=datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc),
        age_seconds=90,
    )


def synthetic_response(
    filters,
    *,
    available: bool = True,
    empty: bool = False,
) -> AnalyticsResponse:
    freshness = synthetic_freshness(available=available)
    if not available:
        return AnalyticsResponse(
            branch_id=filters.branch_id,
            currency_code="INR",
            business_timezone="Asia/Kolkata",
            granularity=filters.granularity,
            requested_start_date=filters.date_range.start_date,
            requested_end_date=filters.date_range.end_date,
            generated_at=datetime(2026, 6, 1, 10, 1, tzinfo=timezone.utc),
            freshness=freshness,
            totals=None,
            buckets=(),
        )
    if empty:
        totals = AnalyticsTotals(0, Decimal("0.00"), None, 0, 0, None, Decimal("0.00"), None)
        revenue = RevenueAnalytics(
            mtd_revenue=Decimal("0.00"),
            ytd_revenue=Decimal("0.00"),
            comparison=RevenueComparison(
                PeriodWindow(date(2026, 5, 1), date(2026, 6, 1)),
                PeriodWindow(date(2026, 4, 1), date(2026, 5, 1)),
                Decimal("0.00"),
                Decimal("0.00"),
                Decimal("0.00"),
                None,
            ),
            average_daily_revenue=Decimal("0.00"),
            best_reporting_day=None,
            worst_reporting_day=None,
            section_breakdown=(),
            payment_breakdown=(),
        )
        customers = CustomerAnalytics(
            overview=CustomerOverview(0, 0, 0, None, Decimal("0.00"), None, None, 0, 0, None, None, None),
            activity=CustomerActivity(0, 0, ()),
            frequency=CustomerFrequency((), None, None, None, None, None, None, 0),
            retention=CustomerRetention(PeriodWindow(date(2026, 4, 1), date(2026, 5, 1)), 0, 0, None, None, "previous_period_identified_customers"),
            classification=CustomerClassification(CustomerActivityThresholds(30, 90, 180), CustomerClassificationCounts(0, 0, 0, 0)),
            cohorts=(),
            reporting_date=filters.date_range.end_date,
            history_start_date=date(2026, 1, 1),
            history_end_date=filters.date_range.end_date,
        )
        services = ServiceAnalytics((), (), ServiceBillProfile(0, 0, 0, 0), (), ())
        payments = PaymentAnalytics((), (), ())
        staff = StaffAnalytics((), (), (), (), Decimal("0.00"), 0, 0)
        rfm = RFMAnalytics(
            filters.date_range.start_date,
            filters.date_range.end_date,
            filters.date_range.end_date,
            0,
            Decimal("0.00"),
            RFMScoringMetadata("distinct_value_rank", 0, 0, 0, 0, False),
            (),
        )
        trends = TrendAnalytics(
            (), (), (), (), (), (),
            (AnomalyStatus("recorded_revenue", False, "insufficient_history", 0, 7),),
            (),
            PeakAnalytics(None, None, (), HourlyAnalytics(False, "no_reliable_submission_timestamp", 0, (), None)),
        )
        return AnalyticsResponse(
            filters.branch_id, "INR", "Asia/Kolkata", filters.granularity,
            filters.date_range.start_date, filters.date_range.end_date,
            datetime(2026, 6, 1, 10, 1, tzinfo=timezone.utc), freshness,
            totals, (), revenue, customers, services, payments, staff, rfm, trends,
        )

    totals = AnalyticsTotals(
        bill_count=12,
        recorded_revenue=Decimal("12000.00"),
        average_bill_value=Decimal("1000.00"),
        identified_customer_bill_count=10,
        distinct_pseudonymous_customer_count=6,
        customer_identity_coverage_percent=Decimal("83.33"),
        identified_customer_revenue=Decimal("10500.00"),
        identified_customer_average_spending=Decimal("1050.00"),
    )
    buckets = (
        AnalyticsBucket(
            PeriodWindow(date(2026, 5, 1), date(2026, 6, 1)),
            totals,
        ),
    )
    revenue = RevenueAnalytics(
        mtd_revenue=Decimal("4000.00"),
        ytd_revenue=Decimal("12000.00"),
        comparison=RevenueComparison(
            PeriodWindow(date(2026, 5, 1), date(2026, 6, 1)),
            PeriodWindow(date(2026, 4, 1), date(2026, 5, 1)),
            Decimal("12000.00"),
            Decimal("10000.00"),
            Decimal("2000.00"),
            Decimal("20.00"),
        ),
        average_daily_revenue=Decimal("400.00"),
        best_reporting_day=RevenueDay(date(2026, 5, 15), 4, Decimal("4500.00"), Decimal("1125.00")),
        worst_reporting_day=RevenueDay(date(2026, 5, 2), 1, Decimal("500.00"), Decimal("500.00")),
        section_breakdown=(
            RevenueBreakdown("STYLORA GENTS", 7, Decimal("7000.00"), Decimal("1000.00")),
            RevenueBreakdown("Unmapped", 5, Decimal("5000.00"), Decimal("1000.00")),
        ),
        payment_breakdown=(
            RevenueBreakdown("GPay", 8, Decimal("8500.00"), Decimal("1062.50")),
            RevenueBreakdown("Cash", 4, Decimal("3500.00"), Decimal("875.00")),
        ),
    )
    customers = CustomerAnalytics(
        overview=CustomerOverview(
            6, 10, 2, Decimal("83.33"), Decimal("10500.00"), Decimal("1750.00"),
            Decimal("1.67"), 3, 3, Decimal("50.00"), date(2026, 1, 5), date(2026, 5, 28),
        ),
        activity=CustomerActivity(
            4, 2,
            (
                CustomerCategory("first_observed", 4, 6, Decimal("6000.00")),
                CustomerCategory("returning", 2, 4, Decimal("4500.00")),
            ),
        ),
        frequency=CustomerFrequency(
            (CustomerFrequencyBucket(1, 3), CustomerFrequencyBucket(2, 2), CustomerFrequencyBucket(3, 1)),
            Decimal("1.67"), Decimal("1.50"), Decimal("12.50"), Decimal("10.00"), Decimal("14.00"), Decimal("14.00"), 4,
        ),
        retention=CustomerRetention(
            PeriodWindow(date(2026, 4, 1), date(2026, 5, 1)),
            5, 2, Decimal("40.00"), Decimal("33.33"), "previous_period_identified_customers",
        ),
        classification=CustomerClassification(
            CustomerActivityThresholds(30, 90, 180),
            CustomerClassificationCounts(4, 1, 1, 0),
        ),
        cohorts=(
            CustomerCohort(
                date(2026, 4, 1), 3,
                (
                    CustomerCohortCell(date(2026, 4, 1), True, 3, Decimal("100.00")),
                    CustomerCohortCell(date(2026, 5, 1), True, 2, Decimal("66.67")),
                    CustomerCohortCell(date(2026, 6, 1), False, None, None),
                ),
            ),
        ),
        reporting_date=filters.date_range.end_date,
        history_start_date=date(2026, 1, 1),
        history_end_date=filters.date_range.end_date,
    )
    services = ServiceAnalytics(
        popularity=(ServicePopularity("Unmapped", 1, 15, 12, Decimal("100.00")),),
        combinations=(ServiceCombination(("Unmapped",), 1, 12),),
        bill_profile=ServiceBillProfile(12, 12, 0, 0),
        section_demand=(ServiceSectionDemand("Missing", "Unmapped", 15, 12),),
        period_demand=(ServicePeriodDemand(date(2026, 5, 1), date(2026, 6, 1), "Unmapped", 15, 12),),
    )
    payments = PaymentAnalytics(
        breakdown=revenue.payment_breakdown,
        status_breakdown=(
            PaymentStatusBreakdown("Mapped", 10, Decimal("10000.00"), Decimal("1000.00")),
            PaymentStatusBreakdown("Unmapped", 2, Decimal("2000.00"), Decimal("1000.00")),
        ),
        period_trends=(
            PaymentPeriodTrend(date(2026, 5, 1), date(2026, 6, 1), "GPay", 8, Decimal("8500.00"), Decimal("1062.50"), Decimal("70.83")),
            PaymentPeriodTrend(date(2026, 5, 1), date(2026, 6, 1), "Cash", 4, Decimal("3500.00"), Decimal("875.00"), Decimal("29.17")),
        ),
    )
    staff = StaffAnalytics(
        summaries=(
            StaffSummary("staff_0001", 7, Decimal("7500.00"), Decimal("1071.43"), 4),
            StaffSummary("staff_0002", 5, Decimal("4500.00"), Decimal("900.00"), 3),
        ),
        status_breakdown=(StaffStatusBreakdown("Mapped", 12, Decimal("12000.00"), Decimal("1000.00")),),
        service_demand=(StaffServiceDemand("staff_0001", "Unmapped", 9, 7),),
        period_trends=(StaffPeriodTrend(date(2026, 5, 1), date(2026, 6, 1), "staff_0001", 7, Decimal("7500.00"), Decimal("1071.43")),),
        label_coverage_percent=Decimal("100.00"),
        missing_staff_bill_count=0,
        unmapped_staff_bill_count=0,
    )
    rfm = RFMAnalytics(
        filters.date_range.start_date,
        filters.date_range.end_date,
        filters.date_range.end_date,
        6,
        Decimal("10500.00"),
        RFMScoringMetadata("distinct_value_rank", 6, 4, 3, 5, False),
        (
            RFMSegmentSummary(
                "Champions", 2, Decimal("33.33"), Decimal("5000.00"), Decimal("2500.00"),
                Decimal("3.00"), Decimal("3.00"), Decimal("2500.00"), Decimal("5.00"), Decimal("5.00"), Decimal("5.00"),
            ),
            RFMSegmentSummary(
                "Loyal customers", 4, Decimal("66.67"), Decimal("5500.00"), Decimal("1375.00"),
                Decimal("14.00"), Decimal("1.50"), Decimal("1375.00"), Decimal("4.00"), Decimal("4.00"), Decimal("4.00"),
            ),
        ),
    )
    trends = TrendAnalytics(
        daily=(
            TrendPoint(date(2026, 5, 1), date(2026, 5, 2), 2, Decimal("2000.00"), Decimal("1000.00"), 2, Decimal("2000.00"), False),
            TrendPoint(date(2026, 5, 2), date(2026, 5, 3), 1, Decimal("500.00"), Decimal("500.00"), 1, Decimal("1250.00"), False),
        ),
        weekly=(
            TrendPoint(date(2026, 4, 27), date(2026, 5, 4), 3, Decimal("2500.00"), Decimal("833.33"), 3, Decimal("2500.00"), True),
        ),
        monthly=(
            TrendPoint(date(2026, 5, 1), date(2026, 6, 1), 12, Decimal("12000.00"), Decimal("1000.00"), 6, Decimal("12000.00"), False),
        ),
        service_demand=(ServiceTrendPoint(date(2026, 5, 1), date(2026, 6, 1), "Unmapped", 15, 12),),
        period_changes=(
            TrendPeriodChange("recorded_revenue", date(2026, 5, 1), date(2026, 6, 1), date(2026, 4, 1), date(2026, 5, 1), Decimal("12000.00"), Decimal("10000.00"), Decimal("2000.00"), Decimal("20.00")),
            TrendPeriodChange("bill_count", date(2026, 5, 1), date(2026, 6, 1), date(2026, 4, 1), date(2026, 5, 1), Decimal("12"), Decimal("10"), Decimal("2"), Decimal("20.00")),
            TrendPeriodChange("distinct_customer_count", date(2026, 5, 1), date(2026, 6, 1), date(2026, 4, 1), date(2026, 5, 1), Decimal("6"), Decimal("5"), Decimal("1"), Decimal("20.00")),
        ),
        monthly_contributions=(MonthlyContribution(date(2026, 5, 1), date(2026, 6, 1), 12, Decimal("12000.00"), Decimal("100.00")),),
        anomaly_statuses=(
            AnomalyStatus("recorded_revenue", True, None, 10, 7),
            AnomalyStatus("bill_count", False, "zero_mad", 10, 7),
        ),
        anomalies=(
            Anomaly("recorded_revenue", None, date(2026, 5, 15), Decimal("4500.00"), Decimal("1000.00"), Decimal("4.50"), "median_mad", Decimal("3.5"), "moderate", "Observed value deviates from prior median baseline."),
        ),
        peak=PeakAnalytics(
            RevenueDay(date(2026, 5, 15), 4, Decimal("4500.00"), Decimal("1125.00")),
            RevenueDay(date(2026, 5, 2), 1, Decimal("500.00"), Decimal("500.00")),
            (
                WeekdayPattern(4, "Friday", 4, 4, Decimal("4500.00"), Decimal("1125.00"), Decimal("1125.00"), Decimal("1.00")),
            ),
            HourlyAnalytics(
                True, None, 12,
                (HourlyActivity(18, 5, Decimal("6000.00"), Decimal("1200.00")),),
                HourlyActivity(18, 5, Decimal("6000.00"), Decimal("1200.00")),
            ),
        ),
    )
    return AnalyticsResponse(
        filters.branch_id, "INR", "Asia/Kolkata", filters.granularity,
        filters.date_range.start_date, filters.date_range.end_date,
        datetime(2026, 6, 1, 10, 1, tzinfo=timezone.utc), freshness,
        totals, buckets, revenue, customers, services, payments, staff, rfm, trends,
    )


class FakeDashboardService:
    def __init__(self, *, available: bool = True, empty: bool = False) -> None:
        self.available = available
        self.empty = empty

    def list_branches(self) -> tuple[BranchSummaryOption, ...]:
        return (
            BranchSummaryOption(
                branch_id="PKPLY",
                branch_code="PKPLY",
                branch_name="STYLORA_PKPLY",
                business_timezone="Asia/Kolkata",
                currency_code="INR",
                latest_observed_sync_run_id=SYNTHETIC_RUN_ID if self.available else None,
                latest_applied_sync_run_id=SYNTHETIC_RUN_ID if self.available else None,
                applied_status="no_change" if self.available else None,
                applied_at=datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc) if self.available else None,
            ),
        )

    def get_freshness(self, _branch_id: str) -> DataFreshness:
        return synthetic_freshness(available=self.available)

    def get_report(self, filters) -> AnalyticsResponse:
        return synthetic_response(filters, available=self.available, empty=self.empty)

    get_overview_report = get_report
    get_revenue_report = get_report
    get_customer_report = get_report
    get_rfm_report = get_report
    get_service_report = get_report
    get_payment_report = get_report
    get_staff_report = get_report
    get_trend_report = get_report
    def get_branch_comparison(self, filters) -> BranchComparisonAnalytics:
        single_branch_filters = AnalyticsFilters(
            branch_id=filters.branch_ids[0],
            date_range=filters.date_range,
            granularity=filters.granularity,
        )

        resp = synthetic_response(
            single_branch_filters,
            available=self.available,
            empty=self.empty,
        )

        branch_summary = BranchSummary(
            branch_id="PKPLY",
            currency_code="INR",
            business_timezone="Asia/Kolkata",
            freshness=resp.freshness,
            totals=resp.totals,
            customers=resp.customers,
            services=resp.services,
            previous_period_revenue=Decimal("10000.00") if resp.totals else None,
            absolute_growth=Decimal("2000.00") if resp.totals else None,
            percentage_growth=Decimal("20.00") if resp.totals else None,
            contribution_percent=Decimal("100.00") if resp.totals else None,
        )
        return BranchComparisonAnalytics(
            selected_branch_ids=filters.branch_ids,
            branches=(branch_summary,),
            consolidated=ConsolidatedBranchAnalytics(
                selected_branch_count=1,
                available_branch_count=1 if resp.totals else 0,
                bill_count=resp.totals.bill_count if resp.totals else 0,
                recorded_revenue=resp.totals.recorded_revenue if resp.totals else Decimal("0.00"),
                average_bill_value=resp.totals.average_bill_value if resp.totals else None,
                identified_bill_count=resp.totals.identified_customer_bill_count if resp.totals else 0,
                identified_customer_coverage_percent=resp.totals.customer_identity_coverage_percent if resp.totals else None,
                distinct_customer_count_available=False,
                distinct_customer_count_reason="branch_scoped_customer_ids_not_global",
                contributions=(
                    BranchContribution("PKPLY", resp.totals.bill_count, resp.totals.recorded_revenue, Decimal("100.00")),
                ) if resp.totals else (),
            ),
        )

    def get_data_quality(self, branch_id: str, start_date: date, end_date: date) -> DataQualityAnalytics:
        return DataQualityAnalytics(
            branch_id=branch_id,
            requested_start_date=start_date,
            requested_end_date=end_date,
            observed_snapshot=DataQualityRunSnapshot(
                "current_observed_snapshot", SYNTHETIC_RUN_ID, "no_change",
                datetime(2026, 6, 1, 9, 59, tzinfo=timezone.utc),
                datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc),
                5, 4, 1, 2,
            ),
            applied_snapshot=DataQualityRunSnapshot(
                "applied_business_checkpoint", SYNTHETIC_RUN_ID if self.available else None,
                "no_change" if self.available else None,
                datetime(2026, 6, 1, 9, 59, tzinfo=timezone.utc) if self.available else None,
                datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc) if self.available else None,
                5 if self.available else 0, 4 if self.available else 0, 1 if self.available else 0, 2 if self.available else 0,
            ),
            historical_issue_observation_count=15,
            historical_rejected_row_observation_count=3,
            issue_categories=(DataQualityCategory("missing_salon_section", 5, 4),),
            coverage=DataQualityCoverage(
                available=self.available,
                reason_code=None if self.available else "applied_checkpoint_unavailable",
                eligible_transaction_count=12 if self.available else 0,
                affected_transaction_count=4 if self.available else 0,
                affected_percentage=Decimal("33.33") if self.available else None,
                identified_customer_bill_count=10 if self.available else 0,
                identified_customer_coverage_percent=Decimal("83.33") if self.available else None,
                missing_section_count=4 if self.available else 0,
                missing_section_coverage_percent=Decimal("33.33") if self.available else None,
                missing_staff_count=0,
                missing_staff_coverage_percent=Decimal("0.00") if self.available else None,
                missing_service_bill_count=0,
                missing_service_coverage_percent=Decimal("0.00") if self.available else None,
                unmapped_section_count=1 if self.available else 0,
                unmapped_payment_count=2 if self.available else 0,
                unmapped_service_count=12 if self.available else 0,
                unmapped_staff_count=0,
                zero_value_bill_count=1 if self.available else 0,
            ),
            synchronization=SynchronizationQualityStatus(
                SYNTHETIC_RUN_ID if self.available else None,
                "no_change" if self.available else None,
                datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc) if self.available else None,
                None, None, None,
                SYNTHETIC_RUN_ID if self.available else None,
                SYNTHETIC_RUN_ID if self.available else None,
                "no_change" if self.available else None,
                "no_change" if self.available else None,
                datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc) if self.available else None,
                datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc) if self.available else None,
                self.available,
                None if self.available else "applied_checkpoint_unavailable",
                0,
            ),
        )

    def get_sync_monitoring_status(self, branch_id: str) -> SyncMonitoringStatus:
        return SyncMonitoringStatus(
            branch_id=branch_id,
            latest_observed_sync_run_id=SYNTHETIC_RUN_ID if self.available else None,
            observed_status="no_change" if self.available else None,
            observed_finished_at=datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc) if self.available else None,
            latest_applied_sync_run_id=SYNTHETIC_RUN_ID if self.available else None,
            applied_status="no_change" if self.available else None,
            applied_finished_at=datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc) if self.available else None,
            last_attempt_id=SYNTHETIC_RUN_ID if self.available else None,
            operation_type="full_snapshot_sync" if self.available else None,
            attempt_status="no_change" if self.available else None,
            attempt_started_at=datetime(2026, 6, 1, 9, 59, 45, tzinfo=timezone.utc) if self.available else None,
            attempt_finished_at=datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc) if self.available else None,
            rows_observed=50,
            rows_accepted=12,
            rows_inserted=0,
            rows_unchanged=12,
            rows_corrected=0,
            rows_pending_review=0,
            rows_rejected=1,
            rows_quarantined=2,
            retry_count=0,
            error_code=None,
            pending_candidates=0,
            scheduler_enabled=False,
        )
