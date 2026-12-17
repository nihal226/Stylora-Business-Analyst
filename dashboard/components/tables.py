"""Reusable data table, search, and pagination components."""

from __future__ import annotations

import math

import pandas as pd
import streamlit as st


def render_table(
    df: pd.DataFrame,
    *,
    empty_message: str = "No records available for the selected filters.",
    search_column: str | None = None,
    page_size: int | None = None,
    key: str = "stylora_table",
) -> None:
    if df.empty:
        st.info(empty_message)
        return

    working = df
    if search_column and search_column in working.columns:
        query = st.text_input(
            f"Search ({search_column})",
            key=f"{key}_search",
            placeholder="Filter rows...",
        ).strip()
        if query:
            mask = working[search_column].astype(str).str.contains(query, case=False, na=False)
            working = working[mask]
            if working.empty:
                st.info("No rows match your search filter.")
                return

    if page_size and len(working) > page_size:
        total_pages = max(1, math.ceil(len(working) / page_size))
        page = st.number_input(
            f"Page (1–{total_pages}, {len(working):,} rows)",
            min_value=1,
            max_value=total_pages,
            value=1,
            step=1,
            key=f"{key}_page",
        )
        start = (int(page) - 1) * page_size
        working = working.iloc[start:start + page_size]

    st.dataframe(working, width="stretch", hide_index=True)
