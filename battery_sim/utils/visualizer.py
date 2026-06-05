"""
Stage 12 — Visualization
--------------------------
Generates publication-quality plots from logged simulation data
using Matplotlib.

Plots produced:
  1. Pack Voltage + Cell Voltage Band  vs Time
  2. Temperature (pack avg, max)        vs Time
  3. Pack Current                        vs Time
  4. State of Charge                     vs Time

All plots share a common time axis and are arranged in a 2×2 grid.
"""

from __future__ import annotations
import os
from typing import List, Optional

try:
    import matplotlib
    matplotlib.use("Agg")          # safe backend (no display required)
    import matplotlib.pyplot as plt
    import matplotlib.gridspec as gridspec
    _HAS_MPL = True
except ImportError:
    _HAS_MPL = False


class Visualizer:
    """
    Parameters
    ----------
    data : list[dict]  – rows from DataLogger.data
    """

    def __init__(self, data: List[dict]):
        self.data = data

    # ------------------------------------------------------------------
    def _col(self, key: str) -> list:
        return [r[key] for r in self.data]

    # ------------------------------------------------------------------
    def plot_all(
        self,
        save_path: str = "output/simulation_plots.png",
        show: bool = True,
        title: str = "Battery Pack Simulation",
    ) -> Optional[str]:
        """
        Render all four panels into a single figure.
        Returns the absolute path of the saved file, or None if
        matplotlib is not installed.
        """
        if not _HAS_MPL:
            print("  [Visualizer] matplotlib not installed — skipping plots.")
            print("  Install with:  pip install matplotlib")
            return None

        t  = self._col("time_s")
        pv = self._col("pack_voltage_V")
        pc = self._col("pack_current_A")
        ps = self._col("avg_soc_pct")
        pt = self._col("pack_temp_C")
        mx = self._col("max_temp_C")
        mn = self._col("min_cell_V")
        mxv = self._col("max_cell_V")
        av = self._col("avg_cell_V")

        fig = plt.figure(figsize=(13, 8), facecolor="#fafafa")
        fig.suptitle(title, fontsize=14, fontweight="bold", y=0.97)

        gs = gridspec.GridSpec(2, 2, figure=fig, hspace=0.38, wspace=0.30)

        # ── Panel 1: Voltage ─────────────────────────────────────────
        ax1 = fig.add_subplot(gs[0, 0])
        ax1.plot(t, pv, color="#1a6faf", lw=1.8, label="Pack Voltage")
        ax1.plot(t, mxv, color="#2ca87f", lw=1.0, ls="--", label="Max Cell V")
        ax1.plot(t, mn,  color="#c0392b", lw=1.0, ls="--", label="Min Cell V")
        ax1.fill_between(t, mn, mxv, alpha=0.08, color="#1a6faf")
        ax1.set_xlabel("Time (s)", fontsize=9)
        ax1.set_ylabel("Voltage (V)", fontsize=9)
        ax1.set_title("Pack & Cell Voltage", fontsize=10, fontweight="bold")
        ax1.legend(fontsize=8, framealpha=0.4)
        ax1.grid(True, alpha=0.3, lw=0.5)
        ax1.tick_params(labelsize=8)

        # ── Panel 2: Temperature ─────────────────────────────────────
        ax2 = fig.add_subplot(gs[0, 1])
        ax2.plot(t, pt, color="#e07b39", lw=1.8, label="Avg Temp")
        ax2.plot(t, mx, color="#c0392b", lw=1.0, ls="--", label="Max Cell Temp")
        ax2.fill_between(t, pt, mx, alpha=0.10, color="#e07b39")
        ax2.set_xlabel("Time (s)", fontsize=9)
        ax2.set_ylabel("Temperature (°C)", fontsize=9)
        ax2.set_title("Pack Temperature", fontsize=10, fontweight="bold")
        ax2.legend(fontsize=8, framealpha=0.4)
        ax2.grid(True, alpha=0.3, lw=0.5)
        ax2.tick_params(labelsize=8)

        # ── Panel 3: Current ─────────────────────────────────────────
        ax3 = fig.add_subplot(gs[1, 0])
        ax3.plot(t, pc, color="#7d5ba6", lw=1.8, label="Pack Current")
        ax3.axhline(0, color="gray", lw=0.7, ls="--", alpha=0.5)
        ax3.set_xlabel("Time (s)", fontsize=9)
        ax3.set_ylabel("Current (A)", fontsize=9)
        ax3.set_title("Pack Current", fontsize=10, fontweight="bold")
        ax3.legend(fontsize=8, framealpha=0.4)
        ax3.grid(True, alpha=0.3, lw=0.5)
        ax3.tick_params(labelsize=8)

        # ── Panel 4: SOC ─────────────────────────────────────────────
        ax4 = fig.add_subplot(gs[1, 1])
        ax4.plot(t, ps, color="#27ae60", lw=1.8, label="Pack SOC")
        ax4.fill_between(t, 0, ps, alpha=0.10, color="#27ae60")
        ax4.set_ylim(-2, 102)
        ax4.set_xlabel("Time (s)", fontsize=9)
        ax4.set_ylabel("SOC (%)", fontsize=9)
        ax4.set_title("State of Charge", fontsize=10, fontweight="bold")
        ax4.legend(fontsize=8, framealpha=0.4)
        ax4.grid(True, alpha=0.3, lw=0.5)
        ax4.tick_params(labelsize=8)

        os.makedirs(os.path.dirname(save_path) or ".", exist_ok=True)
        fig.savefig(save_path, dpi=150, bbox_inches="tight", facecolor="#fafafa")
        print(f"  Plot saved → {os.path.abspath(save_path)}")

        if show:
            try:
                matplotlib.use("TkAgg")
                plt.show()
            except Exception:
                pass   # headless environment — file already saved

        plt.close(fig)
        return os.path.abspath(save_path)

    # ------------------------------------------------------------------
    def plot_voltage(self, ax=None):
        """Single-panel voltage plot (re-usable in notebooks)."""
        if not _HAS_MPL:
            return
        standalone = ax is None
        if standalone:
            _, ax = plt.subplots(figsize=(8, 4))
        t  = self._col("time_s")
        ax.plot(t, self._col("pack_voltage_V"), lw=1.8, color="#1a6faf", label="Pack V")
        ax.plot(t, self._col("min_cell_V"),     lw=1.0, ls="--", color="#c0392b", label="Min cell V")
        ax.plot(t, self._col("max_cell_V"),     lw=1.0, ls="--", color="#2ca87f", label="Max cell V")
        ax.set_xlabel("Time (s)"); ax.set_ylabel("Voltage (V)")
        ax.set_title("Voltage vs Time"); ax.legend(); ax.grid(alpha=0.3)
        if standalone:
            plt.tight_layout(); plt.show()
