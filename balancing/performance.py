"""
Stage 3.9 — Balancing Performance Analyser
============================================
Runs two identical simulations side-by-side:
  Run A: balancing DISABLED
  Run B: balancing ENABLED

Then computes and prints a full comparison report.

Metrics:
    Initial ΔV         mV  (should be same for both)
    Final ΔV           mV
    Max ΔV observed    mV
    Mean ΔV            mV
    ΔV reduction       %
    Balancing events   count
    Energy wasted      J
"""

from __future__ import annotations
from typing import Dict, List


def analyse(
    rows_no_bal: List[dict],
    rows_with_bal: List[dict],
) -> str:
    """
    Compare two simulation logs (no-balancing vs with-balancing).

    Parameters
    ----------
    rows_no_bal    : list[dict]  CSV rows from balancing-disabled run
    rows_with_bal  : list[dict]  CSV rows from balancing-enabled run

    Returns
    -------
    str  formatted report
    """

    def dv(rows):
        return [r.get("delta_v_mV", 0.0) for r in rows]

    def stat(series):
        if not series:
            return dict(initial=0, final=0, max_=0, mean=0)
        return dict(
            initial = series[0],
            final   = series[-1],
            max_    = max(series),
            mean    = sum(series) / len(series),
        )

    a = stat(dv(rows_no_bal))
    b = stat(dv(rows_with_bal))

    bal_ticks   = sum(r.get("balance_active", 0) for r in rows_with_bal)
    e_wasted_j  = sum(r.get("energy_wasted_j", 0.0) for r in rows_with_bal)
    improvement = (1 - b["final"] / max(a["final"], 1e-9)) * 100

    lines = [
        "",
        "  ╔══════════════════════════════════════════════════════╗",
        "  ║       Stage 3.9 — Balancing Performance Report      ║",
        "  ╚══════════════════════════════════════════════════════╝",
        "",
        f"  {'Metric':<28} {'No Balancing':>14} {'With Balancing':>15}",
        "  " + "─" * 60,
        f"  {'Initial ΔV (mV)':<28} {a['initial']:>14.1f} {b['initial']:>15.1f}",
        f"  {'Final ΔV (mV)':<28} {a['final']:>14.1f} {b['final']:>15.1f}",
        f"  {'Max ΔV observed (mV)':<28} {a['max_']:>14.1f} {b['max_']:>15.1f}",
        f"  {'Mean ΔV (mV)':<28} {a['mean']:>14.1f} {b['mean']:>15.1f}",
        "  " + "─" * 60,
        f"  {'ΔV Reduction':<28} {'—':>14} {improvement:>14.1f}%",
        f"  {'Balancing ticks':<28} {'—':>14} {bal_ticks:>15}",
        f"  {'Energy wasted (J)':<28} {'—':>14} {e_wasted_j:>15.3f}",
        f"  {'Energy wasted (Wh)':<28} {'—':>14} {e_wasted_j/3600:>15.5f}",
        "  " + "─" * 60,
    ]

    verdict = "✅ Balancing significantly reduced cell imbalance." if improvement > 20 else \
              "⚠️  Balancing had limited effect — consider lower threshold or higher I_bal."
    lines += [f"\n  {verdict}", ""]
    return "\n".join(lines)


def build_comparison_plots(
    rows_no_bal: List[dict],
    rows_with_bal: List[dict],
    save_path: str = "output/balancing_comparison.png",
) -> str:
    """
    Stage 3.8 & 3.9: Side-by-side ΔV plots for the two runs.
    Returns absolute path of saved file.
    """
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("  [Visualizer] pip install matplotlib")
        return ""

    import os

    t_a   = [r["time_s"]    for r in rows_no_bal]
    dv_a  = [r.get("delta_v_mV", 0) for r in rows_no_bal]
    mnv_a = [r.get("min_cell_V", 0) for r in rows_no_bal]
    mxv_a = [r.get("max_cell_V", 0) for r in rows_no_bal]

    t_b   = [r["time_s"]    for r in rows_with_bal]
    dv_b  = [r.get("delta_v_mV", 0) for r in rows_with_bal]
    mnv_b = [r.get("min_cell_V", 0) for r in rows_with_bal]
    mxv_b = [r.get("max_cell_V", 0) for r in rows_with_bal]
    bal_b = [r.get("balance_active", 0) for r in rows_with_bal]

    fig, axes = plt.subplots(2, 2, figsize=(13, 8), facecolor="#f5f5f5")
    fig.suptitle("Stage 3.9 — Balancing Performance Comparison", fontsize=12, fontweight="bold")

    # ── (0,0) ΔV — no balancing ──────────────────────────────────────
    ax = axes[0][0]
    ax.plot(t_a, dv_a, color="#c9a227", lw=1.5)
    ax.set_title("ΔV — No Balancing", fontsize=10, fontweight="bold")
    ax.set_ylabel("ΔV (mV)", fontsize=9); ax.set_xlabel("Time (s)", fontsize=9)
    ax.grid(True, alpha=0.25); ax.tick_params(labelsize=8)

    # ── (0,1) ΔV — with balancing ────────────────────────────────────
    ax = axes[0][1]
    ax.plot(t_b, dv_b, color="#2ca87f", lw=1.5, label="ΔV")
    _shade_active(ax, t_b, bal_b, "#2ca87f", 0.18)
    ax.set_title("ΔV — With Balancing  (green = active)", fontsize=10, fontweight="bold")
    ax.set_ylabel("ΔV (mV)", fontsize=9); ax.set_xlabel("Time (s)", fontsize=9)
    ax.grid(True, alpha=0.25); ax.tick_params(labelsize=8)

    # ── (1,0) Cell voltage band — no balancing ───────────────────────
    ax = axes[1][0]
    ax.plot(t_a, mxv_a, color="#2ca87f", lw=1.5, label="Max V")
    ax.plot(t_a, mnv_a, color="#c0392b", lw=1.5, label="Min V")
    ax.fill_between(t_a, mnv_a, mxv_a, alpha=0.12, color="#1a6faf")
    ax.set_title("Cell Voltage Band — No Balancing", fontsize=10, fontweight="bold")
    ax.set_ylabel("V / cell", fontsize=9); ax.set_xlabel("Time (s)", fontsize=9)
    ax.legend(fontsize=8, framealpha=0.4); ax.grid(True, alpha=0.25); ax.tick_params(labelsize=8)

    # ── (1,1) Cell voltage band — with balancing ─────────────────────
    ax = axes[1][1]
    ax.plot(t_b, mxv_b, color="#2ca87f", lw=1.5, label="Max V")
    ax.plot(t_b, mnv_b, color="#c0392b", lw=1.5, label="Min V")
    ax.fill_between(t_b, mnv_b, mxv_b, alpha=0.12, color="#1a6faf")
    ax.set_title("Cell Voltage Band — With Balancing", fontsize=10, fontweight="bold")
    ax.set_ylabel("V / cell", fontsize=9); ax.set_xlabel("Time (s)", fontsize=9)
    ax.legend(fontsize=8, framealpha=0.4); ax.grid(True, alpha=0.25); ax.tick_params(labelsize=8)

    os.makedirs(os.path.dirname(save_path) or ".", exist_ok=True)
    fig.tight_layout()
    fig.savefig(save_path, dpi=150, bbox_inches="tight", facecolor="#f5f5f5")
    plt.close(fig)
    print(f"  Comparison plot → {os.path.abspath(save_path)}")
    return os.path.abspath(save_path)


def _shade_active(ax, t, flags, color, alpha):
    in_region = False; t_start = None
    for ti, f in zip(t, flags):
        if f and not in_region:
            t_start = ti; in_region = True
        elif not f and in_region:
            ax.axvspan(t_start, ti, alpha=alpha, color=color, lw=0)
            in_region = False
    if in_region and t_start is not None:
        ax.axvspan(t_start, t[-1], alpha=alpha, color=color, lw=0)
