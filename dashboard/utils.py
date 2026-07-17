"""
dashboard/utils.py
==================
Shared session-state bootstrap, styling, and small formatting helpers used
by every page. Keeping this in one place is what lets Stage 5.13 (dark
mode, status colors, typography) apply consistently across the whole app.
"""
from __future__ import annotations

import sys
import os
from typing import Optional

import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dashboard.sim_runner import LiveSimulator, SimConfig

CHEMISTRIES = ["Li-Ion", "LFP", "NMC", "NiMH"]

STATUS_COLORS = {
    "Excellent": "#22c55e",
    "Good": "#84cc16",
    "Aging": "#f59e0b",
    "Replacement Recommended": "#ef4444",
}

FAULT_COLORS = {"OK": "#22c55e", "WARNING": "#f59e0b", "ERROR": "#ef4444"}


# ──────────────────────────────────────────────────────────────────────
def init_session_state() -> None:
    """Called at the top of every page. Idempotent."""
    defaults = {
        "sim": None,                # LiveSimulator | None
        "cfg": SimConfig(),         # last-used configuration
        "running": False,           # Start/Pause/Resume state (Stage 5.7)
        "status_label": "Not started",
        "steps_per_frame": 4,       # sim ticks advanced per animation frame
        "playback_delay": 0.05,     # seconds between frames
        "last_aging_history": None, # cached Stage 5.9 multi-cycle run
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def new_simulation(cfg: SimConfig) -> None:
    st.session_state.sim = LiveSimulator(cfg)
    st.session_state.cfg = cfg
    st.session_state.running = False
    st.session_state.status_label = "Configured"


def get_sim() -> Optional[LiveSimulator]:
    return st.session_state.get("sim")


# ──────────────────────────────────────────────────────────────────────
def inject_css() -> None:
    """Single fixed dark theme (light mode removed)."""
    bg         = "#0e1117"
    sidebar_bg = "#11151c"
    card_bg    = "#171b24"
    text       = "#e6e6e6"
    subtext    = "#9aa4b2"
    border     = "#262b36"
    input_bg   = "#1c212c"

    st.markdown(
        f"""
        <style>
        .stApp {{ background-color: {bg}; }}
        [data-testid="stHeader"] {{ background-color: {bg}; }}
        [data-testid="stSidebar"] {{ background-color: {sidebar_bg}; border-right: 1px solid {border}; }}
        [data-testid="stSidebar"] * {{ color: {text} !important; }}

        html, body, [class*="css"] {{
            font-family: "Inter", "Segoe UI", system-ui, sans-serif;
        }}

        h1, h2, h3, h4, h5, h6, p, span, label, li,
        [data-testid="stMarkdownContainer"],
        [data-testid="stMetricValue"], [data-testid="stMetricLabel"] {{
            color: {text} !important;
        }}
        [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] * {{
            color: {subtext} !important;
        }}
        hr {{ border-color: {border} !important; }}

        [data-baseweb="select"] > div, .stNumberInput input, .stTextInput input {{
            background-color: {input_bg} !important;
            color: {text} !important;
            border-color: {border} !important;
        }}
        [data-baseweb="select"] * {{ color: {text} !important; }}
        [data-baseweb="popover"] * {{ color: {text} !important; }}
        div[data-baseweb="popover"] {{ background-color: {input_bg} !important; }}

        .stButton > button, .stDownloadButton > button {{
            background-color: {card_bg};
            color: {text} !important;
            border: 1px solid {border};
        }}

        .bms-card {{
            background: {card_bg};
            border: 1px solid {border};
            border-radius: 12px;
            padding: 16px 18px;
            margin-bottom: 10px;
        }}
        .bms-card h4 {{
            margin: 0 0 6px 0;
            font-size: 0.80rem;
            font-weight: 600;
            letter-spacing: .04em;
            text-transform: uppercase;
            color: {subtext} !important;
        }}
        .bms-card .value {{
            font-size: 1.6rem;
            font-weight: 700;
            color: {text} !important;
        }}
        .bms-card .sub {{
            font-size: 0.78rem;
            color: {subtext} !important;
            margin-top: 2px;
        }}
        .status-pill {{
            display: inline-block;
            padding: 3px 12px;
            border-radius: 999px;
            font-weight: 600;
            font-size: 0.80rem;
        }}
        .section-title {{
            font-size: 1.05rem;
            font-weight: 700;
            color: {text} !important;
            margin: 6px 0 10px 0;
            border-left: 4px solid #6366f1;
            padding-left: 10px;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def status_pill(text: str, color: str) -> str:
    return f'<span class="status-pill" style="background:{color}22;color:{color};">{text}</span>'


def metric_card(label: str, value: str, sub: str = "", color: Optional[str] = None) -> None:
    color_style = f"color:{color};" if color else ""
    st.markdown(
        f"""
        <div class="bms-card">
            <h4>{label}</h4>
            <div class="value" style="{color_style}">{value}</div>
            <div class="sub">{sub}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def section_title(text: str) -> None:
    st.markdown(f'<div class="section-title">{text}</div>', unsafe_allow_html=True)


def health_color(label: str) -> str:
    return STATUS_COLORS.get(label, "#9aa4b2")


def fault_color(level: str) -> str:
    return FAULT_COLORS.get(level, "#9aa4b2")


def auto_step_and_rerun() -> None:
    """
    Shared live-playback tick. Any page can call this at the very end of its
    render — since only one Streamlit page executes per rerun, it's safe to
    include on every page: whichever page the user is looking at is the one
    that advances the simulation and refreshes its charts, so Stage 5.4's
    "continuously updating charts" work no matter which page is open.
    """
    import time
    sim = get_sim()
    if sim is None or not st.session_state.get("running"):
        return
    if sim.finished:
        st.session_state.running = False
        st.session_state.status_label = f"Simulation Completed ({sim.stop_reason})"
        return
    for _ in range(st.session_state.get("steps_per_frame", 4)):
        sim.step()
        if sim.finished:
            break
    time.sleep(st.session_state.get("playback_delay", 0.05))
    st.rerun()
