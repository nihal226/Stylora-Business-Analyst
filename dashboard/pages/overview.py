"""Phase 4B — Executive Overview dashboard page."""

from __future__ import annotations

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
from dashboard.data_access import load_data_quality, load_overview
from dashboard.formatting import format_inr, format_int, format_percent
from stylora_iq.analytics.errors import AnalyticsError


def render_page(config: DashboardConfig, filters: ActiveFilters) -> None:
    st.title("Executive Overview")
    st.caption(
        f"Scope: **{filters.branch_id}** | Period: **{filters.start_date.isoformat()}** to **{filters.end_date.isoformat()}** "
        "| All monetary figures represent recorded bill amounts (not profit or expenses)."
    )

    try:
        with st.spinner("Loading executive overview..."):
            report = load_overview(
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
    if not report.freshness.available or report.totals is None:
        render_unavailable_metric("Executive Overview", report.freshness.reason_code)
        return

    totals = report.totals
    revenue = report.revenue
    customers = report.customers
    trends = report.trends
    services = report.services

    bill_growth_pct = None
    if trends and trends.period_changes:
        for change in trends.period_changes:
            if change.metric == "bill_count":
                bill_growth_pct = change.percentage_change
                break

    rev_growth_delta = (
        format_percent(revenue.comparison.percentage_growth, signed=True)
        if revenue and revenue.comparison.percentage_growth is not None
        else None
    )
    bill_growth_delta = (
        format_percent(bill_growth_pct, signed=True)
        if bill_growth_pct is not None
        else None
    )

    render_kpi_row([
        {
            "label": "Recorded Revenue",
            "value": format_inr(totals.recorded_revenue),
            "delta": rev_growth_delta,
            "help_text": metric_help("recorded_revenue"),
            "subtitle": "Gross active bills; not profit",
        },
        {
            "label": "Total Bills",
            "value": format_int(totals.bill_count),
            "delta": bill_growth_delta,
            "help_text": metric_help("bill_count"),
            "subtitle": "One bill = one transaction row",
        },
        {
            "label": "Average Bill Value",
            "value": format_inr(totals.average_bill_value),
            "help_text": metric_help("average_bill_value"),
        },
        {
            "label": "Identified Customers",
            "value": format_int(totals.distinct_pseudonymous_customer_count),
            "help_text": metric_help("distinct_pseudonymous_customer_count"),
            "subtitle": f"Coverage: {format_percent(totals.customer_identity_coverage_percent)}",
        },
    ])

    repeat_count = customers.overview.repeat_customer_count if customers else 0
    single_count = customers.overview.single_bill_customer_count if customers else 0
    repeat_rate = customers.overview.repeat_customer_rate if customers else None
    render_kpi_row([
        {
            "label": "MTD Recorded Revenue",
            "value": format_inr(revenue.mtd_revenue if revenue else None),
            "help_text": metric_help("mtd_revenue"),
        },
        {
            "label": "YTD Recorded Revenue",
            "value": format_inr(revenue.ytd_revenue if revenue else None),
            "help_text": metric_help("ytd_revenue"),
        },
        {
            "label": "Repeat Customers",
            "value": format_int(repeat_count),
            "help_text": metric_help("repeat_customer_count"),
            "subtitle": f"Repeat rate: {format_percent(repeat_rate)}",
        },
        {
            "label": "Single-Bill Customers",
            "value": format_int(single_count),
            "help_text": "Identified customers with exactly 1 recorded bill in the selected period.",
            "subtitle": f"Identified bills: {format_int(totals.identified_customer_bill_count)}",
        },
    ])

    if totals.bill_count == 0:
        render_empty_state(
            "No Active Bills in Selected Period",
            "The applied checkpoint is valid, and zero active bills match the chosen branch and date range.",
        )
        return

    st.divider()
    col_left, col_right = st.columns((3, 2))
    with col_left:
        monthly_points = trends.monthly if trends else ()
        if monthly_points:
            trend_df = pd.DataFrame([
                {
                    "Month": pt.period_start.strftime("%Y-%m"),
                    "Recorded Revenue (INR)": float(pt.recorded_revenue),
                    "Bill Count": pt.bill_count,
                    "Formatted Revenue": format_inr(pt.recorded_revenue),
                }
                for pt in monthly_points
            ])
            st.plotly_chart(
                line_area_chart(
                    trend_df,
                    x="Month",
                    y="Recorded Revenue (INR)",
                    title="Monthly Recorded Revenue Trend",
                    y_title="INR",
                ),
                width="stretch",
            )
        else:
            render_empty_state("Monthly Trend", "No monthly trend points available.")

    with col_right:
        if revenue and revenue.payment_breakdown:
            pay_df = pd.DataFrame([
                {
                    "Category": row.category,
                    "Recorded Revenue (INR)": float(row.recorded_revenue),
                    "Bills": row.bill_count,
                }
                for row in revenue.payment_breakdown
            ])
            st.plotly_chart(
                donut_chart(
                    pay_df,
                    names="Category",
                    values="Recorded Revenue (INR)",
                    title="Payment Mode Distribution (Revenue)",
                ),
                width="stretch",
            )
        else:
            render_empty_state("Payment Breakdown", "No payment distribution rows available.")

    sec_col, cust_col = st.columns(2)
    with sec_col:
        if revenue and revenue.section_breakdown:
            sec_df = pd.DataFrame([
                {
                    "Section": row.category,
                    "Recorded Revenue (INR)": float(row.recorded_revenue),
                    "Bills": row.bill_count,
                }
                for row in revenue.section_breakdown
            ])
            st.plotly_chart(
                bar_chart(
                    sec_df,
                    x="Section",
                    y="Recorded Revenue (INR)",
                    title="Salon-Section Recorded Revenue Breakdown",
                    y_title="INR",
                ),
                width="stretch",
            )
    with cust_col:
        split_df = pd.DataFrame([
            {"Segment": "Repeat Customers (2+ bills)", "Customers": repeat_count},
            {"Segment": "Single-Bill Customers (1 bill)", "Customers": single_count},
        ])
        st.plotly_chart(
            donut_chart(
                split_df,
                names="Segment",
                values="Customers",
                title="Repeat vs. Single-Bill Identified Customers",
            ),
            width="stretch",
        )

    st.subheader("Top Service Labels & Operational Summary")
    svc_col, dq_col = st.columns(2)
    with svc_col:
        if services and services.popularity:
            svc_df = pd.DataFrame([
                {
                    "Rank": row.rank,
                    "Service Label": row.label,
                    "Occurrences": row.occurrence_count,
                    "Distinct Bills": row.distinct_bill_count,
                    "% of Bills": format_percent(row.bill_percentage),
                }
                for row in services.popularity[:10]
            ])
            st.caption(
                "Service counts track occurrences and distinct bills; service revenue is never allocated or summed across services."
            )
            render_table(svc_df, key="overview_top_services")
        else:
            render_empty_state("Service Labels", "No service occurrence rows in selected period.")

    with dq_col:
        try:
            dq = load_data_quality(config, filters.branch_id, filters.start_date, filters.end_date)
            dq_rows = pd.DataFrame([
                {"Measure": "Eligible Active Bills", "Value": format_int(dq.coverage.eligible_transaction_count)},
                {"Measure": "Distinct Affected Bills (Applied Run)", "Value": format_int(dq.coverage.affected_transaction_count)},
                {"Measure": "Affected Bill Percentage", "Value": format_percent(dq.coverage.affected_percentage)},
                {"Measure": "Rejected Rows (Observed Run)", "Value": format_int(dq.observed_snapshot.rejected_row_count)},
                {"Measure": "Quarantined Future Rows (Observed Run)", "Value": format_int(dq.observed_snapshot.quarantined_row_count)},
                {"Measure": "Pending Reconciliation Reviews", "Value": format_int(dq.synchronization.pending_reconciliation_review_count)},
            ])
            st.caption("Data quality summary (applied & observed snapshots; excludes historical cumulative duplicates).")
            render_table(dq_rows, key="overview_dq_summary")
        except (AnalyticsError, Exception) as exc:
            render_error_state(exc)


def page() -> None:
    from dashboard.pages._context import get_page_context

    config, filters = get_page_context()
    render_page(config, filters)


if __name__ == "__main__" or st.runtime.exists():
    page()
