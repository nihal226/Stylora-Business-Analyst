"""Pure Phase 3D service, payment and staff analytics calculators."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from stylora_iq.analytics.filters import AnalyticsFilters
from stylora_iq.analytics.metrics import rounded_ratio
from stylora_iq.analytics.periods import period_for
from stylora_iq.analytics.schemas import (
    PaymentAnalytics,
    PaymentPeriodTrend,
    PaymentStatusBreakdown,
    RevenueBreakdown,
    ServiceAnalytics,
    ServiceBillProfile,
    ServiceCombination,
    ServicePeriodDemand,
    ServicePopularity,
    ServiceSectionDemand,
    StaffAnalytics,
    StaffPeriodTrend,
    StaffServiceDemand,
    StaffStatusBreakdown,
    StaffSummary,
)


@dataclass(frozen=True)
class ServiceOccurrenceRow:
    transaction_id: UUID
    transaction_date: date
    section_label: str | None
    service_label: str | None


@dataclass(frozen=True)
class PaymentActivityRow:
    transaction_id: UUID
    transaction_date: date
    bill_amount: Decimal
    category: str | None
    source: str | None


@dataclass(frozen=True)
class PaymentPeriodAggregate:
    period_start: date
    category: str
    bill_count: int
    recorded_revenue: Decimal


@dataclass(frozen=True)
class StaffActivityRow:
    transaction_id: UUID
    transaction_date: date
    bill_amount: Decimal
    staff_id: str | None
    staff_source: str | None
    customer_id: str | None


@dataclass(frozen=True)
class StaffServiceOccurrenceRow:
    transaction_id: UUID
    transaction_date: date
    staff_id: str
    service_label: str | None


@dataclass(frozen=True)
class StaffPeriodAggregate:
    period_start: date
    staff_id: str
    bill_count: int
    recorded_revenue: Decimal


def build_service_analytics(
    rows: tuple[ServiceOccurrenceRow, ...],
    *,
    total_bill_count: int,
    filters: AnalyticsFilters,
) -> ServiceAnalytics:
    by_transaction: dict[UUID, list[ServiceOccurrenceRow]] = defaultdict(list)
    for row in rows:
        by_transaction[row.transaction_id].append(row)

    occurrence_counts: Counter[str] = Counter()
    bill_counts: Counter[str] = Counter()
    combinations: Counter[tuple[str, ...]] = Counter()
    section_occurrences: Counter[tuple[str, str]] = Counter()
    section_bills: Counter[tuple[str, str]] = Counter()
    period_occurrences: Counter[tuple[date, str]] = Counter()
    period_bills: Counter[tuple[date, str]] = Counter()

    for transaction_rows in by_transaction.values():
        labels = tuple(
            sorted({row.service_label or "Unmapped" for row in transaction_rows})
        )
        combinations[labels] += 1
        for row in transaction_rows:
            label = row.service_label or "Unmapped"
            occurrence_counts[label] += 1
            section = row.section_label or "Missing"
            section_occurrences[(section, label)] += 1
            period = period_for(row.transaction_date, filters.granularity).start_date
            period_occurrences[(period, label)] += 1
        for label in labels:
            bill_counts[label] += 1
            section = next(
                (row.section_label or "Missing" for row in transaction_rows
                 if (row.service_label or "Unmapped") == label),
                "Missing",
            )
            section_bills[(section, label)] += 1
            period = period_for(
                transaction_rows[0].transaction_date,
                filters.granularity,
            ).start_date
            period_bills[(period, label)] += 1

    popularity = tuple(
        ServicePopularity(
            label=label,
            rank=rank,
            occurrence_count=occurrence_counts[label],
            distinct_bill_count=bill_counts[label],
            bill_percentage=_percentage(bill_counts[label], total_bill_count),
        )
        for rank, label in enumerate(
            sorted(
                occurrence_counts,
                key=lambda label: (
                    -bill_counts[label],
                    -occurrence_counts[label],
                    label,
                ),
            ),
            start=1,
        )
    )
    combination_rows = tuple(
        ServiceCombination(
            labels=labels,
            rank=rank,
            distinct_bill_count=count,
        )
        for rank, (labels, count) in enumerate(
            sorted(combinations.items(), key=lambda item: (-item[1], item[0])),
            start=1,
        )
    )
    single_bill_count = sum(len({row.service_label or "Unmapped" for row in rows}) == 1 for rows in by_transaction.values())
    multi_bill_count = sum(len({row.service_label or "Unmapped" for row in rows}) > 1 for rows in by_transaction.values())
    bill_profile = ServiceBillProfile(
        total_bill_count=total_bill_count,
        single_service_bill_count=single_bill_count,
        multi_service_bill_count=multi_bill_count,
        missing_service_bill_count=max(0, total_bill_count - len(by_transaction)),
    )

    section_demand = tuple(
        ServiceSectionDemand(
            section=section,
            service=label,
            occurrence_count=section_occurrences[(section, label)],
            distinct_bill_count=section_bills[(section, label)],
        )
        for section, label in sorted(section_occurrences)
    )
    period_demand = tuple(
        ServicePeriodDemand(
            period_start=period,
            period_end_exclusive=period_for(period, filters.granularity).end_date_exclusive,
            service=label,
            occurrence_count=period_occurrences[(period, label)],
            distinct_bill_count=period_bills[(period, label)],
        )
        for period, label in sorted(period_occurrences)
    )
    return ServiceAnalytics(
        popularity=popularity,
        combinations=combination_rows,
        bill_profile=bill_profile,
        section_demand=section_demand,
        period_demand=period_demand,
    )


def build_payment_analytics(
    rows: tuple[PaymentActivityRow, ...],
    *,
    breakdown: tuple[RevenueBreakdown, ...],
    period_aggregates: tuple[PaymentPeriodAggregate, ...],
    filters: AnalyticsFilters,
) -> PaymentAnalytics:
    status_groups: dict[str, list[PaymentActivityRow]] = defaultdict(list)
    for row in rows:
        if row.category:
            status = "Other" if row.category.casefold() == "other" else "Mapped"
        elif row.source and row.source.strip():
            status = "Unmapped"
        else:
            status = "Missing"
        status_groups[status].append(row)

    status_breakdown = tuple(
        PaymentStatusBreakdown(
            category=status,
            bill_count=len(status_rows),
            recorded_revenue=sum(
                (row.bill_amount for row in status_rows),
                Decimal("0.00"),
            ),
            average_bill_value=_average(
                sum(
                    (row.bill_amount for row in status_rows),
                    Decimal("0.00"),
                ),
                len(status_rows),
            ),
        )
        for status, status_rows in sorted(status_groups.items())
    )

    period_totals: Counter[date] = Counter()
    for aggregate in period_aggregates:
        period_totals[aggregate.period_start] += aggregate.recorded_revenue
    period_trends = tuple(
        PaymentPeriodTrend(
            period_start=aggregate.period_start,
            period_end_exclusive=period_for(
                aggregate.period_start,
                filters.granularity,
            ).end_date_exclusive,
            category=aggregate.category,
            bill_count=aggregate.bill_count,
            recorded_revenue=aggregate.recorded_revenue,
            average_bill_value=_average(
                aggregate.recorded_revenue,
                aggregate.bill_count,
            ),
            contribution_percent=_percentage(
                aggregate.recorded_revenue,
                period_totals[aggregate.period_start],
            ),
        )
        for aggregate in sorted(
            period_aggregates,
            key=lambda row: (row.period_start, row.category),
        )
    )
    return PaymentAnalytics(
        breakdown=breakdown,
        status_breakdown=status_breakdown,
        period_trends=period_trends,
    )


def build_staff_analytics(
    rows: tuple[StaffActivityRow, ...],
    *,
    service_rows: tuple[StaffServiceOccurrenceRow, ...],
    period_aggregates: tuple[StaffPeriodAggregate, ...],
    total_bill_count: int,
    filters: AnalyticsFilters,
) -> StaffAnalytics:
    by_staff: dict[str, list[StaffActivityRow]] = defaultdict(list)
    status_groups: dict[str, list[StaffActivityRow]] = defaultdict(list)
    for row in rows:
        if row.staff_id:
            by_staff[row.staff_id].append(row)
            status_groups["Mapped"].append(row)
        elif row.staff_source and row.staff_source.strip():
            status_groups["Unmapped"].append(row)
        else:
            status_groups["Missing"].append(row)

    summaries = tuple(
        StaffSummary(
            staff_id=staff_id,
            bill_count=len(staff_rows),
            recorded_revenue=sum(
                (row.bill_amount for row in staff_rows),
                Decimal("0.00"),
            ),
            average_bill_value=_average(
                sum(
                    (row.bill_amount for row in staff_rows),
                    Decimal("0.00"),
                ),
                len(staff_rows),
            ),
            distinct_customer_count=len({
                row.customer_id for row in staff_rows if row.customer_id
            }),
        )
        for staff_id, staff_rows in sorted(by_staff.items())
    )
    status_breakdown = tuple(
        StaffStatusBreakdown(
            category=status,
            bill_count=len(status_rows),
            recorded_revenue=sum(
                (row.bill_amount for row in status_rows),
                Decimal("0.00"),
            ),
            average_bill_value=_average(
                sum(
                    (row.bill_amount for row in status_rows),
                    Decimal("0.00"),
                ),
                len(status_rows),
            ),
        )
        for status, status_rows in sorted(status_groups.items())
    )

    service_occurrences: Counter[tuple[str, str]] = Counter()
    service_bills: Counter[tuple[str, str]] = Counter()
    service_transaction_ids: dict[tuple[str, str], set[UUID]] = defaultdict(set)
    for row in service_rows:
        key = (row.staff_id, row.service_label or "Unmapped")
        service_occurrences[key] += 1
        service_transaction_ids[key].add(row.transaction_id)
    for key, transaction_ids in service_transaction_ids.items():
        service_bills[key] = len(transaction_ids)
    service_demand = tuple(
        StaffServiceDemand(
            staff_id=staff_id,
            service=service,
            occurrence_count=service_occurrences[(staff_id, service)],
            distinct_bill_count=service_bills[(staff_id, service)],
        )
        for staff_id, service in sorted(service_occurrences)
    )

    period_trends = tuple(
        StaffPeriodTrend(
            period_start=aggregate.period_start,
            period_end_exclusive=period_for(
                aggregate.period_start,
                filters.granularity,
            ).end_date_exclusive,
            staff_id=aggregate.staff_id,
            bill_count=aggregate.bill_count,
            recorded_revenue=aggregate.recorded_revenue,
            average_bill_value=_average(
                aggregate.recorded_revenue,
                aggregate.bill_count,
            ),
        )
        for aggregate in sorted(
            period_aggregates,
            key=lambda row: (row.period_start, row.staff_id),
        )
    )
    mapped_bill_count = sum(len(rows) for rows in by_staff.values())
    missing_bill_count = len(status_groups.get("Missing", []))
    unmapped_bill_count = len(status_groups.get("Unmapped", []))
    return StaffAnalytics(
        summaries=summaries,
        status_breakdown=status_breakdown,
        service_demand=service_demand,
        period_trends=period_trends,
        label_coverage_percent=_percentage(mapped_bill_count, total_bill_count),
        missing_staff_bill_count=missing_bill_count,
        unmapped_staff_bill_count=unmapped_bill_count,
    )


def _percentage(numerator: int | Decimal, denominator: int | Decimal) -> Decimal:
    if denominator == 0:
        return Decimal("0.00")
    return (
        Decimal(numerator) * Decimal("100") / Decimal(denominator)
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _average(numerator: Decimal, denominator: int) -> Decimal | None:
    if denominator == 0:
        return None
    return rounded_ratio(numerator, denominator)
