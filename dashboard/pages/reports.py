
"""Aggregate business reports and downloads."""

from __future__ import annotations

from datetime import timedelta

import pandas as pd
import streamlit as st

from dashboard.components.filters import ActiveFilters
from dashboard.components.states import (
    render_error_state,
    render_freshness_banner,
    render_unavailable_metric,
)
from dashboard.config import DashboardConfig
from dashboard.data_access import load_full_report
from dashboard.exports import export_csv, export_excel


def _number(value):
    """Preserve numeric values for spreadsheet calculations."""
    return float(value) if value is not None else None


def build_reports(report) -> dict[str, pd.DataFrame]:
    """Convert aggregate analytics into report tables."""

    reports = {}
    totals = report.totals

    # 1. Business summary
    reports["Business Summary"] = pd.DataFrame([{
        "Branch": report.branch_id,
        "Start Date": report.requested_start_date,
        "End Date": report.requested_end_date,
        "Currency": report.currency_code,
        "Recorded Revenue": _number(
            totals.recorded_revenue
        ),
        "Total Bills": totals.bill_count,
        "Average Bill Value": _number(
            totals.average_bill_value
        ),
        "Identified Customers": (
            totals.distinct_pseudonymous_customer_count
        ),
        "Identified Customer Bills": (
            totals.identified_customer_bill_count
        ),
        "Customer Coverage (%)": _number(
            totals.customer_identity_coverage_percent
        ),
    }])

    # 2. Revenue report
    reports["Revenue"] = pd.DataFrame([
        {
            "Period Start": bucket.period.start_date,
            "Period End": (
                bucket.period.end_date_exclusive
                - timedelta(days=1)
            ),
            "Recorded Revenue": _number(
                bucket.totals.recorded_revenue
            ),
            "Bills": bucket.totals.bill_count,
            "Average Bill Value": _number(
                bucket.totals.average_bill_value
            ),
            "Identified Customers": (
                bucket.totals.distinct_pseudonymous_customer_count
            ),
        }
        for bucket in report.buckets
    ], columns=[
        "Period Start",
        "Period End",
        "Recorded Revenue",
        "Bills",
        "Average Bill Value",
        "Identified Customers",
    ])

    # 3. Service report
    if report.services is not None:

        reports["Services"] = pd.DataFrame([
            {
                "Rank": row.rank,
                "Service": row.label,
                "Occurrences": row.occurrence_count,
                "Distinct Bills": row.distinct_bill_count,
                "Bill Percentage (%)": _number(
                    row.bill_percentage
                ),
            }
            for row in report.services.popularity
        ], columns=[
            "Rank",
            "Service",
            "Occurrences",
            "Distinct Bills",
            "Bill Percentage (%)",
        ])

    # 4. Staff report
    if report.staff is not None:

        reports["Staff"] = pd.DataFrame([
            {
                "Staff Identifier": row.staff_id,
                "Associated Bills": row.bill_count,
                "Associated Revenue": _number(
                    row.recorded_revenue
                ),
                "Average Bill Value": _number(
                    row.average_bill_value
                ),
                "Identified Customers": (
                    row.distinct_customer_count
                ),
            }
            for row in report.staff.summaries
        ], columns=[
            "Staff Identifier",
            "Associated Bills",
            "Associated Revenue",
            "Average Bill Value",
            "Identified Customers",
        ])

    # 5. Payment report
    if report.payments is not None:

        reports["Payments"] = pd.DataFrame([
            {
                "Payment Mode": row.category,
                "Bills": row.bill_count,
                "Recorded Revenue": _number(
                    row.recorded_revenue
                ),
                "Average Bill Value": _number(
                    row.average_bill_value
                ),
            }
            for row in report.payments.breakdown
        ], columns=[
            "Payment Mode",
            "Bills",
            "Recorded Revenue",
            "Average Bill Value",
        ])

    return reports


def render_page(
    config: DashboardConfig,
    filters: ActiveFilters,
) -> None:

    st.title("Business Reports")

    st.caption(
        "Download aggregate business analytics "
        "in Excel or CSV format."
    )

    # Report configuration
    c1, c2, c3 = st.columns(3)

    c1.metric("Branch", filters.branch_id)
    c2.metric("Start Date", str(filters.start_date))
    c3.metric("End Date", str(filters.end_date))

    st.caption(
        f"Reporting granularity: {filters.granularity}"
    )

    st.divider()

    # Fetch analytics
    try:
        with st.spinner("Preparing business reports..."):

            report = load_full_report(
                config,
                filters.branch_id,
                filters.start_date,
                filters.end_date,
                filters.granularity,
            )

    except Exception as exc:
        render_error_state(exc)
        return

    render_freshness_banner(
        report.freshness,
        branch_id=filters.branch_id,
        business_timezone=report.business_timezone,
    )

    if not report.freshness.available or report.totals is None:

        render_unavailable_metric(
            "Business Reports",
            report.freshness.reason_code,
        )
        return

    if report.totals.bill_count == 0:
        st.info("No bills found in the selected date range.")
        return

    reports = build_reports(report)

    filename = (
        f"STYLORA_{filters.branch_id}_"
        f"{filters.start_date}_"
        f"{filters.end_date}"
    )

    # Complete Excel workbook
    st.subheader("Complete Excel Report")

    st.write(
        "Download all available reports "
        "in a single Excel workbook."
    )

    for name, df in reports.items():
        st.write(f"• {name} — {len(df)} rows")

    missing_reports = [
        name for name in ["Services", "Staff", "Payments"]
        if name not in reports
    ]

    if missing_reports:
        st.warning(
            "Unavailable reports: "
            + ", ".join(missing_reports)
        )

    try:
        excel_data = export_excel(reports)

        st.download_button(
            label="Download Complete Excel Report",
            data=excel_data,
            file_name=f"{filename}.xlsx",
            mime=(
                "application/vnd.openxmlformats-"
                "officedocument.spreadsheetml.sheet"
            ),
            type="primary",
            icon=":material/download:",
            on_click="ignore",
        )

    except Exception as exc:
        render_error_state(exc)

    st.divider()

    # Individual report preview
    st.subheader("Individual Reports")

    selected_report = st.selectbox(
        "Select a report",
        options=list(reports.keys()),
    )

    selected_df = reports[selected_report]

    st.dataframe(
        selected_df,
        hide_index=True,
        width="stretch",
    )

    csv_name = selected_report.lower().replace(" ", "_")

    st.download_button(
        label=f"Download {selected_report} CSV",
        data=export_csv(selected_df),
        file_name=f"{filename}_{csv_name}.csv",
        mime="text/csv",
        icon=":material/download:",
        on_click="ignore",
    )

    st.divider()

    st.caption(
        "Reports contain aggregate business data only. "
        "Customer names, phone numbers and individual "
        "customer identifiers are not included."
    )

    st.caption(
        "Service occurrences may exceed bill counts "
        "because one bill can contain multiple services. "
        "Staff-associated revenue is not commission or profit. "
        "Customer counts across periods are not additive."
    )


def page() -> None:
    from dashboard.pages._context import get_page_context

    config, filters = get_page_context()
    render_page(config, filters)


if __name__ == "__main__" or st.runtime.exists():
    page()
