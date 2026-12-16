from datetime import date, datetime, timezone
from decimal import Decimal
import unittest

from stylora_iq.analytics.config import AnalyticsConfig
from stylora_iq.analytics.errors import AnalyticsConfigurationInvalid, InvalidAnalyticsFilter
from stylora_iq.analytics.filters import (
    AnalyticsFilters,
    BranchAnalyticsFilters,
    DateRange,
    Granularity,
)
from stylora_iq.analytics.metrics import revenue_growth
from stylora_iq.analytics.periods import (
    business_date,
    month_to_date_period,
    previous_comparable_period,
    previous_period,
    period_for,
    year_to_date_period,
)
from stylora_iq.analytics.schemas import AnalyticsTotals
from stylora_iq.analytics.trends import (
    TrendRow,
    build_trend_analytics,
)
from stylora_iq.analytics.rfm import RFMCustomerRow, build_rfm_analytics
from stylora_iq.analytics.errors import AnalyticsQueryFailed


class AnalyticsUnitTests(unittest.TestCase):
    def test_filter_rejects_prelaunch_range_and_invalid_branch(self):
        with self.assertRaises(InvalidAnalyticsFilter):
            AnalyticsFilters("PKPLY", DateRange(date(2025, 12, 31), date(2026, 1, 1))).validate(AnalyticsConfig())
        with self.assertRaises(InvalidAnalyticsFilter):
            AnalyticsFilters("pkply", DateRange(date(2026, 1, 1), date(2026, 1, 1)))

    def test_calendar_buckets_and_previous_period(self):
        bucket = period_for(date(2026, 5, 19), Granularity.QUARTERLY)
        self.assertEqual((bucket.start_date, bucket.end_date_exclusive), (date(2026, 4, 1), date(2026, 7, 1)))
        prev = previous_period(date(2026, 5, 19), Granularity.QUARTERLY)
        self.assertEqual((prev.start_date, prev.end_date_exclusive), (date(2026, 1, 1), date(2026, 4, 1)))
        self.assertEqual(period_for(date(2026, 5, 19), Granularity.WEEKLY).start_date, date(2026, 5, 18))

    def test_timestamp_converts_to_business_date(self):
        self.assertEqual(business_date(datetime(2026, 1, 1, 20, tzinfo=timezone.utc), "Asia/Kolkata"), date(2026, 1, 2))

    def test_query_error_message_is_safe(self):
        error = AnalyticsQueryFailed("database password and SQL parameter must never appear")
        self.assertEqual(str(error), "analytics_query_failed")

    def test_phase3b_period_boundaries_and_growth(self):
        self.assertEqual(
            (month_to_date_period(date(2026, 5, 19)).start_date,
             month_to_date_period(date(2026, 5, 19)).end_date_exclusive),
            (date(2026, 5, 1), date(2026, 5, 20)),
        )
        self.assertEqual(
            (year_to_date_period(date(2026, 5, 19)).start_date,
             year_to_date_period(date(2026, 5, 19)).end_date_exclusive),
            (date(2026, 1, 1), date(2026, 5, 20)),
        )
        previous = previous_comparable_period(DateRange(date(2026, 1, 1), date(2026, 1, 31)))
        self.assertEqual(
            (previous.start_date, previous.end_date_exclusive),
            (date(2025, 12, 1), date(2026, 1, 1)),
        )
        self.assertEqual(revenue_growth(Decimal("10.00"), Decimal("5.00")), (Decimal("5.00"), Decimal("100.00")))
        self.assertEqual(revenue_growth(Decimal("10.00"), Decimal("0.00")), (Decimal("10.00"), None))

    def test_customer_activity_threshold_configuration_is_ordered(self):
        with self.assertRaises(AnalyticsConfigurationInvalid):
            AnalyticsConfig(
                customer_recent_days=90,
                customer_inactive_days=30,
                customer_dormant_days=180,
            )

    def test_branch_filters_reject_duplicates_and_invalid_ids(self):
        with self.assertRaises(InvalidAnalyticsFilter):
            BranchAnalyticsFilters(
                ("PKPLY", "PKPLY"),
                DateRange(date(2026, 1, 1), date(2026, 1, 31)),
            )
        with self.assertRaises(InvalidAnalyticsFilter):
            BranchAnalyticsFilters(
                ("pkply",),
                DateRange(date(2026, 1, 1), date(2026, 1, 31)),
            )

    def test_rfm_ties_constant_distributions_and_segment_exclusivity(self):
        filters = AnalyticsFilters(
            "PKPLY",
            DateRange(date(2026, 1, 1), date(2026, 1, 31)),
            Granularity.MONTHLY,
        )
        rows = (
            RFMCustomerRow("cust_a", date(2026, 1, 31), Decimal("100.00")),
            RFMCustomerRow("cust_b", date(2026, 1, 31), Decimal("50.00")),
            RFMCustomerRow("cust_c", date(2026, 1, 31), Decimal("50.00")),
        )
        result = build_rfm_analytics(rows, filters)
        self.assertEqual(result.eligible_customer_count, 3)
        self.assertEqual(result.eligible_revenue, Decimal("200.00"))
        self.assertEqual(sum(row.customer_count for row in result.segments), 3)
        self.assertEqual(
            sum(row.customer_percentage for row in result.segments),
            Decimal("100.00"),
        )
        self.assertEqual(result.scoring.method, "distinct_value_rank")
        self.assertEqual(result.scoring.population_size, 3)

        constant = build_rfm_analytics(
            (
                RFMCustomerRow("cust_a", date(2026, 1, 31), Decimal("10.00")),
                RFMCustomerRow("cust_b", date(2026, 1, 31), Decimal("10.00")),
                RFMCustomerRow("cust_c", date(2026, 1, 31), Decimal("10.00")),
            ),
            filters,
        )
        self.assertTrue(constant.scoring.constant_distribution)
        self.assertEqual(constant.scoring.distinct_recency_count, 1)
        self.assertEqual(constant.scoring.distinct_frequency_count, 1)
        self.assertEqual(constant.scoring.distinct_monetary_count, 1)

    def test_trend_rolling_anomaly_and_hourly_unavailable(self):
        filters = AnalyticsFilters(
            "PKPLY",
            DateRange(date(2026, 1, 1), date(2026, 1, 10)),
            Granularity.DAILY,
        )
        config = AnalyticsConfig(
            trend_rolling_periods=2,
            anomaly_min_history=2,
            anomaly_mad_threshold=Decimal("3.5"),
        )
        current = AnalyticsTotals(
            bill_count=4,
            recorded_revenue=Decimal("160.00"),
            average_bill_value=Decimal("40.00"),
            identified_customer_bill_count=4,
            distinct_pseudonymous_customer_count=2,
            customer_identity_coverage_percent=Decimal("100.00"),
            identified_customer_revenue=Decimal("160.00"),
            identified_customer_average_spending=Decimal("40.00"),
        )
        previous = AnalyticsTotals(
            bill_count=0,
            recorded_revenue=Decimal("0.00"),
            average_bill_value=None,
            identified_customer_bill_count=0,
            distinct_pseudonymous_customer_count=0,
            customer_identity_coverage_percent=None,
            identified_customer_revenue=Decimal("0.00"),
            identified_customer_average_spending=None,
        )
        daily = (
            TrendRow(date(2026, 1, 1), 1, Decimal("10.00"), 1),
            TrendRow(date(2026, 1, 2), 1, Decimal("20.00"), 1),
            TrendRow(date(2026, 1, 3), 1, Decimal("30.00"), 1),
            TrendRow(date(2026, 1, 4), 1, Decimal("100.00"), 1),
        )
        result = build_trend_analytics(
            daily,
            (),
            (),
            (),
            (),
            current_totals=current,
            previous_totals=previous,
            filters=filters,
            config=config,
        )
        self.assertEqual(len(result.daily), 10)
        self.assertEqual(result.daily[0].rolling_average_revenue, Decimal("10.00"))
        self.assertEqual(result.daily[1].rolling_average_revenue, Decimal("15.00"))
        self.assertEqual(result.daily[3].rolling_average_revenue, Decimal("65.00"))
        self.assertIn("recorded_revenue", [row.metric for row in result.anomalies])
        revenue_anomaly = next(
            row for row in result.anomalies
            if row.metric == "recorded_revenue"
        )
        self.assertEqual(revenue_anomaly.observation_date, date(2026, 1, 4))
        self.assertEqual(result.peak.hourly.available, False)
        self.assertEqual(
            result.peak.hourly.reason_code,
            "no_reliable_submission_timestamp",
        )

        zero_variance = build_trend_analytics(
            (
                TrendRow(date(2026, 1, 1), 1, Decimal("10.00"), 1),
                TrendRow(date(2026, 1, 2), 1, Decimal("10.00"), 1),
                TrendRow(date(2026, 1, 3), 1, Decimal("10.00"), 1),
                TrendRow(date(2026, 1, 4), 1, Decimal("100.00"), 1),
            ),
            (),
            (),
            (),
            (),
            current_totals=current,
            previous_totals=previous,
            filters=filters,
            config=config,
        )
        revenue_status = next(
            row for row in zero_variance.anomaly_statuses
            if row.metric == "recorded_revenue"
        )
        self.assertFalse(revenue_status.available)
        self.assertEqual(revenue_status.reason_code, "zero_mad")


if __name__ == "__main__":
    unittest.main()
