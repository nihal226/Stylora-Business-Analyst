"""Phase 4D — Service Analytics page."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components.charts import bar_chart, grouped_bar_chart
from dashboard.components.filters import ActiveFilters
from dashboard.components.kpi import metric_help, render_kpi_row
from dashboard.components.states import (
    render_empty_state,
    render_error_state,
    render_freshness_banner,
    render_unavailable_metric,
)
from dashboard.components.tables import render_table
from dashboard.config import DashboardConfig
from dashboard.data_access import load_services
from dashboard.formatting import format_int, format_percent
from stylora_iq.analytics.errors import AnalyticsError


def render_page(config: DashboardConfig, filters: ActiveFilters) -> None:
    st.title("Service Analytics")
    st.caption(
        "Service occurrences and distinct-bill counts only. Bill revenue is never allocated across services, "
        "and service bill percentages are non-additive because one bill can include multiple services."
    )

    try:
        with st.spinner("Loading service analytics..."):
            report = load_services(
                config,
                filters.branch_id,
                filters.start_date,
                filters.end_date,
                filters.granularity,
            )
    except (AnalyticsError, Exception) as exc:
        render_error_state(exc)
        return

    render_freshness_banner(
        report.freshness,
        branch_id=filters.branch_id,
        business_timezone=report.business_timezone,
    )
    if not report.freshness.available or report.services is None:
        render_unavailable_metric("Service Analytics", report.freshness.reason_code)
        return

    svc = report.services
    profile = svc.bill_profile
    total_occurrences = sum(item.occurrence_count for item in svc.popularity)
    unmapped_occ = sum(item.occurrence_count for item in svc.popularity if item.label == "Unmapped")
    mapped_pct = (
        f"{((total_occurrences - unmapped_occ) / total_occurrences * 100):.2f}%"
        if total_occurrences > 0
        else "Unavailable"
    )

    render_kpi_row([
        {
            "label": "Total Service Occurrences",
            "value": format_int(total_occurrences),
            "help_text": metric_help("service_occurrence_count"),
        },
        {
            "label": "Total Active Bills",
            "value": format_int(profile.total_bill_count),
            "help_text": metric_help("service_distinct_bill_count"),
        },
        {
            "label": "Single / Multi / Missing Service Bills",
            "value": f"{format_int(profile.single_service_bill_count)} / {format_int(profile.multi_service_bill_count)} / {format_int(profile.missing_service_bill_count)}",
            "help_text": "Counts distinct canonical service labels per bill.",
        },
        {
            "label": "Approved Catalogue Coverage",
            "value": mapped_pct,
            "help_text": "Share of service occurrences mapped to an approved canonical service.",
            "subtitle": "Unmapped labels shown safely as 'Unmapped'",
        },
    ])

    if total_occurrences > 0 and unmapped_occ == total_occurrences:
        st.info(
            "Approved service catalogue mappings are currently unavailable in this snapshot; "
            "all service occurrences are grouped safely under `Unmapped`."
        )

    if not svc.popularity:
        render_empty_state(
            "No Service Occurrences in Period",
            "Valid checkpoint found, with zero service occurrence links in the selected period.",
        )
        return

    st.divider()
    pop_df = pd.DataFrame([
        {
            "Rank": row.rank,
            "Service": row.label,
            "Occurrences": row.occurrence_count,
            "Distinct Bills": row.distinct_bill_count,
            "Bill % (Non-Additive)": format_percent(row.bill_percentage),
        }
        for row in svc.popularity
    ])
    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(
            bar_chart(
                pop_df.head(15),
                x="Service",
                y="Occurrences",
                title="Top Services by Occurrence Count",
                y_title="Occurrences",
            ),
            width="stretch",
        )
    with c2:
        if svc.section_demand:
            sec_df = pd.DataFrame([
                {
                    "Section": row.section,
                    "Service": row.service,
                    "Occurrences": row.occurrence_count,
                    "Distinct Bills": row.distinct_bill_count,
                }
                for row in svc.section_demand
            ])
            st.plotly_chart(
                grouped_bar_chart(
                    sec_df.head(30),
                    x="Section",
                    y="Occurrences",
                    color="Service",
                    title="Section-Wise Service Demand (Occurrences)",
                    y_title="Occurrences",
                ),
                width="stretch",
            )

    st.subheader("Service Popularity Ranking")
    render_table(pop_df, search_column="Service", page_size=25, key="service_popularity_table")

    comb_col, trend_col = st.columns(2)
    with comb_col:
        st.subheader("Service Combinations")
        if svc.combinations:
            comb_df = pd.DataFrame([
                {
                    "Rank": row.rank,
                    "Service Combination": " + ".join(row.labels),
                    "Distinct Bills": row.distinct_bill_count,
                }
                for row in svc.combinations
            ])
            render_table(comb_df, search_column="Service Combination", page_size=20, key="service_combinations_table")
        else:
            render_empty_state("Service Combinations", "No combination records available.")

    with trend_col:
        st.subheader("Service Demand Trends")
        if svc.period_demand:
            per_df = pd.DataFrame([
                {
                    "Period Start": row.period_start.isoformat(),
                    "Service": row.service,
                    "Occurrences": row.occurrence_count,
                    "Distinct Bills": row.distinct_bill_count,
                }
                for row in svc.period_demand
            ])
            render_table(per_df, search_column="Service", page_size=20, key="service_period_table")
        else:
            render_empty_state("Service Demand Trends", "No period demand rows available.")


def page() -> None:
    from dashboard.pages._context import get_page_context

    config, filters = get_page_context()
    render_page(config, filters)


if __name__ == "__main__" or st.runtime.exists():
    page()
