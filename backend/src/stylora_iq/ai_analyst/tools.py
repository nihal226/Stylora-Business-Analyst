
"""Read-only analytics tools for the AI Business Analyst."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo
from decimal import Decimal, ROUND_HALF_UP
from datetime import timedelta
from stylora_iq.analytics.filters import (
    AnalyticsFilters,
    BranchAnalyticsFilters,
    DateRange,
    Granularity,
)

from stylora_iq.analytics.filters import (
    AnalyticsFilters,
    DateRange,
    Granularity,
)
from stylora_iq.analytics.service import AnalyticsService


class ToolExecutionError(Exception):
    """Safe analytics tool execution error."""


TOOL_REGISTRY = {
    "analyze_revenue": (
        "get_revenue_report",
        "revenue",
        "Analyse recorded revenue, bill count, average bill value, "
        "revenue growth and section breakdown.",
    ),
    "analyze_customers": (
        "get_customer_report",
        "customers",
        "Analyse customer activity, repeat customers, "
        "frequency and retention.",
    ),
    "analyze_services": (
        "get_service_report",
        "services",
        "Analyse service popularity, demand and combinations.",
    ),
    "analyze_staff": (
        "get_staff_report",
        "staff",
        "Analyse staff-associated bills, revenue and coverage.",
    ),
    "analyze_payments": (
        "get_payment_report",
        "payments",
        "Analyse payment modes and payment status.",
    ),
    "analyze_rfm": (
        "get_rfm_report",
        "rfm",
        "Analyse customer segments using recency, frequency "
        "and monetary metrics.",
    ),
    "analyze_trends": (
        "get_trend_report",
        "trends",
        "Analyse revenue trends, period changes, weekday "
        "patterns and form submission hours.",
    ),
}


def get_tool_definitions() -> list[dict[str, Any]]:
    """Return tool definitions for a tool-calling LLM."""

    return [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": description,
                "parameters": {
                    "type": "object",
                    "properties": {
                        "start_date": {
                            "type": "string",
                            "description": "Inclusive date, YYYY-MM-DD.",
                        },
                        "end_date": {
                            "type": "string",
                            "description": "Inclusive date, YYYY-MM-DD.",
                        },
                        "granularity": {
                            "type": "string",
                            "enum": ["day", "week", "month"],
                            "description": "Reporting granularity.",
                        },
                    },
                    "required": ["start_date", "end_date"],
                    "additionalProperties": False,
                },
            },
        }
        for name, (_, _, description) in TOOL_REGISTRY.items()
    ]


def get_multi_branch_tool_definitions() -> list[dict[str, Any]]:
    """Return compact multi-branch analytics tool definitions."""

    return [
        {
            "type": "function",
            "function": {
                "name": "compare_branches",
                "description": (
                    "Analyse consolidated business performance "
                    "and compare branches by revenue, bill count, "
                    "average bill value, revenue growth, "
                    "revenue contribution and data availability."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "start_date": {
                            "type": "string",
                            "description": (
                                "Inclusive date, YYYY-MM-DD."
                            ),
                        },
                        "end_date": {
                            "type": "string",
                            "description": (
                                "Inclusive date, YYYY-MM-DD."
                            ),
                        },
                    },
                    "required": [
                        "start_date",
                        "end_date",
                    ],
                    "additionalProperties": False,
                },
            },
        }
    ]

def _limited_rows(
    rows: list,
    limit: int = 10,
) -> dict[str, Any]:
    """Limit response size without hiding truncation."""

    return {
        "rows": rows[:limit],
        "total_rows": len(rows),
        "truncated": len(rows) > limit,
    }


def _select_fields(
    data: dict,
    fields: tuple[str, ...],
) -> dict:
    return {
        field: data[field]
        for field in fields
        if field in data
    }

def _percentage(
    numerator: Any,
    denominator: Any,
) -> str | None:

    if numerator is None or denominator is None:
        return None

    numerator = Decimal(str(numerator))
    denominator = Decimal(str(denominator))

    if denominator == 0:
        return None

    return str(
        (
            numerator / denominator * Decimal("100")
        ).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
    )


def _inclusive_end_date(value: str) -> str:

    return (
        date.fromisoformat(value) - timedelta(days=1)
    ).isoformat()


def _enrich_revenue_payload(
    analysis: dict[str, Any],
    totals: dict[str, Any],
) -> dict[str, Any]:

    comparison = analysis.get("comparison")

    if comparison:

        comparison["current_period_end_inclusive"] = (
            _inclusive_end_date(
                comparison["current_period_end_exclusive"]
            )
        )

        comparison["previous_period_end_inclusive"] = (
            _inclusive_end_date(
                comparison["previous_period_end_exclusive"]
            )
        )

        comparison["comparison_type"] = (
            "equal_duration_previous_period"
        )

        comparison["growth_driver_available"] = False

        comparison["growth_driver_limitation"] = (
            "Previous-period bill count and average "
            "bill value are not supplied. Revenue growth "
            "cannot be attributed to bill volume or "
            "average bill value."
        )

    section_breakdown = analysis.get(
        "section_breakdown", {}
    )

    for row in section_breakdown.get("rows", []):

        row["revenue_share_percent"] = _percentage(
            row.get("recorded_revenue"),
            totals.get("recorded_revenue"),
        )

        row["bill_share_percent"] = _percentage(
            row.get("bill_count"),
            totals.get("bill_count"),
        )

    return analysis


def _compact_report(
    section: str,
    data: dict,
    granularity: str,
) -> dict[str, Any]:

    if section == "revenue":
        return {
            **_select_fields(
                data,
                (
                    "mtd_revenue",
                    "ytd_revenue",
                    "comparison",
                    "average_daily_revenue",
                    "best_reporting_day",
                    "worst_reporting_day",
                ),
            ),
            "section_breakdown": _limited_rows(
                data.get("section_breakdown", [])
            ),
        }

    if section == "customers":
        frequency = data.get("frequency", {})

        return {
            **_select_fields(
                data,
                (
                    "reporting_date",
                    "history_start_date",
                    "history_end_date",
                    "overview",
                    "activity",
                    "retention",
                    "classification",
                ),
            ),
            "frequency": _select_fields(
                frequency,
                (
                    "average_recorded_frequency",
                    "median_recorded_frequency",
                    "average_recency_days",
                    "average_interval_days",
                    "median_interval_days",
                ),
            ),
        }

    if section == "services":
        return {
            "popularity": _limited_rows(
                data.get("popularity", []), 10
            ),
            "combinations": _limited_rows(
                data.get("combinations", []), 5
            ),
            "bill_profile": data.get("bill_profile"),
        }

    if section == "staff":
        rows = data.get("summaries", [])

        # Exclude staff identifiers from external LLM data.
        summaries = [
            _select_fields(
                row,
                (
                    "bill_count",
                    "recorded_revenue",
                    "average_bill_value",
                    "distinct_customer_count",
                ),
            )
            for row in rows
        ]

        return {
            "summaries": _limited_rows(summaries),
            "staff_count": len(rows),
            "label_coverage_percent": data.get(
                "label_coverage_percent"
            ),
            "missing_staff_bill_count": data.get(
                "missing_staff_bill_count"
            ),
            "unmapped_staff_bill_count": data.get(
                "unmapped_staff_bill_count"
            ),
        }

    if section == "payments":
        return {
            "breakdown": _limited_rows(
                data.get("breakdown", [])
            ),
            "status_breakdown": _limited_rows(
                data.get("status_breakdown", [])
            ),
        }

    if section == "rfm":
        return {
            **_select_fields(
                data,
                (
                    "observation_start",
                    "observation_end",
                    "reporting_date",
                    "eligible_customer_count",
                    "eligible_revenue",
                ),
            ),
            "segments": _limited_rows(
                data.get("segments", [])
            ),
        }

    if section == "trends":
        period_key = {
            "day": "daily",
            "week": "weekly",
            "month": "monthly",
        }[granularity]

        peak = data.get("peak", {})
        hourly = peak.get("hourly", {})

        return {
            "period_changes": _limited_rows(
                data.get("period_changes", [])
            ),
            "time_series": _limited_rows(
                data.get(period_key, []), 12
            ),
            "weekday_patterns": peak.get(
                "weekday_patterns", []
            ),
            "hourly": _select_fields(
                hourly,
                (
                    "available",
                    "reason_code",
                    "timestamp_semantics",
                    "timestamp_coverage_count",
                    "peak_hour",
                ),
            ),
        }

    raise ToolExecutionError("Unsupported analytics section.")


class AnalyticsTools:
    """Execute approved analytics tools for a fixed branch."""

    def __init__(
        self,
        branch_id: str,
        service: AnalyticsService | None = None,
    ):
        self.branch_id = branch_id
        self.service = service or AnalyticsService()

    def execute(
        self,
        name: str,
        arguments: dict[str, Any],
    ) -> dict[str, Any]:

        if name not in TOOL_REGISTRY:
            raise ToolExecutionError("Unknown analytics tool.")

        if not isinstance(arguments, dict):
            raise ToolExecutionError("Invalid tool arguments.")

        allowed = {"start_date", "end_date", "granularity"}

        if set(arguments) - allowed:
            raise ToolExecutionError("Unexpected tool arguments.")

        try:
            start = date.fromisoformat(arguments["start_date"])
            end = date.fromisoformat(arguments["end_date"])
            granularity = arguments.get("granularity", "month")

            today = datetime.now(
                ZoneInfo("Asia/Kolkata")
            ).date()

            if end > today:
                raise ValueError("Future reporting date.")

            if granularity not in {"day", "week", "month"}:
                raise ValueError("Unsupported granularity.")

            filters = AnalyticsFilters(
                branch_id=self.branch_id,
                date_range=DateRange(start, end),
                granularity=Granularity(granularity),
            )

            filters.validate(self.service.config)

        except Exception:
            raise ToolExecutionError(
                "Invalid analytics date range or granularity."
            ) from None

        method_name, section, _ = TOOL_REGISTRY[name]

        try:
            method = getattr(self.service, method_name)
            report = method(filters).to_dict()

            freshness = report.get("freshness", {})

            result = {
                "tool": name,
                "branch_id": self.branch_id,
                "currency": report["currency_code"],
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
                "granularity": granularity,
                "freshness": _select_fields(
                    freshness,
                    (
                        "available",
                        "reason_code",
                        "applied_at",
                        "age_seconds",
                    ),
                ),
            }

            if not freshness.get("available"):
                return {
                    **result,
                    "available": False,
                    "reason": "Applied business data unavailable.",
                }

            
            totals = report.get("totals")
            section_data = report.get(section)

            if totals is None or section_data is None:
                return {
                    **result,
                    "available": False,
                    "reason": "Requested analytics unavailable.",
                }

            analysis = _compact_report(
                section,
                section_data,
                granularity,
            )

            if section == "revenue":
                analysis = _enrich_revenue_payload(
                    analysis,
                    totals,
                )

            return {
                **result,
                "available": True,
                "totals": _select_fields(
                    totals,
                    (
                        "bill_count",
                        "recorded_revenue",
                        "average_bill_value",
                        "identified_customer_bill_count",
                        "distinct_pseudonymous_customer_count",
                        "customer_identity_coverage_percent",
                        "identified_customer_revenue",
                        "identified_customer_average_spending",
                    ),
                ),
                "analysis": analysis,
            }

        except Exception:
            raise ToolExecutionError(
                "Analytics execution failed."
            ) from None

class MultiBranchAnalyticsTools:
    """Execute consolidated analytics for approved branches."""

    def __init__(
        self,
        branch_ids: tuple[str, ...],
        service: AnalyticsService | None = None,
    ):
        if not branch_ids:
            raise ValueError("At least one branch is required.")

        if len(set(branch_ids)) != len(branch_ids):
            raise ValueError("Duplicate branch IDs are not allowed.")

        self.branch_ids = tuple(branch_ids)
        self.service = service or AnalyticsService()

    def execute(
        self,
        name: str,
        arguments: dict[str, Any],
    ) -> dict[str, Any]:

        if name != "compare_branches":
            raise ToolExecutionError(
                "Unknown multi-branch analytics tool."
            )

        if not isinstance(arguments, dict):
            raise ToolExecutionError(
                "Invalid tool arguments."
            )

        allowed = {"start_date", "end_date"}

        if set(arguments) - allowed:
            raise ToolExecutionError(
                "Unexpected tool arguments."
            )

        try:
            start = date.fromisoformat(
                arguments["start_date"]
            )

            end = date.fromisoformat(
                arguments["end_date"]
            )

            today = datetime.now(
                ZoneInfo("Asia/Kolkata")
            ).date()

            if end > today:
                raise ValueError("Future reporting date.")

            filters = BranchAnalyticsFilters(
                branch_ids=self.branch_ids,
                date_range=DateRange(start, end),
                granularity=Granularity.MONTHLY,
            )

            filters.validate(self.service.config)

        except Exception:
            raise ToolExecutionError(
                "Invalid multi-branch reporting period."
            ) from None

        try:
            report = self.service.get_branch_comparison(
                filters
            ).to_dict()

            consolidated = report["consolidated"]

            branch_rows = []

            for branch in report["branches"]:

                freshness = branch.get("freshness") or {}
                totals = branch.get("totals") or {}

                available = bool(
                    freshness.get("available")
                    and branch.get("totals") is not None
                )

                row = {
                    "branch_id": branch["branch_id"],
                    "available": available,
                    "freshness": _select_fields(
                        freshness,
                        (
                            "available",
                            "reason_code",
                            "applied_at",
                            "age_seconds",
                        ),
                    ),
                }

                if available:

                    row.update(
                        _select_fields(
                            totals,
                            (
                                "recorded_revenue",
                                "bill_count",
                                "average_bill_value",
                                "customer_identity_coverage_percent",
                            ),
                        )
                    )

                    row.update(
                        _select_fields(
                            branch,
                            (
                                "previous_period_revenue",
                                "absolute_growth",
                                "percentage_growth",
                                "contribution_percent",
                            ),
                        )
                    )

                branch_rows.append(row)

            available_count = consolidated[
                "available_branch_count"
            ]

            selected_count = consolidated[
                "selected_branch_count"
            ]

            result = {
                "tool": name,
                "scope": "multi_branch",
                "currency": "INR",
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
                "available": available_count > 0,
                "complete_branch_coverage": (
                    available_count == selected_count
                ),
                "selected_branch_count": selected_count,
                "available_branch_count": available_count,
                "branches": branch_rows,
                "limitations": [
                    "Recorded revenue is not profit.",
                    "Unavailable branches are excluded from totals.",
                    "Customer identities are branch-specific.",
                    "Global distinct customer count is unavailable.",
                    "Previous-period bill counts and average bill "
                    "values are not supplied.",
                    "Revenue growth drivers cannot be determined "
                    "from revenue growth alone.",
                    "Branch data freshness may differ.",
                ],
            }

            if available_count == 0:

                result["totals"] = None

                result["reason"] = (
                    "No synchronized branch data available."
                )

                return result

            result["totals"] = _select_fields(
                consolidated,
                (
                    "recorded_revenue",
                    "bill_count",
                    "average_bill_value",
                    "identified_bill_count",
                    "identified_customer_coverage_percent",
                ),
            )

            return result

        except Exception:
            raise ToolExecutionError(
                "Multi-branch analytics execution failed."
            ) from None

