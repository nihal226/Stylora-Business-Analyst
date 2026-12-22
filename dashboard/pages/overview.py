"""Phase 4B — Executive Overview dashboard page."""

from __future__ import annotations

import pandas as pd
import streamlit as st
from decimal import Decimal
from datetime import timedelta
import plotly.express as px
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
from dashboard.data_access import (
    get_active_branches,
    load_branch_comparison,
    load_data_quality,
    load_overview,
    load_revenue,
)
from dashboard.formatting import format_inr, format_int, format_percent
from stylora_iq.analytics.errors import AnalyticsError


def render_consolidated_trends(
    config: DashboardConfig,
    filters: ActiveFilters,
    branch_ids: tuple[str, ...],
    expected_revenue: Decimal,
    expected_bills: int,
) -> None:

    combined = {}
    unavailable_branches = []

    try:
        with st.spinner("Loading consolidated trends..."):

            for branch_id in branch_ids:

                report = load_revenue(
                    config,
                    branch_id,
                    filters.start_date,
                    filters.end_date,
                    filters.granularity,
                )

                if not report.freshness.available:
                    unavailable_branches.append(branch_id)
                    continue

                for bucket in report.buckets:

                    key = (
                        bucket.period.start_date,
                        bucket.period.end_date_exclusive,
                    )

                    if key not in combined:
                        combined[key] = {
                            "revenue": Decimal("0.00"),
                            "bills": 0,
                        }

                    combined[key]["revenue"] += (
                        bucket.totals.recorded_revenue
                    )

                    combined[key]["bills"] += (
                        bucket.totals.bill_count
                    )

    except Exception as exc:
        render_error_state(exc)
        return

    if unavailable_branches:
        st.warning(
            "Trend data unavailable for: "
            + ", ".join(unavailable_branches)
        )

    if not combined:
        st.info("No consolidated trend data available.")
        return

    total_revenue = sum(
        (row["revenue"] for row in combined.values()),
        Decimal("0.00"),
    )

    total_bills = sum(
        row["bills"] for row in combined.values()
    )

    if (
        total_revenue != expected_revenue
        or total_bills != expected_bills
    ):
        st.warning(
            "Trend totals do not match the overview KPIs. "
            "Refresh the dashboard and try again."
        )
        return

    rows = []

    for (start, end), values in sorted(combined.items()):

        rows.append({
            "Period Start": start,
            "Period End": end - timedelta(days=1),
            "Revenue (Lakhs)": float(
                values["revenue"] / Decimal("100000")
            ),
            "Formatted Revenue": format_inr(
                values["revenue"]
            ),
            "Bills": values["bills"],
        })

    trend_df = pd.DataFrame(rows)

    st.divider()
    st.subheader("Consolidated Business Trends")

    granularity = filters.granularity.value.title()

    st.caption(
        f"{granularity} trends across available branches."
    )

    revenue_fig = px.line(
        trend_df,
        x="Period Start",
        y="Revenue (Lakhs)",
        markers=True,
        title=f"{granularity} Revenue Trend",
        custom_data=["Formatted Revenue", "Period End"],
    )

    revenue_fig.update_yaxes(
        title_text="Revenue (₹ Lakhs)",
        ticksuffix="L",
    )

    revenue_fig.update_traces(
        line_color="#0F766E",
        hovertemplate=(
            "From: %{x|%d %b %Y}<br>"
            "To: %{customdata[1]}<br>"
            "Revenue: %{customdata[0]}"
            "<extra></extra>"
        ),
    )

    st.plotly_chart(revenue_fig, width="stretch")

    bills_fig = px.line(
        trend_df,
        x="Period Start",
        y="Bills",
        markers=True,
        title=f"{granularity} Bill Count Trend",
    )

    bills_fig.update_traces(
        line_color="#0284C7",
    )

    bills_fig.update_yaxes(
        title_text="Number of Bills",
        tickformat=",d",
    )

    st.plotly_chart(bills_fig, width="stretch")

def render_consolidated_overview(
    config: DashboardConfig,
    filters: ActiveFilters,
) -> None:

    try:
        with st.spinner("Loading consolidated overview..."):
            branches = get_active_branches(config)

            if not branches:
                st.info("No active branches available.")
                return

            branch_ids = tuple(
                branch.branch_id for branch in branches
            )

            report = load_branch_comparison(
                config,
                branch_ids,
                filters.start_date,
                filters.end_date,
                filters.granularity,
            )

    except Exception as exc:
        render_error_state(exc)
        return

    totals = report.consolidated

    if totals.available_branch_count == 0:
        st.warning("No synchronized branch data available.")
        return

    render_kpi_row([
        {
            "label": "Total Recorded Revenue",
            "value": format_inr(totals.recorded_revenue),
        },
        {
            "label": "Total Bills",
            "value": format_int(totals.bill_count),
        },
        {
            "label": "Average Bill Value",
            "value": format_inr(totals.average_bill_value),
        },
        {
            "label": "Available Branches",
            "value": (
                f"{totals.available_branch_count}/"
                f"{totals.selected_branch_count}"
            ),
        },
    ])

    if (
        totals.available_branch_count
        < totals.selected_branch_count
    ):
        st.warning(
            "Consolidated totals exclude branches "
            "without synchronized data."
        )

    st.caption(
        "Revenue represents recorded bill amounts, not profit. "
        "Customer counts remain branch-specific."
    )

    st.divider()
    st.subheader("Branch Performance")

    branch_df = pd.DataFrame([
        {
            "Branch": row.branch_id,
            "Revenue": float(row.recorded_revenue),
            "Bills": row.bill_count,
            "Contribution (%)": float(row.contribution_percent),
            "Formatted Revenue": format_inr(row.recorded_revenue),
        }
        for row in totals.contributions
    ])

    if branch_df.empty:
        st.info("No branch performance data available.")
        return

    branch_df = branch_df.sort_values(
        "Revenue",
        ascending=False,
    )

    branch_df["Revenue (Lakhs)"] = (
        branch_df["Revenue"] / 100000
    )

    c1, c2 = st.columns(2)

    with c1:
        fig = px.bar(
            branch_df,
            x="Branch",
            y="Revenue (Lakhs)",
            color="Branch",
            title="Revenue by Branch",
            custom_data=["Formatted Revenue"],
        )

        fig.update_yaxes(
            title_text="Revenue (₹ Lakhs)",
            ticksuffix="L",
        )

        fig.update_traces(
            hovertemplate=(
                "%{x}<br>"
                "Revenue: %{customdata[0]}"
                "<extra></extra>"
            )
        )

        fig.update_layout(showlegend=False)

        st.plotly_chart(fig, width="stretch")

    with c2:
        if branch_df["Revenue"].sum() > 0:
            fig = px.pie(
                branch_df,
                names="Branch",
                values="Revenue",
                title="Revenue Contribution",
                hole=0.45,
                custom_data=["Formatted Revenue"],
            )

            fig.update_traces(
                textposition="inside",
                textinfo="percent+label",
                hovertemplate=(
                    "%{label}<br>"
                    "Revenue: %{customdata[0]}<br>"
                    "Contribution: %{percent}"
                    "<extra></extra>"
                ),
            )


            st.plotly_chart(fig, width="stretch")
        else:
            st.info("No revenue contribution to display.")

    render_consolidated_trends(
        config=config,
        filters=filters,
        branch_ids=branch_ids,
        expected_revenue=totals.recorded_revenue,
        expected_bills=totals.bill_count,
    )



def render_page(config: DashboardConfig, filters: ActiveFilters) -> None:
    st.title("Executive Overview")
    reporting_scope = st.radio(
    "Reporting Scope",
    options=["All Branches", "Selected Branch"],
    horizontal=True,
    key="overview_reporting_scope",
)

    if reporting_scope == "All Branches":
        st.caption(
            f"Reporting period: {filters.start_date} "
            f"to {filters.end_date}"
        )

        render_consolidated_overview(config, filters)
        return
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

        if (
            filters.branch_id == "PKPLY"
            and revenue
            and revenue.section_breakdown
        ):
            sec_df = pd.DataFrame([
                {
                    "Section": row.category,
                    "Recorded Revenue (Lakhs)": (
                        float(row.recorded_revenue) / 100000
                    ),
                    "Bills": row.bill_count,
                }
                for row in revenue.section_breakdown
            ])

            fig = bar_chart(
                sec_df,
                x="Section",
                y="Recorded Revenue (Lakhs)",
                title="Salon-Section Recorded Revenue Breakdown",
                y_title="Revenue (₹ Lakhs)",
            )

            fig.update_yaxes(ticksuffix="L")

            st.plotly_chart(fig, width="stretch")

        elif monthly_points:

            bills_df = pd.DataFrame([
                {
                    "Month": pt.period_start.strftime("%Y-%m"),
                    "Bill Count": pt.bill_count,
                }
                for pt in monthly_points
            ])

            fig = line_area_chart(
                bills_df,
                x="Month",
                y="Bill Count",
                title="Monthly Bill Count Trend",
                y_title="Number of Bills",
                area=False,
            )

            fig.update_traces(
                line_color="#0284C7",
                mode="lines+markers",
            )

            fig.update_yaxes(tickformat=",d")

            st.plotly_chart(fig, width="stretch")

        else:
            st.info("No monthly bill count data available.")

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
