
"""Synchronization status dashboard."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components.filters import ActiveFilters
from dashboard.components.states import (
    render_error_state,
    render_freshness_banner,
)
from dashboard.config import DashboardConfig
from dashboard.data_access import (
    load_sync_status,
    get_branch_freshness,
)
from dashboard.formatting import format_int


def render_page(
    config: DashboardConfig,
    filters: ActiveFilters,
) -> None:

    st.title("Sync Status")

    st.caption(
        f"Branch: {filters.branch_id} | "
        "Synchronization status is independent of date filters."
    )

    # Retrieve synchronization information
    try:
        with st.spinner("Loading synchronization status..."):
            status = load_sync_status(
                config,
                filters.branch_id,
            )

            freshness = get_branch_freshness(
                config,
                filters.branch_id,
            )

    except Exception as exc:
        render_error_state(exc)
        return

    render_freshness_banner(
        freshness,
        branch_id=filters.branch_id,
        business_timezone="Asia/Kolkata",
    )

    # Synchronization overview
    st.subheader("Synchronization Overview")

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Last Attempt",
        status.attempt_status or "Unavailable",
    )

    c2.metric(
        "Applied Status",
        status.applied_status or "Unavailable",
    )

    c3.metric(
        "Pending Reviews",
        format_int(status.pending_candidates),
    )

    if status.applied_finished_at is not None:
        st.write(
            "**Last Applied Synchronization:**",
            status.applied_finished_at,
        )
    else:
        st.warning("No applied synchronization available.")

    if status.attempt_finished_at is not None:
        st.write(
            "**Last Sync Attempt:**",
            status.attempt_finished_at,
        )

    if status.error_code:
        st.warning(
            f"Latest synchronization error: {status.error_code}"
        )

    st.divider()

    # Latest attempt statistics
    st.subheader("Latest Synchronization Attempt")

    if status.last_attempt_id is not None:

        c1, c2, c3 = st.columns(3)

        c1.metric(
            "Rows Observed",
            format_int(status.rows_observed),
        )

        c2.metric(
            "Rows Accepted",
            format_int(status.rows_accepted),
        )

        c3.metric(
            "Rows Inserted",
            format_int(status.rows_inserted),
        )

        c1, c2, c3 = st.columns(3)

        c1.metric(
            "Rows Unchanged",
            format_int(status.rows_unchanged),
        )

        c2.metric(
            "Rows Rejected",
            format_int(status.rows_rejected),
        )

        c3.metric(
            "Rows Quarantined",
            format_int(status.rows_quarantined),
        )

        details = pd.DataFrame([
            {
                "Metric": "Rows Corrected",
                "Value": status.rows_corrected,
            },
            {
                "Metric": "Rows Pending Review",
                "Value": status.rows_pending_review,
            },
            {
                "Metric": "Retry Count",
                "Value": status.retry_count,
            },
        ])

        st.dataframe(
            details,
            hide_index=True,
            width="stretch",
        )

        st.caption(
            "These figures describe the latest sync attempt, "
            "not the total historical database contents."
        )

    else:
        st.info("No synchronization attempts recorded.")

    st.divider()

    # Scheduler configuration
    st.subheader("Automatic Synchronization")

    if status.scheduler_enabled:
        st.info(
            "Automatic synchronization is configured as enabled. "
            "This does not confirm that the scheduler is running."
        )
    else:
        st.info(
            "Automatic synchronization is disabled. "
            "Scheduled synchronization will be enabled "
            "in Phase 5."
        )

    st.caption(
        "This page is read-only and does not trigger "
        "Google Sheets synchronization or modify the database."
    )

    if st.button("Refresh Status"):
        st.rerun()


def page() -> None:
    from dashboard.pages._context import get_page_context

    config, filters = get_page_context()
    render_page(config, filters)


if __name__ == "__main__" or st.runtime.exists():
    page()
