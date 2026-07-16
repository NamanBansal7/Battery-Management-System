"""
Simulation Engine — Phase 1 + Phase 2 + Phase 3 + Phase 4
===========================================================
Phase 4 adds SOH estimation (aging, cycle counting, health reporting).

CSV columns (* Phase 2, † Phase 3, ‡ Phase 4):
    time_s, pack_voltage_V, pack_current_A,
    true_soc_pct*, cc_soc_pct*, ocv_soc_pct*, hybrid_soc_pct*,
    cc_error_pct*, ocv_error_pct*, hybrid_error_pct*,
    pack_temp_C, max_temp_C,
    min_cell_V†, max_cell_V†, avg_cell_V†, delta_v_mV†,
    balance_active†, balanced_cells†, energy_wasted_j†,
    cycle_count‡, soh_pct‡, remaining_capacity_ah‡,
    internal_resistance_mohm‡, temp_accel_factor‡, health_label‡,
    fault_codes
"""

from __future__ import annotations
import csv, os, time as _time
from typing import Callable, List, Optional

from models.pack                import BatteryPack
from simulation.safety          import SafetyMonitor
from estimation.coulomb_counter import CoulombCounter
from estimation.ocv_estimator   import OCVEstimator
from estimation.soc_estimator   import HybridSOCEstimator
from estimation.metrics         import SOCMetrics, comparison_table
from balancing.controller       import BalancingController
from soh.estimator              import SOHEstimator, HealthReporter


class Simulator:
    """
    Full BMS simulation engine — all four phases.

    Key Phase 4 parameters
    ----------------------
    soh_enabled             : bool   master switch for SOH tracking
    rated_capacity_ah       : float  Ah  factory spec (aging reference)
    rated_resistance_ohm    : float  Ω   factory spec
    cycle_life              : int        cycles to 80% SOH
    capacity_fade_rate      : float|None
    resistance_growth_rate  : float|None
    apply_aging_to_pack     : bool   feed aged C/R back to cells live
    """

    def __init__(
        self,
        pack: BatteryPack,
        current: float = 15.0,
        duration: float = 3600.0,
        mode: str = "discharge",
        dt: float = 5.0,
        thermal_coefficient: float = 0.15,
        cooling_factor: float = 0.02,
        overvoltage_limit: float = 4.25,
        undervoltage_limit: float = 2.75,
        overtemp_limit: float = 55.0,
        overcurrent_limit: float = 50.0,
        initial_soc: float = 1.0,
        current_error_pct: float = 0.0,
        voltage_error_pct: float = 0.0,
        chemistry: str = "Li-Ion",
        # Phase 3
        balancing_enabled: bool = True,
        balance_threshold_v: float = 0.050,
        balancing_current_a: float = 0.20,
        balance_check_interval: float = 5.0,
        max_balance_cells: int = 4,
        # Phase 4
        soh_enabled: bool = True,
        rated_capacity_ah: float = 3.0,
        rated_resistance_ohm: float = 0.050,
        cycle_life: int = 1000,
        capacity_fade_rate: float = None,
        resistance_growth_rate: float = None,
        apply_aging_to_pack: bool = False,   # off for single-run (not enough cycles)
        # ─────────────────────────────────────────────────────────────
        verbose: bool = True,
        on_tick: Optional[Callable] = None,
    ):
        self.pack     = pack
        self.current  = abs(current)
        self.duration = duration
        self.mode     = mode.lower()
        self.dt       = dt
        self.verbose  = verbose
        self.on_tick  = on_tick
        self.initial_soc = initial_soc
        self.thermal_coefficient = thermal_coefficient
        self.cooling_factor      = cooling_factor

        # Phase 1
        self.safety = SafetyMonitor(
            overvoltage_limit  = overvoltage_limit,
            undervoltage_limit = undervoltage_limit,
            overtemp_limit     = overtemp_limit,
            overcurrent_limit  = overcurrent_limit,
        )

        # Phase 2
        self.cc = CoulombCounter(
            initial_soc=initial_soc, capacity_ah=pack.pack_capacity,
            current_error_pct=current_error_pct,
        )
        self.ocv_est = OCVEstimator(
            chemistry=chemistry, series_cells=pack.S,
            voltage_error_pct=voltage_error_pct,
        )
        self.hybrid = HybridSOCEstimator(
            initial_soc=initial_soc, capacity_ah=pack.pack_capacity,
            series_cells=pack.S, chemistry=chemistry,
            ocv_blend_alpha=0.15,
            ocv_correction_every=max(1, int(300 / dt)),
            current_error_pct=current_error_pct,
            voltage_error_pct=voltage_error_pct,
        )
        self.metrics_cc     = SOCMetrics("Coulomb Counter")
        self.metrics_ocv    = SOCMetrics("OCV Estimator")
        self.metrics_hybrid = SOCMetrics("Hybrid Estimator")

        # Phase 3
        self.balancing_controller = BalancingController(
            series_count=pack.S, enabled=balancing_enabled,
            balance_threshold_v=balance_threshold_v,
            balancing_current_a=balancing_current_a,
            check_interval_s=balance_check_interval,
            max_cells_at_once=max_balance_cells,
        )
        self.balancing_enabled = balancing_enabled

        # Phase 4
        self.soh_enabled = soh_enabled
        self.soh_est = SOHEstimator(
            rated_capacity_ah      = rated_capacity_ah,
            rated_resistance_ohm   = rated_resistance_ohm,
            cycle_life             = cycle_life,
            capacity_fade_rate     = capacity_fade_rate,
            resistance_growth_rate = resistance_growth_rate,
            apply_aging_to_pack    = apply_aging_to_pack,
            log_every_n_steps      = max(1, int(60 / dt)),
        ) if soh_enabled else None

        self._rows: List[dict] = []
        self._ran         = False
        self.elapsed_s    = 0.0
        self.stop_reason  = "not started"

    # ------------------------------------------------------------------
    @property
    def _effective_current(self) -> float:
        return -self.current if self.mode == "charge" else self.current

    # ------------------------------------------------------------------
    def run(self) -> None:
        self.safety.reset()
        self.cc.reset(self.initial_soc)
        self.hybrid.reset(self.initial_soc)
        self.balancing_controller.reset()
        if self.soh_est: self.soh_est.reset()
        self._rows.clear()
        self.metrics_cc.reset(); self.metrics_ocv.reset(); self.metrics_hybrid.reset()

        eff    = self._effective_current
        t      = 0.0
        wall_t0 = _time.perf_counter()

        if self.verbose:
            print(self.pack.summary())
            bal = (f"ON ({self.balancing_controller.threshold*1000:.0f}mV)"
                   if self.balancing_enabled else "OFF")
            soh = (f"ON (cycle_life={self.soh_est.model.cycle_life})"
                   if self.soh_est else "OFF")
            print(f"\n  Mode      : {self.mode.upper()}")
            print(f"  Current   : {self.current:.1f}A  |  Duration: {self.duration:.0f}s")
            print(f"  Balancing : {bal}  |  SOH: {soh}")
            print(f"\n  {'Time':>6}  {'PkV':>7}  {'SOC':>6}  {'ΔV':>7}  "
                  f"{'Bal':>4}  {'SOH':>7}  {'Cycles':>7}  Status")
            print("  " + "─" * 72)

        while t < self.duration:
            # ── Phase 1: physics ──────────────────────────────────────
            self.pack.step(eff, self.dt, self.thermal_coefficient, self.cooling_factor)
            t += self.dt
            stats = self.pack.statistics(eff)

            # ── Phase 3: cell balancing ───────────────────────────────
            cell_i     = eff / self.pack.P
            cell_volts = [
                sum(self.pack.cells[s][p].terminal_voltage(cell_i)
                    for p in range(self.pack.P)) / self.pack.P
                for s in range(self.pack.S)
            ]
            action = self.balancing_controller.step(t, cell_volts, self.pack.cells, self.dt)
            stats  = self.pack.statistics(eff)   # re-read after balancing

            # ── Phase 2: SOC estimation ───────────────────────────────
            pv         = stats["pack_voltage"]
            true_soc   = stats["avg_soc"]
            soc_cc     = self.cc.update(eff, self.dt)
            soc_ocv    = self.ocv_est.estimate(pv)
            soc_hybrid = self.hybrid.update(eff, pv, self.dt, t)

            self.metrics_cc.add(t, true_soc, soc_cc)
            self.metrics_ocv.add(t, true_soc, soc_ocv)
            self.metrics_hybrid.add(t, true_soc, soc_hybrid)

            # ── Phase 4: SOH estimation ───────────────────────────────
            soh_snap = None
            if self.soh_est:
                ah_step = abs(eff) * self.dt / 3600.0
                soh_snap = self.soh_est.update(
                    soc        = true_soc,
                    ah_step    = ah_step,
                    avg_temp_c = stats["pack_temp"],
                    time_s     = t,
                    pack       = self.pack,
                )

            # ── Phase 1: safety ───────────────────────────────────────
            new_faults  = self.safety.check(stats, t, self.mode)
            fault_codes = "|".join(f.code for f in new_faults) if new_faults else "OK"

            # ── Balancing monitor snapshot ────────────────────────────
            snap    = self.balancing_controller.monitor.latest
            delta_v = snap.delta_v    if snap else 0.0
            min_cv  = snap.min_voltage if snap else stats["min_cell_voltage"]
            max_cv  = snap.max_voltage if snap else stats["max_cell_voltage"]
            avg_cv  = snap.avg_voltage if snap else stats["avg_cell_voltage"]

            # ── Stage 4.8: extended CSV row ───────────────────────────
            row = {
                "time_s":               round(t, 1),
                "pack_voltage_V":       round(pv, 4),
                "pack_current_A":       round(eff, 4),
                "true_soc_pct":         round(true_soc   * 100, 3),
                "cc_soc_pct":           round(soc_cc     * 100, 3),
                "hybrid_soc_pct":       round(soc_hybrid * 100, 3),
                "cc_error_pct":         round(abs(true_soc - soc_cc)     * 100, 4),
                "hybrid_error_pct":     round(abs(true_soc - soc_hybrid) * 100, 4),
                "pack_temp_C":          round(stats["pack_temp"], 3),
                "max_temp_C":           round(stats["max_temp"],  3),
                "min_cell_V":           round(min_cv, 4),
                "max_cell_V":           round(max_cv, 4),
                "avg_cell_V":           round(avg_cv, 4),
                "delta_v_mV":           round(delta_v * 1000, 2),
                "balance_active":       int(action.active),
                "energy_wasted_j":      round(action.energy_wasted_j, 4),
                # Phase 4
                "cycle_count":          round(self.soh_est.equiv_cycles, 4) if self.soh_est else 0,
                "soh_pct":              round(self.soh_est.soh_pct, 3) if self.soh_est else 100.0,
                "remaining_capacity_ah": round(self.soh_est.remaining_capacity, 5) if self.soh_est else self.pack.cell_capacity,
                "internal_resistance_mohm": round(self.soh_est.internal_resistance * 1000, 4) if self.soh_est else self.pack.cells[0][0].resistance * 1000,
                "temp_accel_factor":    round(soh_snap.temp_accel_factor, 4) if soh_snap else 1.0,
                "health_label":         self.soh_est.health_label if self.soh_est else "N/A",
                "fault_codes":          fault_codes,
            }
            self._rows.append(row)

            if self.on_tick:
                self.on_tick(t, stats, new_faults, soc_cc, soc_ocv, soc_hybrid, action, soh_snap)

            # ── Verbose line (every 60 s sim-time) ───────────────────
            if self.verbose and (t % 60 < self.dt or new_faults):
                bal_tag = "YES" if action.active else " no"
                soh_str = f"{self.soh_est.soh_pct:6.2f}%" if self.soh_est else "  N/A "
                cyc_str = f"{self.soh_est.equiv_cycles:7.3f}" if self.soh_est else "    N/A"
                status  = ", ".join(f"{f.level}:{f.code}" for f in new_faults) if new_faults else "OK"
                print(
                    f"  {t:6.0f}s  {pv:7.3f}V  "
                    f"{true_soc*100:5.1f}%  "
                    f"{delta_v*1000:6.1f}mV  "
                    f"{bal_tag:>4}  {soh_str}  {cyc_str}  {status}"
                )

            if self.safety.trip:
                self.stop_reason = f"Safety trip at t={t:.0f}s"; break
        else:
            self.stop_reason = "Duration completed"

        self.elapsed_s = t
        self._ran = True
        wall_elapsed = _time.perf_counter() - wall_t0

        if self.verbose:
            print("  " + "─" * 72)
            print(f"\n  {self.stop_reason}  |  wall: {wall_elapsed:.2f}s  |  rows: {len(self._rows)}")

            last = self._rows[-1] if self._rows else {}
            print(f"\n  ── SOC Accuracy ─────────────────────────────────────")
            print(comparison_table([self.metrics_cc, self.metrics_ocv, self.metrics_hybrid]))

            print(f"\n  ── Cell Balancing ───────────────────────────────────")
            print(self.balancing_controller.performance_report())

            if self.soh_est:
                print(f"\n  ── State of Health ──────────────────────────────────")
                print(HealthReporter(self.soh_est).summary(self.elapsed_s))

            if self.safety.fault_log:
                print("\n" + self.safety.report())

    # ------------------------------------------------------------------
    def save_csv(self, path: str = "output/simulation_log.csv") -> str:
        if not self._ran: raise RuntimeError("Call sim.run() first.")
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        if not self._rows: return path
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(self._rows[0].keys()))
            w.writeheader(); w.writerows(self._rows)
        if self.verbose:
            print(f"\n  CSV → {os.path.abspath(path)}")
        return os.path.abspath(path)

    def plot(self, save_path: str = "output/simulation_plots.png") -> None:
        from utils.visualizer import Visualizer
        Visualizer(self._rows).plot_all(save_path=save_path, show=False)

    def summary_dict(self) -> dict:
        if not self._ran or not self._rows: return {}
        last   = self._rows[-1]
        bc     = self.balancing_controller
        dv_all = bc.delta_v_series()
        return {
            "stop_reason":            self.stop_reason,
            "elapsed_s":              self.elapsed_s,
            "true_soc_pct":           last.get("true_soc_pct"),
            "hybrid_soc_pct":         last.get("hybrid_soc_pct"),
            "hybrid_mae_pct":         round(self.metrics_hybrid.mae() * 100, 4),
            "initial_delta_v_mV":     round(dv_all[0]  * 1000, 2) if dv_all else 0,
            "final_delta_v_mV":       round(dv_all[-1] * 1000, 2) if dv_all else 0,
            "balance_ticks":          sum(bc.balancing_active_flags()),
            "soh_pct":                last.get("soh_pct"),
            "equiv_cycles":           last.get("cycle_count"),
            "remaining_capacity_ah":  last.get("remaining_capacity_ah"),
            "internal_resistance_mohm": last.get("internal_resistance_mohm"),
            "health_label":           last.get("health_label"),
            "fault_count":            len(self.safety.fault_log),
        }
