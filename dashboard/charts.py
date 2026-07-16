"""
dashboard/charts.py
====================
Reusable Plotly chart builders (Stage 5.4 real-time charts, Stage 5.9
health-analytics charts, Stage 5.10 balancing view). Kept separate from the
pages so every page renders charts with the same look and feel.
"""
from __future__ import annotations

from typing import List, Sequence

import pandas as pd
import plotly.graph_objects as go

TEMPLATE = "plotly_dark"

PALETTE = {
    "voltage": "#6366f1",
    "current": "#f97316",
    "soc": "#22c55e",
    "soh": "#06b6d4",
    "temp": "#ef4444",
    "min": "#f59e0b",
    "max": "#ef4444",
    "avg": "#6366f1",
}


def _base_layout(fig: go.Figure, title: str, y_title: str) -> go.Figure:
    fig.update_layout(
        template=TEMPLATE,
        title=title,
        margin=dict(l=10, r=10, t=40, b=10),
        height=300,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        xaxis_title="Time (s)",
        yaxis_title=y_title,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def rows_to_df(rows: List[dict]) -> pd.DataFrame:
    return pd.DataFrame(rows)


def time_series_chart(df: pd.DataFrame, x: str, y_cols: Sequence[str], title: str,
                       y_title: str, colors: Sequence[str] = None) -> go.Figure:
    fig = go.Figure()
    for i, col in enumerate(y_cols):
        if col not in df.columns:
            continue
        color = colors[i] if colors else None
        fig.add_trace(go.Scatter(x=df[x], y=df[col], mode="lines", name=col, line=dict(color=color, width=2)))
    return _base_layout(fig, title, y_title)


def voltage_chart(df: pd.DataFrame) -> go.Figure:
    return time_series_chart(df, "time_s", ["pack_voltage_V"], "Voltage vs Time", "Volts (V)",
                              [PALETTE["voltage"]])


def current_chart(df: pd.DataFrame) -> go.Figure:
    return time_series_chart(df, "time_s", ["pack_current_A"], "Current vs Time", "Amps (A)",
                              [PALETTE["current"]])


def soc_chart(df: pd.DataFrame) -> go.Figure:
    return time_series_chart(df, "time_s", ["true_soc_pct", "hybrid_soc_pct"], "SOC vs Time", "SOC (%)",
                              [PALETTE["soc"], "#a3e635"])


def soh_chart(df: pd.DataFrame) -> go.Figure:
    return time_series_chart(df, "time_s", ["soh_pct"], "SOH vs Time", "SOH (%)", [PALETTE["soh"]])


def temperature_chart(df: pd.DataFrame) -> go.Figure:
    return time_series_chart(df, "time_s", ["pack_temp_C", "max_temp_C"], "Temperature vs Time", "°C",
                              [PALETTE["temp"], "#fca5a5"])


def cell_voltage_bar(cell_df: pd.DataFrame) -> go.Figure:
    colors = ["#ef4444" if v == cell_df["voltage_V"].max() else
              ("#f59e0b" if v == cell_df["voltage_V"].min() else "#6366f1")
              for v in cell_df["voltage_V"]]
    fig = go.Figure(go.Bar(x=cell_df["cell"], y=cell_df["voltage_V"], marker_color=colors))
    fig.update_layout(
        template=TEMPLATE, title="Cell Voltages", height=320,
        xaxis_title="Cell #", yaxis_title="Voltage (V)",
        margin=dict(l=10, r=10, t=40, b=10),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def cell_temp_bar(cell_df: pd.DataFrame) -> go.Figure:
    colors = ["#ef4444" if t == cell_df["temperature_C"].max() else "#6366f1"
              for t in cell_df["temperature_C"]]
    fig = go.Figure(go.Bar(x=cell_df["cell"], y=cell_df["temperature_C"], marker_color=colors))
    fig.update_layout(
        template=TEMPLATE, title="Cell Temperatures", height=320,
        xaxis_title="Cell #", yaxis_title="Temperature (°C)",
        margin=dict(l=10, r=10, t=40, b=10),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def balancing_chart(df: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=df["time_s"], y=df["min_cell_V"], name="min_cell_V",
                              line=dict(color=PALETTE["min"], width=2)))
    fig.add_trace(go.Scatter(x=df["time_s"], y=df["max_cell_V"], name="max_cell_V",
                              line=dict(color=PALETTE["max"], width=2)))
    fig.add_trace(go.Scatter(x=df["time_s"], y=df["avg_cell_V"], name="avg_cell_V",
                              line=dict(color=PALETTE["avg"], width=2, dash="dot")))
    return _base_layout(fig, "Min / Max / Avg Cell Voltage", "Volts (V)")


def delta_v_chart(df: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=df["time_s"], y=df["delta_v_mV"], name="ΔV (mV)",
                              fill="tozeroy", line=dict(color="#f59e0b", width=2)))
    if "balance_active" in df.columns:
        active = df[df["balance_active"] == 1]
        if not active.empty:
            fig.add_trace(go.Scatter(x=active["time_s"], y=active["delta_v_mV"], mode="markers",
                                      name="Balancing active", marker=dict(color="#22c55e", size=6)))
    return _base_layout(fig, "Cell Imbalance (ΔV) Over Time", "ΔV (mV)")


def soh_vs_cycles_chart(history_df: pd.DataFrame) -> go.Figure:
    fig = go.Figure(go.Scatter(x=history_df["cycle_number"], y=history_df["soh_pct"],
                                mode="lines+markers", line=dict(color=PALETTE["soh"], width=2)))
    fig.update_layout(
        template=TEMPLATE, title="SOH vs Cycle Count", height=320,
        xaxis_title="Cycle #", yaxis_title="SOH (%)",
        margin=dict(l=10, r=10, t=40, b=10),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def capacity_vs_time_chart(df: pd.DataFrame) -> go.Figure:
    return time_series_chart(df, "time_s", ["remaining_capacity_ah"], "Capacity vs Time", "Ah",
                              ["#06b6d4"])
