
"""Synchronization status dashboard."""

from __future__ import annotations
from stylora_iq.config import Settings
from stylora_iq.scheduler import run_one_time, log_result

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
    clear_analytics_cache,
)
from dashboard.formatting import format_int


def trigger_manual_sync(branch_id: str) -> None:
    """Run synchronization using the existing backend."""

    try:
        settings = Settings.from_environment()

        if settings.branch_id != branch_id:
            st.warning(
                "Synchronization is not configured for this branch."
            )
            return

        with st.spinner(
            "Synchronizing Google Sheets with PostgreSQL..."
        ):
            result = run_one_time(
                settings,
                interactive_auth=False,
            )

            log_result(result)

        if result.status in {"succeeded", "no_change"}:
            clear_analytics_cache()

            st.session_state["_sync_success_message"] = (
                f"Synchronization completed: {result.status}. "
                f"New bills: {result.inserted:,}. "
                f"Unchanged bills: {result.unchanged:,}."
            )

            st.rerun()

        else:
            st.warning(
                "Synchronization did not complete successfully. "
                "Check the synchronization status."
            )

    except Exception:
        st.error(
            "Synchronization could not be completed. "
            "Check the network connection, OAuth authorization "
            "and synchronization status."
        )

def render_page(
    config: DashboardConfig,
    filters: ActiveFilters,
) -> None:

    st.title("Sync Status")
    message = st.session_state.pop(
    "_sync_success_message",
    None,
)

    if message:
        st.success(message)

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

    # Scheduler configuration
    st.subheader("Synchronization Controls")

    try:
        settings = Settings.from_environment()
        interval_hours = settings.sync_interval_seconds / 3600

        c1, c2 = st.columns(2)

        c1.metric(
            "Automatic Sync Interval",
            f"{interval_hours:g} hours",
        )

        c2.metric(
            "Startup Synchronization",
            "Enabled via launcher",
        )

    except Exception:
        st.warning(
            "Synchronization configuration unavailable."
        )

    st.caption(
        "When launched through run_app.py, the scheduler "
        "synchronizes on startup and repeats at the "
        "configured interval while running."
    )

    st.divider()

    c1, c2 = st.columns(2)

    with c1:
        if st.button(
            "Sync Now",
            type="primary",
            width="stretch",
        ):
            trigger_manual_sync(filters.branch_id)

    with c2:
        if st.button(
            "Refresh Status",
            width="stretch",
        ):
            clear_analytics_cache()
            st.rerun()

    st.caption(
        "Sync Now reads Google Sheets and updates the "
        "local PostgreSQL database. "
        "The original Google Sheet is never modified."
    )


def page() -> None:
    from dashboard.pages._context import get_page_context

    config, filters = get_page_context()
    render_page(config, filters)


if __name__ == "__main__" or st.runtime.exists():
    page()
