"""STYLORA IQ — Localhost-only Streamlit Business Intelligence Dashboard."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

# Ensure project root and backend/src are importable regardless of working directory.
_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_BACKEND_SRC = _PROJECT_ROOT / "backend" / "src"
for _path in (str(_PROJECT_ROOT), str(_BACKEND_SRC)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from dashboard.components.filters import render_sidebar_filters
from dashboard.components.states import render_error_state
from dashboard.config import DashboardConfig
from dashboard.data_access import get_active_branches
from stylora_iq.analytics.errors import AnalyticsError


_CUSTOM_CSS = """
<style>
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2.5rem;
    }
    [data-testid="stMetric"] {
        border: 1px solid rgba(148, 163, 184, 0.28);
        border-radius: 10px;
        padding: 0.75rem 0.9rem;
        background-color: rgba(148, 163, 184, 0.04);
    }
    [data-testid="stMetricValue"] {
        font-variant-numeric: tabular-nums;
    }
    @media print {
        [data-testid="stSidebar"],
        header[data-testid="stHeader"],
        .no-print {
            display: none !important;
        }
        .block-container {
            padding-top: 0.5rem !important;
            max-width: 100% !important;
        }
    }
</style>
"""


def _page_if_exists(rel_path: str, *, title: str, icon: str, url_path: str, default: bool = False):
    full_path = _PROJECT_ROOT / "dashboard" / rel_path
    if not full_path.is_file():
        return None
    return st.Page(rel_path, title=title, icon=icon, url_path=url_path, default=default)


def _build_navigation() -> dict[str, list]:
    """Return grouped Streamlit st.Page definitions for all implemented views."""
    groups_spec = [
        (
            "Executive & Financial",
            [
                ("pages/overview.py", "Executive Overview", ":material/dashboard:", "overview", True),
                ("pages/revenue.py", "Revenue Analytics", ":material/payments:", "revenue", False),
            ],
        ),
        (
            "Customers & Segments",
            [
                ("pages/customers.py", "Customer Intelligence", ":material/groups:", "customers", False),
                ("pages/rfm.py", "RFM Segmentation", ":material/loyalty:", "rfm", False),
            ],
        ),
        (
            "Operations & Dimensions",
            [
                ("pages/services.py", "Service Analytics", ":material/content_cut:", "services", False),
                ("pages/staff.py", "Staff Analytics", ":material/badge:", "staff", False),
                ("pages/payments.py", "Payment Analytics", ":material/credit_card:", "payments", False),
            ],
        ),
            (
        "Trends & Branches",
        [
            ("pages/trends.py", "Business Trends", ":material/monitoring:", "trends", False),
            ("pages/branches.py", "Branch Analytics", ":material/storefront:", "branches", False),
        ],
    ),
    (
    "Artificial Intelligence",
    [
        (
            "pages/ai_analyst.py",
            "AI Business Analyst",
            ":material/psychology:",
            "ai-analyst",
            False,
        ),
    ],
),
        (
            "Governance & Reports",
            [
                ("pages/data_quality.py", "Data Quality", ":material/verified:", "data-quality", False),
                ("pages/sync_status.py", "Sync Status", ":material/sync:", "sync-status", False),
                ("pages/reports.py", "Aggregate Reports", ":material/download:", "reports", False),
            ],
        ),
    ]
    pages: dict[str, list] = {}
    for group_name, entries in groups_spec:
        group_pages = []
        for rel_path, title, icon, url_path, default in entries:
            page_obj = _page_if_exists(rel_path, title=title, icon=icon, url_path=url_path, default=default)
            if page_obj is not None:
                group_pages.append(page_obj)
        if group_pages:
            pages[group_name] = group_pages
    return pages


def _foundation_landing_page() -> None:
    st.title("STYLORA IQ")
    st.caption("Localhost-only salon business intelligence foundation")
    st.info("Navigation shell and filters are initialized. Analytics pages load as modules are registered.")


def main() -> None:
    st.set_page_config(
        page_title="STYLORA IQ — Business Intelligence",
        page_icon=":material/analytics:",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.markdown(_CUSTOM_CSS, unsafe_allow_html=True)

    config = st.session_state.get("_stylora_dashboard_config") or DashboardConfig.from_environment()
    st.session_state["_active_config"] = config

    with st.sidebar:
        st.markdown(f"## {config.app_title}")
        st.caption(config.app_subtitle)

    try:
        branches = get_active_branches(config)
    except (AnalyticsError, Exception) as exc:
        render_error_state(exc)
        return

    filters = render_sidebar_filters(branches, config)
    st.session_state["_active_filters"] = filters

    nav_groups = _build_navigation()
    if not nav_groups:
        _foundation_landing_page()
        return

    current_page = st.navigation(nav_groups)
    current_page.run()


if __name__ == "__main__" or st.runtime.exists():
    main()
