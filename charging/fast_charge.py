"""
Stage 6.5 — Fast Charging Algorithm
======================================
Multi-step "staircase" fast-charge profile: charges at an aggressive
current in an initial low-SOC region (where Li-plating risk is lower),
then steps current down in bands as SOC rises, finishing with a
CV taper — the same shape used by real multi-step fast chargers.

Guardrails (feeds into charging_optimizer's adaptive selection):
    - current is derated if pack temperature is elevated
    - current is derated if SOH has degraded (aged cells tolerate less)
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Tuple

from charging.cc_cv import ChargeCommand


# (soc_upper_bound, current_multiplier_of_1C)
DEFAULT_STAIRCASE: List[Tuple[float, float]] = [
    (0.20, 2.00),   # 0-20%   SOC : 2.0C
    (0.50, 1.50),   # 20-50%  SOC : 1.5C
    (0.80, 1.00),   # 50-80%  SOC : 1.0C
    (0.90, 0.50),   # 80-90%  SOC : 0.5C
    (1.00, 0.20),   # 90-100% SOC : 0.2C (blends into CV taper)
]


class FastChargeProfile:
    """
    Parameters
    ----------
    capacity_ah        : Ah   pack capacity (defines 1C current)
    target_voltage_v    : V    pack voltage ceiling
    staircase           : list of (soc_upper_bound, C-rate) steps
    max_safe_temp_c     : °C   derate current above this temperature
    """
    def __init__(self, capacity_ah: float, target_voltage_v: float,
                 staircase: List[Tuple[float, float]] = None, max_safe_temp_c: float = 40.0):
        self.capacity_ah = capacity_ah
        self.target_v = target_voltage_v
        self.staircase = staircase or DEFAULT_STAIRCASE
        self.max_safe_temp = max_safe_temp_c

    def base_current(self, soc: float) -> float:
        c_rate = self.staircase[-1][1]
        for upper, rate in self.staircase:
            if soc <= upper:
                c_rate = rate
                break
        return c_rate * self.capacity_ah

    def command(self, soc: float, pack_voltage: float, pack_temp_c: float,
                soh_pct: float = 100.0) -> ChargeCommand:
        if pack_voltage >= self.target_v or soc >= 0.999:
            return ChargeCommand(0.0, "DONE", done=True)

        current = self.base_current(soc)

        # Thermal derate — linearly cut current above max_safe_temp, halved by +15°C over it
        if pack_temp_c > self.max_safe_temp:
            over = pack_temp_c - self.max_safe_temp
            derate = max(0.2, 1.0 - over / 15.0)
            current *= derate

        # SOH derate — aged cells (higher resistance) get gentler treatment
        if soh_pct < 90.0:
            soh_derate = max(0.4, soh_pct / 90.0)
            current *= soh_derate

        return ChargeCommand(current, "FAST")
