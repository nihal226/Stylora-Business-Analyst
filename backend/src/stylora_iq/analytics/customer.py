"""Deterministic customer analytics over pseudonymous transaction activity."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from stylora_iq.analytics.config import AnalyticsConfig
from stylora_iq.analytics.filters import AnalyticsFilters
from stylora_iq.analytics.metrics import rounded_ratio
from stylora_iq.analytics.periods import previous_comparable_period
from stylora_iq.analytics.schemas import (
    AnalyticsTotals,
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
)


@dataclass(frozen=True)
class CustomerActivityRow:
    customer_id: str
    transaction_date: date
    bill_amount: Decimal


def build_customer_analytics(
    rows: tuple[CustomerActivityRow, ...],
    totals: AnalyticsTotals,
    filters: AnalyticsFilters,
    config: AnalyticsConfig,
) -> CustomerAnalytics:
    """Build customer aggregates without returning pseudonymous customer IDs."""
    report_start = filters.date_range.start_date
    report_end = filters.date_range.end_date
    selected_rows = tuple(
        row for row in rows
        if report_start <= row.transaction_date <= report_end
    )
    historical_rows = tuple(row for row in rows if row.transaction_date <= report_end)
    selected_by_customer = _group_by_customer(selected_rows)
    historical_by_customer = _group_by_customer(historical_rows)
    selected_ids = set(selected_by_customer)

    first_observed = {
        customer_id: min(row.transaction_date for row in customer_rows)
        for customer_id, customer_rows in historical_by_customer.items()
    }
    first_observed_ids = {
        customer_id for customer_id, observed_at in first_observed.items()
        if report_start <= observed_at <= report_end
    }
    returning_ids = selected_ids - first_observed_ids
    current_bill_counts = {
        customer_id: len(customer_rows)
        for customer_id, customer_rows in selected_by_customer.items()
    }
    repeat_customer_count = sum(count > 1 for count in current_bill_counts.values())
    single_bill_customer_count = sum(count == 1 for count in current_bill_counts.values())

    overview = CustomerOverview(
        distinct_identified_customers=len(selected_ids),
        identified_bill_count=totals.identified_customer_bill_count,
        unidentified_bill_count=totals.bill_count - totals.identified_customer_bill_count,
        identification_coverage_percent=totals.customer_identity_coverage_percent,
        identified_revenue=totals.identified_customer_revenue,
        average_spending_per_identified_customer=_divide(
            totals.identified_customer_revenue,
            len(selected_ids),
        ),
        average_bills_per_identified_customer=_divide(
            Decimal(totals.identified_customer_bill_count),
            len(selected_ids),
        ),
        repeat_customer_count=repeat_customer_count,
        single_bill_customer_count=single_bill_customer_count,
        repeat_customer_rate=_percentage(repeat_customer_count, len(selected_ids)),
        first_observed_activity_date=min(
            (row.transaction_date for row in historical_rows),
            default=None,
        ),
        most_recent_observed_activity_date=max(
            (row.transaction_date for row in historical_rows),
            default=None,
        ),
    )

    first_observed_rows = tuple(
        row for row in selected_rows if row.customer_id in first_observed_ids
    )
    returning_rows = tuple(
        row for row in selected_rows if row.customer_id in returning_ids
    )
    activity = CustomerActivity(
        first_observed_customer_count=len(first_observed_ids),
        returning_customer_count=len(returning_ids),
        category_breakdown=(
            CustomerCategory(
                category="first_observed",
                customer_count=len(first_observed_ids),
                bill_count=len(first_observed_rows),
                recorded_revenue=sum(
                    (row.bill_amount for row in first_observed_rows),
                    Decimal("0.00"),
                ),
            ),
            CustomerCategory(
                category="returning",
                customer_count=len(returning_ids),
                bill_count=len(returning_rows),
                recorded_revenue=sum(
                    (row.bill_amount for row in returning_rows),
                    Decimal("0.00"),
                ),
            ),
        ),
    )

    frequency = _frequency_analytics(
        selected_by_customer,
        historical_by_customer,
        report_end,
    )
    retention = _retention_analytics(
        historical_rows,
        selected_ids,
        filters,
    )
    classification = _classification_analytics(
        historical_by_customer,
        report_end,
        config,
    )
    cohorts = _cohort_analytics(
        historical_by_customer,
        report_end,
        config.customer_cohort_horizon_months,
    )

    return CustomerAnalytics(
        overview=overview,
        activity=activity,
        frequency=frequency,
        retention=retention,
        classification=classification,
        cohorts=cohorts,
        reporting_date=report_end,
        history_start_date=config.data_start_date,
        history_end_date=report_end,
    )


def _group_by_customer(
    rows: tuple[CustomerActivityRow, ...],
) -> dict[str, tuple[CustomerActivityRow, ...]]:
    grouped: dict[str, list[CustomerActivityRow]] = defaultdict(list)
    for row in rows:
        grouped[row.customer_id].append(row)
    return {
        customer_id: tuple(customer_rows)
        for customer_id, customer_rows in grouped.items()
    }


def _frequency_analytics(
    selected_by_customer: dict[str, tuple[CustomerActivityRow, ...]],
    historical_by_customer: dict[str, tuple[CustomerActivityRow, ...]],
    report_end: date,
) -> CustomerFrequency:
    frequencies = [len(rows) for rows in selected_by_customer.values()]
    frequency_counts = Counter(frequencies)
    recency = [
        (report_end - max(row.transaction_date for row in rows)).days
        for rows in selected_by_customer.values()
    ]
    intervals: list[int] = []
    for rows in historical_by_customer.values():
        activity_dates = sorted({row.transaction_date for row in rows})
        intervals.extend(
            (later - earlier).days
            for earlier, later in zip(activity_dates, activity_dates[1:])
        )

    return CustomerFrequency(
        frequency_distribution=tuple(
            CustomerFrequencyBucket(
                bill_count=frequency,
                customer_count=frequency_counts[frequency],
            )
            for frequency in sorted(frequency_counts)
        ),
        average_recorded_frequency=_average(frequencies),
        median_recorded_frequency=_median(frequencies),
        average_recency_days=_average(recency),
        median_recency_days=_median(recency),
        average_interval_days=_average(intervals),
        median_interval_days=_median(intervals),
        interval_count=len(intervals),
    )


def _retention_analytics(
    historical_rows: tuple[CustomerActivityRow, ...],
    selected_ids: set[str],
    filters: AnalyticsFilters,
) -> CustomerRetention:
    previous_period = previous_comparable_period(filters.date_range)
    previous_start = previous_period.start_date
    previous_end = previous_period.end_date_exclusive - timedelta(days=1)
    previous_ids = {
        row.customer_id for row in historical_rows
        if previous_start <= row.transaction_date <= previous_end
    }
    retained_ids = selected_ids & previous_ids
    return CustomerRetention(
        previous_period=previous_period,
        previous_period_customer_count=len(previous_ids),
        retained_customer_count=len(retained_ids),
        period_retention_rate=_percentage(len(retained_ids), len(previous_ids)),
        returning_customer_rate=_percentage(
            sum(
                1
                for customer_id in selected_ids
                if any(
                    row.customer_id == customer_id
                    and row.transaction_date < filters.date_range.start_date
                    for row in historical_rows
                )
            ),
            len(selected_ids),
        ),
        retention_denominator="previous_period_identified_customers",
    )


def _classification_analytics(
    historical_by_customer: dict[str, tuple[CustomerActivityRow, ...]],
    report_end: date,
    config: AnalyticsConfig,
) -> CustomerClassification:
    counts = CustomerClassificationCounts(0, 0, 0, 0)
    recent = at_risk = inactive = dormant = 0
    for rows in historical_by_customer.values():
        recency = (report_end - max(row.transaction_date for row in rows)).days
        if recency <= config.customer_recent_days:
            recent += 1
        elif recency <= config.customer_inactive_days:
            at_risk += 1
        elif recency <= config.customer_dormant_days:
            inactive += 1
        else:
            dormant += 1
    counts = CustomerClassificationCounts(recent, at_risk, inactive, dormant)
    return CustomerClassification(
        thresholds=CustomerActivityThresholds(
            recent_days=config.customer_recent_days,
            inactive_days=config.customer_inactive_days,
            dormant_days=config.customer_dormant_days,
        ),
        counts=counts,
    )


def _cohort_analytics(
    historical_by_customer: dict[str, tuple[CustomerActivityRow, ...]],
    report_end: date,
    horizon_months: int,
) -> tuple[CustomerCohort, ...]:
    first_observed_by_customer = {
        customer_id: min(row.transaction_date for row in rows)
        for customer_id, rows in historical_by_customer.items()
    }
    cohort_ids: dict[date, set[str]] = defaultdict(set)
    for customer_id, observed_at in first_observed_by_customer.items():
        cohort_ids[observed_at.replace(day=1)].add(customer_id)

    report_month = report_end.replace(day=1)
    horizon_end = _shift_month(report_month, horizon_months)
    cohorts: list[CustomerCohort] = []
    for cohort_month in sorted(cohort_ids):
        cohort_customer_ids = cohort_ids[cohort_month]
        cells: list[CustomerCohortCell] = []
        target_month = cohort_month
        while target_month <= horizon_end:
            next_month = _shift_month(target_month, 1)
            if target_month <= report_month:
                returning_count = sum(
                    1
                    for customer_id in cohort_customer_ids
                    if any(
                        target_month <= row.transaction_date < next_month
                        for row in historical_by_customer[customer_id]
                    )
                )
                cells.append(
                    CustomerCohortCell(
                        period_month=target_month,
                        available=True,
                        returning_customer_count=returning_count,
                        retention_rate=_percentage(
                            returning_count,
                            len(cohort_customer_ids),
                        ),
                    )
                )
            else:
                cells.append(
                    CustomerCohortCell(
                        period_month=target_month,
                        available=False,
                        returning_customer_count=None,
                        retention_rate=None,
                    )
                )
            target_month = next_month
        cohorts.append(
            CustomerCohort(
                cohort_month=cohort_month,
                cohort_size=len(cohort_customer_ids),
                cells=tuple(cells),
            )
        )
    return tuple(cohorts)


def _divide(numerator: Decimal, denominator: int) -> Decimal | None:
    if denominator == 0:
        return None
    return rounded_ratio(numerator, denominator)


def _percentage(numerator: int, denominator: int) -> Decimal | None:
    if denominator == 0:
        return None
    return rounded_ratio(Decimal(numerator) * Decimal("100"), denominator)


def _average(values: list[int]) -> Decimal | None:
    if not values:
        return None
    return rounded_ratio(Decimal(sum(values)), len(values))


def _median(values: list[int]) -> Decimal | None:
    if not values:
        return None
    ordered = sorted(values)
    midpoint = len(ordered) // 2
    if len(ordered) % 2:
        value = Decimal(ordered[midpoint])
    else:
        value = (
            Decimal(ordered[midpoint - 1]) + Decimal(ordered[midpoint])
        ) / Decimal("2")
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _shift_month(value: date, months: int) -> date:
    month_index = value.year * 12 + (value.month - 1) + months
    year, zero_based_month = divmod(month_index, 12)
    return date(year, zero_based_month + 1, 1)
