
"""Branch comparison dashboard."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.components.filters import ActiveFilters
from dashboard.components.states import render_error_state
from dashboard.config import DashboardConfig
from dashboard.data_access import (
    get_active_branches,
    load_branch_comparison,
)
from dashboard.formatting import (
    format_inr,
    format_int,
    format_percent,
)


def render_page(
    config: DashboardConfig,
    filters: ActiveFilters,
) -> None:

    st.title("Branch Analytics")

    st.caption(
        f"Reporting period: "
        f"{filters.start_date} to {filters.end_date}"
    )

    # Retrieve registered branches
    try:
        branches = get_active_branches(config)
    except Exception as exc:
        render_error_state(exc)
        return

    if not branches:
        st.info("No branches are available.")
        return

    branch_names = {
        branch.branch_id: branch.branch_name
        for branch in branches
    }

    # Branch selection
    selected = st.multiselect(
        "Select branches to compare",
        options=list(branch_names),
        default=list(branch_names),
        format_func=lambda branch_id: branch_names[branch_id],
        key="comparison_branches",
    )

    if not selected:
        st.info("Select at least one branch.")
        return

    if len(selected) == 1:
        st.info(
            "Only one branch is selected. "
            "Select additional branches when available "
            "to compare their performance."
        )

    # Load existing backend analytics
    try:
        with st.spinner("Loading branch analytics..."):
            report = load_branch_comparison(
                config,
                tuple(selected),
                filters.start_date,
                filters.end_date,
                filters.granularity,
            )
    except Exception as exc:
        render_error_state(exc)
        return

    consolidated = report.consolidated

    if consolidated.available_branch_count == 0:
        st.warning(
            "No synchronized data is available "
            "for the selected branches."
        )
        return

    # Consolidated KPI cards
    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "Total Revenue",
        format_inr(consolidated.recorded_revenue),
    )

    c2.metric(
        "Total Bills",
        format_int(consolidated.bill_count),
    )

    c3.metric(
        "Average Bill Value",
        format_inr(consolidated.average_bill_value),
    )

    c4.metric(
        "Available Branches",
        f"{consolidated.available_branch_count}/"
        f"{consolidated.selected_branch_count}",
    )

    if (
        consolidated.available_branch_count
        < consolidated.selected_branch_count
    ):
        st.warning(
            "Totals exclude branches without "
            "available synchronized data."
        )

    st.divider()

    # Prepare branch comparison data
    rows = []

    for branch in report.branches:

        if not branch.freshness.available or branch.totals is None:
            st.warning(
                f"Data unavailable for "
                f"{branch_names.get(branch.branch_id, branch.branch_id)}"
            )
            continue

        totals = branch.totals

        rows.append({
            "Branch": branch_names.get(
                branch.branch_id,
                branch.branch_id,
            ),
            "Revenue": float(totals.recorded_revenue),
            "Bills": totals.bill_count,
            "Average Bill": (
                float(totals.average_bill_value)
                if totals.average_bill_value is not None
                else None
            ),
            "Contribution": (
                float(branch.contribution_percent)
                if branch.contribution_percent is not None
                else None
            ),
        })

    df = pd.DataFrame(rows)

    if df.empty:
        st.info("No branch comparison data available.")
        return

    df = df.sort_values(
        "Revenue",
        ascending=False,
    )

    # Revenue and bill comparison
    st.subheader("Branch Performance")

    c1, c2 = st.columns(2)


    with c1:
        revenue_df = df.copy()

        revenue_df["Revenue (Lakhs)"] = (
            revenue_df["Revenue"] / 100000
        )

        revenue_df["Formatted Revenue"] = (
            revenue_df["Revenue"].apply(format_inr)
        )

        fig = px.bar(
            revenue_df,
            x="Branch",
            y="Revenue (Lakhs)",
            color="Branch",
            title="Revenue by Branch",
            custom_data=["Formatted Revenue"],
            color_discrete_sequence=[
                "#0F766E",
                "#0284C7",
                "#D97706",
                "#475569",
                "#059669",
            ],
        )

        fig.update_yaxes(
            title_text="Revenue (₹ Lakhs)",
            ticksuffix="L",
            tickformat=",.1f",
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
        st.plotly_chart(
            px.bar(
                df,
                x="Branch",
                y="Bills",
                color="Branch",
                title="Bill Count by Branch",
            ),
            width="stretch",
        )

    # Revenue contribution
    c1, c2 = st.columns(2)

    with c1:
        if df["Revenue"].sum() > 0 and (df["Revenue"] >= 0).all():
            st.plotly_chart(
                px.pie(
                    df,
                    names="Branch",
                    values="Revenue",
                    hole=0.5,
                    title="Revenue Contribution",
                ),
                width="stretch",
            )
        else:
            st.info("Revenue contribution chart unavailable.")

    with c2:
        st.plotly_chart(
            px.bar(
                df,
                x="Branch",
                y="Average Bill",
                color="Branch",
                title="Average Bill Value by Branch",
                labels={"Average Bill": "Average Bill (INR)"},
            ),
            width="stretch",
        )

    # Branch summary table
    st.subheader("Branch Summary")

    summary_rows = []

    for branch in report.branches:

        if not branch.freshness.available or branch.totals is None:
            continue

        totals = branch.totals

        summary_rows.append({
            "Branch": branch_names.get(
                branch.branch_id,
                branch.branch_id,
            ),
            "Revenue": format_inr(totals.recorded_revenue),
            "Bills": format_int(totals.bill_count),
            "Average Bill": format_inr(
                totals.average_bill_value
            ),
            "Revenue Contribution": format_percent(
                branch.contribution_percent
            ),
            "Identified Customers": format_int(
                totals.distinct_pseudonymous_customer_count
            ),
        })

    st.dataframe(
        pd.DataFrame(summary_rows),
        hide_index=True,
        width="stretch",
    )

    st.caption(
        "Customer counts are branch-specific. "
        "They are not added together because the same "
        "customer may appear in multiple branches."
    )


def page() -> None:
    from dashboard.pages._context import get_page_context

    config, filters = get_page_context()
    render_page(config, filters)


if __name__ == "__main__" or st.runtime.exists():
    page()
