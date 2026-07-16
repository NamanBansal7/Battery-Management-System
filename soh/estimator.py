"""
Stage 4.6 & 4.10 — SOH Estimator + Health Reporter
=====================================================

SOHEstimator
------------
Wraps the AgingModel and CycleCounter into a single interface that
the Simulator calls once per tick. It:
  1. Feeds the current SOC + Ah step into the CycleCounter
  2. Feeds equiv_cycles + temp into the AgingModel
  3. Returns an AgingSnapshot with all derived metrics

SOH is defined here as capacity-based (industry standard):

    SOH(%) = (C_remaining / C_rated) × 100

Health labels (Stage 4.6):
    ≥ 95%  Excellent
    ≥ 85%  Good
    ≥ 70%  Aging
    < 70%  Replacement Recommended

HealthReporter (Stage 4.10)
---------------------------
Generates a formatted summary at the end of a simulation run.
"""

from __future__ import annotations
from typing import List, Optional

from soh.cycle_counter import CycleCounter
from soh.aging_model   import AgingModel, AgingSnapshot


class SOHEstimator:
    """
    Unified SOH estimation interface.

    Parameters (Stage 4.11 — all configurable)
    ----------
    rated_capacity_ah       : float  Ah   factory spec
    rated_resistance_ohm    : float  Ω    factory spec
    cycle_life              : int         cycles to 80% SOH
    capacity_fade_rate      : float|None  auto-derived if None
    resistance_growth_rate  : float|None  auto-derived if None
    temp_normal_max         : float  °C   35 default
    temp_accel_start        : float  °C   35 default
    temp_severe_start       : float  °C   45 default
    apply_aging_to_pack     : bool        write aged C/R back to cells
    apply_every_n_cycles    : float       throttle pack-write operations
    log_every_n_steps       : int         snapshot logging interval
    """

    def __init__(
        self,
        rated_capacity_ah:       float = 3.0,
        rated_resistance_ohm:    float = 0.050,
        cycle_life:              int   = 1000,
        capacity_fade_rate:      float = None,
        resistance_growth_rate:  float = None,
        temp_normal_max:         float = 35.0,
        temp_accel_start:        float = 35.0,
        temp_severe_start:       float = 45.0,
        apply_aging_to_pack:     bool  = True,
        apply_every_n_cycles:    float = 0.5,    # apply aging every 0.5 equiv cycles
        log_every_n_steps:       int   = 10,
    ):
        self.counter = CycleCounter(nominal_capacity_ah=rated_capacity_ah)
        self.model   = AgingModel(
            rated_capacity_ah      = rated_capacity_ah,
            rated_resistance_ohm   = rated_resistance_ohm,
            cycle_life             = cycle_life,
            capacity_fade_rate     = capacity_fade_rate,
            resistance_growth_rate = resistance_growth_rate,
            temp_normal_max        = temp_normal_max,
            temp_accel_start       = temp_accel_start,
            temp_severe_start      = temp_severe_start,
        )

        self.apply_aging_to_pack  = apply_aging_to_pack
        self.apply_every_n_cycles = apply_every_n_cycles
        self.log_every_n_steps    = log_every_n_steps

        self._step_count:       int   = 0
        self._last_apply_cycle: float = 0.0
        self._latest:           Optional[AgingSnapshot] = None

    # ------------------------------------------------------------------
    def update(
        self,
        soc:          float,
        ah_step:      float,
        avg_temp_c:   float,
        time_s:       float,
        pack          = None,     # BatteryPack or None
    ) -> AgingSnapshot:
        """
        Advance SOH estimation one simulation step.

        Parameters
        ----------
        soc        : float  current average pack SOC (0–1)
        ah_step    : float  Ah that flowed this step (positive)
        avg_temp_c : float  average pack temperature (°C)
        time_s     : float  simulation clock (s)
        pack       : BatteryPack | None  — mutated if apply_aging_to_pack

        Returns
        -------
        AgingSnapshot  with SOH, capacity, resistance, cycle count
        """
        self._step_count += 1

        # 1. Cycle counting
        equiv = self.counter.update(soc, ah_step, time_s)

        # 2. Aging model update (log only on interval)
        do_log = (self._step_count % self.log_every_n_steps == 0)
        snap   = self.model.update(equiv, avg_temp_c, time_s, log=do_log)

        # 3. Propagate aged C/R back to cells (throttled)
        if (
            pack is not None
            and self.apply_aging_to_pack
            and (equiv - self._last_apply_cycle) >= self.apply_every_n_cycles
        ):
            self.model.apply_to_pack(pack)
            self._last_apply_cycle = equiv

        self._latest = snap
        return snap

    # ------------------------------------------------------------------
    @property
    def soh_pct(self) -> float:
        return self.model.soh_pct

    @property
    def remaining_capacity(self) -> float:
        return self.model.remaining_capacity

    @property
    def internal_resistance(self) -> float:
        return self.model.internal_resistance

    @property
    def equiv_cycles(self) -> float:
        return self.counter.equivalent_cycles

    @property
    def health_label(self) -> str:
        return self.model.health_label()

    def project_soh(self, at_cycles: float) -> float:
        return self.model.project_soh(at_cycles)

    def cycles_to_eol(self, eol_soh: float = 80.0) -> float:
        return self.model.cycles_to_eol(eol_soh)

    # ------------------------------------------------------------------
    def reset(self) -> None:
        self.counter.reset()
        self.model.reset()
        self._step_count       = 0
        self._last_apply_cycle = 0.0
        self._latest           = None

    def __repr__(self) -> str:
        return (
            f"SOHEstimator(SOH={self.soh_pct:.2f}%, "
            f"cycles={self.equiv_cycles:.2f}, "
            f"C={self.remaining_capacity:.3f}Ah, "
            f"R={self.internal_resistance*1000:.2f}mΩ, "
            f"status='{self.health_label}')"
        )


# ══════════════════════════════════════════════════════════════════════
# Stage 4.10 — Health Reporter
# ══════════════════════════════════════════════════════════════════════

class HealthReporter:
    """
    Generates a formatted battery health summary report.

    Usage:
        reporter = HealthReporter(estimator)
        print(reporter.summary())
        print(reporter.projection_table())
    """

    def __init__(self, estimator: SOHEstimator):
        self.est = estimator

    # ------------------------------------------------------------------
    def summary(self, sim_elapsed_s: float = 0.0) -> str:
        e     = self.est
        m     = e.model
        reset = "\033[0m"
        color = m.health_color()

        lines = [
            "",
            "  ╔════════════════════════════════════════════════════╗",
            "  ║            Battery Health Report                  ║",
            "  ╚════════════════════════════════════════════════════╝",
            "",
            f"  {'SOH':<30}: {color}{e.soh_pct:.2f} %{reset}",
            f"  {'Health Status':<30}: {color}{e.health_label}{reset}",
            "",
            f"  {'Equivalent Cycles':<30}: {e.equiv_cycles:.2f}",
            f"  {'Full Charge Cycles':<30}: {e.counter.full_cycles}",
            f"  {'Ah Throughput':<30}: {e.counter.total_ah_throughput:.3f} Ah",
            "",
            f"  {'Rated Capacity':<30}: {m.C0:.3f} Ah",
            f"  {'Remaining Capacity':<30}: {e.remaining_capacity:.4f} Ah",
            f"  {'Capacity Lost':<30}: {(m.C0 - e.remaining_capacity):.4f} Ah  "
              f"({(1 - e.remaining_capacity/m.C0)*100:.2f}%)",
            "",
            f"  {'Rated Resistance':<30}: {m.R0*1000:.2f} mΩ",
            f"  {'Current Resistance':<30}: {e.internal_resistance*1000:.3f} mΩ",
            f"  {'Resistance Growth':<30}: {(e.internal_resistance/m.R0 - 1)*100:.2f}%",
            "",
            f"  {'Avg Operating Temp':<30}: {m.avg_temp_history:.1f} °C",
            f"  {'Temp Accel Factor':<30}: "
              f"{m.temperature_factor(m.avg_temp_history):.3f}×",
            "",
        ]

        # Projection table
        lines.append(f"  {'─'*50}")
        lines.append(f"  {'Projected SOH at future cycles':}")
        lines.append(f"  {'─'*50}")
        cur = e.equiv_cycles
        for delta in [100, 200, 500, 1000]:
            target = cur + delta
            proj   = e.project_soh(target)
            label  = m.health_label() if proj >= 95 else (
                     "Good"    if proj >= 85 else (
                     "Aging"   if proj >= 70 else "⚠  Replacement"))
            lines.append(f"    +{delta:<5} cycles  ({target:>6.0f} total)  →  "
                         f"SOH {proj:>5.1f}%   {label}")

        eol = e.cycles_to_eol(80.0)
        lines += [
            f"  {'─'*50}",
            f"  Cycles to EOL (80% SOH): {eol:.0f} equiv cycles",
            f"  {'─'*50}",
            "",
        ]
        return "\n".join(lines)

    # ------------------------------------------------------------------
    def short_summary(self) -> str:
        """One-line status for embedding in verbose sim output."""
        e = self.est
        return (
            f"SOH={e.soh_pct:.2f}%  "
            f"[{e.health_label}]  "
            f"C={e.remaining_capacity:.3f}Ah  "
            f"R={e.internal_resistance*1000:.2f}mΩ  "
            f"cycles={e.equiv_cycles:.2f}"
        )
