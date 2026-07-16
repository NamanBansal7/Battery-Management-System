"""
Stage 6.7 — Efficiency Analytics
====================================
Round-trip efficiency: energy recovered on discharge vs. energy put in
during a prior charge. Instantaneous (Coulombic) efficiency approximates
losses tick-by-tick from I²R heating relative to delivered power.
"""
from __future__ import annotations
from typing import List
from analytics.energy_analysis import analyze_energy


def round_trip_efficiency(charge_rows: List[dict], discharge_rows: List[dict],
                           series_resistance_ohm: float = None) -> float:
    """
    η_rt = Energy_out(discharge) / Energy_in(charge)   [%]
    """
    charge_report    = analyze_energy(charge_rows, series_resistance_ohm)
    discharge_report = analyze_energy(discharge_rows, series_resistance_ohm)
    e_in = charge_report.input_energy_wh
    e_out = discharge_report.output_energy_wh
    if e_in <= 1e-9:
        return 0.0
    return round(100.0 * e_out / e_in, 3)


def instantaneous_efficiency_series(rows: List[dict], series_resistance_ohm: float = None) -> List[float]:
    """
    Per-tick efficiency = 1 - (I²R loss / |power|), clipped to [0, 100]%.
    Useful for spotting the efficiency-vs-load-current curve.
    """
    out = []
    for row in rows:
        v = row.get("pack_voltage_V", 0.0)
        i = row.get("pack_current_A", 0.0)
        r = series_resistance_ohm
        if r is None and "internal_resistance_mohm" in row:
            r = row["internal_resistance_mohm"] / 1000.0
        power = abs(v * i)
        loss = (i ** 2) * (r or 0.0)
        eff = 100.0 if power <= 1e-9 else max(0.0, min(100.0, 100.0 * (1 - loss / power)))
        out.append(round(eff, 3))
    return out
