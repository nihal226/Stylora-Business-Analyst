"""Freshness, loading, empty, unavailable, and sanitized error UI states."""

from __future__ import annotations

import streamlit as st

from dashboard.formatting import format_duration_seconds, format_timestamp
from stylora_iq.analytics.errors import AnalyticsError
from stylora_iq.analytics.schemas import DataFreshness


def render_freshness_banner(
    freshness: DataFreshness | None,
    *,
    branch_id: str,
    business_timezone: str = "Asia/Kolkata",
) -> None:
    if freshness is None or not freshness.available:
        reason = freshness.reason_code if freshness else "applied_checkpoint_unavailable"
        st.warning(
            f"Applied data snapshot unavailable for branch **{branch_id}** (`{reason}`). "
            "Metrics cannot be computed until a valid applied checkpoint exists.",
        )
        return
    run_short = str(freshness.applied_sync_run_id)[:8] if freshness.applied_sync_run_id else "n/a"
    applied_str = format_timestamp(freshness.applied_at, timezone_name=business_timezone)
    age_str = format_duration_seconds(freshness.age_seconds)
    st.caption(
        f"Branch: **{branch_id}** | Applied checkpoint: `{run_short}` ({freshness.applied_status}) "
        f"| Applied at: **{applied_str}** | Snapshot age: **{age_str}** | Read-only mode"
    )


def render_unavailable_metric(label: str, reason_code: str | None = None) -> None:
    reason = f" (`{reason_code}`)" if reason_code else ""
    st.info(f"**{label}** is currently unavailable{reason}. This is distinct from a zero value.")


def render_empty_state(title: str, description: str) -> None:
    st.info(f"**{title}** — {description}")


def render_error_state(error: Exception) -> None:
    if isinstance(error, AnalyticsError):
        st.error(
            f"Analytics request could not be completed (`{error.error_code}`). "
            "Verify filter bounds and local PostgreSQL availability."
        )
        return
    st.error(
        f"Unable to load dashboard section ({type(error).__name__}). "
        "Detailed diagnostics are suppressed to protect credentials and source data."
    )


def render_loading_placeholder(label: str = "Loading analytics from PostgreSQL...") -> None:
    st.caption(label)
