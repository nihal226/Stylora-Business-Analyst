"""Phase 4C — Customer Intelligence and Retention page."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components.charts import bar_chart, cohort_heatmap, donut_chart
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
from dashboard.data_access import load_customers
from dashboard.formatting import format_decimal_value, format_inr, format_int, format_percent
from stylora_iq.analytics.errors import AnalyticsError


def render_page(config: DashboardConfig, filters: ActiveFilters) -> None:
    st.title("Customer Intelligence & Retention")
    st.caption(
        "Pseudonymous branch-scoped customer analytics. "
        "Available history begins 2026-01-01: 'first-observed' reflects observed history (not first-ever salon visit), "
        "and repeat counts measure recorded bills (not necessarily distinct physical visits)."
    )

    try:
        with st.spinner("Loading customer analytics..."):
            report = load_customers(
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
    if not report.freshness.available or report.customers is None:
        render_unavailable_metric("Customer Analytics", report.freshness.reason_code)
        return

    cust = report.customers
    ov = cust.overview
    act = cust.activity
    freq = cust.frequency
    ret = cust.retention

    render_kpi_row([
        {
            "label": "Distinct Identified Customers",
            "value": format_int(ov.distinct_identified_customers),
            "help_text": metric_help("distinct_identified_customers"),
            "subtitle": f"Coverage: {format_percent(ov.identification_coverage_percent)}",
        },
        {
            "label": "Identified / Unidentified Bills",
            "value": f"{format_int(ov.identified_bill_count)} / {format_int(ov.unidentified_bill_count)}",
            "help_text": metric_help("identified_customer_bill_count"),
            "subtitle": f"Identified rev: {format_inr(ov.identified_revenue)}",
        },
        {
            "label": "Repeat vs. Single-Bill Customers",
            "value": f"{format_int(ov.repeat_customer_count)} / {format_int(ov.single_bill_customer_count)}",
            "help_text": metric_help("repeat_customer_count"),
            "subtitle": f"Repeat rate: {format_percent(ov.repeat_customer_rate)}",
        },
        {
            "label": "First-Observed / Returning",
            "value": f"{format_int(act.first_observed_customer_count)} / {format_int(act.returning_customer_count)}",
            "help_text": metric_help("first_observed_customer_count"),
            "subtitle": f"Avg spend: {format_inr(ov.average_spending_per_identified_customer)}",
        },
    ])

    render_kpi_row([
        {
            "label": "Period Retention Rate",
            "value": format_percent(ret.period_retention_rate),
            "help_text": metric_help("period_retention_rate"),
            "subtitle": f"Retained {format_int(ret.retained_customer_count)} of {format_int(ret.previous_period_customer_count)} prior",
        },
        {
            "label": "Returning Customer Share",
            "value": format_percent(ret.returning_customer_rate),
            "help_text": metric_help("returning_customer_count"),
        },
        {
            "label": "Median / Avg Recency (Days)",
            "value": f"{format_decimal_value(freq.median_recency_days)} / {format_decimal_value(freq.average_recency_days)}",
            "help_text": metric_help("customer_recency_days"),
        },
        {
            "label": "Median / Avg Inter-Bill Interval",
            "value": f"{format_decimal_value(freq.median_interval_days)} / {format_decimal_value(freq.average_interval_days)}",
            "help_text": "Calendar days between distinct active bill dates across observed history.",
            "subtitle": f"Observed intervals: {format_int(freq.interval_count)}",
        },
    ])

    if ov.distinct_identified_customers == 0:
        render_empty_state(
            "No Identified Customers in Range",
            "Valid checkpoint found, with zero identified-customer bills in the selected period.",
        )
        return

    st.divider()
    col_left, col_right = st.columns(2)
    with col_left:
        if freq.frequency_distribution:
            freq_df = pd.DataFrame([
                {"Recorded Bills": f"{b.bill_count} bill(s)", "Customers": b.customer_count}
                for b in freq.frequency_distribution
            ])
            st.plotly_chart(
                bar_chart(
                    freq_df,
                    x="Recorded Bills",
                    y="Customers",
                    title="Recorded Bill-Frequency Distribution",
                    y_title="Customers",
                ),
                width="stretch",
            )
    with col_right:
        if act.category_breakdown:
            cat_df = pd.DataFrame([
                {
                    "Activity Group": "First Observed" if c.category == "first_observed" else "Returning",
                    "Customers": c.customer_count,
                    "Bills": c.bill_count,
                    "Recorded Revenue": format_inr(c.recorded_revenue),
                    "Revenue (INR)": float(c.recorded_revenue),
                }
                for c in act.category_breakdown
            ])
            st.plotly_chart(
                donut_chart(
                    cat_df,
                    names="Activity Group",
                    values="Customers",
                    title="First-Observed vs. Returning Customers",
                ),
                width="stretch",
            )

    st.subheader("Activity Window Classification")
    thresholds = cust.classification.thresholds
    counts = cust.classification.counts
    class_df = pd.DataFrame([
        {"Classification": f"Recent (<= {thresholds.recent_days}d)", "Customers": counts.recent_count},
        {"Classification": f"At Risk ({thresholds.recent_days + 1}–{thresholds.inactive_days}d)", "Customers": counts.at_risk_count},
        {"Classification": f"Inactive ({thresholds.inactive_days + 1}–{thresholds.dormant_days}d)", "Customers": counts.inactive_count},
        {"Classification": f"Dormant (> {thresholds.dormant_days}d)", "Customers": counts.dormant_count},
    ])
    cls_col, tbl_col = st.columns((3, 2))
    with cls_col:
        st.plotly_chart(
            bar_chart(class_df, x="Classification", y="Customers", title="Historical Activity Recency Tiers", y_title="Customers"),
            width="stretch",
        )
    with tbl_col:
        st.caption("Configurable recency buckets do not imply confirmed permanent churn.")
        render_table(class_df, key="customer_classification_table")

    st.subheader("Monthly Cohort Retention Matrix")
    if cust.cohorts:
        all_months = sorted({cell.period_month for cohort in cust.cohorts for cell in cohort.cells})
        matrix_rows = []
        table_rows = []
        for cohort in cust.cohorts:
            cell_map = {cell.period_month: cell for cell in cohort.cells}
            z_row = []
            t_row = {
                "Cohort Month": cohort.cohort_month.strftime("%Y-%m"),
                "Cohort Size": cohort.cohort_size,
            }
            for month in all_months:
                cell = cell_map.get(month)
                col_name = month.strftime("%Y-%m")
                if cell is None or not cell.available or cell.retention_rate is None:
                    z_row.append(None)
                    t_row[col_name] = "Unavailable"
                else:
                    z_row.append(float(cell.retention_rate))
                    t_row[col_name] = f"{format_percent(cell.retention_rate)} ({cell.returning_customer_count})"
            matrix_rows.append(z_row)
            table_rows.append(t_row)

        matrix_df = pd.DataFrame(
            matrix_rows,
            index=[c.cohort_month.strftime("%Y-%m") for c in cust.cohorts],
            columns=[m.strftime("%Y-%m") for m in all_months],
        )
        st.plotly_chart(
            cohort_heatmap(matrix_df, title="Cohort Retention Rate (%) — Future Cells Marked Unavailable"),
            width="stretch",
        )
        render_table(pd.DataFrame(table_rows), key="customer_cohort_table")
    else:
        render_empty_state("Cohort Retention", "No cohort data available for the selected history window.")


def page() -> None:
    from dashboard.pages._context import get_page_context

    config, filters = get_page_context()
    render_page(config, filters)


if __name__ == "__main__" or st.runtime.exists():
    page()
