
"""Data quality dashboard."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.components.filters import ActiveFilters
from dashboard.components.states import render_error_state
from dashboard.config import DashboardConfig
from dashboard.data_access import load_data_quality
from dashboard.formatting import format_int, format_percent


def render_page(
    config: DashboardConfig,
    filters: ActiveFilters,
) -> None:

    st.title("Data Quality")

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
