"""Deterministic trend, peak-period and anomaly analytics."""

from __future__ import annotations

from calendar import day_name
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo

from stylora_iq.analytics.config import AnalyticsConfig
from stylora_iq.analytics.filters import AnalyticsFilters, Granularity
from stylora_iq.analytics.metrics import rounded_ratio
from stylora_iq.analytics.periods import period_for, previous_comparable_period
from stylora_iq.analytics.schemas import (
    AnalyticsTotals,
    Anomaly,
    AnomalyStatus,
    HourlyActivity,
    HourlyAnalytics,
    MonthlyContribution,
    PeakAnalytics,
    RevenueDay,
    ServiceTrendPoint,
    TrendAnalytics,
    TrendPeriodChange,
    TrendPoint,
    WeekdayPattern,
)


@dataclass(frozen=True)
class TrendRow:
    period_start: date
    bill_count: int
    recorded_revenue: Decimal
    distinct_customer_count: int


@dataclass(frozen=True)
class ServiceTrendRow:
    period_start: date
    service: str
    occurrence_count: int
    distinct_bill_count: int


@dataclass(frozen=True)
class HourlyActivityRow:
    submitted_at: datetime
    bill_amount: Decimal


def build_trend_analytics(
    daily_rows: tuple[TrendRow, ...],
    weekly_rows: tuple[TrendRow, ...],
    monthly_rows: tuple[TrendRow, ...],
    service_rows: tuple[ServiceTrendRow, ...],
    hourly_rows: tuple[HourlyActivityRow, ...],
    *,
    current_totals: AnalyticsTotals,
    previous_totals: AnalyticsTotals,
    filters: AnalyticsFilters,
    config: AnalyticsConfig,
) -> TrendAnalytics:
    filled_daily = _fill_daily(daily_rows, filters)
    daily = _trend_points(
        filled_daily,
        filters,
        granularity=Granularity.DAILY,
        rolling_periods=config.trend_rolling_periods,
    )
    weekly = _trend_points(
        weekly_rows,
        filters,
        granularity=Granularity.WEEKLY,
        rolling_periods=config.trend_rolling_periods,
    )
    monthly = _trend_points(
        monthly_rows,
        filters,
        granularity=Granularity.MONTHLY,
        rolling_periods=config.trend_rolling_periods,
    )
    service_demand = _service_demand(service_rows, filters)
    period_changes = _period_changes(
        current_totals,
        previous_totals,
        filters,
    )
    monthly_contributions = _monthly_contributions(monthly_rows)
    anomaly_statuses, anomalies = _anomaly_analytics(
        filled_daily,
        service_rows,
        config,
    )
    peak = _peak_analytics(
        daily_rows,
        filled_daily,
        hourly_rows,
        filters,
    )
    return TrendAnalytics(
        daily=daily,
        weekly=weekly,
        monthly=monthly,
        service_demand=service_demand,
        period_changes=period_changes,
        monthly_contributions=monthly_contributions,
        anomaly_statuses=anomaly_statuses,
        anomalies=anomalies,
        peak=peak,
    )


def _fill_daily(
    rows: tuple[TrendRow, ...],
    filters: AnalyticsFilters,
) -> tuple[TrendRow, ...]:
    by_date = {row.period_start: row for row in rows}
    filled: list[TrendRow] = []
    current = filters.date_range.start_date
    while current <= filters.date_range.end_date:
        filled.append(
            by_date.get(
                current,
                TrendRow(current, 0, Decimal("0.00"), 0),
            )
        )
        current += timedelta(days=1)
    return tuple(filled)


def _trend_points(
    rows: tuple[TrendRow, ...],
    filters: AnalyticsFilters,
    *,
    granularity: Granularity,
    rolling_periods: int,
) -> tuple[TrendPoint, ...]:
    ordered = tuple(sorted(rows, key=lambda row: row.period_start))
    points: list[TrendPoint] = []
    for index, row in enumerate(ordered):
        period = period_for(row.period_start, granularity)
        start = max(period.start_date, filters.date_range.start_date)
        end = min(
            period.end_date_exclusive,
            filters.date_range.end_date + timedelta(days=1),
        )
        partial = start != period.start_date or end != period.end_date_exclusive
        rolling = ordered[max(0, index - rolling_periods + 1):index + 1]
        rolling_average = rounded_ratio(
            sum(
                (item.recorded_revenue for item in rolling),
                Decimal("0.00"),
            ),
            len(rolling),
        )
        points.append(
            TrendPoint(
                period_start=period.start_date,
                period_end_exclusive=period.end_date_exclusive,
                bill_count=row.bill_count,
                recorded_revenue=row.recorded_revenue,
                average_bill_value=_average(
                    row.recorded_revenue,
                    row.bill_count,
                ),
                distinct_customer_count=row.distinct_customer_count,
                rolling_average_revenue=rolling_average,
                partial_period=partial,
            )
        )
    return tuple(points)


def _service_demand(
    rows: tuple[ServiceTrendRow, ...],
    filters: AnalyticsFilters,
) -> tuple[ServiceTrendPoint, ...]:
    return tuple(
        ServiceTrendPoint(
            period_start=period_for(row.period_start, filters.granularity).start_date,
            period_end_exclusive=period_for(
                row.period_start,
                filters.granularity,
            ).end_date_exclusive,
            service=row.service,
            occurrence_count=row.occurrence_count,
            distinct_bill_count=row.distinct_bill_count,
        )
        for row in sorted(rows, key=lambda row: (row.period_start, row.service))
    )


def _period_changes(
    current_totals: AnalyticsTotals,
    previous_totals: AnalyticsTotals,
    filters: AnalyticsFilters,
) -> tuple[TrendPeriodChange, ...]:
    previous = previous_comparable_period(filters.date_range)
    values = (
        ("recorded_revenue", current_totals.recorded_revenue, previous_totals.recorded_revenue),
        ("bill_count", Decimal(current_totals.bill_count), Decimal(previous_totals.bill_count)),
        (
            "distinct_customer_count",
            Decimal(current_totals.distinct_pseudonymous_customer_count),
            Decimal(previous_totals.distinct_pseudonymous_customer_count),
        ),
    )
    changes: list[TrendPeriodChange] = []
    for metric, current_value, previous_value in values:
        absolute = current_value - previous_value
        percentage = _percentage_change(current_value, previous_value)
        changes.append(
            TrendPeriodChange(
                metric=metric,
                current_period_start=filters.date_range.start_date,
                current_period_end_exclusive=filters.date_range.end_date + timedelta(days=1),
                previous_period_start=previous.start_date,
                previous_period_end_exclusive=previous.end_date_exclusive,
                current_value=current_value,
                previous_value=previous_value,
                absolute_change=absolute,
                percentage_change=percentage,
            )
        )
    return tuple(changes)


def _monthly_contributions(
    rows: tuple[TrendRow, ...],
) -> tuple[MonthlyContribution, ...]:
    total = sum((row.recorded_revenue for row in rows), Decimal("0.00"))
    return tuple(
        MonthlyContribution(
            period_start=row.period_start,
            period_end_exclusive=period_for(
                row.period_start,
                Granularity.MONTHLY,
            ).end_date_exclusive,
            bill_count=row.bill_count,
            recorded_revenue=row.recorded_revenue,
            contribution_percent=_percentage(row.recorded_revenue, total),
        )
        for row in sorted(rows, key=lambda row: row.period_start)
    )


def _anomaly_analytics(
    daily_rows: tuple[TrendRow, ...],
    service_rows: tuple[ServiceTrendRow, ...],
    config: AnalyticsConfig,
) -> tuple[tuple[AnomalyStatus, ...], tuple[Anomaly, ...]]:
    statuses: list[AnomalyStatus] = []
    anomalies: list[Anomaly] = []
    metrics = (
        (
            "recorded_revenue",
            [row.recorded_revenue for row in daily_rows],
            [row.period_start for row in daily_rows],
        ),
        (
            "bill_count",
            [Decimal(row.bill_count) for row in daily_rows],
            [row.period_start for row in daily_rows],
        ),
        (
            "average_bill_value",
            [
                row.recorded_revenue / Decimal(row.bill_count)
                for row in daily_rows
                if row.bill_count
            ],
            [row.period_start for row in daily_rows if row.bill_count],
        ),
    )
    for metric, values, dates in metrics:
        status, detected = _detect_anomalies(
            metric,
            values,
            dates,
            config,
        )
        statuses.append(status)
        anomalies.extend(detected)

    service_values: dict[str, list[Decimal]] = defaultdict(list)
    for row in service_rows:
        service_values[row.service].append(Decimal(row.occurrence_count))
    service_statuses: list[AnomalyStatus] = []
    service_anomalies: list[Anomaly] = []
    for service, values in sorted(service_values.items()):
        status, detected = _detect_anomalies(
            "service_demand",
            values,
            [row.period_start for row in service_rows if row.service == service],
            config,
            dimension=service,
        )
        service_statuses.append(status)
        service_anomalies.extend(detected)
    if service_statuses:
        statuses.append(
            AnomalyStatus(
                metric="service_demand",
                available=all(status.available for status in service_statuses),
                reason_code=next(
                    (status.reason_code for status in service_statuses if status.reason_code),
                    None,
                ),
                observations_evaluated=sum(
                    status.observations_evaluated for status in service_statuses
                ),
                minimum_history=config.anomaly_min_history,
            )
        )
    else:
        statuses.append(
            AnomalyStatus(
                metric="service_demand",
                available=False,
                reason_code="no_service_observations",
                observations_evaluated=0,
                minimum_history=config.anomaly_min_history,
            )
        )
    anomalies.extend(service_anomalies)
    return tuple(statuses), tuple(anomalies)


def _detect_anomalies(
    metric: str,
    values: list[Decimal],
    dates: list[date],
    config: AnalyticsConfig,
    *,
    dimension: str | None = None,
) -> tuple[AnomalyStatus, tuple[Anomaly, ...]]:
    if len(values) < config.anomaly_min_history:
        return (
            AnomalyStatus(
                metric=metric,
                available=False,
                reason_code="insufficient_history",
                observations_evaluated=0,
                minimum_history=config.anomaly_min_history,
            ),
            (),
        )
    anomalies: list[Anomaly] = []
    zero_mad = False
    evaluated = 0
    for index in range(config.anomaly_min_history, len(values)):
        baseline_values = values[:index]
        baseline = _median(baseline_values)
        mad = _median([
            abs(value - baseline) for value in baseline_values
        ])
        observed = values[index]
        evaluated += 1
        if mad == Decimal("0"):
            if observed != baseline:
                zero_mad = True
            continue
        deviation = abs(observed - baseline) / mad
        if deviation > config.anomaly_mad_threshold:
            severity = (
                "high"
                if deviation >= config.anomaly_mad_threshold * Decimal("2")
                else "moderate"
            )
            anomalies.append(
                Anomaly(
                    metric=metric,
                    dimension=dimension,
                    observation_date=dates[index],
                    observed_value=observed,
                    baseline=baseline,
                    deviation=deviation.quantize(
                        Decimal("0.01"),
                        rounding=ROUND_HALF_UP,
                    ),
                    method="median_mad",
                    threshold=config.anomaly_mad_threshold,
                    severity=severity,
                    explanation="Observed value deviates from prior median baseline.",
                )
            )
    reason = "zero_mad" if zero_mad else None
    return (
        AnomalyStatus(
            metric=metric,
            available=reason is None,
            reason_code=reason,
            observations_evaluated=evaluated,
            minimum_history=config.anomaly_min_history,
        ),
        tuple(anomalies),
    )


def _peak_analytics(
    original_daily_rows: tuple[TrendRow, ...],
    filled_daily_rows: tuple[TrendRow, ...],
    hourly_rows: tuple[HourlyActivityRow, ...],
    filters: AnalyticsFilters,
) -> PeakAnalytics:
    revenue_days = tuple(
        RevenueDay(
            transaction_date=row.period_start,
            bill_count=row.bill_count,
            recorded_revenue=row.recorded_revenue,
            average_bill_value=_average(row.recorded_revenue, row.bill_count),
        )
        for row in original_daily_rows
    )
    highest = (
        sorted(
            revenue_days,
            key=lambda row: (-row.recorded_revenue, row.transaction_date),
        )[0]
        if revenue_days
        else None
    )
    lowest = (
        sorted(
            revenue_days,
            key=lambda row: (row.recorded_revenue, row.transaction_date),
        )[0]
        if revenue_days
        else None
    )
    weekday_patterns = _weekday_patterns(filled_daily_rows, filters)
    hourly = _hourly_analytics(hourly_rows)
    return PeakAnalytics(
        highest_revenue_day=highest,
        lowest_revenue_day=lowest,
        weekday_patterns=weekday_patterns,
        hourly=hourly,
    )


def _weekday_patterns(
    rows: tuple[TrendRow, ...],
    filters: AnalyticsFilters,
) -> tuple[WeekdayPattern, ...]:
    calendar_counts = Counter()
    current = filters.date_range.start_date
    while current <= filters.date_range.end_date:
        calendar_counts[current.weekday()] += 1
        current += timedelta(days=1)
    revenue_by_weekday: Counter[int] = Counter()
    bill_count_by_weekday: Counter[int] = Counter()
    for row in rows:
        weekday = row.period_start.weekday()
        revenue_by_weekday[weekday] += row.recorded_revenue
        bill_count_by_weekday[weekday] += row.bill_count
    patterns: list[WeekdayPattern] = []
    for weekday in range(7):
        calendar_count = calendar_counts[weekday]
        revenue = revenue_by_weekday[weekday]
        bill_count = bill_count_by_weekday[weekday]
        patterns.append(
            WeekdayPattern(
                weekday=weekday,
                weekday_name=day_name[weekday],
                calendar_day_count=calendar_count,
                bill_count=bill_count,
                recorded_revenue=revenue,
                average_bill_value=_average(revenue, bill_count),
                average_revenue_per_observed_weekday=_divide(
                    revenue,
                    calendar_count,
                ),
                average_bill_count_per_observed_weekday=_divide(
                    Decimal(bill_count),
                    calendar_count,
                ),
            )
        )
    return tuple(patterns)


def _hourly_analytics(
    rows: tuple[HourlyActivityRow, ...],
) -> HourlyAnalytics:
    if not rows:
        return HourlyAnalytics(
            available=False,
            reason_code="no_reliable_submission_timestamp",
            timestamp_coverage_count=0,
            activity=(),
            peak_hour=None,
        )
    grouped: dict[int, list[HourlyActivityRow]] = defaultdict(list)
    for row in rows:
        hour = row.submitted_at.astimezone(ZoneInfo("Asia/Kolkata")).hour
        grouped[hour].append(row)
    activity = tuple(
        HourlyActivity(
            hour=hour,
            bill_count=len(hour_rows),
            recorded_revenue=sum(
                (row.bill_amount for row in hour_rows),
                Decimal("0.00"),
            ),
            average_bill_value=_average(
                sum(
                    (row.bill_amount for row in hour_rows),
                    Decimal("0.00"),
                ),
                len(hour_rows),
            ),
        )
        for hour, hour_rows in sorted(grouped.items())
    )
    peak = sorted(
        activity,
        key=lambda row: (-row.recorded_revenue, row.hour),
    )[0]
    return HourlyAnalytics(
        available=True,
        reason_code=None,
        timestamp_coverage_count=len(rows),
        activity=activity,
        peak_hour=peak,
    )


def _median(values: list[Decimal]) -> Decimal:
    ordered = sorted(values)
    midpoint = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[midpoint]
    return (
        ordered[midpoint - 1] + ordered[midpoint]
    ) / Decimal("2")


def _percentage_change(current: Decimal, previous: Decimal) -> Decimal | None:
    if previous == Decimal("0"):
        return None
    return (
        (current - previous) / previous * Decimal("100")
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _percentage(numerator: Decimal, denominator: Decimal) -> Decimal:
    if denominator == Decimal("0"):
        return Decimal("0.00")
    return (
        numerator / denominator * Decimal("100")
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _average(numerator: Decimal, denominator: int) -> Decimal | None:
    if denominator == 0:
        return None
    return rounded_ratio(numerator, denominator)


def _divide(numerator: Decimal, denominator: int) -> Decimal:
    if denominator == 0:
        return Decimal("0.00")
    return rounded_ratio(numerator, denominator)
