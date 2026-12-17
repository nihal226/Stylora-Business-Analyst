"""Phase 4D — Staff Analytics page."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components.charts import bar_chart, grouped_bar_chart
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
from dashboard.data_access import load_staff
from dashboard.formatting import format_inr, format_int, format_percent
from stylora_iq.analytics.errors import AnalyticsError


def render_page(config: DashboardConfig, filters: ActiveFilters) -> None:
    st.title("Staff-Associated Analytics")
    st.caption(
        "Attribution reflects one staff identifier per bill (`staff_*` pseudonymous key). "
        "Metrics do not measure employee productivity, working hours, salary, commissions, or individual service execution."
    )

    try:
        with st.spinner("Loading staff analytics..."):
            report = load_staff(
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
    if not report.freshness.available or report.staff is None:
        render_unavailable_metric("Staff Analytics", report.freshness.reason_code)
        return

    staff = report.staff
    total_associated_bills = sum(s.bill_count for s in staff.summaries)
    total_associated_rev = sum((s.recorded_revenue for s in staff.summaries), start=report.totals.recorded_revenue * 0 if report.totals else 0)

    render_kpi_row([
        {
            "label": "Observed Staff Identifiers",
            "value": format_int(len(staff.summaries)),
            "help_text": "Distinct staff keys observed on active bills; not a current headcount.",
        },
        {
            "label": "Staff-Associated Bills",
            "value": format_int(total_associated_bills),
            "help_text": metric_help("staff_associated_bill_count"),
            "subtitle": f"Coverage: {format_percent(staff.label_coverage_percent)}",
        },
        {
            "label": "Staff-Associated Revenue",
            "value": format_inr(total_associated_rev),
            "help_text": metric_help("staff_associated_revenue"),
        },
        {
            "label": "Missing / Unmapped Staff Bills",
            "value": f"{format_int(staff.missing_staff_bill_count)} / {format_int(staff.unmapped_staff_bill_count)}",
            "help_text": metric_help("staff_label_coverage_percent"),
        },
    ])

    if not staff.summaries:
        render_empty_state(
            "No Staff-Associated Bills in Range",
            "Valid checkpoint found, with zero staff-associated active bills in the selected period.",
        )
        return

    st.divider()
    sum_df = pd.DataFrame([
        {
            "Staff ID": s.staff_id,
            "Associated Bills": s.bill_count,
            "Associated Revenue": format_inr(s.recorded_revenue),
            "Revenue (INR)": float(s.recorded_revenue),
            "Average Bill": format_inr(s.average_bill_value),
            "Distinct Identified Customers": s.distinct_customer_count,
        }
        for s in sorted(staff.summaries, key=lambda row: (-row.recorded_revenue, row.staff_id))
    ])

    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(
            bar_chart(
                sum_df.head(15),
                x="Staff ID",
                y="Revenue (INR)",
                title="Top 15 Staff Keys by Associated Recorded Revenue",
                y_title="INR",
            ),
            width="stretch",
        )
    with c2:
        if staff.status_breakdown:
            st_df = pd.DataFrame([
                {
                    "Attribution Status": row.category,
                    "Bills": row.bill_count,
                    "Recorded Revenue": format_inr(row.recorded_revenue),
                    "Revenue (INR)": float(row.recorded_revenue),
                    "Average Bill": format_inr(row.average_bill_value),
                }
                for row in staff.status_breakdown
            ])
            st.plotly_chart(
                bar_chart(st_df, x="Attribution Status", y="Bills", title="Staff Attribution Status", y_title="Bills"),
                width="stretch",
            )

    st.subheader("Staff-Associated Summary Table")
    render_table(
        sum_df.drop(columns=["Revenue (INR)"]),
        search_column="Staff ID",
        page_size=25,
        key="staff_summary_table",
    )

    t_col, s_col = st.columns(2)
    with t_col:
        st.subheader("Staff-Associated Period Trends")
        if staff.period_trends:
            pt_df = pd.DataFrame([
                {
                    "Period Start": row.period_start.isoformat(),
                    "Staff ID": row.staff_id,
                    "Bills": row.bill_count,
                    "Recorded Revenue": format_inr(row.recorded_revenue),
                    "Revenue (INR)": float(row.recorded_revenue),
                }
                for row in staff.period_trends
            ])
            top_staff = set(sum_df.head(5)["Staff ID"].tolist())
            top_pt_df = pt_df[pt_df["Staff ID"].isin(top_staff)]
            if not top_pt_df.empty:
                st.plotly_chart(
                    grouped_bar_chart(
                        top_pt_df,
                        x="Period Start",
                        y="Revenue (INR)",
                        color="Staff ID",
                        title="Top 5 Staff Keys — Period Revenue Trend",
                        y_title="INR",
                    ),
                    width="stretch",
                )
            render_table(pt_df.drop(columns=["Revenue (INR)"]), search_column="Staff ID", page_size=20, key="staff_trends_table")
        else:
            render_empty_state("Staff Trends", "No staff period trends available.")

    with s_col:
        st.subheader("Staff Service Associations")
        if staff.service_demand:
            sd_df = pd.DataFrame([
                {
                    "Staff ID": row.staff_id,
                    "Service": row.service,
                    "Occurrences": row.occurrence_count,
                    "Distinct Bills": row.distinct_bill_count,
                }
                for row in staff.service_demand
            ])
            render_table(sd_df, search_column="Staff ID", page_size=20, key="staff_services_table")
        else:
            render_empty_state("Staff Service Associations", "No staff-service links available.")


def page() -> None:
    from dashboard.pages._context import get_page_context

    config, filters = get_page_context()
    render_page(config, filters)


if __name__ == "__main__" or st.runtime.exists():
    page()
