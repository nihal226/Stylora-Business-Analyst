"""KPI cards and metric-definition tooltip helpers."""

from __future__ import annotations

from typing import Sequence

import streamlit as st

from stylora_iq.analytics.metrics import METRIC_DEFINITIONS


def metric_help(metric_id: str, extra_note: str | None = None) -> str | None:
    definition = METRIC_DEFINITIONS.get(metric_id)
    if definition is None:
        return extra_note
    parts = [
        f"{definition.description}",
        f"Formula: {definition.formula}",
        f"Limitation: {definition.limitations}",
    ]
    if extra_note:
        parts.append(extra_note)
    return "\n\n".join(parts)


def render_kpi_card(
    label: str,
    value: str,
    *,
    delta: str | None = None,
    delta_color: str = "normal",
    help_text: str | None = None,
    subtitle: str | None = None,
) -> None:
    st.metric(
        label=label,
        value=value,
        delta=delta,
        delta_color=delta_color,
        help=help_text,
    )
    if subtitle:
        st.caption(subtitle)


def render_kpi_row(items: Sequence[dict]) -> None:
    if not items:
        return
    columns = st.columns(len(items))
    for col, item in zip(columns, items, strict=True):
        with col:
            render_kpi_card(
                label=item["label"],
                value=item["value"],
                delta=item.get("delta"),
                delta_color=item.get("delta_color", "normal"),
                help_text=item.get("help_text"),
                subtitle=item.get("subtitle"),
            )
