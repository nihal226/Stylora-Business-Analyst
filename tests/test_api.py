from datetime import date
import unittest

from fastapi import HTTPException

from stylora_iq.analytics import Granularity
from stylora_iq.api import create_analytics_router


class FakeResponse:
    def to_dict(self) -> dict:
        return {
            "branch_id": "PKPLY",
            "currency_code": "INR",
            "business_timezone": "Asia/Kolkata",
            "requested_start_date": "2026-01-01",
            "requested_end_date": "2026-01-31",
            "freshness": {
                "available": True,
                "reason_code": None,
            },
            "totals": {"bill_count": 1, "recorded_revenue": "10.00"},
            "buckets": [{"period_start": "2026-01-01"}],
            "revenue": {
                "mtd_revenue": "10.00",
                "ytd_revenue": "10.00",
                "comparison": {"current_revenue": "10.00"},
                "section_breakdown": [],
            },
            "customers": {
                "retention": {"period_retention_rate": "50.00"},
                "cohorts": [],
            },
            "services": {
                "popularity": [{"label": "Unmapped"}],
                "combinations": [],
            },
            "payments": {"breakdown": []},
            "staff": {
                "summaries": [],
                "period_trends": [],
            },
            "rfm": {"eligible_customer_count": 1},
            "trends": {
                "daily": [{"period_start": "2026-01-01"}],
                "weekly": [],
                "monthly": [],
                "anomaly_statuses": [],
                "anomalies": [],
            },
        }


class FakeBranchComparison:
    def to_dict(self) -> dict:
        return {
            "selected_branch_ids": ["PKPLY"],
            "branches": [],
            "consolidated": {
                "selected_branch_count": 1,
                "available_branch_count": 1,
            },
        }


class FakeDataQuality:
    def to_dict(self) -> dict:
        return {
            "branch_id": "PKPLY",
            "historical_issue_observation_count": 19479,
            "coverage": {
                "available": True,
                "eligible_transaction_count": 19998,
            },
        }


class FakeService:
    def get_report(self, _filters):
        return FakeResponse()

    def get_branch_comparison(self, _filters):
        return FakeBranchComparison()

    def get_data_quality(self, _branch_id, _start_date, _end_date):
        return FakeDataQuality()


class AnalyticsApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.router = create_analytics_router(lambda: FakeService())
        self.endpoints = {
            route.path: route.endpoint
            for route in self.router.routes
        }

    def test_valid_overview_and_result_limit_routes(self) -> None:
        overview = self.endpoints["/analytics/overview"](
            branch_id="PKPLY",
            start_date=date(2026, 1, 1),
            end_date=date(2026, 1, 31),
            granularity=Granularity.MONTHLY,
        )
        self.assertEqual(overview["branch_id"], "PKPLY")
        self.assertEqual(overview["totals"]["recorded_revenue"], "10.00")
        time_series = self.endpoints["/analytics/revenue/time-series"](
            branch_id="PKPLY",
            start_date=date(2026, 1, 1),
            end_date=date(2026, 1, 31),
            granularity=Granularity.MONTHLY,
            limit=1,
        )
        self.assertEqual(len(time_series["buckets"]), 1)

    def test_invalid_branch_and_range_are_safe_http_errors(self) -> None:
        with self.assertRaises(HTTPException) as invalid_branch:
            self.endpoints["/analytics/overview"](
                branch_id="pkply",
                start_date=date(2026, 1, 1),
                end_date=date(2026, 1, 31),
                granularity=Granularity.MONTHLY,
            )
        self.assertEqual(invalid_branch.exception.status_code, 422)
        self.assertEqual(
            invalid_branch.exception.detail["error_code"],
            "invalid_analytics_filter",
        )
        with self.assertRaises(HTTPException) as invalid_range:
            self.endpoints["/analytics/overview"](
                branch_id="PKPLY",
                start_date=date(2026, 2, 1),
                end_date=date(2026, 1, 31),
                granularity=Granularity.MONTHLY,
            )
        self.assertEqual(invalid_range.exception.status_code, 422)

    def test_branch_and_phase3i_contract_routes(self) -> None:
        comparison = self.endpoints["/analytics/branches"](
            branch_ids=["PKPLY"],
            start_date=date(2026, 1, 1),
            end_date=date(2026, 1, 31),
            granularity=Granularity.MONTHLY,
        )
        self.assertEqual(comparison["selected_branch_ids"], ["PKPLY"])
        data_quality = self.endpoints["/analytics/data-quality"](
            branch_id="PKPLY",
            start_date=date(2026, 1, 1),
            end_date=date(2026, 1, 31),
            granularity=Granularity.MONTHLY,
        )
        self.assertEqual(data_quality["branch_id"], "PKPLY")
        self.assertTrue(data_quality["coverage"]["available"])


if __name__ == "__main__":
    unittest.main()
