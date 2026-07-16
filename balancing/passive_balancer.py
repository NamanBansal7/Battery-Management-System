"""
Stage 3.4 — Passive Balancer
==============================
Models top-balancing via bleed resistors:

    The highest-voltage cell(s) are connected to a bypass resistor.
    This drains a small balancing current through the resistor,
    slowly reducing that cell's SOC (and thus OCV/voltage) until
    it converges to the pack average.

Physics
-------
Each balancing step the targeted cell loses charge:

    ΔAh = I_bal × Δt / 3600

    SOC_new = SOC_old − ΔAh / C_cell

Heat is also generated in the bypass resistor (wasted energy):

    P_dissipated = I_bal² × R_shunt   [W]

This is the fundamental disadvantage of passive balancing —
the excess energy is converted to heat, not recovered.

Algorithm — Top Balancing
--------------------------
1. Compute mean voltage of the series string.
2. Any cell whose voltage exceeds (mean + threshold/2) is
   flagged as a balancing target.
3. Each flagged cell has balancing_current_A drained from it
   for one time step.
4. Repeat until all cells are within threshold of each other.

Stage 3.10: balancing_current_A and enabled flag are configurable.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Optional

from balancing.detector import VoltageSnapshot


# ── Result returned per tick ──────────────────────────────────────────
@dataclass
class BalancingAction:
    time_s:           float
    active:           bool           = False
    targeted_cells:   List[int]      = field(default_factory=list)  # 0-indexed
    balancing_current: float         = 0.0   # A per targeted cell
    energy_wasted_j:  float          = 0.0   # J dissipated in resistors
    delta_v_before:   float          = 0.0
    delta_v_after:    float          = 0.0   # filled in after step


# ── Passive Balancer ──────────────────────────────────────────────────
class PassiveBalancer:
    """
    Passive (dissipative) cell balancer.

    Parameters
    ----------
    balancing_current_a : float  A    bypass current per cell
    shunt_resistance    : float  Ω    bypass resistor value  (for heat calc)
    max_cells_at_once   : int         limit simultaneous bypass channels
                                      (real hardware constraint)
    """

    def __init__(
        self,
        balancing_current_a: float = 0.20,
        shunt_resistance:    float = 18.5,   # ≈ 3.7V / 0.2A
        max_cells_at_once:   int   = 4,
    ):
        self.i_bal          = balancing_current_a
        self.r_shunt        = shunt_resistance
        self.max_cells      = max_cells_at_once

        # Cumulative statistics
        self.total_actions:    int   = 0
        self.total_energy_j:   float = 0.0
        self.total_charge_ah:  float = 0.0

    # ------------------------------------------------------------------
    def balance_step(
        self,
        snap:        VoltageSnapshot,
        pack_cells,                         # pack.cells  (List[List[BatteryCell]])
        dt:          float,
        threshold:   float,
        time_s:      float,
    ) -> BalancingAction:
        """
        Execute one balancing time-step.

        Identifies cells above (avg + threshold/2) and bleeds
        I_bal from them for dt seconds.

        Parameters
        ----------
        snap       : VoltageSnapshot  from VoltageMonitor
        pack_cells : list[list[BatteryCell]]  pack.cells[s][p]
        dt         : float  s  simulation time step
        threshold  : float  V  imbalance trigger threshold
        time_s     : float  s  simulation clock

        Returns
        -------
        BalancingAction  describing what happened this tick
        """
        action = BalancingAction(
            time_s         = time_s,
            delta_v_before = snap.delta_v,
            balancing_current = self.i_bal,
        )

        avg_v    = snap.avg_voltage
        target_v = avg_v + threshold / 2.0   # bleed cells above this line

        # Identify candidates (highest first)
        candidates = [
            i for i, v in enumerate(snap.cell_voltages)
            if v > target_v
        ]
        # Sort descending by voltage, limit to hardware channel count
        candidates.sort(key=lambda i: snap.cell_voltages[i], reverse=True)
        candidates = candidates[: self.max_cells]

        if not candidates:
            action.active = False
            return action

        action.active          = True
        action.targeted_cells  = candidates
        energy_j = 0.0

        for s_idx in candidates:
            # Apply balancing drain to all parallel cells at position s_idx
            p_count = len(pack_cells[s_idx])
            for cell in pack_cells[s_idx]:
                # Drain balancing current from this cell
                delta_ah = self.i_bal * dt / 3600.0
                cell.soc = max(0.0, cell.soc - delta_ah / cell.capacity)
                # Heat in shunt resistor (wasted energy per parallel cell)
                energy_j += (self.i_bal ** 2) * self.r_shunt * dt

        action.energy_wasted_j = energy_j
        self.total_actions   += len(candidates)
        self.total_energy_j  += energy_j
        self.total_charge_ah += self.i_bal * dt / 3600.0 * len(candidates)

        return action

    # ------------------------------------------------------------------
    def report(self) -> str:
        return "\n".join([
            "  Passive Balancer — Session Report",
            f"  Total balancing actions : {self.total_actions}",
            f"  Total energy wasted     : {self.total_energy_j:.3f} J  "
              f"({self.total_energy_j/3600:.4f} Wh)",
            f"  Total charge bled       : {self.total_charge_ah:.4f} Ah",
        ])

    def reset(self) -> None:
        self.total_actions   = 0
        self.total_energy_j  = 0.0
        self.total_charge_ah = 0.0
