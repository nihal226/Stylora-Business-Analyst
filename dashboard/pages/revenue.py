"""Phase 4B — Revenue and Financial Analytics page."""

from __future__ import annotations

from decimal import Decimal

import pandas as pd
import streamlit as st

from dashboard.components.charts import bar_chart, donut_chart, line_area_chart
from dashboard.components.filters import ActiveFilters
from dashboard.components.kpi import metric_help, render_kpi_row
from dashboard.components.states import (
    render_empty_state,
    render_error_state,
    render_freshness_banner,
    render_unavailable_metric,
)
from dashboard.components.tables import render_table
from dashboard.config import DashboardConfig
from dashboard.data_access import load_revenue
from dashboard.formatting import format_inr, format_int, format_percent
from stylora_iq.analytics.errors import AnalyticsError


def render_page(config: DashboardConfig, filters: ActiveFilters) -> None:
    st.title("Revenue & Financial Analytics")
    st.caption(
        f"Branch: **{filters.branch_id}** | Granularity: **{filters.granularity.value.title()}** "
        "| Figures represent gross recorded bill revenue in INR; profit, margins, and bank settlements are not inferred."
    )

    try:
        with st.spinner("Loading revenue analytics..."):
            report = load_revenue(
                config,
                filters.branch_id,
                filters.start_date,
                filters.end_date,
                filters.granularity,
            )
    except (AnalyticsError, Exception) as exc:
        render_error_state(exc)
        return

    render_freshness_banner(
        report.freshness,
        branch_id=filters.branch_id,
        business_timezone=report.business_timezone,
    )
    if not report.freshness.available or report.totals is None or report.revenue is None:
        render_unavailable_metric("Revenue Analytics", report.freshness.reason_code)
        return

    totals = report.totals
    revenue = report.revenue
    comp = revenue.comparison
    unidentified_revenue = totals.recorded_revenue - totals.identified_customer_revenue
    unidentified_bills = totals.bill_count - totals.identified_customer_bill_count

    growth_pct = format_percent(comp.percentage_growth, signed=True)
    render_kpi_row([
        {
            "label": "Recorded Revenue",
            "value": format_inr(totals.recorded_revenue),
            "delta": growth_pct if comp.percentage_growth is not None else None,
            "help_text": metric_help("recorded_revenue"),
        },
        {
            "label": "Bill Count",
            "value": format_int(totals.bill_count),
            "help_text": metric_help("bill_count"),
        },
        {
            "label": "Average Bill Value",
            "value": format_inr(totals.average_bill_value),
            "help_text": metric_help("average_bill_value"),
        },
        {
            "label": "Average Daily Revenue",
            "value": format_inr(revenue.average_daily_revenue),
            "help_text": metric_help("average_daily_revenue"),
            "subtitle": "Denominator: inclusive calendar days",
        },
    ])

    render_kpi_row([
        {
            "label": "MTD Revenue",
            "value": format_inr(revenue.mtd_revenue),
            "help_text": metric_help("mtd_revenue"),
        },
        {
            "label": "YTD Revenue",
            "value": format_inr(revenue.ytd_revenue),
            "help_text": metric_help("ytd_revenue"),
        },
        {
            "label": "Previous Comparable Period",
            "value": format_inr(comp.previous_revenue),
            "help_text": metric_help("previous_period_revenue"),
            "subtitle": f"{comp.previous_period.start_date} to {comp.previous_period.end_date_exclusive} (excl.)",
        },
        {
            "label": "Absolute / % Growth",
            "value": format_inr(comp.absolute_growth),
            "help_text": metric_help("revenue_percentage_growth"),
            "subtitle": f"% growth: {growth_pct}",
        },
    ])

    render_kpi_row([
        {
            "label": "Identified-Customer Revenue",
            "value": format_inr(totals.identified_customer_revenue),
            "help_text": metric_help("identified_customer_revenue"),
            "subtitle": f"{format_int(totals.identified_customer_bill_count)} bills | Avg: {format_inr(totals.identified_customer_average_spending)}",
        },
        {
            "label": "Unidentified-Customer Revenue",
            "value": format_inr(unidentified_revenue),
            "help_text": "Active bills without a pseudonymous customer ID remain in revenue totals.",
            "subtitle": f"{format_int(unidentified_bills)} bills",
        },
        {
            "label": "Best Reporting Day",
            "value": format_inr(revenue.best_reporting_day.recorded_revenue) if revenue.best_reporting_day else "Unavailable",
            "help_text": metric_help("best_reporting_day"),
            "subtitle": (
                f"{revenue.best_reporting_day.transaction_date} ({revenue.best_reporting_day.bill_count} bills)"
                if revenue.best_reporting_day
                else "No active bill days"
            ),
        },
        {
            "label": "Worst Reporting Day",
            "value": format_inr(revenue.worst_reporting_day.recorded_revenue) if revenue.worst_reporting_day else "Unavailable",
            "help_text": metric_help("worst_reporting_day"),
            "subtitle": (
                f"{revenue.worst_reporting_day.transaction_date} ({revenue.worst_reporting_day.bill_count} bills)"
                if revenue.worst_reporting_day
                else "No active bill days"
            ),
        },
    ])

    if totals.bill_count == 0:
        render_empty_state(
            "No Active Revenue in Range",
            "Valid checkpoint found, with zero active bills matching the requested range.",
        )
        return

    st.divider()
    bucket_rows = [
        {
            "Period Start": b.period.start_date.isoformat(),
            "Period End (Excl.)": b.period.end_date_exclusive.isoformat(),
            "Bills": b.totals.bill_count,
            "Recorded Revenue": format_inr(b.totals.recorded_revenue),
            "Revenue (INR)": float(b.totals.recorded_revenue),
            "Average Bill": format_inr(b.totals.average_bill_value),
            "Identified Coverage": format_percent(b.totals.customer_identity_coverage_percent),
        }
        for b in report.buckets
    ]
    if bucket_rows:
        buckets_df = pd.DataFrame(bucket_rows)
        chart_col, comp_col = st.columns((3, 2))
        with chart_col:
            st.plotly_chart(
                line_area_chart(
                    buckets_df,
                    x="Period Start",
                    y="Revenue (INR)",
                    title=f"Recorded Revenue by {filters.granularity.value.title()} Bucket",
                    y_title="INR",
                ),
                width="stretch",
            )
        with comp_col:
            comp_df = pd.DataFrame([
                {"Window": "Previous Period", "Recorded Revenue (INR)": float(comp.previous_revenue)},
                {"Window": "Current Period", "Recorded Revenue (INR)": float(comp.current_revenue)},
            ])
            st.plotly_chart(
                bar_chart(
                    comp_df,
                    x="Window",
                    y="Recorded Revenue (INR)",
                    title="Current vs. Previous Comparable Period",
                    y_title="INR",
                ),
                width="stretch",
            )

        st.subheader("Period Breakdown Table")
        render_table(
            buckets_df.drop(columns=["Revenue (INR)"]),
            page_size=24,
            key="revenue_buckets_table",
        )

    st.subheader("Revenue Breakdown & Spending Trends")
    pay_col, sec_col = st.columns(2)
    with pay_col:
        if revenue.payment_breakdown:
            pay_df = pd.DataFrame([
                {
                    "Payment Category": row.category,
                    "Bills": row.bill_count,
                    "Recorded Revenue": format_inr(row.recorded_revenue),
                    "Revenue (INR)": float(row.recorded_revenue),
                    "Average Bill": format_inr(row.average_bill_value),
                }
                for row in revenue.payment_breakdown
            ])
            st.plotly_chart(
                donut_chart(pay_df, names="Payment Category", values="Revenue (INR)", title="Revenue by Payment Mode"),
                width="stretch",
            )
            render_table(pay_df.drop(columns=["Revenue (INR)"]), key="revenue_payment_table")
        else:
            render_empty_state("Payment Breakdown", "No payment rows available.")


    with sec_col:

        if (
            filters.branch_id == "PKPLY"
            and revenue.section_breakdown
        ):
            sec_df = pd.DataFrame([
                {
                    "Salon Section": row.category,
                    "Bills": row.bill_count,
                    "Recorded Revenue": format_inr(
                        row.recorded_revenue
                    ),
                    "Revenue (Lakhs)": (
                        float(row.recorded_revenue) / 100000
                    ),
                    "Average Bill": format_inr(
                        row.average_bill_value
                    ),
                }
                for row in revenue.section_breakdown
            ])

            fig = bar_chart(
                sec_df,
                x="Salon Section",
                y="Revenue (Lakhs)",
                title="Revenue by Salon Section",
                y_title="Revenue (₹ Lakhs)",
            )

            fig.update_yaxes(ticksuffix="L")

            st.plotly_chart(fig, width="stretch")

            render_table(
                sec_df.drop(columns=["Revenue (Lakhs)"]),
                key="revenue_section_table",
            )

        elif report.buckets:

            avg_df = pd.DataFrame([
                {
                    "Period": bucket.period.start_date.isoformat(),
                    "Average Bill Value": (
                        float(bucket.totals.average_bill_value)
                        if bucket.totals.average_bill_value is not None
                        else None
                    ),
                }
                for bucket in report.buckets
            ])

            fig = line_area_chart(
                avg_df,
                x="Period",
                y="Average Bill Value",
                title="Average Bill Value by Period",
                y_title="Average Bill Value (₹)",
                area=False,
            )

            fig.update_traces(
                line_color="#0284C7",
                mode="lines+markers",
                connectgaps=False,
            )

            fig.update_yaxes(
                tickprefix="₹",
                tickformat=",.0f",
            )

            st.plotly_chart(fig, width="stretch")

        else:
            st.info("No breakdown data available.")


def page() -> None:
    from dashboard.pages._context import get_page_context

    config, filters = get_page_context()
    render_page(config, filters)


if __name__ == "__main__" or st.runtime.exists():
    page()
