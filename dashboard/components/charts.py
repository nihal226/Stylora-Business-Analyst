"""Reusable Plotly chart builders with consistent, theme-adaptive styling."""

from __future__ import annotations

from typing import Sequence

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


PALETTE: tuple[str, ...] = (
    "#0F766E",  # Emerald / Teal primary
    "#0284C7",  # Slate blue
    "#D97706",  # Amber
    "#475569",  # Neutral slate
    "#059669",  # Emerald
    "#6366F1",  # Indigo
    "#DC2626",  # Alert red
    "#64748B",  # Muted slate
)


def _apply_layout(fig: go.Figure, *, title: str, height: int = 360) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, font=dict(size=15)),
        height=height,
        margin=dict(l=16, r=16, t=44, b=16),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        hovermode="x unified",
    )
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor="rgba(148, 163, 184, 0.2)", zerolinecolor="rgba(148, 163, 184, 0.3)")
    return fig


def line_area_chart(
    df: pd.DataFrame,
    *,
    x: str,
    y: str | Sequence[str],
    title: str,
    y_title: str = "",
    x_title: str = "",
    area: bool = True,
    height: int = 360,
) -> go.Figure:
    if isinstance(y, str):
        fig = px.area(df, x=x, y=y, color_discrete_sequence=PALETTE) if area else px.line(df, x=x, y=y, color_discrete_sequence=PALETTE)
    else:
        fig = px.line(df, x=x, y=list(y), color_discrete_sequence=PALETTE, markers=True)
    fig.update_xaxes(title_text=x_title)
    fig.update_yaxes(title_text=y_title)
    return _apply_layout(fig, title=title, height=height)


def bar_chart(
    df: pd.DataFrame,
    *,
    x: str,
    y: str,
    title: str,
    color: str | None = None,
    orientation: str = "v",
    y_title: str = "",
    x_title: str = "",
    height: int = 360,
) -> go.Figure:
    fig = px.bar(
        df,
        x=x,
        y=y,
        color=color,
        orientation=orientation,
        color_discrete_sequence=PALETTE,
    )
    fig.update_xaxes(title_text=x_title)
    fig.update_yaxes(title_text=y_title)
    return _apply_layout(fig, title=title, height=height)


def grouped_bar_chart(
    df: pd.DataFrame,
    *,
    x: str,
    y: str,
    color: str,
    title: str,
    barmode: str = "group",
    y_title: str = "",
    x_title: str = "",
    height: int = 360,
) -> go.Figure:
    fig = px.bar(
        df,
        x=x,
        y=y,
        color=color,
        barmode=barmode,
        color_discrete_sequence=PALETTE,
    )
    fig.update_xaxes(title_text=x_title)
    fig.update_yaxes(title_text=y_title)
    return _apply_layout(fig, title=title, height=height)


def donut_chart(
    df: pd.DataFrame,
    *,
    names: str,
    values: str,
    title: str,
    height: int = 340,
) -> go.Figure:
    fig = px.pie(
        df,
        names=names,
        values=values,
        hole=0.52,
        color_discrete_sequence=PALETTE,
    )
    fig.update_traces(textposition="inside", textinfo="percent+label")
    fig.update_layout(
        title=dict(text=title, font=dict(size=15)),
        height=height,
        margin=dict(l=16, r=16, t=44, b=16),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", yanchor="bottom", y=-0.12, xanchor="center", x=0.5),
    )
    return fig


def cohort_heatmap(
    matrix_df: pd.DataFrame,
    *,
    title: str,
    height: int = 420,
) -> go.Figure:
    fig = go.Figure(
        data=go.Heatmap(
            z=matrix_df.values,
            x=list(matrix_df.columns),
            y=list(matrix_df.index),
            colorscale="Teal",
            zmin=0,
            zmax=100,
            hovertemplate="Cohort %{y}<br>Month %{x}<br>Retention: %{z:.2f}%<extra></extra>",
        )
    )
    fig.update_layout(
        title=dict(text=title, font=dict(size=15)),
        height=height,
        margin=dict(l=16, r=16, t=44, b=16),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        xaxis_title="Period Month",
        yaxis_title="First-Observed Cohort",
        yaxis=dict(autorange="reversed"),
    )
    return fig
