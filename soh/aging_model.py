"""
Stages 4.4, 4.5 & 4.7 — Battery Aging Model
=============================================
Models two coupled degradation mechanisms:

1. Capacity Fade  (Stage 4.4)
   ---------------------------
   Capacity decreases with cycles and calendar time.
   Model: power-law degradation per the Wöhler-curve approach
   used in IEC 62660 and most EV BMS literature.

       C(n) = C₀ × (1 − k_cyc × n^α)

   where n = equivalent cycle count, k_cyc = fade rate, α = 0.5
   (square-root law empirically fits Li-Ion fading well).

   At end-of-life (typically 80% SOH) cells are replaced.

2. Internal Resistance Growth  (Stage 4.5)
   -----------------------------------------
   Resistance rises with cycles and temperature stress:

       R(n) = R₀ × (1 + k_res × n)

   Higher R causes larger voltage sag and more Joule heating,
   which in turn accelerates further aging (positive feedback).

3. Temperature Acceleration  (Stage 4.7)
   ----------------------------------------
   Elevated temperature dramatically accelerates both mechanisms
   via the Arrhenius equation:

       k_eff = k_base × exp(E_a/R × (1/T_ref − 1/T))

   Simplified to a piecewise linear model for clarity:

       T < 35°C  → normal aging (factor 1.0)
       35–45°C   → moderate acceleration (factor 1.0 + (T−35)/10 × 1.5)
       T > 45°C  → severe acceleration (factor 2.5 + (T−45)/10 × 2.5)

Configuration  (Stage 4.11)
---------------------------
All rates are user-configurable. Defaults model a typical
NMC/NCR 18650 cell with ~1000-cycle life to 80% SOH.
"""

from __future__ import annotations
import math
from dataclasses import dataclass, field
from typing import List


@dataclass
class AgingSnapshot:
    """One-tick aging state record."""
    time_s:              float
    cycle_count:         float
    remaining_capacity:  float    # Ah
    internal_resistance: float    # Ω
    soh_pct:             float    # 0–100
    temp_accel_factor:   float    # 1.0 = no acceleration
    capacity_fade_pct:   float    # total % lost from nominal
    resistance_growth_pct: float  # total % gained from nominal


class AgingModel:
    """
    Battery aging model.

    Parameters (Stage 4.11)
    ----------
    rated_capacity_ah       : float  Ah   factory-rated capacity  (C₀)
    rated_resistance_ohm    : float  Ω    factory-rated resistance (R₀)
    cycle_life              : int         cycles to reach 80% SOH (EOL)
    capacity_fade_rate      : float       k_cyc  (per equivalent cycle^0.5)
    resistance_growth_rate  : float       k_res  (per equivalent cycle)
    temp_normal_max         : float  °C   below this = normal aging
    temp_accel_start        : float  °C   above this = accelerated aging
    temp_severe_start       : float  °C   above this = severe aging
    """

    def __init__(
        self,
        rated_capacity_ah:      float = 3.0,
        rated_resistance_ohm:   float = 0.050,
        cycle_life:             int   = 1000,
        capacity_fade_rate:     float = None,   # auto-computed if None
        resistance_growth_rate: float = None,   # auto-computed if None
        temp_normal_max:        float = 35.0,
        temp_accel_start:       float = 35.0,
        temp_severe_start:      float = 45.0,
    ):
        self.C0 = rated_capacity_ah
        self.R0 = rated_resistance_ohm
        self.cycle_life = cycle_life

        # Auto-derive fade rate so that at cycle_life cycles,
        # capacity = 80% of C0  (industry end-of-life definition)
        # C0 × (1 − k × √n_life) = 0.80 × C0  →  k = 0.20 / √n_life
        if capacity_fade_rate is None:
            self.k_cyc = 0.20 / math.sqrt(max(1, cycle_life))
        else:
            self.k_cyc = capacity_fade_rate

        # Resistance grows ~50% over cycle_life (typical Li-Ion)
        if resistance_growth_rate is None:
            self.k_res = 0.50 / max(1, cycle_life)
        else:
            self.k_res = resistance_growth_rate

        self.t_normal = temp_normal_max
        self.t_accel  = temp_accel_start
        self.t_severe = temp_severe_start

        # Running aging accumulators (updated each tick)
        self._cycle_accel:   float = 0.0   # accumulated with temp factor
        self._temp_history:  List[float] = []
        self.snapshots:      List[AgingSnapshot] = []

        # Current state
        self.remaining_capacity  = rated_capacity_ah
        self.internal_resistance = rated_resistance_ohm
        self.soh_pct             = 100.0
        self.cycle_accel_total   = 0.0

    # ------------------------------------------------------------------
    def temperature_factor(self, temp_c: float) -> float:
        """
        Stage 4.7 — Arrhenius-inspired piecewise temperature acceleration.
        Returns a multiplier on the aging rate: 1.0 = baseline.
        """
        t = temp_c
        if t <= self.t_normal:
            return 1.0
        elif t <= self.t_severe:
            # Linear ramp from 1.0 at t_normal to 2.5 at t_severe
            frac = (t - self.t_normal) / (self.t_severe - self.t_normal)
            return 1.0 + frac * 1.5
        else:
            # Above t_severe: steeper ramp
            frac = (t - self.t_severe) / 10.0   # per 10°C above severe
            return 2.5 + frac * 2.5

    # ------------------------------------------------------------------
    def update(
        self,
        equiv_cycles: float,
        avg_temp_c:   float,
        time_s:       float,
        log: bool     = True,
    ) -> AgingSnapshot:
        """
        Recompute aging state given current cycle count and temperature.

        Parameters
        ----------
        equiv_cycles : float  current throughput-equivalent cycle count
        avg_temp_c   : float  average pack temperature this step
        time_s       : float  simulation clock
        log          : bool   whether to append to snapshots list

        Returns
        -------
        AgingSnapshot
        """
        temp_factor = self.temperature_factor(avg_temp_c)
        self._temp_history.append(avg_temp_c)

        # Accelerated equivalent cycle count
        # (temperature amplifies the effective aging per cycle)
        eff_cycles = equiv_cycles * temp_factor

        # Stage 4.4 — Capacity Fade (square-root law)
        fade_fraction       = self.k_cyc * math.sqrt(max(0.0, eff_cycles))
        fade_fraction       = min(fade_fraction, 1.0)
        self.remaining_capacity = self.C0 * (1.0 - fade_fraction)
        self.remaining_capacity = max(0.0, self.remaining_capacity)

        # Stage 4.5 — Resistance Growth (linear law)
        growth_fraction         = self.k_res * eff_cycles
        self.internal_resistance = self.R0 * (1.0 + growth_fraction)

        # Stage 4.6 — SOH (capacity-based primary metric)
        self.soh_pct = (self.remaining_capacity / self.C0) * 100.0

        snap = AgingSnapshot(
            time_s              = time_s,
            cycle_count         = equiv_cycles,
            remaining_capacity  = round(self.remaining_capacity, 5),
            internal_resistance = round(self.internal_resistance, 6),
            soh_pct             = round(self.soh_pct, 3),
            temp_accel_factor   = round(temp_factor, 4),
            capacity_fade_pct   = round(fade_fraction * 100, 3),
            resistance_growth_pct = round(growth_fraction * 100, 3),
        )

        if log:
            self.snapshots.append(snap)

        return snap

    # ------------------------------------------------------------------
    def health_label(self) -> str:
        """Stage 4.6 — human-readable health category."""
        soh = self.soh_pct
        if   soh >= 95:  return "Excellent"
        elif soh >= 85:  return "Good"
        elif soh >= 70:  return "Aging"
        else:            return "Replacement Recommended"

    def health_color(self) -> str:
        """ANSI colour code for the health label (terminal output)."""
        soh = self.soh_pct
        if   soh >= 95:  return "\033[92m"   # bright green
        elif soh >= 85:  return "\033[32m"   # green
        elif soh >= 70:  return "\033[93m"   # yellow
        else:            return "\033[91m"   # red

    # ------------------------------------------------------------------
    def apply_to_pack(self, pack) -> None:
        """
        Propagate current aging state back to all cells in the pack.
        Scales each cell's capacity and resistance proportionally.

        Called periodically by the simulator (not every tick —
        typically every N cycles to avoid float drift).
        """
        for row in pack.cells:
            for cell in row:
                # Scale from current cell capacity → aged capacity
                scale_c = self.remaining_capacity / self.C0
                scale_r = self.internal_resistance / self.R0
                # Apply relative to the cell's own (variable) baseline
                cell.capacity   = cell.capacity   * scale_c   # proportional fade
                cell.resistance = cell.resistance * scale_r   # proportional growth
                # Clamp
                cell.capacity   = max(0.001, cell.capacity)
                cell.resistance = max(1e-6,  cell.resistance)

    # ------------------------------------------------------------------
    def project_soh(self, target_cycles: float) -> float:
        """Project SOH at a future cycle count (no temperature factor)."""
        fade = self.k_cyc * math.sqrt(max(0.0, target_cycles))
        return max(0.0, (1.0 - fade) * 100.0)

    def cycles_to_eol(self, eol_soh: float = 80.0) -> float:
        """Estimate remaining cycles to end-of-life SOH threshold."""
        # Invert: C0×(1−k√n) = eol_soh/100×C0 → n = ((1−eol/100)/k)²
        remaining_fade = max(0, 1.0 - eol_soh / 100.0)
        if self.k_cyc <= 0:
            return float("inf")
        n_eol = (remaining_fade / self.k_cyc) ** 2
        return max(0.0, n_eol - self.snapshots[-1].cycle_count if self.snapshots else n_eol)

    # ------------------------------------------------------------------
    @property
    def avg_temp_history(self) -> float:
        if not self._temp_history: return 25.0
        return sum(self._temp_history) / len(self._temp_history)

    def reset(self) -> None:
        self._cycle_accel        = 0.0
        self._temp_history.clear()
        self.snapshots.clear()
        self.remaining_capacity  = self.C0
        self.internal_resistance = self.R0
        self.soh_pct             = 100.0

    def __repr__(self) -> str:
        return (
            f"AgingModel(SOH={self.soh_pct:.1f}%, "
            f"C={self.remaining_capacity:.3f}Ah, "
            f"R={self.internal_resistance*1000:.1f}mΩ, "
            f"status='{self.health_label()}')"
        )
