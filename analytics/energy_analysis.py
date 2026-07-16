"""
Stage 6.7 — Energy Analytics
================================
Computes energy in, energy out, heat loss, and power loss from a
simulation's logged rows (works with either Simulator._rows or
VariableLoadRunner.rows — anything with time_s/pack_voltage_V/pack_current_A).
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Dict


@dataclass
class EnergyReport:
    input_energy_wh:  float   # energy delivered INTO the pack (charging)
    output_energy_wh: float   # energy delivered OUT of the pack (discharging)
    heat_loss_wh:     float   # I^2*R resistive loss, approximated from ΔT proxy
    net_energy_wh:    float
    avg_power_w:      float
    peak_power_w:     float


def analyze_energy(rows: List[dict], series_resistance_ohm: float = None) -> EnergyReport:
    """
    Parameters
    ----------
    rows                    : list of per-tick dict rows (needs time_s, pack_voltage_V, pack_current_A)
    series_resistance_ohm   : effective pack resistance used to estimate I²R heat loss.
                              If None, heat loss is only estimated when
                              rows also contain internal_resistance_mohm.
    """
    if not rows:
        return EnergyReport(0, 0, 0, 0, 0, 0)

    in_wh = out_wh = heat_wh = 0.0
    powers = []
    prev_t = None
    for row in rows:
        t = row.get("time_s", 0.0)
        v = row.get("pack_voltage_V", 0.0)
        i = row.get("pack_current_A", 0.0)
        dt = 0.0 if prev_t is None else max(0.0, t - prev_t)
        prev_t = t

        p = v * i   # + discharge (out), - charge (in), by this codebase's sign convention
        powers.append(abs(p))
        e_wh = p * dt / 3600.0
        if p >= 0:
            out_wh += e_wh
        else:
            in_wh += -e_wh

        r = series_resistance_ohm
        if r is None and "internal_resistance_mohm" in row:
            r = row["internal_resistance_mohm"] / 1000.0
        if r is not None:
            heat_wh += (i ** 2) * r * dt / 3600.0

    return EnergyReport(
        input_energy_wh  = round(in_wh, 4),
        output_energy_wh = round(out_wh, 4),
        heat_loss_wh      = round(heat_wh, 4),
        net_energy_wh     = round(out_wh - in_wh, 4),
        avg_power_w       = round(sum(powers) / len(powers), 3) if powers else 0.0,
        peak_power_w      = round(max(powers), 3) if powers else 0.0,
    )


def report_text(r: EnergyReport) -> str:
    lines = [
        "  ── Energy Analytics ─────────────────────────────────",
        f"  Input energy (charge)    : {r.input_energy_wh:.3f} Wh",
        f"  Output energy (discharge): {r.output_energy_wh:.3f} Wh",
        f"  Estimated heat loss      : {r.heat_loss_wh:.3f} Wh",
        f"  Net energy               : {r.net_energy_wh:.3f} Wh",
        f"  Average power            : {r.avg_power_w:.1f} W",
        f"  Peak power               : {r.peak_power_w:.1f} W",
        "  ──────────────────────────────────────────────────────",
    ]
    return "\n".join(lines)
