
"""Tests for multi-branch AI analytics."""

import unittest
from datetime import date
from unittest.mock import Mock

from stylora_iq.ai_analyst.tools import (
    MultiBranchAnalyticsTools,
    ToolExecutionError,
    get_multi_branch_tool_definitions,
    get_tool_definitions,
)

from stylora_iq.ai_analyst.prompts import build_system_prompt


class TestMultiBranchAI(unittest.TestCase):

    def setUp(self):
        self.service = Mock()
        self.service.config.data_start_date = date(2026, 1, 1)

        self.tools = MultiBranchAnalyticsTools(
            branch_ids=("PKPLY", "KGM"),
            service=self.service,
        )

        self.arguments = {
            "start_date": "2026-11-01",
            "end_date": "2026-11-30",
        }

    def test_multi_branch_tool_definition(self):
        definitions = get_multi_branch_tool_definitions()

        self.assertEqual(len(definitions), 1)
        self.assertEqual(
            definitions[0]["function"]["name"],
            "compare_branches",
        )

    def test_single_branch_tools_unchanged(self):
        self.assertEqual(len(get_tool_definitions()), 7)

    def test_empty_branch_selection(self):
        with self.assertRaises(ValueError):
            MultiBranchAnalyticsTools(
                branch_ids=(),
                service=self.service,
            )

    def test_duplicate_branch_selection(self):
        with self.assertRaises(ValueError):
            MultiBranchAnalyticsTools(
                branch_ids=("PKPLY", "PKPLY"),
                service=self.service,
            )

    def test_unknown_tool_rejected(self):
        with self.assertRaises(ToolExecutionError):
            self.tools.execute(
                "analyze_revenue",
                self.arguments,
            )

        self.service.get_branch_comparison.assert_not_called()

    def test_branch_override_rejected(self):
        with self.assertRaises(ToolExecutionError):
            self.tools.execute(
                "compare_branches",
                {
                    **self.arguments,
                    "branch_ids": ["UNKNOWN"],
                },
            )

        self.service.get_branch_comparison.assert_not_called()

    def test_invalid_date_range(self):
        with self.assertRaises(ToolExecutionError):
            self.tools.execute(
                "compare_branches",
                {
                    "start_date": "2026-11-30",
                    "end_date": "2026-11-01",
                },
            )

        self.service.get_branch_comparison.assert_not_called()

    def test_future_date_rejected(self):
        with self.assertRaises(ToolExecutionError):
            self.tools.execute(
                "compare_branches",
                {
                    "start_date": "2099-01-01",
                    "end_date": "2099-01-31",
                },
            )

        self.service.get_branch_comparison.assert_not_called()

    def test_consolidated_report(self):
        self.service.get_branch_comparison.return_value.to_dict.return_value = {
            "consolidated": {
                "selected_branch_count": 2,
                "available_branch_count": 2,
                "recorded_revenue": "150000.00",
                "bill_count": 300,
                "average_bill_value": "500.00",
            },
            "branches": [
                {
                    "branch_id": "PKPLY",
                    "freshness": {"available": True},
                    "totals": {
                        "recorded_revenue": "100000.00",
                        "bill_count": 200,
                        "average_bill_value": "500.00",
                    },
                    "contribution_percent": "66.67",
                },
                {
                    "branch_id": "KGM",
                    "freshness": {"available": True},
                    "totals": {
                        "recorded_revenue": "50000.00",
                        "bill_count": 100,
                        "average_bill_value": "500.00",
                    },
                    "contribution_percent": "33.33",
                },
            ],
        }

        result = self.tools.execute(
            "compare_branches",
            self.arguments,
        )

        self.assertTrue(result["available"])
        self.assertTrue(result["complete_branch_coverage"])
        self.assertEqual(result["available_branch_count"], 2)
        self.assertEqual(len(result["branches"]), 2)

        self.assertEqual(
            result["totals"]["recorded_revenue"],
            "150000.00",
        )

        self.assertEqual(
            result["totals"]["bill_count"],
            300,
        )

        self.assertNotIn(
            "distinct_customer_count",
            result["totals"],
        )

        self.service.get_branch_comparison.assert_called_once()

        filters = (
            self.service.get_branch_comparison.call_args.args[0]
        )

        self.assertEqual(
            filters.branch_ids,
            ("PKPLY", "KGM"),
        )

    def test_unavailable_branches(self):
        self.service.get_branch_comparison.return_value.to_dict.return_value = {
            "consolidated": {
                "selected_branch_count": 2,
                "available_branch_count": 0,
            },
            "branches": [
                {
                    "branch_id": "PKPLY",
                    "freshness": {"available": False},
                    "totals": None,
                },
                {
                    "branch_id": "KGM",
                    "freshness": {"available": False},
                    "totals": None,
                },
            ],
        }

        result = self.tools.execute(
            "compare_branches",
            self.arguments,
        )

        self.assertFalse(result["available"])
        self.assertFalse(result["complete_branch_coverage"])
        self.assertIsNone(result["totals"])

    def test_multi_branch_prompt(self):
        prompt = build_system_prompt(
            branch_id="",
            today=date(2026, 12, 22),
            start_date=date(2026, 11, 1),
            end_date=date(2026, 11, 30),
            branch_ids=("PKPLY", "KGM"),
        )

        self.assertIn("Multi-branch analysis", prompt)
        self.assertIn("PKPLY, KGM", prompt)
        self.assertIn("compare_branches", prompt)

    def test_single_branch_prompt(self):
        prompt = build_system_prompt(
            branch_id="PKPLY",
            today=date(2026, 12, 22),
            start_date=date(2026, 11, 1),
            end_date=date(2026, 11, 30),
        )

        self.assertIn("Single branch", prompt)
        self.assertIn("Branch: PKPLY", prompt)


if __name__ == "__main__":
    unittest.main()
