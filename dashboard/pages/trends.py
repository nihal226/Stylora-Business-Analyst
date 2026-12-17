
"""Business Trends dashboard."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.components.filters import ActiveFilters
from dashboard.components.states import (
    render_error_state,
    render_freshness_banner,
    render_empty_state,
    render_unavailable_metric,
)
from dashboard.config import DashboardConfig
from dashboard.data_access import load_trends
from dashboard.formatting import format_inr, format_int


def render_page(
    config: DashboardConfig,
    filters: ActiveFilters,
) -> None:

    st.title("Business Trends")
    st.caption(
        f"Branch: {filters.branch_id} | "
        f"{filters.start_date} to {filters.end_date}"
    )

    # Fetch analytics
    try:
        with st.spinner("Loading business trends..."):
            report = load_trends(
                config,
                filters.branch_id,
                filters.start_date,
                filters.end_date,
                filters.granularity,
            )
    except Exception as exc:
        render_error_state(exc)
        return

    render_freshness_banner(
        report.freshness,
        branch_id=filters.branch_id,
        business_timezone=report.business_timezone,
    )

    if (
        not report.freshness.available
        or report.totals is None
        or report.trends is None
    ):
        render_unavailable_metric(
            "Business Trends",
            report.freshness.reason_code,
        )
        return

    totals = report.totals
    trends = report.trends

    # KPI cards
    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Recorded Revenue",
        format_inr(totals.recorded_revenue),
    )

    c2.metric(
        "Total Bills",
        format_int(totals.bill_count),
    )

    c3.metric(
        "Average Bill Value",
        format_inr(totals.average_bill_value),
    )

    if totals.bill_count == 0:
        render_empty_state(
            "No Business Activity",
            "No bills found in the selected date range.",
        )
        return

    st.divider()

    # Revenue and bill trends
    st.subheader("Revenue and Bill Trends")

    frequency = st.radio(
        "View by",
        ["Daily", "Weekly", "Monthly"],
        index=2,
        horizontal=True,
    )

    points = {
        "Daily": trends.daily,
        "Weekly": trends.weekly,
        "Monthly": trends.monthly,
    }[frequency]

    df = pd.DataFrame([
        {
            "Date": p.period_start,
            "Revenue": float(p.recorded_revenue),
            "Bills": p.bill_count,
            "Average Bill": (
                float(p.average_bill_value)
                if p.average_bill_value is not None
                else None
            ),
            "Rolling Average": (
                float(p.rolling_average_revenue)
                if p.rolling_average_revenue is not None
                else None
            ),
            "Partial Period": p.partial_period,
        }
        for p in points
    ])

    if not df.empty:

        df = df.sort_values("Date")

        st.plotly_chart(
            px.line(
                df,
                x="Date",
                y=["Revenue", "Rolling Average"],
                title=f"{frequency} Revenue Trend",
                markers=True,
                labels={"value": "Revenue (INR)"},
                hover_data=["Partial Period"],
            ),
            width="stretch",
        )

        c1, c2 = st.columns(2)

        with c1:
            st.plotly_chart(
                px.bar(
                    df,
                    x="Date",
                    y="Bills",
                    title=f"{frequency} Bill Count",
                    hover_data=["Partial Period"],
                ),
                width="stretch",
            )

        with c2:
            st.plotly_chart(
                px.line(
                    df,
                    x="Date",
                    y="Average Bill",
                    title="Average Bill Value",
                    markers=True,
                    hover_data=["Partial Period"],
                ),
                width="stretch",
            )

        if df["Partial Period"].any():
            st.caption(
                "Some periods are incomplete. Compare "
                "their totals with complete periods carefully."
            )

        with st.expander("View Trend Data"):
            st.dataframe(
                df,
                hide_index=True,
                width="stretch",
            )
    else:
        st.info("No trend data available.")

    st.divider()

    # Weekday performance
    st.subheader("Weekday Performance")
    st.caption("Average per calendar occurrence of each weekday.")

    weekday_df = pd.DataFrame([
        {
            "Weekday": row.weekday_name,
            "Average Revenue": float(
                row.average_revenue_per_observed_weekday
            ),
            "Average Bills": float(
                row.average_bill_count_per_observed_weekday
            ),
        }
        for row in sorted(
            trends.peak.weekday_patterns,
            key=lambda row: row.weekday,
        )
    ])

    if not weekday_df.empty:

        c1, c2 = st.columns(2)

        with c1:
            st.plotly_chart(
                px.bar(
                    weekday_df,
                    x="Weekday",
                    y="Average Revenue",
                    title="Average Revenue by Weekday",
                ),
                width="stretch",
            )

        with c2:
            st.plotly_chart(
                px.bar(
                    weekday_df,
                    x="Weekday",
                    y="Average Bills",
                    title="Average Bills by Weekday",
                ),
                width="stretch",
            )
    else:
        st.info("No weekday data available.")

    st.divider()

    # Hourly activity
    st.subheader("Hourly Billing Submissions")

    st.caption(
        "Based on Google Form submission time, "
        "not actual customer arrival time."
    )

    hourly = trends.peak.hourly

    if hourly.available and hourly.activity:

        hourly_df = pd.DataFrame([
            {
                "Hour": f"{row.hour:02d}:00",
                "Bills": row.bill_count,
            }
            for row in sorted(
                hourly.activity,
                key=lambda row: row.hour,
            )
        ])

        st.caption(
            f"Bills with timestamps: "
            f"{format_int(hourly.timestamp_coverage_count)}"
        )

        st.plotly_chart(
            px.bar(
                hourly_df,
                x="Hour",
                y="Bills",
                title="Bill Submissions by Hour",
            ),
            width="stretch",
        )
    else:
        st.info("Hourly data is unavailable.")


def page() -> None:
    from dashboard.pages._context import get_page_context

    config, filters = get_page_context()
    render_page(config, filters)


if __name__ == "__main__" or st.runtime.exists():
    page()
