"""
dashboard/pages/overview.py
============================
Stage 5.3 — Live Battery Overview homepage
Stage 5.4 — Real-Time Charts
"""
from __future__ import annotations

import sys
import os

import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from dashboard.utils import (
    init_session_state, inject_css, section_title, metric_card,
    status_pill, health_color, auto_step_and_rerun,
)
from dashboard.charts import (
    rows_to_df, voltage_chart, current_chart, soc_chart, soh_chart, temperature_chart,
)

st.set_page_config(page_title="Battery Overview", page_icon="🔋", layout="wide")
init_session_state()
inject_css()

st.title("🔋 Live Battery Overview")

sim = st.session_state.sim
if sim is None or not sim.rows:
    st.info("No simulation data yet. Go to **Simulation Controls** to configure and start a run.")
    st.stop()

row = sim.rows[-1]
health_label = row.get("health_label", "N/A")
faults_ok = row.get("fault_codes", "OK") == "OK"

run_status = st.session_state.get("status_label", "Not started")
status_color = "#22c55e" if run_status == "Simulation Running" else (
    "#f59e0b" if run_status == "Simulation Stopped" else "#06b6d4")
st.markdown(status_pill(run_status, status_color), unsafe_allow_html=True)
st.caption(f"t = {row['time_s']:.0f}s  ·  {sim.cfg.series}S{sim.cfg.parallel}P  {sim.cfg.battery_type}  ·  {sim.cfg.mode.title()} @ {sim.cfg.current:.1f} A")

# ── Stage 5.3: summary cards ────────────────────────────────────────
c1, c2, c3, c4, c5, c6, c7 = st.columns(7)
with c1:
    metric_card("Battery Type", sim.cfg.battery_type, f"{sim.cfg.series}S{sim.cfg.parallel}P")
with c2:
    metric_card("Pack Voltage", f"{row['pack_voltage_V']:.2f} V")
with c3:
    metric_card("Pack Current", f"{row['pack_current_A']:.2f} A", sim.cfg.mode.title())
with c4:
    metric_card("SOC", f"{row['true_soc_pct']:.1f} %")
with c5:
    metric_card("SOH", f"{row.get('soh_pct', 100.0):.1f} %", color=health_color(health_label))
with c6:
    metric_card("Temperature", f"{row['pack_temp_C']:.1f} °C", f"max {row['max_temp_C']:.1f} °C")
with c7:
    fault_txt = "Healthy" if faults_ok else row["fault_codes"]
    metric_card("Fault Status", fault_txt, color="#22c55e" if faults_ok else "#ef4444")

st.divider()

# ── Stage 5.4: real-time charts ─────────────────────────────────────
section_title("Real-Time Charts")
df = rows_to_df(sim.rows)

r1c1, r1c2 = st.columns(2)
with r1c1:
    st.plotly_chart(voltage_chart(df), use_container_width=True)
with r1c2:
    st.plotly_chart(current_chart(df), use_container_width=True)

r2c1, r2c2 = st.columns(2)
with r2c1:
    st.plotly_chart(soc_chart(df), use_container_width=True)
with r2c2:
    st.plotly_chart(soh_chart(df), use_container_width=True)

st.plotly_chart(temperature_chart(df), use_container_width=True)

auto_step_and_rerun()
