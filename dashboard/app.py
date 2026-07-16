"""
dashboard/app.py
==================
Entry point for the BMS Dashboard (Phase 5).

Run with:
    streamlit run dashboard/app.py

Stage 5.2 architecture:
    dashboard/
    ├── app.py            <- you are here
    ├── pages/
    │   ├── overview.py    Stage 5.3 + 5.4
    │   ├── battery.py     Stage 5.5 + 5.10
    │   ├── simulation.py  Stage 5.6 + 5.7 + 5.8
    │   └── reports.py     Stage 5.9 + 5.11 + 5.12
    ├── charts.py
    ├── sim_runner.py
    └── utils.py
"""
from __future__ import annotations

import sys
import os

import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dashboard.utils import init_session_state, inject_css, health_color, status_pill

st.set_page_config(page_title="BMS Dashboard", page_icon="🔋", layout="wide")
init_session_state()
inject_css()

overview_page = st.Page("pages/overview.py", title="Overview", icon="🔋", default=True)
battery_page = st.Page("pages/battery.py", title="Cell Monitor", icon="🧩")
simulation_page = st.Page("pages/simulation.py", title="Simulation Controls", icon="🎛️")
reports_page = st.Page("pages/reports.py", title="Reports", icon="📊")

nav = st.navigation([overview_page, battery_page, simulation_page, reports_page])

with st.sidebar:
    st.markdown("## 🔋 Battery Management System")
    st.caption("Simulation Engine · Live Dashboard")
    st.divider()

    sim = st.session_state.get("sim")
    if sim is not None:
        st.markdown("**Current configuration**")
        st.write(f"{sim.cfg.battery_type} · {sim.cfg.series}S{sim.cfg.parallel}P")
        st.write(f"{sim.cfg.mode.title()} @ {sim.cfg.current:.1f} A")
        if sim.rows:
            last = sim.rows[-1]
            st.markdown(
                status_pill(last.get("health_label", "N/A"), health_color(last.get("health_label", ""))),
                unsafe_allow_html=True,
            )
    else:
        st.info("No simulation configured yet.")

    st.divider()
    st.toggle("Dark mode", key="dark_mode")
    st.caption("Battery Management System — Phase 5 Dashboard")

nav.run()
