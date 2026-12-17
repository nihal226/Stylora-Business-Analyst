"""Shared page-context helpers for multipage Streamlit views."""

from __future__ import annotations

import streamlit as st

from dashboard.components.filters import ActiveFilters
from dashboard.config import DashboardConfig
from stylora_iq.analytics.filters import Granularity


def get_page_context() -> tuple[DashboardConfig, ActiveFilters]:
    config = st.session_state.get("_active_config") or DashboardConfig.from_environment()
    filters = st.session_state.get("_active_filters")
    if filters is None:
        today = config.today_business_date()
        filters = ActiveFilters(
            branch_id=config.default_branch_id,
            selected_branches=(config.default_branch_id,),
            start_date=config.data_start_date,
            end_date=today,
            granularity=Granularity.MONTHLY,
            date_preset="All Pilot (2026+)",
            business_timezone=config.business_timezone,
            currency_code="INR",
        )
    return config, filters
