"""
dashboard/pages/reports.py
============================
Stage 5.9  — Health Analytics
Stage 5.11 — Data Export
Stage 5.12 — Final Report Page
"""
from __future__ import annotations

import sys
import os
import io
import csv as csv_mod
from datetime import datetime

import streamlit as st
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from dashboard.utils import init_session_state, inject_css, section_title, metric_card, health_color
from dashboard.charts import rows_to_df, soh_chart, capacity_vs_time_chart, soh_vs_cycles_chart

st.set_page_config(page_title="Reports & Health Analytics", page_icon="📊", layout="wide")
init_session_state()
inject_css()

st.title("📊 Health Analytics & Reports")

sim = st.session_state.sim
if sim is None or not sim.rows:
    st.info("No simulation data yet. Go to **Simulation Controls** to configure and start a run.")
    st.stop()

row = sim.rows[-1]
df = rows_to_df(sim.rows)

# ── Stage 5.9: Health Analytics ─────────────────────────────────────
section_title("Health Analytics")

h1, h2, h3, h4, h5 = st.columns(5)
with h1:
    metric_card("Remaining Capacity", f"{row.get('remaining_capacity_ah', 0):.3f} Ah")
with h2:
    metric_card("Cycle Count", f"{row.get('cycle_count', 0):.2f}")
with h3:
    label = row.get("health_label", "N/A")
    metric_card("SOH Trend", f"{row.get('soh_pct', 100):.2f} %", label, color=health_color(label))
with h4:
    rated = sim.cfg.rated_capacity_ah
    remaining = row.get("remaining_capacity_ah", rated)
    loss_pct = (1 - remaining / rated) * 100 if rated else 0
    metric_card("Capacity Loss", f"{loss_pct:.2f} %")
with h5:
    metric_card("Internal Resistance", f"{row.get('internal_resistance_mohm', 0):.2f} mΩ")

hc1, hc2 = st.columns(2)
with hc1:
    st.plotly_chart(soh_chart(df), use_container_width=True)
with hc2:
    st.plotly_chart(capacity_vs_time_chart(df), use_container_width=True)

with st.expander("SOH vs Cycle Count — multi-cycle aging analysis"):
    st.caption(
        "A single run only accumulates a fraction of a charge/discharge cycle. "
        "Run a multi-cycle aging simulation to see SOH degrade over many cycles."
    )
    n_cycles = st.slider("Number of cycles to simulate", 5, 200, 30, step=5)
    if st.button("Run Multi-Cycle Aging Analysis"):
        with st.spinner(f"Simulating {n_cycles} charge/discharge cycles..."):
            from soh.analytics import MultiCycleRunner
            runner = MultiCycleRunner(
                battery_type=sim.cfg.battery_type, series=sim.cfg.series, parallel=sim.cfg.parallel,
                capacity_ah=sim.cfg.capacity, variability_pct=sim.cfg.variability,
                discharge_current_a=sim.cfg.current, ambient_temp_c=sim.cfg.ambient_temp,
                rated_capacity_ah=sim.cfg.rated_capacity_ah, rated_resistance_ohm=sim.cfg.rated_resistance_ohm,
                cycle_life=sim.cfg.cycle_life, n_cycles=n_cycles,
                balancing_enabled=sim.cfg.balancing_enabled, verbose=False,
            )
            history = runner.run()
            st.session_state.last_aging_history = [r.__dict__ for r in history]
        st.success(f"Completed {len(history)} cycles.")

    if st.session_state.last_aging_history:
        hist_df = pd.DataFrame(st.session_state.last_aging_history)
        st.plotly_chart(soh_vs_cycles_chart(hist_df), use_container_width=True)
        st.dataframe(hist_df, use_container_width=True, hide_index=True)

st.divider()

# ── Stage 5.12: Final Report Page ───────────────────────────────────
section_title("Final Simulation Report")

summary = sim.summary_dict()
report_lines = [
    "Battery Pack Report",
    "",
    f"Battery Type       : {summary.get('battery_type')}",
    f"Configuration      : {summary.get('configuration')}",
    f"Simulation Time    : {summary.get('elapsed_s'):.0f} s",
    f"SOC                : {summary.get('true_soc_pct'):.1f} %",
    f"SOH                : {summary.get('soh_pct'):.1f} %",
    f"Pack Voltage       : {summary.get('pack_voltage_V'):.2f} V",
    f"Maximum Temperature: {summary.get('max_temp_C'):.1f} °C",
    f"Cycle Count        : {summary.get('equiv_cycles'):.2f}",
    f"Faults             : {summary.get('faults')}",
]
report_text = "\n".join(report_lines)

rc1, rc2 = st.columns([1, 1])
with rc1:
    st.code(report_text, language=None)
with rc2:
    metric_card("Health Status", summary.get("health_label", "N/A"),
                color=health_color(summary.get("health_label", "")))
    metric_card("Stop Reason", summary.get("stop_reason", "N/A"))
    metric_card("Hybrid SOC MAE", f"{summary.get('hybrid_mae_pct', 0):.3f} %")

st.divider()

# ── Stage 5.11: Data Export ─────────────────────────────────────────
section_title("Data Export")

e1, e2, e3, e4 = st.columns(4)

csv_buf = io.StringIO()
if sim.rows:
    writer = csv_mod.DictWriter(csv_buf, fieldnames=list(sim.rows[0].keys()))
    writer.writeheader()
    writer.writerows(sim.rows)

with e1:
    st.download_button("⬇ Simulation CSV", data=csv_buf.getvalue(),
                        file_name=f"bms_simulation_{datetime.now():%Y%m%d_%H%M%S}.csv",
                        mime="text/csv", use_container_width=True)

with e2:
    try:
        from utils.visualizer import Visualizer
        png_path = "/tmp/bms_dashboard_export.png"
        Visualizer(sim.rows).plot_all(save_path=png_path, show=False)
        with open(png_path, "rb") as f:
            png_bytes = f.read()
        st.download_button("⬇ PNG Graphs", data=png_bytes,
                            file_name=f"bms_plots_{datetime.now():%Y%m%d_%H%M%S}.png",
                            mime="image/png", use_container_width=True)
    except Exception as exc:
        st.button("⬇ PNG Graphs", disabled=True, use_container_width=True)
        st.caption(f"Plot export unavailable: {exc}")

with e3:
    st.download_button("⬇ Simulation Summary", data=str(summary),
                        file_name=f"bms_summary_{datetime.now():%Y%m%d_%H%M%S}.txt",
                        mime="text/plain", use_container_width=True)

with e4:
    st.download_button("⬇ Battery Report", data=report_text,
                        file_name=f"bms_report_{datetime.now():%Y%m%d_%H%M%S}.txt",
                        mime="text/plain", use_container_width=True)
