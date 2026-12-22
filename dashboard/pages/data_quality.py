
"""Data quality dashboard."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.components.filters import ActiveFilters
from dashboard.components.states import render_error_state
from dashboard.config import DashboardConfig
from dashboard.data_access import (
    load_data_quality,
    get_active_branches,
)
from dashboard.formatting import format_int, format_percent


def render_all_branch_data_quality(
    config: DashboardConfig,
    filters: ActiveFilters,
) -> None:

    rows = []
    unavailable = []

    try:
        with st.spinner("Checking all branch data quality..."):

            branches = get_active_branches(config)

            for branch in branches:

                try:
                    report = load_data_quality(
                        config,
                        branch.branch_id,
                        filters.start_date,
                        filters.end_date,
                    )

                    coverage = report.coverage
                    observed = report.observed_snapshot

                    if not coverage.available:
                        unavailable.append(branch.branch_id)
                        continue

                    rows.append({
                        "Branch": branch.branch_id,
                        "Eligible Bills": (
                            coverage.eligible_transaction_count
                        ),
                        "Affected Bills": (
                            coverage.affected_transaction_count
                        ),
                        "Affected (%)": (
                            float(coverage.affected_percentage)
                            if coverage.affected_percentage is not None
                            else None
                        ),
                        "Missing Section": (
                            coverage.missing_section_count
                        ),
                        "Missing Staff": (
                            coverage.missing_staff_count
                        ),
                        "Missing Service": (
                            coverage.missing_service_bill_count
                        ),
                        "Unmapped Payment": (
                            coverage.unmapped_payment_count
                        ),
                        "Zero Value Bills": (
                            coverage.zero_value_bill_count
                        ),
                        "Rejected Rows": (
                            observed.rejected_row_count
                            if observed.sync_run_id is not None
                            else None
                        ),
                        "Quarantined Rows": (
                            observed.quarantined_row_count
                            if observed.sync_run_id is not None
                            else None
                        ),
                    })

                except Exception:
                    unavailable.append(branch.branch_id)

    except Exception as exc:
        render_error_state(exc)
        return

    if unavailable:
        st.warning(
            "Data quality unavailable for: "
            + ", ".join(unavailable)
        )

    if not rows:
        st.info("No branch data quality information available.")
        return

    df = pd.DataFrame(rows)

    total_bills = int(df["Eligible Bills"].sum())
    affected_bills = int(df["Affected Bills"].sum())

    affected_percentage = (
        affected_bills / total_bills * 100
        if total_bills > 0
        else None
    )

    st.subheader("Consolidated Data Quality")

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "Eligible Bills",
        format_int(total_bills),
    )

    c2.metric(
        "Affected Bills",
        format_int(affected_bills),
    )

    c3.metric(
        "Affected Percentage",
        (
            f"{affected_percentage:.2f}%"
            if affected_percentage is not None
            else "Unavailable"
        ),
    )

    c4.metric(
        "Reporting Branches",
        f"{len(rows)}/{len(branches)}",
    )

    st.caption(
        "Quality issues do not necessarily mean "
        "that bills are invalid."
    )

    st.divider()
    st.subheader("Data Quality by Branch")

    chart_df = df.sort_values(
        "Affected (%)",
        ascending=False,
    )

    fig = px.bar(
        chart_df,
        x="Branch",
        y="Affected (%)",
        color="Branch",
        text_auto=".2f",
        title="Percentage of Bills with Quality Issues",
        custom_data=["Affected Bills", "Eligible Bills"],
    )

    fig.update_yaxes(
        title_text="Affected Bills (%)",
        ticksuffix="%",
        range=[0, 100],
    )

    fig.update_traces(
        hovertemplate=(
            "%{x}<br>"
            "Affected: %{y:.2f}%<br>"
            "Affected Bills: %{customdata[0]:,}<br>"
            "Eligible Bills: %{customdata[1]:,}"
            "<extra></extra>"
        )
    )

    fig.update_layout(showlegend=False)

    st.plotly_chart(fig, width="stretch")

    st.subheader("Branch Quality Summary")

    st.dataframe(
        df,
        hide_index=True,
        width="stretch",
        column_config={
            "Affected (%)": st.column_config.NumberColumn(
                format="%.2f%%",
            ),
        },
    )

    st.caption(
        "Bill quality metrics follow the selected date range. "
        "Rejected and quarantined rows refer to each branch's "
        "latest observed synchronization snapshot."
    )

    st.info(
        "Some branches do not capture salon section information. "
        "Missing section counts may reflect differences in "
        "source sheet structure rather than invalid bills."
    )

def render_page(
    config: DashboardConfig,
    filters: ActiveFilters,
) -> None:

    st.title("Data Quality")

    scope = st.radio(
        "Reporting Scope",
        options=["All Branches", "Selected Branch"],
        horizontal=True,
        key="quality_reporting_scope",
    )

    if scope == "All Branches":
        st.caption(
            f"All Branches | "
            f"{filters.start_date} to {filters.end_date}"
        )

        render_all_branch_data_quality(
            config,
            filters,
        )
        return


    st.caption(
        f"Branch: {filters.branch_id} | "
        f"{filters.start_date} to {filters.end_date}"
    )

    try:
        with st.spinner("Checking data quality..."):
            report = load_data_quality(
                config,
                filters.branch_id,
                filters.start_date,
                filters.end_date,
            )
    except Exception as exc:
        render_error_state(exc)
        return

    coverage = report.coverage
    observed = report.observed_snapshot

    if not coverage.available:
        st.warning("Data quality information is unavailable.")
        return

    # Selected-period quality metrics
    st.subheader("Data Quality Overview")

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Total Eligible Bills",
        format_int(coverage.eligible_transaction_count),
    )

    c2.metric(
        "Bills with Quality Issues",
        format_int(coverage.affected_transaction_count),
    )

    c3.metric(
        "Affected Percentage",
        format_percent(coverage.affected_percentage),
    )

    st.caption(
        "A quality issue does not necessarily mean "
        "that a bill is invalid."
    )

    st.divider()

    # Missing information
    st.subheader("Missing Information")

    missing_df = pd.DataFrame([
        {
            "Category": "Missing Salon Section",
            "Bills": coverage.missing_section_count,
        },
        {
            "Category": "Missing Staff",
            "Bills": coverage.missing_staff_count,
        },
        {
            "Category": "Missing Service",
            "Bills": coverage.missing_service_bill_count,
        },
        {
            "Category": "Zero Value Bills",
            "Bills": coverage.zero_value_bill_count,
        },
    ])

    st.plotly_chart(
        px.bar(
            missing_df,
            x="Bills",
            y="Category",
            orientation="h",
            text_auto=True,
            title="Missing or Unusual Bill Information",
        ),
        width="stretch",
    )

    st.divider()

    # Unmapped categories
    st.subheader("Unmapped Categories")

    unmapped_df = pd.DataFrame([
        {
            "Category": "Salon Section",
            "Bills": coverage.unmapped_section_count,
        },
        {
            "Category": "Payment Mode",
            "Bills": coverage.unmapped_payment_count,
        },
        {
            "Category": "Service",
            "Bills": coverage.unmapped_service_count,
        },
        {
            "Category": "Staff",
            "Bills": coverage.unmapped_staff_count,
        },
    ])

    st.dataframe(
        unmapped_df,
        hide_index=True,
        width="stretch",
    )

    st.caption(
        "Unmapped values may be valid source labels "
        "that have not yet been assigned to an "
        "approved catalogue."
    )

    st.divider()

    # Latest observed synchronization
    st.subheader("Latest Observed Data Snapshot")

    st.caption(
        "These metrics describe the latest observed "
        "sync snapshot, not just the selected date range."
    )

    if observed.sync_run_id is not None:

        c1, c2, c3 = st.columns(3)

        c1.metric(
            "Quality Issue Observations",
            format_int(observed.issue_count),
        )

        c2.metric(
            "Rejected Rows",
            format_int(observed.rejected_row_count),
        )

        c3.metric(
            "Quarantined Rows",
            format_int(observed.quarantined_row_count),
        )

    else:
        st.info("No observed synchronization available.")

    st.caption(
        "A single bill can have multiple quality issues. "
        "Issue counts should not be interpreted as "
        "unique bill counts."
    )


def page() -> None:
    from dashboard.pages._context import get_page_context

    config, filters = get_page_context()
    render_page(config, filters)


if __name__ == "__main__" or st.runtime.exists():
    page()
