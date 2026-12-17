"""Phase 4D — Payment Analytics page."""

from __future__ import annotations

from decimal import Decimal

import pandas as pd
import streamlit as st

from dashboard.components.charts import bar_chart, donut_chart, grouped_bar_chart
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
from dashboard.data_access import load_payments
from dashboard.formatting import format_inr, format_int, format_percent
from stylora_iq.analytics.errors import AnalyticsError


def render_page(config: DashboardConfig, filters: ActiveFilters) -> None:
    st.title("Payment Analytics")
    st.caption(
        "Recorded payment-mode classifications from active bills. "
        "These figures are not independently verified bank settlement or cash-drawer reconciliations."
    )

    try:
        with st.spinner("Loading payment analytics..."):
            report = load_payments(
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
    if not report.freshness.available or report.payments is None:
        render_unavailable_metric("Payment Analytics", report.freshness.reason_code)
        return

    pay = report.payments
    status_map = {s.category: s for s in pay.status_breakdown}
    total_bills = sum(s.bill_count for s in pay.status_breakdown)
    total_rev = sum((s.recorded_revenue for s in pay.status_breakdown), Decimal("0.00"))
    mapped_bills = status_map.get("Mapped").bill_count if "Mapped" in status_map else 0
    unmapped_bills = status_map.get("Unmapped").bill_count if "Unmapped" in status_map else 0
    missing_bills = status_map.get("Missing").bill_count if "Missing" in status_map else 0
    mapped_pct = (
        Decimal(mapped_bills) * Decimal("100") / Decimal(total_bills)
        if total_bills > 0
        else None
    )

    render_kpi_row([
        {
            "label": "Payment-Associated Revenue",
            "value": format_inr(total_rev),
            "help_text": metric_help("payment_revenue_breakdown"),
        },
        {
            "label": "Mapped Coverage",
            "value": format_percent(mapped_pct),
            "help_text": "Share of active bills matched to an approved canonical payment category.",
            "subtitle": f"{format_int(mapped_bills)} of {format_int(total_bills)} bills",
        },
        {
            "label": "Unmapped Payment Labels",
            "value": format_int(unmapped_bills),
            "help_text": "Bills with a non-empty source label not mapped to an approved payment mode.",
        },
        {
            "label": "Missing Payment Labels",
            "value": format_int(missing_bills),
            "help_text": "Active bills with blank payment mode.",
        },
    ])

    if not pay.breakdown and not pay.status_breakdown:
        render_empty_state(
            "No Payment Records in Period",
            "Valid checkpoint found, with zero active bills in the selected period.",
        )
        return

    st.divider()
    c1, c2 = st.columns(2)
    with c1:
        if pay.breakdown:
            bd_df = pd.DataFrame([
                {
                    "Category": row.category,
                    "Bills": row.bill_count,
                    "Recorded Revenue": format_inr(row.recorded_revenue),
                    "Revenue (INR)": float(row.recorded_revenue),
                    "Average Bill": format_inr(row.average_bill_value),
                }
                for row in pay.breakdown
            ])
            st.plotly_chart(
                donut_chart(bd_df, names="Category", values="Revenue (INR)", title="Recorded Revenue by Payment Category"),
                width="stretch",
            )
            render_table(bd_df.drop(columns=["Revenue (INR)"]), key="payment_breakdown_table")

    with c2:
        if pay.status_breakdown:
            st_df = pd.DataFrame([
                {
                    "Mapping Status": row.category,
                    "Bills": row.bill_count,
                    "Recorded Revenue": format_inr(row.recorded_revenue),
                    "Revenue (INR)": float(row.recorded_revenue),
                    "Average Bill": format_inr(row.average_bill_value),
                }
                for row in pay.status_breakdown
            ])
            st.plotly_chart(
                bar_chart(st_df, x="Mapping Status", y="Bills", title="Payment Label Coverage Status", y_title="Bills"),
                width="stretch",
            )
            render_table(st_df.drop(columns=["Revenue (INR)"]), key="payment_status_table")

    st.subheader("Payment Category Period Trends")
    if pay.period_trends:
        pt_df = pd.DataFrame([
            {
                "Period Start": row.period_start.isoformat(),
                "Category": row.category,
                "Bills": row.bill_count,
                "Recorded Revenue": format_inr(row.recorded_revenue),
                "Revenue (INR)": float(row.recorded_revenue),
                "Average Bill": format_inr(row.average_bill_value),
                "Contribution %": format_percent(row.contribution_percent),
            }
            for row in pay.period_trends
        ])
        st.plotly_chart(
            grouped_bar_chart(
                pt_df,
                x="Period Start",
                y="Revenue (INR)",
                color="Category",
                title=f"Payment Category Revenue ({filters.granularity.value.title()})",
                y_title="INR",
            ),
            width="stretch",
        )
        render_table(pt_df.drop(columns=["Revenue (INR)"]), page_size=24, key="payment_trends_table")
    else:
        render_empty_state("Payment Trends", "No period trend rows available.")


def page() -> None:
    from dashboard.pages._context import get_page_context

    config, filters = get_page_context()
    render_page(config, filters)


if __name__ == "__main__" or st.runtime.exists():
    page()
