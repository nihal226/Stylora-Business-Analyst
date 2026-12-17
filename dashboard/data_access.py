"""Read-only, checkpoint-aware data access layer for the Streamlit dashboard."""

from __future__ import annotations

from datetime import date
from typing import Callable

import streamlit as st

from dashboard.config import DashboardConfig
from stylora_iq.analytics.filters import (
    AnalyticsFilters,
    BranchAnalyticsFilters,
    DateRange,
    Granularity,
)
from stylora_iq.analytics.schemas import (
    AnalyticsResponse,
    BranchComparisonAnalytics,
    BranchSummaryOption,
    DataFreshness,
    DataQualityAnalytics,
    SyncMonitoringStatus,
)
from stylora_iq.analytics.service import AnalyticsService


ServiceFactory = Callable[[str], AnalyticsService]


def get_service(config: DashboardConfig) -> tuple[AnalyticsService, str]:
    """Return an AnalyticsService and an isolation scope key."""
    custom_factory = st.session_state.get("_stylora_service_factory")
    if custom_factory is not None:
        scope = str(st.session_state.get("_stylora_cache_scope", "test"))
        return custom_factory(config.database_name), scope
    return AnalyticsService(database_name=config.database_name), f"local:{config.database_name}"


def _build_filters(
    branch_id: str,
    start_date: date,
    end_date: date,
    granularity: Granularity,
) -> AnalyticsFilters:
    return AnalyticsFilters(
        branch_id=branch_id,
        date_range=DateRange(start_date=start_date, end_date=end_date),
        granularity=granularity,
    )


def get_active_branches(config: DashboardConfig) -> tuple[BranchSummaryOption, ...]:
    service, _ = get_service(config)
    return service.list_branches()


def get_branch_freshness(config: DashboardConfig, branch_id: str) -> DataFreshness:
    service, _ = get_service(config)
    return service.get_freshness(branch_id)


def _checkpoint_key(freshness: DataFreshness) -> str:
    if not freshness.available or freshness.applied_sync_run_id is None:
        return "unavailable"
    return f"{freshness.applied_sync_run_id}:{freshness.applied_status}"


def _use_cache() -> bool:
    return st.session_state.get("_stylora_service_factory") is None


@st.cache_data(ttl=300, max_entries=128, show_spinner=False)
def _cached_overview(
    database_name: str,
    auth_scope: str,
    checkpoint: str,
    branch_id: str,
    start_date: date,
    end_date: date,
    granularity_value: str,
) -> AnalyticsResponse:
    _ = (auth_scope, checkpoint)
    service = AnalyticsService(database_name=database_name)
    return service.get_overview_report(
        _build_filters(branch_id, start_date, end_date, Granularity(granularity_value))
    )


@st.cache_data(ttl=300, max_entries=128, show_spinner=False)
def _cached_revenue(
    database_name: str,
    auth_scope: str,
    checkpoint: str,
    branch_id: str,
    start_date: date,
    end_date: date,
    granularity_value: str,
) -> AnalyticsResponse:
    _ = (auth_scope, checkpoint)
    service = AnalyticsService(database_name=database_name)
    return service.get_revenue_report(
        _build_filters(branch_id, start_date, end_date, Granularity(granularity_value))
    )


@st.cache_data(ttl=300, max_entries=128, show_spinner=False)
def _cached_customers(
    database_name: str,
    auth_scope: str,
    checkpoint: str,
    branch_id: str,
    start_date: date,
    end_date: date,
    granularity_value: str,
) -> AnalyticsResponse:
    _ = (auth_scope, checkpoint)
    service = AnalyticsService(database_name=database_name)
    return service.get_customer_report(
        _build_filters(branch_id, start_date, end_date, Granularity(granularity_value))
    )


@st.cache_data(ttl=300, max_entries=128, show_spinner=False)
def _cached_rfm(
    database_name: str,
    auth_scope: str,
    checkpoint: str,
    branch_id: str,
    start_date: date,
    end_date: date,
    granularity_value: str,
) -> AnalyticsResponse:
    _ = (auth_scope, checkpoint)
    service = AnalyticsService(database_name=database_name)
    return service.get_rfm_report(
        _build_filters(branch_id, start_date, end_date, Granularity(granularity_value))
    )


@st.cache_data(ttl=300, max_entries=128, show_spinner=False)
def _cached_services(
    database_name: str,
    auth_scope: str,
    checkpoint: str,
    branch_id: str,
    start_date: date,
    end_date: date,
    granularity_value: str,
) -> AnalyticsResponse:
    _ = (auth_scope, checkpoint)
    service = AnalyticsService(database_name=database_name)
    return service.get_service_report(
        _build_filters(branch_id, start_date, end_date, Granularity(granularity_value))
    )


@st.cache_data(ttl=300, max_entries=128, show_spinner=False)
def _cached_staff(
    database_name: str,
    auth_scope: str,
    checkpoint: str,
    branch_id: str,
    start_date: date,
    end_date: date,
    granularity_value: str,
) -> AnalyticsResponse:
    _ = (auth_scope, checkpoint)
    service = AnalyticsService(database_name=database_name)
    return service.get_staff_report(
        _build_filters(branch_id, start_date, end_date, Granularity(granularity_value))
    )


@st.cache_data(ttl=300, max_entries=128, show_spinner=False)
def _cached_payments(
    database_name: str,
    auth_scope: str,
    checkpoint: str,
    branch_id: str,
    start_date: date,
    end_date: date,
    granularity_value: str,
) -> AnalyticsResponse:
    _ = (auth_scope, checkpoint)
    service = AnalyticsService(database_name=database_name)
    return service.get_payment_report(
        _build_filters(branch_id, start_date, end_date, Granularity(granularity_value))
    )


@st.cache_data(ttl=300, max_entries=128, show_spinner=False)
def _cached_trends(
    database_name: str,
    auth_scope: str,
    checkpoint: str,
    branch_id: str,
    start_date: date,
    end_date: date,
    granularity_value: str,
) -> AnalyticsResponse:
    _ = (auth_scope, checkpoint)
    service = AnalyticsService(database_name=database_name)
    return service.get_trend_report(
        _build_filters(branch_id, start_date, end_date, Granularity(granularity_value))
    )


@st.cache_data(ttl=300, max_entries=128, show_spinner=False)
def _cached_branch_comparison(
    database_name: str,
    auth_scope: str,
    checkpoints: tuple[tuple[str, str], ...],
    branch_ids: tuple[str, ...],
    start_date: date,
    end_date: date,
    granularity_value: str,
) -> BranchComparisonAnalytics:
    _ = (auth_scope, checkpoints)
    service = AnalyticsService(database_name=database_name)
    return service.get_branch_comparison(
        BranchAnalyticsFilters(
            branch_ids=branch_ids,
            date_range=DateRange(start_date=start_date, end_date=end_date),
            granularity=Granularity(granularity_value),
        )
    )


@st.cache_data(ttl=300, max_entries=128, show_spinner=False)
def _cached_data_quality(
    database_name: str,
    auth_scope: str,
    observed_and_applied: str,
    branch_id: str,
    start_date: date,
    end_date: date,
) -> DataQualityAnalytics:
    _ = (auth_scope, observed_and_applied)
    service = AnalyticsService(database_name=database_name)
    return service.get_data_quality(branch_id, start_date, end_date)


def _fetch_scoped(
    config: DashboardConfig,
    branch_id: str,
    start_date: date,
    end_date: date,
    granularity: Granularity,
    *,
    cached_fn,
    direct_method: str,
) -> AnalyticsResponse:
    service, scope = get_service(config)
    if _use_cache():
        freshness = service.get_freshness(branch_id)
        return cached_fn(
            config.database_name,
            scope,
            _checkpoint_key(freshness),
            branch_id,
            start_date,
            end_date,
            granularity.value,
        )
    filters = _build_filters(branch_id, start_date, end_date, granularity)
    return getattr(service, direct_method)(filters)


def load_overview(config: DashboardConfig, branch_id: str, start_date: date, end_date: date, granularity: Granularity) -> AnalyticsResponse:
    return _fetch_scoped(
        config, branch_id, start_date, end_date, granularity,
        cached_fn=_cached_overview, direct_method="get_overview_report",
    )


def load_revenue(config: DashboardConfig, branch_id: str, start_date: date, end_date: date, granularity: Granularity) -> AnalyticsResponse:
    return _fetch_scoped(
        config, branch_id, start_date, end_date, granularity,
        cached_fn=_cached_revenue, direct_method="get_revenue_report",
    )


def load_customers(config: DashboardConfig, branch_id: str, start_date: date, end_date: date, granularity: Granularity) -> AnalyticsResponse:
    return _fetch_scoped(
        config, branch_id, start_date, end_date, granularity,
        cached_fn=_cached_customers, direct_method="get_customer_report",
    )


def load_rfm(config: DashboardConfig, branch_id: str, start_date: date, end_date: date, granularity: Granularity) -> AnalyticsResponse:
    return _fetch_scoped(
        config, branch_id, start_date, end_date, granularity,
        cached_fn=_cached_rfm, direct_method="get_rfm_report",
    )


def load_services(config: DashboardConfig, branch_id: str, start_date: date, end_date: date, granularity: Granularity) -> AnalyticsResponse:
    return _fetch_scoped(
        config, branch_id, start_date, end_date, granularity,
        cached_fn=_cached_services, direct_method="get_service_report",
    )


def load_staff(config: DashboardConfig, branch_id: str, start_date: date, end_date: date, granularity: Granularity) -> AnalyticsResponse:
    return _fetch_scoped(
        config, branch_id, start_date, end_date, granularity,
        cached_fn=_cached_staff, direct_method="get_staff_report",
    )


def load_payments(config: DashboardConfig, branch_id: str, start_date: date, end_date: date, granularity: Granularity) -> AnalyticsResponse:
    return _fetch_scoped(
        config, branch_id, start_date, end_date, granularity,
        cached_fn=_cached_payments, direct_method="get_payment_report",
    )


def load_trends(config: DashboardConfig, branch_id: str, start_date: date, end_date: date, granularity: Granularity) -> AnalyticsResponse:
    return _fetch_scoped(
        config, branch_id, start_date, end_date, granularity,
        cached_fn=_cached_trends, direct_method="get_trend_report",
    )


def load_branch_comparison(
    config: DashboardConfig,
    branch_ids: tuple[str, ...],
    start_date: date,
    end_date: date,
    granularity: Granularity,
) -> BranchComparisonAnalytics:
    service, scope = get_service(config)
    if _use_cache():
        checkpoints = tuple(
            (branch_id, _checkpoint_key(service.get_freshness(branch_id)))
            for branch_id in branch_ids
        )
        return _cached_branch_comparison(
            config.database_name,
            scope,
            checkpoints,
            branch_ids,
            start_date,
            end_date,
            granularity.value,
        )
    return service.get_branch_comparison(
        BranchAnalyticsFilters(
            branch_ids=branch_ids,
            date_range=DateRange(start_date=start_date, end_date=end_date),
            granularity=granularity,
        )
    )


def load_data_quality(
    config: DashboardConfig,
    branch_id: str,
    start_date: date,
    end_date: date,
) -> DataQualityAnalytics:
    service, scope = get_service(config)
    if _use_cache():
        sync_status = service.get_sync_monitoring_status(branch_id)
        key_token = f"{sync_status.latest_observed_sync_run_id}:{sync_status.latest_applied_sync_run_id}:{sync_status.last_attempt_id}:{sync_status.pending_candidates}"
        return _cached_data_quality(
            config.database_name,
            scope,
            key_token,
            branch_id,
            start_date,
            end_date,
        )
    return service.get_data_quality(branch_id, start_date, end_date)


def load_sync_status(config: DashboardConfig, branch_id: str) -> SyncMonitoringStatus:
    service, _ = get_service(config)
    return service.get_sync_monitoring_status(branch_id)


def load_full_report(
    config: DashboardConfig,
    branch_id: str,
    start_date: date,
    end_date: date,
    granularity: Granularity,
) -> AnalyticsResponse:
    service, _ = get_service(config)
    return service.get_report(_build_filters(branch_id, start_date, end_date, granularity))


def clear_analytics_cache() -> None:
    st.cache_data.clear()
