"""Stable dataclass response contracts for analytics services and future APIs."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from stylora_iq.analytics.filters import Granularity
from stylora_iq.analytics.periods import PeriodWindow


@dataclass(frozen=True)
class AnalyticsTotals:
    bill_count: int
    recorded_revenue: Decimal
    average_bill_value: Decimal | None
    identified_customer_bill_count: int
    distinct_pseudonymous_customer_count: int
    customer_identity_coverage_percent: Decimal | None
    identified_customer_revenue: Decimal
    identified_customer_average_spending: Decimal | None


@dataclass(frozen=True)
class AnalyticsBucket:
    period: PeriodWindow
    totals: AnalyticsTotals


@dataclass(frozen=True)
class RevenueComparison:
    current_period: PeriodWindow
    previous_period: PeriodWindow
    current_revenue: Decimal
    previous_revenue: Decimal
    absolute_growth: Decimal
    percentage_growth: Decimal | None


@dataclass(frozen=True)
class RevenueDay:
    transaction_date: date
    bill_count: int
    recorded_revenue: Decimal
    average_bill_value: Decimal | None


@dataclass(frozen=True)
class RevenueBreakdown:
    category: str
    bill_count: int
    recorded_revenue: Decimal
    average_bill_value: Decimal | None


@dataclass(frozen=True)
class RevenueAnalytics:
    mtd_revenue: Decimal
    ytd_revenue: Decimal
    comparison: RevenueComparison
    average_daily_revenue: Decimal
    best_reporting_day: RevenueDay | None
    worst_reporting_day: RevenueDay | None
    section_breakdown: tuple[RevenueBreakdown, ...]
    payment_breakdown: tuple[RevenueBreakdown, ...]


@dataclass(frozen=True)
class CustomerOverview:
    distinct_identified_customers: int
    identified_bill_count: int
    unidentified_bill_count: int
    identification_coverage_percent: Decimal | None
    identified_revenue: Decimal
    average_spending_per_identified_customer: Decimal | None
    average_bills_per_identified_customer: Decimal | None
    repeat_customer_count: int
    single_bill_customer_count: int
    repeat_customer_rate: Decimal | None
    first_observed_activity_date: date | None
    most_recent_observed_activity_date: date | None


@dataclass(frozen=True)
class CustomerCategory:
    category: str
    customer_count: int
    bill_count: int
    recorded_revenue: Decimal


@dataclass(frozen=True)
class CustomerActivity:
    first_observed_customer_count: int
    returning_customer_count: int
    category_breakdown: tuple[CustomerCategory, ...]


@dataclass(frozen=True)
class CustomerFrequencyBucket:
    bill_count: int
    customer_count: int


@dataclass(frozen=True)
class CustomerFrequency:
    frequency_distribution: tuple[CustomerFrequencyBucket, ...]
    average_recorded_frequency: Decimal | None
    median_recorded_frequency: Decimal | None
    average_recency_days: Decimal | None
    median_recency_days: Decimal | None
    average_interval_days: Decimal | None
    median_interval_days: Decimal | None
    interval_count: int


@dataclass(frozen=True)
class CustomerRetention:
    previous_period: PeriodWindow
    previous_period_customer_count: int
    retained_customer_count: int
    period_retention_rate: Decimal | None
    returning_customer_rate: Decimal | None
    retention_denominator: str


@dataclass(frozen=True)
class CustomerActivityThresholds:
    recent_days: int
    inactive_days: int
    dormant_days: int


@dataclass(frozen=True)
class CustomerClassificationCounts:
    recent_count: int
    at_risk_count: int
    inactive_count: int
    dormant_count: int


@dataclass(frozen=True)
class CustomerClassification:
    thresholds: CustomerActivityThresholds
    counts: CustomerClassificationCounts


@dataclass(frozen=True)
class CustomerCohortCell:
    period_month: date
    available: bool
    returning_customer_count: int | None
    retention_rate: Decimal | None


@dataclass(frozen=True)
class CustomerCohort:
    cohort_month: date
    cohort_size: int
    cells: tuple[CustomerCohortCell, ...]


@dataclass(frozen=True)
class CustomerAnalytics:
    overview: CustomerOverview
    activity: CustomerActivity
    frequency: CustomerFrequency
    retention: CustomerRetention
    classification: CustomerClassification
    cohorts: tuple[CustomerCohort, ...]
    reporting_date: date
    history_start_date: date
    history_end_date: date


@dataclass(frozen=True)
class ServicePopularity:
    label: str
    rank: int
    occurrence_count: int
    distinct_bill_count: int
    bill_percentage: Decimal


@dataclass(frozen=True)
class ServiceCombination:
    labels: tuple[str, ...]
    rank: int
    distinct_bill_count: int


@dataclass(frozen=True)
class ServiceBillProfile:
    total_bill_count: int
    single_service_bill_count: int
    multi_service_bill_count: int
    missing_service_bill_count: int


@dataclass(frozen=True)
class ServiceSectionDemand:
    section: str
    service: str
    occurrence_count: int
    distinct_bill_count: int


@dataclass(frozen=True)
class ServicePeriodDemand:
    period_start: date
    period_end_exclusive: date
    service: str
    occurrence_count: int
    distinct_bill_count: int


@dataclass(frozen=True)
class ServiceAnalytics:
    popularity: tuple[ServicePopularity, ...]
    combinations: tuple[ServiceCombination, ...]
    bill_profile: ServiceBillProfile
    section_demand: tuple[ServiceSectionDemand, ...]
    period_demand: tuple[ServicePeriodDemand, ...]


@dataclass(frozen=True)
class PaymentStatusBreakdown:
    category: str
    bill_count: int
    recorded_revenue: Decimal
    average_bill_value: Decimal | None


@dataclass(frozen=True)
class PaymentPeriodTrend:
    period_start: date
    period_end_exclusive: date
    category: str
    bill_count: int
    recorded_revenue: Decimal
    average_bill_value: Decimal | None
    contribution_percent: Decimal


@dataclass(frozen=True)
class PaymentAnalytics:
    breakdown: tuple[RevenueBreakdown, ...]
    status_breakdown: tuple[PaymentStatusBreakdown, ...]
    period_trends: tuple[PaymentPeriodTrend, ...]


@dataclass(frozen=True)
class StaffSummary:
    staff_id: str
    bill_count: int
    recorded_revenue: Decimal
    average_bill_value: Decimal | None
    distinct_customer_count: int


@dataclass(frozen=True)
class StaffStatusBreakdown:
    category: str
    bill_count: int
    recorded_revenue: Decimal
    average_bill_value: Decimal | None


@dataclass(frozen=True)
class StaffServiceDemand:
    staff_id: str
    service: str
    occurrence_count: int
    distinct_bill_count: int


@dataclass(frozen=True)
class StaffPeriodTrend:
    period_start: date
    period_end_exclusive: date
    staff_id: str
    bill_count: int
    recorded_revenue: Decimal
    average_bill_value: Decimal | None


@dataclass(frozen=True)
class StaffAnalytics:
    summaries: tuple[StaffSummary, ...]
    status_breakdown: tuple[StaffStatusBreakdown, ...]
    service_demand: tuple[StaffServiceDemand, ...]
    period_trends: tuple[StaffPeriodTrend, ...]
    label_coverage_percent: Decimal
    missing_staff_bill_count: int
    unmapped_staff_bill_count: int


@dataclass(frozen=True)
class RFMScoringMetadata:
    method: str
    population_size: int
    distinct_recency_count: int
    distinct_frequency_count: int
    distinct_monetary_count: int
    constant_distribution: bool


@dataclass(frozen=True)
class RFMSegmentSummary:
    segment: str
    customer_count: int
    customer_percentage: Decimal | None
    recorded_revenue: Decimal
    average_recorded_spending: Decimal | None
    average_recency_days: Decimal | None
    average_frequency: Decimal | None
    average_monetary: Decimal | None
    average_r_score: Decimal | None
    average_f_score: Decimal | None
    average_m_score: Decimal | None


@dataclass(frozen=True)
class RFMAnalytics:
    observation_start: date
    observation_end: date
    reporting_date: date
    eligible_customer_count: int
    eligible_revenue: Decimal
    scoring: RFMScoringMetadata
    segments: tuple[RFMSegmentSummary, ...]


@dataclass(frozen=True)
class TrendPoint:
    period_start: date
    period_end_exclusive: date
    bill_count: int
    recorded_revenue: Decimal
    average_bill_value: Decimal | None
    distinct_customer_count: int
    rolling_average_revenue: Decimal | None
    partial_period: bool


@dataclass(frozen=True)
class ServiceTrendPoint:
    period_start: date
    period_end_exclusive: date
    service: str
    occurrence_count: int
    distinct_bill_count: int


@dataclass(frozen=True)
class TrendPeriodChange:
    metric: str
    current_period_start: date
    current_period_end_exclusive: date
    previous_period_start: date
    previous_period_end_exclusive: date
    current_value: Decimal
    previous_value: Decimal
    absolute_change: Decimal
    percentage_change: Decimal | None


@dataclass(frozen=True)
class WeekdayPattern:
    weekday: int
    weekday_name: str
    calendar_day_count: int
    bill_count: int
    recorded_revenue: Decimal
    average_bill_value: Decimal | None
    average_revenue_per_observed_weekday: Decimal
    average_bill_count_per_observed_weekday: Decimal


@dataclass(frozen=True)
class MonthlyContribution:
    period_start: date
    period_end_exclusive: date
    bill_count: int
    recorded_revenue: Decimal
    contribution_percent: Decimal


@dataclass(frozen=True)
class AnomalyStatus:
    metric: str
    available: bool
    reason_code: str | None
    observations_evaluated: int
    minimum_history: int


@dataclass(frozen=True)
class Anomaly:
    metric: str
    dimension: str | None
    observation_date: date
    observed_value: Decimal
    baseline: Decimal
    deviation: Decimal
    method: str
    threshold: Decimal
    severity: str
    explanation: str


@dataclass(frozen=True)
class HourlyActivity:
    hour: int
    bill_count: int
    recorded_revenue: Decimal
    average_bill_value: Decimal | None


@dataclass(frozen=True)
class HourlyAnalytics:
    available: bool
    reason_code: str | None
    timestamp_coverage_count: int
    activity: tuple[HourlyActivity, ...]
    peak_hour: HourlyActivity | None
    timestamp_semantics: str = "google_form_submission_time"


@dataclass(frozen=True)
class PeakAnalytics:
    highest_revenue_day: RevenueDay | None
    lowest_revenue_day: RevenueDay | None
    weekday_patterns: tuple[WeekdayPattern, ...]
    hourly: HourlyAnalytics


@dataclass(frozen=True)
class TrendAnalytics:
    daily: tuple[TrendPoint, ...]
    weekly: tuple[TrendPoint, ...]
    monthly: tuple[TrendPoint, ...]
    service_demand: tuple[ServiceTrendPoint, ...]
    period_changes: tuple[TrendPeriodChange, ...]
    monthly_contributions: tuple[MonthlyContribution, ...]
    anomaly_statuses: tuple[AnomalyStatus, ...]
    anomalies: tuple[Anomaly, ...]
    peak: PeakAnalytics


@dataclass(frozen=True)
class BranchSummary:
    branch_id: str
    currency_code: str
    business_timezone: str
    freshness: DataFreshness
    totals: AnalyticsTotals | None
    customers: CustomerAnalytics | None
    services: ServiceAnalytics | None
    previous_period_revenue: Decimal | None
    absolute_growth: Decimal | None
    percentage_growth: Decimal | None
    contribution_percent: Decimal | None


@dataclass(frozen=True)
class BranchContribution:
    branch_id: str
    bill_count: int
    recorded_revenue: Decimal
    contribution_percent: Decimal


@dataclass(frozen=True)
class ConsolidatedBranchAnalytics:
    selected_branch_count: int
    available_branch_count: int
    bill_count: int
    recorded_revenue: Decimal
    average_bill_value: Decimal | None
    identified_bill_count: int
    identified_customer_coverage_percent: Decimal | None
    distinct_customer_count_available: bool
    distinct_customer_count_reason: str
    contributions: tuple[BranchContribution, ...]


@dataclass(frozen=True)
class BranchComparisonAnalytics:
    selected_branch_ids: tuple[str, ...]
    branches: tuple[BranchSummary, ...]
    consolidated: ConsolidatedBranchAnalytics

    def to_dict(self) -> dict[str, Any]:
        return _branch_comparison_to_dict(self)


@dataclass(frozen=True)
class DataQualityRunSnapshot:
    population: str
    sync_run_id: UUID | None
    status: str | None
    started_at: datetime | None
    finished_at: datetime | None
    issue_count: int
    affected_transaction_count: int
    rejected_row_count: int
    quarantined_row_count: int


@dataclass(frozen=True)
class DataQualityCategory:
    category: str
    issue_count: int
    affected_transaction_count: int


@dataclass(frozen=True)
class DataQualityCoverage:
    available: bool
    reason_code: str | None
    eligible_transaction_count: int
    affected_transaction_count: int
    affected_percentage: Decimal | None
    identified_customer_bill_count: int
    identified_customer_coverage_percent: Decimal | None
    missing_section_count: int
    missing_section_coverage_percent: Decimal | None
    missing_staff_count: int
    missing_staff_coverage_percent: Decimal | None
    missing_service_bill_count: int
    missing_service_coverage_percent: Decimal | None
    unmapped_section_count: int
    unmapped_payment_count: int
    unmapped_service_count: int
    unmapped_staff_count: int
    zero_value_bill_count: int


@dataclass(frozen=True)
class SynchronizationQualityStatus:
    latest_successful_sync_run_id: UUID | None
    latest_successful_status: str | None
    latest_successful_finished_at: datetime | None
    latest_failed_sync_run_id: UUID | None
    latest_failed_status: str | None
    latest_failed_finished_at: datetime | None
    latest_observed_sync_run_id: UUID | None
    latest_applied_sync_run_id: UUID | None
    latest_observed_status: str | None
    latest_applied_status: str | None
    latest_observed_finished_at: datetime | None
    latest_applied_finished_at: datetime | None
    freshness_available: bool
    freshness_reason_code: str | None
    pending_reconciliation_review_count: int


@dataclass(frozen=True)
class DataQualityAnalytics:
    branch_id: str
    requested_start_date: date
    requested_end_date: date
    observed_snapshot: DataQualityRunSnapshot
    applied_snapshot: DataQualityRunSnapshot
    historical_issue_observation_count: int
    historical_rejected_row_observation_count: int
    issue_categories: tuple[DataQualityCategory, ...]
    coverage: DataQualityCoverage
    synchronization: SynchronizationQualityStatus

    def to_dict(self) -> dict[str, Any]:
        return _data_quality_to_dict(self)


@dataclass(frozen=True)
class DataFreshness:
    available: bool
    reason_code: str | None
    applied_sync_run_id: UUID | None
    applied_status: str | None
    applied_at: datetime | None
    age_seconds: int | None


@dataclass(frozen=True)
class BranchSummaryOption:
    branch_id: str
    branch_code: str
    branch_name: str
    business_timezone: str
    currency_code: str
    latest_observed_sync_run_id: UUID | None
    latest_applied_sync_run_id: UUID | None
    applied_status: str | None
    applied_at: datetime | None


@dataclass(frozen=True)
class SyncMonitoringStatus:
    branch_id: str
    latest_observed_sync_run_id: UUID | None
    observed_status: str | None
    observed_finished_at: datetime | None
    latest_applied_sync_run_id: UUID | None
    applied_status: str | None
    applied_finished_at: datetime | None
    last_attempt_id: UUID | None
    operation_type: str | None
    attempt_status: str | None
    attempt_started_at: datetime | None
    attempt_finished_at: datetime | None
    rows_observed: int
    rows_accepted: int
    rows_inserted: int
    rows_unchanged: int
    rows_corrected: int
    rows_pending_review: int
    rows_rejected: int
    rows_quarantined: int
    retry_count: int
    error_code: str | None
    pending_candidates: int
    scheduler_enabled: bool = False


@dataclass(frozen=True)
class AnalyticsResponse:
    branch_id: str
    currency_code: str
    business_timezone: str
    granularity: Granularity
    requested_start_date: date
    requested_end_date: date
    generated_at: datetime
    freshness: DataFreshness
    totals: AnalyticsTotals | None
    buckets: tuple[AnalyticsBucket, ...]
    revenue: RevenueAnalytics | None = None
    customers: CustomerAnalytics | None = None
    services: ServiceAnalytics | None = None
    payments: PaymentAnalytics | None = None
    staff: StaffAnalytics | None = None
    rfm: RFMAnalytics | None = None
    trends: TrendAnalytics | None = None
    branch_comparison: BranchComparisonAnalytics | None = None
    data_quality: DataQualityAnalytics | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return JSON-compatible values while preserving exact Decimal text."""
        return {
            "branch_id": self.branch_id,
            "currency_code": self.currency_code,
            "business_timezone": self.business_timezone,
            "granularity": self.granularity.value,
            "requested_start_date": self.requested_start_date.isoformat(),
            "requested_end_date": self.requested_end_date.isoformat(),
            "generated_at": self.generated_at.isoformat(),
            "freshness": {
                "available": self.freshness.available,
                "reason_code": self.freshness.reason_code,
                "applied_sync_run_id": str(self.freshness.applied_sync_run_id) if self.freshness.applied_sync_run_id else None,
                "applied_status": self.freshness.applied_status,
                "applied_at": self.freshness.applied_at.isoformat() if self.freshness.applied_at else None,
                "age_seconds": self.freshness.age_seconds,
            },
            "totals": _totals_to_dict(self.totals) if self.totals else None,
            "buckets": [
                {
                    "period_start": bucket.period.start_date.isoformat(),
                    "period_end_exclusive": bucket.period.end_date_exclusive.isoformat(),
                    "totals": _totals_to_dict(bucket.totals),
                }
                for bucket in self.buckets
            ],
            "revenue": _revenue_to_dict(self.revenue) if self.revenue else None,
            "customers": _customers_to_dict(self.customers) if self.customers else None,
            "services": _services_to_dict(self.services) if self.services else None,
            "payments": _payments_to_dict(self.payments) if self.payments else None,
            "staff": _staff_to_dict(self.staff) if self.staff else None,
            "rfm": _rfm_to_dict(self.rfm) if self.rfm else None,
            "trends": _trends_to_dict(self.trends) if self.trends else None,
            "branch_comparison": _branch_comparison_to_dict(self.branch_comparison) if self.branch_comparison else None,
            "data_quality": _data_quality_to_dict(self.data_quality) if self.data_quality else None,
        }


def _totals_to_dict(totals: AnalyticsTotals) -> dict[str, Any]:
    return {
        "bill_count": totals.bill_count,
        "recorded_revenue": format(totals.recorded_revenue, "f"),
        "average_bill_value": format(totals.average_bill_value, "f") if totals.average_bill_value is not None else None,
        "identified_customer_bill_count": totals.identified_customer_bill_count,
        "distinct_pseudonymous_customer_count": totals.distinct_pseudonymous_customer_count,
        "customer_identity_coverage_percent": format(totals.customer_identity_coverage_percent, "f") if totals.customer_identity_coverage_percent is not None else None,
        "identified_customer_revenue": format(totals.identified_customer_revenue, "f"),
        "identified_customer_average_spending": format(totals.identified_customer_average_spending, "f") if totals.identified_customer_average_spending is not None else None,
    }


def _revenue_to_dict(revenue: RevenueAnalytics) -> dict[str, Any]:
    comparison = revenue.comparison
    return {
        "mtd_revenue": format(revenue.mtd_revenue, "f"),
        "ytd_revenue": format(revenue.ytd_revenue, "f"),
        "comparison": {
            "current_period_start": comparison.current_period.start_date.isoformat(),
            "current_period_end_exclusive": comparison.current_period.end_date_exclusive.isoformat(),
            "previous_period_start": comparison.previous_period.start_date.isoformat(),
            "previous_period_end_exclusive": comparison.previous_period.end_date_exclusive.isoformat(),
            "current_revenue": format(comparison.current_revenue, "f"),
            "previous_revenue": format(comparison.previous_revenue, "f"),
            "absolute_growth": format(comparison.absolute_growth, "f"),
            "percentage_growth": format(comparison.percentage_growth, "f") if comparison.percentage_growth is not None else None,
        },
        "average_daily_revenue": format(revenue.average_daily_revenue, "f"),
        "best_reporting_day": _day_to_dict(revenue.best_reporting_day),
        "worst_reporting_day": _day_to_dict(revenue.worst_reporting_day),
        "section_breakdown": [_breakdown_to_dict(row) for row in revenue.section_breakdown],
        "payment_breakdown": [_breakdown_to_dict(row) for row in revenue.payment_breakdown],
    }


def _day_to_dict(day: RevenueDay | None) -> dict[str, Any] | None:
    if day is None:
        return None
    return {
        "transaction_date": day.transaction_date.isoformat(),
        "bill_count": day.bill_count,
        "recorded_revenue": format(day.recorded_revenue, "f"),
        "average_bill_value": format(day.average_bill_value, "f") if day.average_bill_value is not None else None,
    }


def _breakdown_to_dict(row: RevenueBreakdown) -> dict[str, Any]:
    return {
        "category": row.category,
        "bill_count": row.bill_count,
        "recorded_revenue": format(row.recorded_revenue, "f"),
        "average_bill_value": format(row.average_bill_value, "f") if row.average_bill_value is not None else None,
    }


def _customers_to_dict(customers: CustomerAnalytics) -> dict[str, Any]:
    overview = customers.overview
    activity = customers.activity
    frequency = customers.frequency
    retention = customers.retention
    classification = customers.classification
    return {
        "reporting_date": customers.reporting_date.isoformat(),
        "history_start_date": customers.history_start_date.isoformat(),
        "history_end_date": customers.history_end_date.isoformat(),
        "overview": {
            "distinct_identified_customers": overview.distinct_identified_customers,
            "identified_bill_count": overview.identified_bill_count,
            "unidentified_bill_count": overview.unidentified_bill_count,
            "identification_coverage_percent": format(overview.identification_coverage_percent, "f") if overview.identification_coverage_percent is not None else None,
            "identified_revenue": format(overview.identified_revenue, "f"),
            "average_spending_per_identified_customer": format(overview.average_spending_per_identified_customer, "f") if overview.average_spending_per_identified_customer is not None else None,
            "average_bills_per_identified_customer": format(overview.average_bills_per_identified_customer, "f") if overview.average_bills_per_identified_customer is not None else None,
            "repeat_customer_count": overview.repeat_customer_count,
            "single_bill_customer_count": overview.single_bill_customer_count,
            "repeat_customer_rate": format(overview.repeat_customer_rate, "f") if overview.repeat_customer_rate is not None else None,
            "first_observed_activity_date": overview.first_observed_activity_date.isoformat() if overview.first_observed_activity_date else None,
            "most_recent_observed_activity_date": overview.most_recent_observed_activity_date.isoformat() if overview.most_recent_observed_activity_date else None,
        },
        "activity": {
            "first_observed_customer_count": activity.first_observed_customer_count,
            "returning_customer_count": activity.returning_customer_count,
            "category_breakdown": [
                {
                    "category": row.category,
                    "customer_count": row.customer_count,
                    "bill_count": row.bill_count,
                    "recorded_revenue": format(row.recorded_revenue, "f"),
                }
                for row in activity.category_breakdown
            ],
        },
        "frequency": {
            "frequency_distribution": [
                {
                    "bill_count": row.bill_count,
                    "customer_count": row.customer_count,
                }
                for row in frequency.frequency_distribution
            ],
            "average_recorded_frequency": format(frequency.average_recorded_frequency, "f") if frequency.average_recorded_frequency is not None else None,
            "median_recorded_frequency": format(frequency.median_recorded_frequency, "f") if frequency.median_recorded_frequency is not None else None,
            "average_recency_days": format(frequency.average_recency_days, "f") if frequency.average_recency_days is not None else None,
            "median_recency_days": format(frequency.median_recency_days, "f") if frequency.median_recency_days is not None else None,
            "average_interval_days": format(frequency.average_interval_days, "f") if frequency.average_interval_days is not None else None,
            "median_interval_days": format(frequency.median_interval_days, "f") if frequency.median_interval_days is not None else None,
            "interval_count": frequency.interval_count,
        },
        "retention": {
            "previous_period_start": retention.previous_period.start_date.isoformat(),
            "previous_period_end_exclusive": retention.previous_period.end_date_exclusive.isoformat(),
            "previous_period_customer_count": retention.previous_period_customer_count,
            "retained_customer_count": retention.retained_customer_count,
            "period_retention_rate": format(retention.period_retention_rate, "f") if retention.period_retention_rate is not None else None,
            "returning_customer_rate": format(retention.returning_customer_rate, "f") if retention.returning_customer_rate is not None else None,
            "retention_denominator": retention.retention_denominator,
        },
        "classification": {
            "thresholds": {
                "recent_days": classification.thresholds.recent_days,
                "inactive_days": classification.thresholds.inactive_days,
                "dormant_days": classification.thresholds.dormant_days,
            },
            "counts": {
                "recent_count": classification.counts.recent_count,
                "at_risk_count": classification.counts.at_risk_count,
                "inactive_count": classification.counts.inactive_count,
                "dormant_count": classification.counts.dormant_count,
            },
        },
        "cohorts": [
            {
                "cohort_month": cohort.cohort_month.isoformat(),
                "cohort_size": cohort.cohort_size,
                "cells": [
                    {
                        "period_month": cell.period_month.isoformat(),
                        "available": cell.available,
                        "returning_customer_count": cell.returning_customer_count,
                        "retention_rate": format(cell.retention_rate, "f") if cell.retention_rate is not None else None,
                    }
                    for cell in cohort.cells
                ],
            }
            for cohort in customers.cohorts
        ],
    }


def _services_to_dict(services: ServiceAnalytics) -> dict[str, Any]:
    return {
        "popularity": [
            {
                "label": row.label,
                "rank": row.rank,
                "occurrence_count": row.occurrence_count,
                "distinct_bill_count": row.distinct_bill_count,
                "bill_percentage": format(row.bill_percentage, "f"),
            }
            for row in services.popularity
        ],
        "combinations": [
            {
                "labels": list(row.labels),
                "rank": row.rank,
                "distinct_bill_count": row.distinct_bill_count,
            }
            for row in services.combinations
        ],
        "bill_profile": {
            "total_bill_count": services.bill_profile.total_bill_count,
            "single_service_bill_count": services.bill_profile.single_service_bill_count,
            "multi_service_bill_count": services.bill_profile.multi_service_bill_count,
            "missing_service_bill_count": services.bill_profile.missing_service_bill_count,
        },
        "section_demand": [
            {
                "section": row.section,
                "service": row.service,
                "occurrence_count": row.occurrence_count,
                "distinct_bill_count": row.distinct_bill_count,
            }
            for row in services.section_demand
        ],
        "period_demand": [
            {
                "period_start": row.period_start.isoformat(),
                "period_end_exclusive": row.period_end_exclusive.isoformat(),
                "service": row.service,
                "occurrence_count": row.occurrence_count,
                "distinct_bill_count": row.distinct_bill_count,
            }
            for row in services.period_demand
        ],
    }


def _payments_to_dict(payments: PaymentAnalytics) -> dict[str, Any]:
    return {
        "breakdown": [_breakdown_to_dict(row) for row in payments.breakdown],
        "status_breakdown": [
            {
                "category": row.category,
                "bill_count": row.bill_count,
                "recorded_revenue": format(row.recorded_revenue, "f"),
                "average_bill_value": format(row.average_bill_value, "f") if row.average_bill_value is not None else None,
            }
            for row in payments.status_breakdown
        ],
        "period_trends": [
            {
                "period_start": row.period_start.isoformat(),
                "period_end_exclusive": row.period_end_exclusive.isoformat(),
                "category": row.category,
                "bill_count": row.bill_count,
                "recorded_revenue": format(row.recorded_revenue, "f"),
                "average_bill_value": format(row.average_bill_value, "f") if row.average_bill_value is not None else None,
                "contribution_percent": format(row.contribution_percent, "f"),
            }
            for row in payments.period_trends
        ],
    }


def _staff_to_dict(staff: StaffAnalytics) -> dict[str, Any]:
    return {
        "summaries": [
            {
                "staff_id": row.staff_id,
                "bill_count": row.bill_count,
                "recorded_revenue": format(row.recorded_revenue, "f"),
                "average_bill_value": format(row.average_bill_value, "f") if row.average_bill_value is not None else None,
                "distinct_customer_count": row.distinct_customer_count,
            }
            for row in staff.summaries
        ],
        "status_breakdown": [
            {
                "category": row.category,
                "bill_count": row.bill_count,
                "recorded_revenue": format(row.recorded_revenue, "f"),
                "average_bill_value": format(row.average_bill_value, "f") if row.average_bill_value is not None else None,
            }
            for row in staff.status_breakdown
        ],
        "service_demand": [
            {
                "staff_id": row.staff_id,
                "service": row.service,
                "occurrence_count": row.occurrence_count,
                "distinct_bill_count": row.distinct_bill_count,
            }
            for row in staff.service_demand
        ],
        "period_trends": [
            {
                "period_start": row.period_start.isoformat(),
                "period_end_exclusive": row.period_end_exclusive.isoformat(),
                "staff_id": row.staff_id,
                "bill_count": row.bill_count,
                "recorded_revenue": format(row.recorded_revenue, "f"),
                "average_bill_value": format(row.average_bill_value, "f") if row.average_bill_value is not None else None,
            }
            for row in staff.period_trends
        ],
        "label_coverage_percent": format(staff.label_coverage_percent, "f"),
        "missing_staff_bill_count": staff.missing_staff_bill_count,
        "unmapped_staff_bill_count": staff.unmapped_staff_bill_count,
    }


def _rfm_to_dict(rfm: RFMAnalytics) -> dict[str, Any]:
    return {
        "observation_start": rfm.observation_start.isoformat(),
        "observation_end": rfm.observation_end.isoformat(),
        "reporting_date": rfm.reporting_date.isoformat(),
        "eligible_customer_count": rfm.eligible_customer_count,
        "eligible_revenue": format(rfm.eligible_revenue, "f"),
        "scoring": {
            "method": rfm.scoring.method,
            "population_size": rfm.scoring.population_size,
            "distinct_recency_count": rfm.scoring.distinct_recency_count,
            "distinct_frequency_count": rfm.scoring.distinct_frequency_count,
            "distinct_monetary_count": rfm.scoring.distinct_monetary_count,
            "constant_distribution": rfm.scoring.constant_distribution,
        },
        "segments": [
            {
                "segment": row.segment,
                "customer_count": row.customer_count,
                "customer_percentage": format(row.customer_percentage, "f") if row.customer_percentage is not None else None,
                "recorded_revenue": format(row.recorded_revenue, "f"),
                "average_recorded_spending": format(row.average_recorded_spending, "f") if row.average_recorded_spending is not None else None,
                "average_recency_days": format(row.average_recency_days, "f") if row.average_recency_days is not None else None,
                "average_frequency": format(row.average_frequency, "f") if row.average_frequency is not None else None,
                "average_monetary": format(row.average_monetary, "f") if row.average_monetary is not None else None,
                "average_r_score": format(row.average_r_score, "f") if row.average_r_score is not None else None,
                "average_f_score": format(row.average_f_score, "f") if row.average_f_score is not None else None,
                "average_m_score": format(row.average_m_score, "f") if row.average_m_score is not None else None,
            }
            for row in rfm.segments
        ],
    }


def _trends_to_dict(trends: TrendAnalytics) -> dict[str, Any]:
    return {
        "daily": [_trend_point_to_dict(row) for row in trends.daily],
        "weekly": [_trend_point_to_dict(row) for row in trends.weekly],
        "monthly": [_trend_point_to_dict(row) for row in trends.monthly],
        "service_demand": [
            {
                "period_start": row.period_start.isoformat(),
                "period_end_exclusive": row.period_end_exclusive.isoformat(),
                "service": row.service,
                "occurrence_count": row.occurrence_count,
                "distinct_bill_count": row.distinct_bill_count,
            }
            for row in trends.service_demand
        ],
        "period_changes": [
            {
                "metric": row.metric,
                "current_period_start": row.current_period_start.isoformat(),
                "current_period_end_exclusive": row.current_period_end_exclusive.isoformat(),
                "previous_period_start": row.previous_period_start.isoformat(),
                "previous_period_end_exclusive": row.previous_period_end_exclusive.isoformat(),
                "current_value": format(row.current_value, "f"),
                "previous_value": format(row.previous_value, "f"),
                "absolute_change": format(row.absolute_change, "f"),
                "percentage_change": format(row.percentage_change, "f") if row.percentage_change is not None else None,
            }
            for row in trends.period_changes
        ],
        "monthly_contributions": [
            {
                "period_start": row.period_start.isoformat(),
                "period_end_exclusive": row.period_end_exclusive.isoformat(),
                "bill_count": row.bill_count,
                "recorded_revenue": format(row.recorded_revenue, "f"),
                "contribution_percent": format(row.contribution_percent, "f"),
            }
            for row in trends.monthly_contributions
        ],
        "anomaly_statuses": [
            {
                "metric": row.metric,
                "available": row.available,
                "reason_code": row.reason_code,
                "observations_evaluated": row.observations_evaluated,
                "minimum_history": row.minimum_history,
            }
            for row in trends.anomaly_statuses
        ],
        "anomalies": [
            {
                "metric": row.metric,
                "dimension": row.dimension,
                "observation_date": row.observation_date.isoformat(),
                "observed_value": format(row.observed_value, "f"),
                "baseline": format(row.baseline, "f"),
                "deviation": format(row.deviation, "f"),
                "method": row.method,
                "threshold": format(row.threshold, "f"),
                "severity": row.severity,
                "explanation": row.explanation,
            }
            for row in trends.anomalies
        ],
        "peak": {
            "highest_revenue_day": _day_to_dict(trends.peak.highest_revenue_day),
            "lowest_revenue_day": _day_to_dict(trends.peak.lowest_revenue_day),
            "weekday_patterns": [
                {
                    "weekday": row.weekday,
                    "weekday_name": row.weekday_name,
                    "calendar_day_count": row.calendar_day_count,
                    "bill_count": row.bill_count,
                    "recorded_revenue": format(row.recorded_revenue, "f"),
                    "average_bill_value": format(row.average_bill_value, "f") if row.average_bill_value is not None else None,
                    "average_revenue_per_observed_weekday": format(row.average_revenue_per_observed_weekday, "f"),
                    "average_bill_count_per_observed_weekday": format(row.average_bill_count_per_observed_weekday, "f"),
                }
                for row in trends.peak.weekday_patterns
            ],
            "hourly": {
                "available": trends.peak.hourly.available,
                "reason_code": trends.peak.hourly.reason_code,
                "timestamp_semantics": trends.peak.hourly.timestamp_semantics,
                "timestamp_coverage_count": trends.peak.hourly.timestamp_coverage_count,
                "activity": [
                    {
                        "hour": row.hour,
                        "bill_count": row.bill_count,
                        "recorded_revenue": format(row.recorded_revenue, "f"),
                        "average_bill_value": format(row.average_bill_value, "f") if row.average_bill_value is not None else None,
                    }
                    for row in trends.peak.hourly.activity
                ],
                "peak_hour": {
                    "hour": trends.peak.hourly.peak_hour.hour,
                    "bill_count": trends.peak.hourly.peak_hour.bill_count,
                    "recorded_revenue": format(trends.peak.hourly.peak_hour.recorded_revenue, "f"),
                    "average_bill_value": format(trends.peak.hourly.peak_hour.average_bill_value, "f") if trends.peak.hourly.peak_hour.average_bill_value is not None else None,
                } if trends.peak.hourly.peak_hour else None,
            },
        },
    }


def _trend_point_to_dict(row: TrendPoint) -> dict[str, Any]:
    return {
        "period_start": row.period_start.isoformat(),
        "period_end_exclusive": row.period_end_exclusive.isoformat(),
        "bill_count": row.bill_count,
        "recorded_revenue": format(row.recorded_revenue, "f"),
        "average_bill_value": format(row.average_bill_value, "f") if row.average_bill_value is not None else None,
        "distinct_customer_count": row.distinct_customer_count,
        "rolling_average_revenue": format(row.rolling_average_revenue, "f") if row.rolling_average_revenue is not None else None,
        "partial_period": row.partial_period,
    }


def _branch_comparison_to_dict(
    comparison: BranchComparisonAnalytics,
) -> dict[str, Any]:
    consolidated = comparison.consolidated
    return {
        "selected_branch_ids": list(comparison.selected_branch_ids),
        "branches": [
            {
                "branch_id": row.branch_id,
                "currency_code": row.currency_code,
                "business_timezone": row.business_timezone,
                "freshness": {
                    "available": row.freshness.available,
                    "reason_code": row.freshness.reason_code,
                    "applied_sync_run_id": str(row.freshness.applied_sync_run_id) if row.freshness.applied_sync_run_id else None,
                    "applied_status": row.freshness.applied_status,
                    "applied_at": row.freshness.applied_at.isoformat() if row.freshness.applied_at else None,
                    "age_seconds": row.freshness.age_seconds,
                },
                "totals": _totals_to_dict(row.totals) if row.totals else None,
                "customers": _customers_to_dict(row.customers) if row.customers else None,
                "services": _services_to_dict(row.services) if row.services else None,
                "previous_period_revenue": format(row.previous_period_revenue, "f") if row.previous_period_revenue is not None else None,
                "absolute_growth": format(row.absolute_growth, "f") if row.absolute_growth is not None else None,
                "percentage_growth": format(row.percentage_growth, "f") if row.percentage_growth is not None else None,
                "contribution_percent": format(row.contribution_percent, "f") if row.contribution_percent is not None else None,
            }
            for row in comparison.branches
        ],
        "consolidated": {
            "selected_branch_count": consolidated.selected_branch_count,
            "available_branch_count": consolidated.available_branch_count,
            "bill_count": consolidated.bill_count,
            "recorded_revenue": format(consolidated.recorded_revenue, "f"),
            "average_bill_value": format(consolidated.average_bill_value, "f") if consolidated.average_bill_value is not None else None,
            "identified_bill_count": consolidated.identified_bill_count,
            "identified_customer_coverage_percent": format(consolidated.identified_customer_coverage_percent, "f") if consolidated.identified_customer_coverage_percent is not None else None,
            "distinct_customer_count_available": consolidated.distinct_customer_count_available,
            "distinct_customer_count_reason": consolidated.distinct_customer_count_reason,
            "contributions": [
                {
                    "branch_id": row.branch_id,
                    "bill_count": row.bill_count,
                    "recorded_revenue": format(row.recorded_revenue, "f"),
                    "contribution_percent": format(row.contribution_percent, "f"),
                }
                for row in consolidated.contributions
            ],
        },
    }


def _data_quality_to_dict(data_quality: DataQualityAnalytics) -> dict[str, Any]:
    def run_to_dict(run: DataQualityRunSnapshot) -> dict[str, Any]:
        return {
            "population": run.population,
            "sync_run_id": str(run.sync_run_id) if run.sync_run_id else None,
            "status": run.status,
            "started_at": run.started_at.isoformat() if run.started_at else None,
            "finished_at": run.finished_at.isoformat() if run.finished_at else None,
            "issue_count": run.issue_count,
            "affected_transaction_count": run.affected_transaction_count,
            "rejected_row_count": run.rejected_row_count,
            "quarantined_row_count": run.quarantined_row_count,
        }

    coverage = data_quality.coverage
    synchronization = data_quality.synchronization
    return {
        "branch_id": data_quality.branch_id,
        "requested_start_date": data_quality.requested_start_date.isoformat(),
        "requested_end_date": data_quality.requested_end_date.isoformat(),
        "observed_snapshot": run_to_dict(data_quality.observed_snapshot),
        "applied_snapshot": run_to_dict(data_quality.applied_snapshot),
        "historical_issue_observation_count": data_quality.historical_issue_observation_count,
        "historical_rejected_row_observation_count": data_quality.historical_rejected_row_observation_count,
        "issue_categories": [
            {
                "category": row.category,
                "issue_count": row.issue_count,
                "affected_transaction_count": row.affected_transaction_count,
            }
            for row in data_quality.issue_categories
        ],
        "coverage": {
            "available": coverage.available,
            "reason_code": coverage.reason_code,
            "eligible_transaction_count": coverage.eligible_transaction_count,
            "affected_transaction_count": coverage.affected_transaction_count,
            "affected_percentage": format(coverage.affected_percentage, "f") if coverage.affected_percentage is not None else None,
            "identified_customer_bill_count": coverage.identified_customer_bill_count,
            "identified_customer_coverage_percent": format(coverage.identified_customer_coverage_percent, "f") if coverage.identified_customer_coverage_percent is not None else None,
            "missing_section_count": coverage.missing_section_count,
            "missing_section_coverage_percent": format(coverage.missing_section_coverage_percent, "f") if coverage.missing_section_coverage_percent is not None else None,
            "missing_staff_count": coverage.missing_staff_count,
            "missing_staff_coverage_percent": format(coverage.missing_staff_coverage_percent, "f") if coverage.missing_staff_coverage_percent is not None else None,
            "missing_service_bill_count": coverage.missing_service_bill_count,
            "missing_service_coverage_percent": format(coverage.missing_service_coverage_percent, "f") if coverage.missing_service_coverage_percent is not None else None,
            "unmapped_section_count": coverage.unmapped_section_count,
            "unmapped_payment_count": coverage.unmapped_payment_count,
            "unmapped_service_count": coverage.unmapped_service_count,
            "unmapped_staff_count": coverage.unmapped_staff_count,
            "zero_value_bill_count": coverage.zero_value_bill_count,
        },
        "synchronization": {
            "latest_successful_sync_run_id": str(synchronization.latest_successful_sync_run_id) if synchronization.latest_successful_sync_run_id else None,
            "latest_successful_status": synchronization.latest_successful_status,
            "latest_successful_finished_at": synchronization.latest_successful_finished_at.isoformat() if synchronization.latest_successful_finished_at else None,
            "latest_failed_sync_run_id": str(synchronization.latest_failed_sync_run_id) if synchronization.latest_failed_sync_run_id else None,
            "latest_failed_status": synchronization.latest_failed_status,
            "latest_failed_finished_at": synchronization.latest_failed_finished_at.isoformat() if synchronization.latest_failed_finished_at else None,
            "latest_observed_sync_run_id": str(synchronization.latest_observed_sync_run_id) if synchronization.latest_observed_sync_run_id else None,
            "latest_applied_sync_run_id": str(synchronization.latest_applied_sync_run_id) if synchronization.latest_applied_sync_run_id else None,
            "latest_observed_status": synchronization.latest_observed_status,
            "latest_applied_status": synchronization.latest_applied_status,
            "latest_observed_finished_at": synchronization.latest_observed_finished_at.isoformat() if synchronization.latest_observed_finished_at else None,
            "latest_applied_finished_at": synchronization.latest_applied_finished_at.isoformat() if synchronization.latest_applied_finished_at else None,
            "freshness_available": synchronization.freshness_available,
            "freshness_reason_code": synchronization.freshness_reason_code,
            "pending_reconciliation_review_count": synchronization.pending_reconciliation_review_count,
        },
    }
