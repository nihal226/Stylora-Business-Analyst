"""Deterministic Recency, Frequency and Monetary customer segmentation."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from stylora_iq.analytics.filters import AnalyticsFilters
from stylora_iq.analytics.metrics import rounded_ratio
from stylora_iq.analytics.schemas import (
    RFMAnalytics,
    RFMSegmentSummary,
    RFMScoringMetadata,
)


@dataclass(frozen=True)
class RFMCustomerRow:
    customer_id: str
    transaction_date: date
    bill_amount: Decimal


@dataclass(frozen=True)
class _RFMCustomer:
    customer_id: str
    recency_days: int
    frequency: int
    monetary: Decimal
    r_score: int
    f_score: int
    m_score: int
    segment: str


def build_rfm_analytics(
    rows: tuple[RFMCustomerRow, ...],
    filters: AnalyticsFilters,
) -> RFMAnalytics:
    """Build aggregate RFM segment summaries without exposing customer IDs."""
    grouped: dict[str, list[RFMCustomerRow]] = defaultdict(list)
    for row in rows:
        grouped[row.customer_id].append(row)

    reporting_date = filters.date_range.end_date
    metrics = [
        (
            customer_id,
            (reporting_date - max(row.transaction_date for row in customer_rows)).days,
            len(customer_rows),
            sum(
                (row.bill_amount for row in customer_rows),
                Decimal("0.00"),
            ),
        )
        for customer_id, customer_rows in grouped.items()
    ]
    recency_values = [item[1] for item in metrics]
    frequency_values = [item[2] for item in metrics]
    monetary_values = [item[3] for item in metrics]
    r_scores = _score_values(recency_values, higher_is_better=False)
    f_scores = _score_values(frequency_values, higher_is_better=True)
    m_scores = _score_values(monetary_values, higher_is_better=True)

    customers = tuple(
        _RFMCustomer(
            customer_id=customer_id,
            recency_days=recency,
            frequency=frequency,
            monetary=monetary,
            r_score=r_scores[recency],
            f_score=f_scores[frequency],
            m_score=m_scores[monetary],
            segment=_segment(
                r_scores[recency],
                f_scores[frequency],
                m_scores[monetary],
            ),
        )
        for customer_id, recency, frequency, monetary in metrics
    )
    segment_names = (
        "Champions",
        "Loyal customers",
        "Potential loyal customers",
        "Recently observed customers",
        "Customers needing attention",
        "At-risk customers",
        "Inactive or hibernating customers",
        "Other customers",
    )
    segments = tuple(
        _segment_summary(segment, customers)
        for segment in segment_names
        if any(customer.segment == segment for customer in customers)
    )
    eligible_revenue = sum(
        (customer.monetary for customer in customers),
        Decimal("0.00"),
    )
    return RFMAnalytics(
        observation_start=filters.date_range.start_date,
        observation_end=filters.date_range.end_date,
        reporting_date=reporting_date,
        eligible_customer_count=len(customers),
        eligible_revenue=eligible_revenue,
        scoring=RFMScoringMetadata(
            method="distinct_value_rank",
            population_size=len(customers),
            distinct_recency_count=len(set(recency_values)),
            distinct_frequency_count=len(set(frequency_values)),
            distinct_monetary_count=len(set(monetary_values)),
            constant_distribution=(
                len(set(recency_values)) == 1
                and len(set(frequency_values)) == 1
                and len(set(monetary_values)) == 1
            ),
        ),
        segments=segments,
    )


def _score_values(
    values: list[int | Decimal],
    *,
    higher_is_better: bool,
) -> dict[int | Decimal, int]:
    distinct = sorted(set(values))
    if len(distinct) == 1:
        return {distinct[0]: 3}
    score_by_value: dict[int | Decimal, int] = {}
    for index, value in enumerate(distinct):
        score = 1 + (index * 4 // (len(distinct) - 1))
        if not higher_is_better:
            score = 6 - score
        score_by_value[value] = score
    return score_by_value


def _segment(r_score: int, f_score: int, m_score: int) -> str:
    if r_score == 5 and f_score == 5 and m_score == 5:
        return "Champions"
    if r_score >= 4 and f_score >= 4 and m_score >= 4:
        return "Loyal customers"
    if r_score >= 4 and f_score >= 3 and m_score >= 3:
        return "Potential loyal customers"
    if r_score >= 4 and f_score <= 2 and m_score <= 2:
        return "Recently observed customers"
    if r_score >= 3 and f_score >= 3 and m_score >= 3:
        return "Customers needing attention"
    if r_score <= 2 and f_score >= 3 and m_score >= 3:
        return "At-risk customers"
    if r_score <= 2 and f_score <= 2 and m_score <= 2:
        return "Inactive or hibernating customers"
    return "Other customers"


def _segment_summary(
    segment: str,
    customers: tuple[_RFMCustomer, ...],
) -> RFMSegmentSummary:
    segment_customers = tuple(
        customer for customer in customers if customer.segment == segment
    )
    count = len(segment_customers)
    revenue = sum(
        (customer.monetary for customer in segment_customers),
        Decimal("0.00"),
    )
    return RFMSegmentSummary(
        segment=segment,
        customer_count=count,
        customer_percentage=_percentage(count, len(customers)),
        recorded_revenue=revenue,
        average_recorded_spending=_average(revenue, count),
        average_recency_days=_average(
            Decimal(sum(customer.recency_days for customer in segment_customers)),
            count,
        ),
        average_frequency=_average(
            Decimal(sum(customer.frequency for customer in segment_customers)),
            count,
        ),
        average_monetary=_average(revenue, count),
        average_r_score=_average(
            Decimal(sum(customer.r_score for customer in segment_customers)),
            count,
        ),
        average_f_score=_average(
            Decimal(sum(customer.f_score for customer in segment_customers)),
            count,
        ),
        average_m_score=_average(
            Decimal(sum(customer.m_score for customer in segment_customers)),
            count,
        ),
    )


def _percentage(numerator: int, denominator: int) -> Decimal | None:
    if denominator == 0:
        return None
    return rounded_ratio(Decimal(numerator) * Decimal("100"), denominator)


def _average(numerator: Decimal, denominator: int) -> Decimal | None:
    if denominator == 0:
        return None
    return rounded_ratio(numerator, denominator)
