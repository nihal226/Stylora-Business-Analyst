
"""Excel and CSV exports for aggregate business reports."""

from __future__ import annotations

from io import BytesIO

import pandas as pd


def _safe_cell(value):
    """Prevent spreadsheet formula injection."""
    if isinstance(value, str):
        if value.lstrip().startswith(
            ("=", "+", "-", "@")
        ) or value.startswith(("\t", "\r", "\n")):
            return "'" + value

    return value


def _safe_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    safe = df.copy()

    for column in safe.columns:
        safe[column] = safe[column].map(_safe_cell)

    safe.columns = [_safe_cell(c) for c in safe.columns]

    return safe


def export_csv(df: pd.DataFrame) -> bytes:
    """Generate a CSV file in memory."""

    return (
        _safe_dataframe(df)
        .to_csv(index=False)
        .encode("utf-8-sig")
    )


def export_excel(
    reports: dict[str, pd.DataFrame],
) -> bytes:
    """Generate an Excel workbook with multiple worksheets."""

    output = BytesIO()

    with pd.ExcelWriter(
        output,
        engine="openpyxl",
    ) as writer:

        for sheet_name, df in reports.items():

            safe_df = _safe_dataframe(df)

            safe_df.to_excel(
                writer,
                sheet_name=sheet_name,
                index=False,
            )

            worksheet = writer.sheets[sheet_name]

            worksheet.freeze_panes = "A2"

            if len(safe_df.columns) > 0:
                worksheet.auto_filter.ref = worksheet.dimensions

            # Adjust column widths for readability
            for column in worksheet.columns:

                max_length = max(
                    len(str(cell.value))
                    if cell.value is not None
                    else 0
                    for cell in column
                )

                worksheet.column_dimensions[
                    column[0].column_letter
                ].width = min(max_length + 3, 45)

    return output.getvalue()
