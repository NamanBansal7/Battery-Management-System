"""
dashboard/pages/battery.py
============================
Stage 5.5  — Cell Monitoring Page
Stage 5.10 — Cell Balancing View
"""
from __future__ import annotations

import sys
import os

import streamlit as st
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from dashboard.utils import init_session_state, inject_css, section_title, metric_card, auto_step_and_rerun
from dashboard.charts import rows_to_df, cell_voltage_bar, cell_temp_bar, balancing_chart, delta_v_chart

st.set_page_config(page_title="Cell Monitor", page_icon="🧩", layout="wide")
init_session_state()
inject_css()

st.title("🧩 Cell Monitoring & Balancing")

sim = st.session_state.sim
if sim is None or not sim.rows:
    st.info("No simulation data yet. Go to **Simulation Controls** to configure and start a run.")
    st.stop()

# ── Stage 5.5: Cell Monitoring ──────────────────────────────────────
section_title("Cell Monitoring")

cells = sim.cell_table()
cell_df = pd.DataFrame(cells)

max_v_cell = cell_df.loc[cell_df["voltage_V"].idxmax()]
min_v_cell = cell_df.loc[cell_df["voltage_V"].idxmin()]
hot_cell = cell_df.loc[cell_df["temperature_C"].idxmax()]

c1, c2, c3 = st.columns(3)
with c1:
    metric_card("Highest Voltage", f"{max_v_cell['voltage_V']:.4f} V", f"Cell {int(max_v_cell['cell'])}", color="#ef4444")
with c2:
    metric_card("Lowest Voltage", f"{min_v_cell['voltage_V']:.4f} V", f"Cell {int(min_v_cell['cell'])}", color="#f59e0b")
with c3:
    metric_card("Hottest Cell", f"{hot_cell['temperature_C']:.2f} °C", f"Cell {int(hot_cell['cell'])}", color="#ef4444")

def _highlight(row):
    styles = [""] * len(row)
    if row["cell"] == max_v_cell["cell"]:
        styles = ["background-color: rgba(239,68,68,0.18)"] * len(row)
    elif row["cell"] == min_v_cell["cell"]:
        styles = ["background-color: rgba(245,158,11,0.18)"] * len(row)
    if row["cell"] == hot_cell["cell"]:
        styles[cell_df.columns.get_loc("temperature_C")] = "background-color: rgba(239,68,68,0.30)"
    return styles

st.dataframe(cell_df.style.apply(_highlight, axis=1), use_container_width=True, hide_index=True, height=360)

cc1, cc2 = st.columns(2)
with cc1:
    st.plotly_chart(cell_voltage_bar(cell_df), use_container_width=True)
with cc2:
    st.plotly_chart(cell_temp_bar(cell_df), use_container_width=True)

st.divider()

# ── Stage 5.10: Cell Balancing View ─────────────────────────────────
section_title("Cell Balancing View")

snap = sim.latest_snapshot()
action = sim.latest_action()
row = sim.rows[-1]

b1, b2, b3, b4 = st.columns(4)
with b1:
    metric_card("Max Cell Voltage", f"{row['max_cell_V']:.4f} V")
with b2:
    metric_card("Min Cell Voltage", f"{row['min_cell_V']:.4f} V")
with b3:
    metric_card("Voltage Difference (ΔV)", f"{row['delta_v_mV']:.1f} mV")
with b4:
    active = bool(row["balance_active"])
    metric_card("Balancing Status", "ACTIVE" if active else "idle", color="#22c55e" if active else "#9aa4b2")

if action and action.active and action.targeted_cells:
    targeted = ", ".join(f"Series position {i + 1}" for i in action.targeted_cells)
    st.success(f"Currently balanced cell(s): {targeted}")
else:
    st.caption("No cells currently being balanced.")

df = rows_to_df(sim.rows)
st.plotly_chart(balancing_chart(df), use_container_width=True)
st.plotly_chart(delta_v_chart(df), use_container_width=True)

auto_step_and_rerun()
