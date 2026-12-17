"""Global sidebar branch, date-range, preset, and granularity filters."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import streamlit as st

from dashboard.config import (
    DATE_PRESETS,
    DashboardConfig,
    GRANULARITY_OPTIONS,
    resolve_date_preset,
)
from dashboard.data_access import clear_analytics_cache
from stylora_iq.analytics.filters import Granularity
from stylora_iq.analytics.schemas import BranchSummaryOption


@dataclass(frozen=True)
class ActiveFilters:
    branch_id: str
    selected_branches: tuple[str, ...]
    start_date: date
    end_date: date
    granularity: Granularity
    date_preset: str
    business_timezone: str
    currency_code: str


def render_sidebar_filters(
    branches: tuple[BranchSummaryOption, ...],
    config: DashboardConfig,
) -> ActiveFilters:
    branch_ids = tuple(b.branch_id for b in branches) or (config.default_branch_id,)
    branch_map = {b.branch_id: b for b in branches}

    if "branch_id" not in st.session_state or st.session_state["branch_id"] not in branch_ids:
        st.session_state["branch_id"] = (
            config.default_branch_id if config.default_branch_id in branch_ids else branch_ids[0]
        )
    if "date_preset" not in st.session_state:
        st.session_state["date_preset"] = DATE_PRESETS[0]
    today = config.today_business_date()
    if "start_date" not in st.session_state or "end_date" not in st.session_state:
        default_start, default_end = resolve_date_preset(
            st.session_state["date_preset"],
            reference_date=today,
            min_date=config.data_start_date,
        )
        st.session_state["start_date"] = default_start
        st.session_state["end_date"] = default_end
    if "granularity_label" not in st.session_state:
        st.session_state["granularity_label"] = "Monthly"
    if "selected_branches" not in st.session_state:
        st.session_state["selected_branches"] = list(branch_ids)

    with st.sidebar:
        st.markdown("### Reporting Scope")
        branch_id = st.selectbox(
            "Branch",
            options=branch_ids,
            key="branch_id",
            help="Pilot branch scope. All metrics remain strictly isolated by branch.",
        )

        preset = st.selectbox(
            "Date Preset",
            options=DATE_PRESETS,
            key="date_preset",
        )
        preset_changed = st.session_state.get("_last_date_preset") != preset
        if preset != "Custom" and (preset_changed or "start_date_input" not in st.session_state):
            preset_start, preset_end = resolve_date_preset(
                preset,
                reference_date=today,
                min_date=config.data_start_date,
            )
            st.session_state["start_date"] = preset_start
            st.session_state["end_date"] = preset_end
            st.session_state["start_date_input"] = preset_start
            st.session_state["end_date_input"] = preset_end
        st.session_state["_last_date_preset"] = preset

        if "start_date_input" not in st.session_state:
            st.session_state["start_date_input"] = st.session_state["start_date"]
        if "end_date_input" not in st.session_state:
            st.session_state["end_date_input"] = st.session_state["end_date"]

        date_cols = st.columns(2)
        with date_cols[0]:
            start_date = st.date_input(
                "Start Date",
                min_value=config.data_start_date,
                max_value=today,
                key="start_date_input",
            )
        with date_cols[1]:
            end_date = st.date_input(
                "End Date",
                min_value=config.data_start_date,
                max_value=today,
                key="end_date_input",
            )

        if isinstance(start_date, date) and isinstance(end_date, date):
            if start_date > end_date:
                st.warning("Start date cannot follow end date; clamping to start date.")
                end_date = start_date
            st.session_state["start_date"] = start_date
            st.session_state["end_date"] = end_date

        granularity_labels = tuple(GRANULARITY_OPTIONS.keys())
        granularity_label = st.selectbox(
            "Granularity",
            options=granularity_labels,
            key="granularity_label",
        )
        granularity = GRANULARITY_OPTIONS[granularity_label]

        if len(branch_ids) > 1:
            selected_branches_list = st.multiselect(
                "Comparison Branches",
                options=list(branch_ids),
                default=[b for b in st.session_state["selected_branches"] if b in branch_ids] or list(branch_ids),
                key="selected_branches",
            )
            selected_branches = tuple(selected_branches_list) if selected_branches_list else (branch_id,)
        else:
            selected_branches = (branch_id,)

        if st.button("Refresh Cached Data", width="stretch"):
            clear_analytics_cache()
            st.rerun()

        st.divider()
        st.caption(
            "Read-only pilot analytics (`2026-01-01+`, `Asia/Kolkata`). "
            "Continuous sync is disabled."
        )

    active_branch = branch_map.get(branch_id)
    return ActiveFilters(
        branch_id=branch_id,
        selected_branches=selected_branches,
        start_date=st.session_state["start_date"],
        end_date=st.session_state["end_date"],
        granularity=granularity,
        date_preset=preset,
        business_timezone=active_branch.business_timezone if active_branch else config.business_timezone,
        currency_code=active_branch.currency_code if active_branch else "INR",
    )
