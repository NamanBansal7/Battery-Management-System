"""
Visualizer — Phase 1 + 2 + 3 + 4
====================================
12-panel figure (3×4 grid):

  Row 1 — Pack Overview
    1. Pack Voltage + cell band
    2. Temperature
    3. Pack Current
    4. SOC: True vs Estimated

  Row 2 — Phase 2+3
    5. SOC Estimation Error
    6. Cell ΔV + balancing events
    7. Balancing activity strip
    8. Energy wasted in shunts

  Row 3 — Phase 4 (SOH)
    9.  SOH% vs Time
    10. Remaining Capacity vs Time
    11. Internal Resistance vs Time
    12. Temperature Acceleration Factor vs Time

Stage 4.9 multi-cycle plots are in soh/analytics.py (plot_aging_curves).
"""

from __future__ import annotations
import os
from typing import List

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.gridspec as gridspec
    from matplotlib.patches import Patch
    _MPL = True
except ImportError:
    _MPL = False

_P = {
    "blue":   "#1a6faf", "green":  "#2ca87f", "red":    "#c0392b",
    "orange": "#e07b39", "purple": "#7d5ba6", "dark":   "#1a1a2e",
    "teal":   "#0f7b6c", "gold":   "#c9a227", "gray":   "#888888",
    "lime":   "#5cb85c", "pink":   "#e75480", "navy":   "#1b3a6b",
}


class Visualizer:
    def __init__(self, data: List[dict]):
        self.data = data

    def _col(self, key, default=0.0):
        return [r.get(key, default) for r in self.data]

    # ------------------------------------------------------------------
    def plot_all(
        self,
        save_path: str = "output/simulation_plots.png",
        show: bool = False,
        title: str = "Battery Management System — Phase 1–4",
    ):
        if not _MPL:
            print("  pip install matplotlib"); return None

        t   = self._col("time_s")
        pv  = self._col("pack_voltage_V")
        pc  = self._col("pack_current_A")
        pt  = self._col("pack_temp_C")
        mxt = self._col("max_temp_C")
        ts  = self._col("true_soc_pct")
        cc  = self._col("cc_soc_pct")
        hyb = self._col("hybrid_soc_pct")
        ecc = self._col("cc_error_pct")
        ehyb= self._col("hybrid_error_pct")
        mnv = self._col("min_cell_V")
        mxv = self._col("max_cell_V")
        dv  = self._col("delta_v_mV")
        bal = self._col("balance_active")
        ew  = self._col("energy_wasted_j")
        # Phase 4
        soh = self._col("soh_pct",                100.0)
        cap = self._col("remaining_capacity_ah",   3.0)
        res = self._col("internal_resistance_mohm", 50.0)
        taf = self._col("temp_accel_factor",        1.0)

        cum_e = []
        total = 0.0
        for e in ew:
            total += e; cum_e.append(total)

        fig = plt.figure(figsize=(20, 15), facecolor="#f4f4f4")
        fig.suptitle(title, fontsize=14, fontweight="bold", y=0.99)
        gs  = gridspec.GridSpec(
            3, 4, figure=fig,
            hspace=0.48, wspace=0.30,
            top=0.95, bottom=0.05, left=0.05, right=0.98,
        )
        lw = dict(lw=1.5)

        # ── Row 1 ─────────────────────────────────────────────────────
        ax = fig.add_subplot(gs[0, 0])
        ax.plot(t, pv,  color=_P["blue"],  label="Pack V", **lw)
        ax.plot(t, mxv, color=_P["green"], ls="--", lw=1.0, label="Max cell")
        ax.plot(t, mnv, color=_P["red"],   ls="--", lw=1.0, label="Min cell")
        ax.fill_between(t, mnv, mxv, alpha=0.07, color=_P["blue"])
        _s(ax, "Pack Voltage", "V"); ax.legend(fontsize=7, framealpha=0.4)

        ax = fig.add_subplot(gs[0, 1])
        ax.plot(t, pt,  color=_P["orange"], label="Avg", **lw)
        ax.plot(t, mxt, color=_P["red"],    ls="--", lw=1.0, label="Max")
        ax.fill_between(t, pt, mxt, alpha=0.10, color=_P["orange"])
        _s(ax, "Temperature", "°C"); ax.legend(fontsize=7, framealpha=0.4)

        ax = fig.add_subplot(gs[0, 2])
        ax.plot(t, pc, color=_P["purple"], **lw)
        ax.axhline(0, color=_P["gray"], lw=0.6, ls="--")
        _s(ax, "Pack Current", "A")

        ax = fig.add_subplot(gs[0, 3])
        ax.plot(t, ts,  color=_P["dark"],   lw=2.0, label="True")
        ax.plot(t, cc,  color=_P["orange"], ls="--", lw=1.2, label="CC")
        ax.plot(t, hyb, color=_P["teal"],   ls="-.", lw=1.2, label="Hybrid")
        ax.set_ylim(-2, 102)
        _s(ax, "SOC: True vs Estimated", "%"); ax.legend(fontsize=7, framealpha=0.4)

        # ── Row 2 ─────────────────────────────────────────────────────
        ax = fig.add_subplot(gs[1, 0])
        ax.plot(t, ecc,  color=_P["orange"], ls="--", lw=1.2, label="CC")
        ax.plot(t, ehyb, color=_P["teal"],   ls="-.", lw=1.2, label="Hybrid")
        ax.fill_between(t, ehyb, alpha=0.15, color=_P["teal"])
        _s(ax, "SOC Error", "|Err| %"); ax.legend(fontsize=7, framealpha=0.4)

        ax = fig.add_subplot(gs[1, 1])
        ax.plot(t, dv, color=_P["gold"], **lw)
        _shade(ax, t, bal, "#2ca87f", 0.20)
        ax.legend(handles=[
            Patch(facecolor=_P["gold"],  label="ΔV (mV)"),
            Patch(facecolor="#2ca87f", alpha=0.5, label="Balancing"),
        ], fontsize=7, framealpha=0.4)
        _s(ax, "Voltage Spread ΔV", "mV")

        ax = fig.add_subplot(gs[1, 2])
        ax.fill_between(t, bal, alpha=0.7, color=_P["teal"], step="post")
        ax.set_ylim(-0.1, 1.5)
        ax.set_yticks([0, 1]); ax.set_yticklabels(["OFF", "ON"], fontsize=8)
        _s(ax, "Balancing Active", "")

        ax = fig.add_subplot(gs[1, 3])
        ax.plot(t, cum_e, color=_P["red"], **lw)
        ax.fill_between(t, cum_e, alpha=0.12, color=_P["red"])
        _s(ax, "Shunt Energy Wasted", "J (cumul.)")

        # ── Row 3 — Phase 4 SOH ───────────────────────────────────────
        ax = fig.add_subplot(gs[2, 0])
        ax.plot(t, soh, color=_P["lime"], **lw)
        ax.axhline(80, color=_P["red"],    lw=0.9, ls="--", label="EOL (80%)")
        ax.axhline(95, color=_P["green"],  lw=0.9, ls=":", label="Excellent (95%)")
        ax.set_ylim(0, 105)
        _s(ax, "State of Health (SOH)", "%"); ax.legend(fontsize=7, framealpha=0.4)

        ax = fig.add_subplot(gs[2, 1])
        ax.plot(t, cap, color=_P["blue"], **lw)
        _s(ax, "Remaining Capacity", "Ah")

        ax = fig.add_subplot(gs[2, 2])
        ax.plot(t, res, color=_P["pink"], **lw)
        _s(ax, "Internal Resistance", "mΩ")

        ax = fig.add_subplot(gs[2, 3])
        ax.plot(t, taf, color=_P["navy"], **lw)
        ax.axhline(1.0, color=_P["gray"], lw=0.6, ls="--", label="Baseline (1×)")
        ax.axhline(2.5, color=_P["orange"], lw=0.6, ls="--", label="Severe (2.5×)")
        _s(ax, "Temp Accel Factor", "×"); ax.legend(fontsize=7, framealpha=0.4)

        os.makedirs(os.path.dirname(save_path) or ".", exist_ok=True)
        fig.savefig(save_path, dpi=150, bbox_inches="tight", facecolor="#f4f4f4")
        print(f"  Plot → {os.path.abspath(save_path)}")
        plt.close(fig)
        return os.path.abspath(save_path)


def _s(ax, title, ylabel):
    ax.set_title(title, fontsize=9, fontweight="bold")
    ax.set_xlabel("Time (s)", fontsize=8)
    if ylabel: ax.set_ylabel(ylabel, fontsize=8)
    ax.grid(True, alpha=0.22, lw=0.5)
    ax.tick_params(labelsize=8)


def _shade(ax, t, flags, color, alpha):
    in_r = False; ts = None
    for ti, f in zip(t, flags):
        if f and not in_r:   ts = ti; in_r = True
        elif not f and in_r: ax.axvspan(ts, ti, alpha=alpha, color=color, lw=0); in_r = False
    if in_r and ts: ax.axvspan(ts, t[-1], alpha=alpha, color=color, lw=0)


# ── Stage 4.9: multi-cycle aging plots ────────────────────────────────
def plot_aging_curves(history, save_path="output/aging_curves.png"):
    """Generate SOH / Capacity / Resistance vs cycle-count plots."""
    if not _MPL: print("pip install matplotlib"); return
    from soh.analytics import CycleRecord

    cycles = [r.cycle_number       for r in history]
    equiv  = [r.equiv_cycles       for r in history]
    soh    = [r.soh_pct            for r in history]
    cap    = [r.remaining_capacity for r in history]
    res    = [r.internal_resistance * 1000 for r in history]
    taf    = [r.temp_accel_factor  for r in history]
    avg_t  = [r.avg_temp_c         for r in history]

    fig, axes = plt.subplots(2, 3, figsize=(16, 9), facecolor="#f4f4f4")
    fig.suptitle("Stage 4.9 — Battery Aging Analysis (Multi-Cycle)", fontsize=13, fontweight="bold")

    lw = dict(lw=1.8)

    ax = axes[0][0]
    ax.plot(equiv, soh, color="#5cb85c", **lw)
    ax.axhline(80, color="#c0392b",  lw=1.0, ls="--", label="EOL 80%")
    ax.axhline(95, color="#2ca87f",  lw=0.8, ls=":", label="Excellent 95%")
    ax.set_ylim(60, 102); ax.fill_between(equiv, soh, 80, where=[s>80 for s in soh], alpha=0.10, color="#5cb85c")
    _s2(ax, "SOH vs Equivalent Cycles", "Equiv. Cycles", "SOH (%)"); ax.legend(fontsize=8)

    ax = axes[0][1]
    rated_c = cap[0] if cap else 3.0
    ax.plot(equiv, cap, color="#1a6faf", **lw)
    ax.axhline(rated_c * 0.80, color="#c0392b", lw=1.0, ls="--", label="80% EOL threshold")
    _s2(ax, "Capacity Fade vs Cycles", "Equiv. Cycles", "Remaining Capacity (Ah)"); ax.legend(fontsize=8)

    ax = axes[0][2]
    ax.plot(equiv, res, color="#e75480", **lw)
    _s2(ax, "Internal Resistance Growth vs Cycles", "Equiv. Cycles", "Resistance (mΩ)")

    ax = axes[1][0]
    ax.plot(equiv, taf, color="#1b3a6b", **lw)
    ax.axhline(1.0, color="#888", lw=0.8, ls="--", label="Baseline")
    ax.axhline(2.5, color="#e07b39", lw=0.8, ls="--", label="Severe (45°C)")
    _s2(ax, "Temperature Acceleration Factor", "Equiv. Cycles", "Factor (×)"); ax.legend(fontsize=8)

    ax = axes[1][1]
    ax.plot(equiv, avg_t, color="#e07b39", **lw)
    ax.axhline(35, color="#c9a227",  lw=0.8, ls="--", label="Accel. threshold 35°C")
    ax.axhline(45, color="#c0392b",  lw=0.8, ls="--", label="Severe threshold 45°C")
    _s2(ax, "Avg Pack Temp During Aging", "Equiv. Cycles", "Temp (°C)"); ax.legend(fontsize=8)

    ax = axes[1][2]
    fade_pct = [(1 - c / rated_c) * 100 for c in cap]
    res_rated = res[0] if res else 50
    grow_pct  = [(r / res_rated - 1) * 100 for r in res]
    ax.plot(equiv, fade_pct, color="#1a6faf",  **lw, label="Capacity fade %")
    ax.plot(equiv, grow_pct, color="#e75480",  **lw, label="Resistance growth %")
    _s2(ax, "Degradation % vs Cycles", "Equiv. Cycles", "Change (%)"); ax.legend(fontsize=8)

    os.makedirs(os.path.dirname(save_path) or ".", exist_ok=True)
    fig.tight_layout()
    fig.savefig(save_path, dpi=150, bbox_inches="tight", facecolor="#f4f4f4")
    print(f"  Aging curves → {os.path.abspath(save_path)}")
    plt.close(fig)
    return os.path.abspath(save_path)


def _s2(ax, title, xlabel, ylabel):
    ax.set_title(title, fontsize=9, fontweight="bold")
    ax.set_xlabel(xlabel, fontsize=8); ax.set_ylabel(ylabel, fontsize=8)
    ax.grid(True, alpha=0.22, lw=0.5); ax.tick_params(labelsize=8)
