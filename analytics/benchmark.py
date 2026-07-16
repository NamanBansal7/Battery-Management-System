"""
Stage 6.8 — Battery Comparison Tool (Benchmarking)
======================================================
Runs the same discharge duty cycle across several chemistries
(Li-Ion, NMC, LFP, NiMH) and compares runtime, temperature,
efficiency, SOH degradation, and voltage stability.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List

from models.pack import BatteryPack
from simulation.engine import Simulator
from analytics.energy_analysis import analyze_energy


@dataclass
class BenchmarkResult:
    chemistry:          str
    runtime_s:          float
    final_soc_pct:      float
    max_temp_c:         float
    avg_temp_c:         float
    min_cell_v:         float
    max_cell_v:         float
    voltage_spread_mV:  float
    soh_pct_after:      float
    heat_loss_wh:       float
    stop_reason:        str


def run_benchmark(chemistries: List[str] = None, series: int = 12, parallel: int = 4,
                   capacity_ah: float = 3.0, current_a: float = 15.0,
                   duration_s: float = 3600.0, cycle_life: int = 1000) -> Dict[str, BenchmarkResult]:
    chemistries = chemistries or ["Li-Ion", "NMC", "LFP", "NiMH"]
    results: Dict[str, BenchmarkResult] = {}

    for chem in chemistries:
        pack = BatteryPack(battery_type=chem, series=series, parallel=parallel,
                            capacity=capacity_ah, variability=2.0, initial_soc=1.0)
        sim = Simulator(pack=pack, current=current_a, duration=duration_s, mode="discharge",
                         chemistry=chem, rated_capacity_ah=capacity_ah, cycle_life=cycle_life,
                         verbose=False)
        sim.run()
        rows = sim._rows
        if not rows:
            continue
        last = rows[-1]
        temps = [r["pack_temp_C"] for r in rows]
        min_vs = [r["min_cell_V"] for r in rows]
        max_vs = [r["max_cell_V"] for r in rows]
        energy = analyze_energy(rows)

        results[chem] = BenchmarkResult(
            chemistry          = chem,
            runtime_s           = sim.elapsed_s,
            final_soc_pct       = last["true_soc_pct"],
            max_temp_c          = max(temps),
            avg_temp_c          = round(sum(temps) / len(temps), 2),
            min_cell_v          = min(min_vs),
            max_cell_v          = max(max_vs),
            voltage_spread_mV   = round((max(max_vs) - min(min_vs)) * 1000, 2),
            soh_pct_after       = last["soh_pct"],
            heat_loss_wh        = energy.heat_loss_wh,
            stop_reason         = sim.stop_reason,
        )
    return results


def comparison_table(results: Dict[str, BenchmarkResult]) -> str:
    if not results:
        return "  No benchmark results."
    header = (f"  {'Chemistry':<8} {'Runtime(s)':>11} {'FinalSOC%':>10} {'MaxT°C':>8} "
              f"{'AvgT°C':>8} {'ΔV(mV)':>8} {'SOH%':>7} {'HeatLoss(Wh)':>13}")
    lines = [header, "  " + "-" * len(header)]
    for chem, r in results.items():
        lines.append(f"  {chem:<8} {r.runtime_s:>11.0f} {r.final_soc_pct:>10.2f} {r.max_temp_c:>8.1f} "
                     f"{r.avg_temp_c:>8.1f} {r.voltage_spread_mV:>8.1f} {r.soh_pct_after:>7.2f} {r.heat_loss_wh:>13.3f}")
    return "\n".join(lines)
