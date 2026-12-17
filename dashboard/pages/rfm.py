"""Phase 4C — RFM Customer Segmentation page."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components.charts import bar_chart, donut_chart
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
from dashboard.data_access import load_rfm
from dashboard.formatting import format_decimal_value, format_inr, format_int, format_percent
from stylora_iq.analytics.errors import AnalyticsError


RFM_SEGMENT_DEFINITIONS: tuple[tuple[str, str], ...] = (
    ("Champions", "R=5, F=5, M=5 — Most recent, frequent, and highest-spending identified customers."),
    ("Loyal customers", "R>=4, F>=4, M>=4 — Consistent recent repeat billers with strong recorded spend."),
    ("Potential loyal customers", "R>=4, F>=3, M>=3 — Recent customers building repeat frequency and spend."),
    ("Recently observed customers", "R>=4, F<=2, M<=2 — Newly observed or low-frequency recent customers."),
    ("Customers needing attention", "R>=3, F>=3, M>=3 — Moderate recency with solid prior frequency and spend."),
    ("At-risk customers", "R<=2, F>=3, M>=3 — Previously active/high-value customers not observed recently."),
    ("Inactive or hibernating customers", "R<=2, F<=2, M<=2 — Low frequency/spend and older last observed bill."),
    ("Other customers", "All remaining R/F/M score combinations."),
)


def render_page(config: DashboardConfig, filters: ActiveFilters) -> None:
    st.title("RFM Customer Segmentation")
    st.caption(
        "Deterministic distinct-value rank scoring (1–5) over identified pseudonymous customers in the observation window. "
        "Segments are heuristic business classifications, not churn predictions. Customer pseudonyms are never exposed."
    )

    try:
        with st.spinner("Loading RFM segmentation..."):
            report = load_rfm(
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
    if not report.freshness.available or report.rfm is None:
        render_unavailable_metric("RFM Segmentation", report.freshness.reason_code)
        return

    rfm = report.rfm
    scoring = rfm.scoring
    render_kpi_row([
        {
            "label": "Eligible Identified Customers",
            "value": format_int(rfm.eligible_customer_count),
            "help_text": metric_help("rfm_segment"),
            "subtitle": f"Window: {rfm.observation_start} to {rfm.observation_end}",
        },
        {
            "label": "Eligible Recorded Revenue",
            "value": format_inr(rfm.eligible_revenue),
            "help_text": metric_help("rfm_monetary"),
        },
        {
            "label": "Active Segments",
            "value": format_int(len(rfm.segments)),
            "help_text": "Non-empty segments out of 8 mutually exclusive rules.",
        },
        {
            "label": "Scoring Method",
            "value": scoring.method,
            "help_text": "Constant distributions receive score 3 across dimensions.",
            "subtitle": f"Constant distribution: {'Yes' if scoring.constant_distribution else 'No'}",
        },
    ])

    if not rfm.segments:
        render_empty_state(
            "Empty RFM Population",
            "No identified customers have active bills in the selected observation window.",
        )
        return

    seg_map = {s.segment: s for s in rfm.segments}
    active_df = pd.DataFrame([
        {
            "Segment": s.segment,
            "Customers": s.customer_count,
            "Customer Share (%)": float(s.customer_percentage) if s.customer_percentage is not None else 0.0,
            "Customer Share": format_percent(s.customer_percentage),
            "Recorded Revenue": format_inr(s.recorded_revenue),
            "Revenue (INR)": float(s.recorded_revenue),
            "Avg Spend": format_inr(s.average_recorded_spending),
            "Avg Recency (d)": format_decimal_value(s.average_recency_days),
            "Avg Frequency": format_decimal_value(s.average_frequency),
            "Avg R/F/M Score": (
                f"{format_decimal_value(s.average_r_score, decimals=1)} / "
                f"{format_decimal_value(s.average_f_score, decimals=1)} / "
                f"{format_decimal_value(s.average_m_score, decimals=1)}"
            ),
        }
        for s in rfm.segments
    ])

    st.divider()
    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(
            bar_chart(
                active_df,
                x="Segment",
                y="Customers",
                title="Customer Count by RFM Segment",
                y_title="Customers",
            ),
            width="stretch",
        )
    with c2:
        st.plotly_chart(
            donut_chart(
                active_df,
                names="Segment",
                values="Revenue (INR)",
                title="Recorded Revenue Contribution by RFM Segment",
            ),
            width="stretch",
        )

    st.subheader("All Supported Segment Characteristics (8 Mutually Exclusive Rules)")
    full_rows = []
    for name, rule_desc in RFM_SEGMENT_DEFINITIONS:
        seg = seg_map.get(name)
        full_rows.append({
            "Segment": name,
            "Customers": seg.customer_count if seg else 0,
            "Customer %": format_percent(seg.customer_percentage) if seg else "0.00%",
            "Recorded Revenue": format_inr(seg.recorded_revenue) if seg else format_inr("0.00"),
            "Avg Spend": format_inr(seg.average_recorded_spending) if seg else "Unavailable",
            "Avg Recency (d)": format_decimal_value(seg.average_recency_days) if seg else "Unavailable",
            "Avg Bills": format_decimal_value(seg.average_frequency) if seg else "Unavailable",
            "Avg R / F / M": (
                f"{format_decimal_value(seg.average_r_score, decimals=1)} / "
                f"{format_decimal_value(seg.average_f_score, decimals=1)} / "
                f"{format_decimal_value(seg.average_m_score, decimals=1)}"
            ) if seg else "Unavailable",
            "Rule Definition": rule_desc,
        })
    render_table(pd.DataFrame(full_rows), key="rfm_segments_table")


def page() -> None:
    from dashboard.pages._context import get_page_context

    config, filters = get_page_context()
    render_page(config, filters)


if __name__ == "__main__" or st.runtime.exists():
    page()
