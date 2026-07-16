"""
Stage 4.9 — SOH Analytics & Multi-Cycle Runner
================================================
Two capabilities:

1. SOHAnalytics
   Processes a list of CSV log rows (from DataLogger) and extracts
   SOH-specific time series for the visualizer.

2. MultiCycleRunner
   Simulates N complete charge/discharge cycles in sequence,
   collecting aging snapshots after each cycle.
   This is the key tool for generating "SOH vs cycle number" plots
   because a single 1-hour discharge only accumulates a fraction of
   a cycle — you need dozens of cycles to see meaningful degradation.

Usage:
    runner = MultiCycleRunner(pack_config, n_cycles=200)
    history = runner.run()
    # history is a list of dicts: one entry per cycle
"""

from __future__ import annotations
import os
import sys
from dataclasses import dataclass, field
from typing import List, Dict, Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))


@dataclass
class CycleRecord:
    """Aging state snapshot after one complete charge+discharge cycle."""
    cycle_number:        int
    equiv_cycles:        float
    soh_pct:             float
    remaining_capacity:  float   # Ah
    internal_resistance: float   # Ω
    temp_accel_factor:   float
    avg_temp_c:          float
    capacity_fade_pct:   float
    resistance_growth_pct: float
    health_label:        str


class MultiCycleRunner:
    """
    Simulates many complete charge/discharge cycles to observe SOH
    degradation over battery lifetime.

    Parameters
    ----------
    battery_type          : str
    series / parallel     : int
    capacity_ah           : float   Ah per cell
    variability_pct       : float   cell spread
    discharge_current_a   : float   A
    charge_current_a      : float   A
    ambient_temp_c        : float   °C
    rated_capacity_ah     : float   Ah  (for aging model)
    rated_resistance_ohm  : float   Ω
    cycle_life            : int     cycles to 80% SOH
    capacity_fade_rate    : float|None
    resistance_growth_rate: float|None
    n_cycles              : int     number of cycles to simulate
    balancing_enabled     : bool
    balance_threshold_v   : float
    apply_aging_to_pack   : bool    feed aged C/R back to cells each cycle
    verbose               : bool
    """

    def __init__(
        self,
        battery_type:           str   = "Li-Ion",
        series:                 int   = 12,
        parallel:               int   = 4,
        capacity_ah:            float = 3.0,
        variability_pct:        float = 2.0,
        discharge_current_a:    float = 15.0,
        charge_current_a:       float = 10.0,
        ambient_temp_c:         float = 25.0,
        rated_capacity_ah:      float = 3.0,
        rated_resistance_ohm:   float = 0.050,
        cycle_life:             int   = 500,     # fewer for demo speed
        capacity_fade_rate:     float = None,
        resistance_growth_rate: float = None,
        n_cycles:               int   = 100,
        balancing_enabled:      bool  = True,
        balance_threshold_v:    float = 0.050,
        apply_aging_to_pack:    bool  = True,
        verbose:                bool  = True,
    ):
        self.battery_type           = battery_type
        self.series                 = series
        self.parallel               = parallel
        self.capacity_ah            = capacity_ah
        self.variability_pct        = variability_pct
        self.discharge_current_a    = discharge_current_a
        self.charge_current_a       = charge_current_a
        self.ambient_temp_c         = ambient_temp_c
        self.rated_capacity_ah      = rated_capacity_ah
        self.rated_resistance_ohm   = rated_resistance_ohm
        self.cycle_life             = cycle_life
        self.capacity_fade_rate     = capacity_fade_rate
        self.resistance_growth_rate = resistance_growth_rate
        self.n_cycles               = n_cycles
        self.balancing_enabled      = balancing_enabled
        self.balance_threshold_v    = balance_threshold_v
        self.apply_aging_to_pack    = apply_aging_to_pack
        self.verbose                = verbose

        self.history: List[CycleRecord] = []

    # ------------------------------------------------------------------
    def run(self) -> List[CycleRecord]:
        """
        Run n_cycles complete charge+discharge cycles.
        Returns a list of CycleRecord (one per cycle).
        """
        from models.pack       import BatteryPack
        from simulation.engine import Simulator
        from soh.estimator     import SOHEstimator

        # Persistent SOH estimator across all cycles
        soh_est = SOHEstimator(
            rated_capacity_ah      = self.rated_capacity_ah,
            rated_resistance_ohm   = self.rated_resistance_ohm,
            cycle_life             = self.cycle_life,
            capacity_fade_rate     = self.capacity_fade_rate,
            resistance_growth_rate = self.resistance_growth_rate,
            apply_aging_to_pack    = self.apply_aging_to_pack,
            log_every_n_steps      = 1,
        )

        if self.verbose:
            print(f"\n  Multi-Cycle Runner: {self.n_cycles} cycles")
            print(f"  {self.series}S{self.parallel}P  {self.battery_type}")
            print(f"  Discharge: {self.discharge_current_a}A  |  "
                  f"Charge: {self.charge_current_a}A")
            print(f"  Cycle life: {self.cycle_life} (to 80% SOH)\n")
            print(f"  {'Cycle':>6}  {'Equiv':>7}  {'SOH':>7}  "
                  f"{'Capacity':>10}  {'Resistance':>12}  {'Status'}")
            print("  " + "─" * 62)

        self.history.clear()

        for cycle_num in range(1, self.n_cycles + 1):
            # Fresh pack each cycle (with current aged C/R applied)
            pack = BatteryPack(
                battery_type        = self.battery_type,
                series              = self.series,
                parallel            = self.parallel,
                capacity            = soh_est.remaining_capacity,   # aged capacity
                resistance          = soh_est.internal_resistance,   # aged resistance
                ambient_temperature = self.ambient_temp_c,
                variability         = self.variability_pct,
                initial_soc         = 1.0,
            )

            # Discharge phase
            sim_dis = Simulator(
                pack                = pack,
                current             = self.discharge_current_a,
                duration            = 7200,    # generous window
                mode                = "discharge",
                dt                  = 10.0,
                balancing_enabled   = self.balancing_enabled,
                balance_threshold_v = self.balance_threshold_v,
                initial_soc         = 1.0,
                verbose             = False,
            )
            sim_dis.run()

            # Feed discharge data into SOH estimator
            for row in sim_dis._rows:
                ah   = abs(row["pack_current_A"]) * 10.0 / 3600.0
                soc  = row["true_soc_pct"] / 100.0
                temp = row["pack_temp_C"]
                soh_est.update(soc, ah, temp, row["time_s"], pack=None)

            # Charge phase
            pack_charge = BatteryPack(
                battery_type        = self.battery_type,
                series              = self.series,
                parallel            = self.parallel,
                capacity            = soh_est.remaining_capacity,
                resistance          = soh_est.internal_resistance,
                ambient_temperature = self.ambient_temp_c,
                variability         = self.variability_pct,
                initial_soc         = sim_dis._rows[-1]["true_soc_pct"] / 100.0,
            )
            sim_chg = Simulator(
                pack                = pack_charge,
                current             = self.charge_current_a,
                duration            = 7200,
                mode                = "charge",
                dt                  = 10.0,
                balancing_enabled   = self.balancing_enabled,
                balance_threshold_v = self.balance_threshold_v,
                initial_soc         = sim_dis._rows[-1]["true_soc_pct"] / 100.0,
                verbose             = False,
            )
            sim_chg.run()

            # Feed charge data into SOH estimator
            for row in sim_chg._rows:
                ah   = abs(row["pack_current_A"]) * 10.0 / 3600.0
                soc  = row["true_soc_pct"] / 100.0
                temp = row["pack_temp_C"]
                soh_est.update(soc, ah, temp, row["time_s"], pack=None)

            # Record state after this cycle
            m = soh_est.model
            avg_t = m.avg_temp_history
            record = CycleRecord(
                cycle_number          = cycle_num,
                equiv_cycles          = soh_est.equiv_cycles,
                soh_pct               = soh_est.soh_pct,
                remaining_capacity    = soh_est.remaining_capacity,
                internal_resistance   = soh_est.internal_resistance,
                temp_accel_factor     = m.temperature_factor(avg_t),
                avg_temp_c            = avg_t,
                capacity_fade_pct     = (1 - soh_est.remaining_capacity / m.C0) * 100,
                resistance_growth_pct = (soh_est.internal_resistance / m.R0 - 1) * 100,
                health_label          = soh_est.health_label,
            )
            self.history.append(record)

            if self.verbose and cycle_num % max(1, self.n_cycles // 20) == 0:
                print(
                    f"  {cycle_num:>6}  "
                    f"{record.equiv_cycles:>7.2f}  "
                    f"{record.soh_pct:>6.2f}%  "
                    f"{record.remaining_capacity:>9.4f}Ah  "
                    f"{record.internal_resistance*1000:>10.3f}mΩ  "
                    f"{record.health_label}"
                )

            # Stop at EOL
            if soh_est.soh_pct < 70.0:
                if self.verbose:
                    print(f"\n  ⚠  EOL reached at cycle {cycle_num}  "
                          f"(SOH = {soh_est.soh_pct:.1f}%)")
                break

        if self.verbose:
            print("  " + "─" * 62)
            from soh.estimator import HealthReporter
            print(HealthReporter(soh_est).summary())

        self._soh_est = soh_est
        return self.history

    # ------------------------------------------------------------------
    def to_csv(self, path: str = "output/multicycle_aging.csv") -> str:
        import csv
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        if not self.history: return path
        fields = list(self.history[0].__dataclass_fields__.keys())
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            for r in self.history:
                w.writerow({k: getattr(r, k) for k in fields})
        print(f"  Multi-cycle CSV → {os.path.abspath(path)}")
        return os.path.abspath(path)
