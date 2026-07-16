"""
dashboard/pages/simulation.py
==============================
Stage 5.6 — Battery Configuration Panel
Stage 5.7 — Simulation Controls (Start / Pause / Resume / Reset)
Stage 5.8 — Fault Monitoring
"""
from __future__ import annotations

import sys
import os

import streamlit as st
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from dashboard.utils import (
    init_session_state, inject_css, section_title, metric_card,
    status_pill, fault_color, CHEMISTRIES, new_simulation, auto_step_and_rerun,
)
from dashboard.sim_runner import SimConfig

st.set_page_config(page_title="Simulation Controls", page_icon="🎛️", layout="wide")
init_session_state()
inject_css()

st.title("🎛️ Simulation Controls")

# ── Stage 5.6: Configuration Panel ──────────────────────────────────
section_title("Battery Configuration")

cfg: SimConfig = st.session_state.cfg
locked = st.session_state.running

with st.form("config_form"):
    c1, c2, c3 = st.columns(3)
    with c1:
        battery_type = st.selectbox("Battery Chemistry", CHEMISTRIES,
                                     index=CHEMISTRIES.index(cfg.battery_type), disabled=locked)
        mode = st.selectbox("Mode", ["discharge", "charge"],
                             index=["discharge", "charge"].index(cfg.mode), disabled=locked)
        initial_soc_pct = st.slider("Initial SOC (%)", 0, 100, int(cfg.initial_soc * 100), disabled=locked)
    with c2:
        series = st.number_input("Series Cells (S)", min_value=1, max_value=48, value=cfg.series, disabled=locked)
        parallel = st.number_input("Parallel Cells (P)", min_value=1, max_value=16, value=cfg.parallel, disabled=locked)
        capacity = st.number_input("Cell Capacity (Ah)", min_value=0.1, value=float(cfg.capacity), step=0.1, disabled=locked)
    with c3:
        current = st.number_input("Current (A)", min_value=0.1, value=float(cfg.current), step=1.0, disabled=locked)
        duration = st.number_input("Simulation Time (s)", min_value=10.0, value=float(cfg.duration), step=60.0, disabled=locked)
        ambient_temp = st.number_input("Ambient Temperature (°C)", value=float(cfg.ambient_temp), step=1.0, disabled=locked)

    with st.expander("Advanced: balancing, SOH & safety limits"):
        a1, a2, a3 = st.columns(3)
        with a1:
            balancing_enabled = st.checkbox("Balancing Enabled", value=cfg.balancing_enabled, disabled=locked)
            balance_threshold_mv = st.number_input("Balance Threshold (mV)", min_value=1.0,
                                                     value=cfg.balance_threshold_v * 1000, disabled=locked)
            balancing_current_a = st.number_input("Balancing Current (A)", min_value=0.01,
                                                    value=float(cfg.balancing_current_a), step=0.05, disabled=locked)
        with a2:
            soh_enabled = st.checkbox("SOH Tracking Enabled", value=cfg.soh_enabled, disabled=locked)
            cycle_life = st.number_input("Cycle Life (to 80% SOH)", min_value=10, value=cfg.cycle_life, disabled=locked)
            variability = st.number_input("Cell Variability (%)", min_value=0.0, value=float(cfg.variability), disabled=locked)
        with a3:
            overtemp_limit = st.number_input("Overtemp Limit (°C)", value=float(cfg.overtemp_limit), disabled=locked)
            overcurrent_limit = st.number_input("Overcurrent Limit (A)", value=float(cfg.overcurrent_limit), disabled=locked)
            dt = st.number_input("Time Step dt (s)", min_value=1.0, value=float(cfg.dt), disabled=locked)

    submitted = st.form_submit_button("Apply Configuration & Reset", disabled=locked, use_container_width=True)

if submitted:
    new_cfg = SimConfig(
        battery_type=battery_type, series=int(series), parallel=int(parallel),
        capacity=float(capacity), variability=float(variability), ambient_temp=float(ambient_temp),
        initial_soc=initial_soc_pct / 100.0, current=float(current), duration=float(duration),
        mode=mode, dt=float(dt), balancing_enabled=balancing_enabled,
        balance_threshold_v=balance_threshold_mv / 1000.0, balancing_current_a=float(balancing_current_a),
        soh_enabled=soh_enabled, rated_capacity_ah=float(capacity), cycle_life=int(cycle_life),
        overtemp_limit=float(overtemp_limit), overcurrent_limit=float(overcurrent_limit),
    )
    new_simulation(new_cfg)
    st.success("Configuration applied. Simulation reset — head to the controls below to Start.")
    st.rerun()

st.divider()

# ── Stage 5.7: Simulation Controls ──────────────────────────────────
section_title("Simulation Controls")

sim = st.session_state.sim
if sim is None:
    new_simulation(st.session_state.cfg)
    sim = st.session_state.sim

b1, b2, b3, b4, b5 = st.columns(5)
with b1:
    if st.button("▶ Start", use_container_width=True,
                 disabled=st.session_state.running or (sim.finished and sim.t > 0)):
        st.session_state.running = True
        st.session_state.status_label = "Simulation Running"
        st.rerun()
with b2:
    if st.button("⏸ Pause", use_container_width=True, disabled=not st.session_state.running):
        st.session_state.running = False
        st.session_state.status_label = "Simulation Stopped"
        st.rerun()
with b3:
    if st.button("⏵ Resume", use_container_width=True,
                 disabled=st.session_state.running or sim.finished or sim.t == 0):
        st.session_state.running = True
        st.session_state.status_label = "Simulation Running"
        st.rerun()
with b4:
    if st.button("⟲ Reset", use_container_width=True):
        new_simulation(st.session_state.cfg)
        st.session_state.status_label = "Not started"
        st.rerun()
with b5:
    speed = st.selectbox("Speed", [1, 2, 4, 8, 16], index=[1, 2, 4, 8, 16].index(st.session_state.steps_per_frame))
    st.session_state.steps_per_frame = speed

if sim.finished and sim.t > 0:
    st.session_state.running = False
    st.session_state.status_label = f"Simulation Completed ({sim.stop_reason})"

status_map = {
    "Simulation Running": "#22c55e",
    "Simulation Stopped": "#f59e0b",
    "Not started": "#9aa4b2",
    "Configured": "#9aa4b2",
}
status_color = status_map.get(st.session_state.status_label, "#06b6d4")
st.markdown(status_pill(st.session_state.status_label, status_color), unsafe_allow_html=True)

progress = min(1.0, sim.t / sim.cfg.duration) if sim.cfg.duration else 0.0
st.progress(progress, text=f"t = {sim.t:.0f}s / {sim.cfg.duration:.0f}s")

# ── Stage 5.8: Fault Monitoring ─────────────────────────────────────
st.divider()
section_title("Fault Monitoring")

latest_row = sim.rows[-1] if sim.rows else None
codes = latest_row["fault_codes"].split("|") if latest_row and latest_row["fault_codes"] != "OK" else []

fc1, fc2, fc3, fc4 = st.columns(4)
for col, code in zip([fc1, fc2, fc3, fc4], ["OVP", "UVP", "OTP", "OCP"]):
    active = any(f.code == code for f in sim.fault_history[-5:] if f.code == code) and code in [c for c in codes]
    color = "#ef4444" if active else "#22c55e"
    with col:
        metric_card(code, "ACTIVE" if active else "clear", color=color)

if not sim.fault_history:
    st.info("No faults recorded. Visual indicator: 🟢 all systems nominal.")
else:
    hist_df = pd.DataFrame([
        {"time_s": f.time_s, "code": f.code, "level": f.level, "message": f.message}
        for f in sim.fault_history
    ])
    st.dataframe(hist_df.iloc[::-1], use_container_width=True, hide_index=True)

# ── Animation loop: advance simulation while "running" ─────────────
auto_step_and_rerun()
