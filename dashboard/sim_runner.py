"""
dashboard/sim_runner.py
=======================
Steppable live-simulation wrapper for the Streamlit dashboard (Phase 5).

Why this exists
----------------
`simulation.engine.Simulator.run()` is a single blocking call that runs a
scenario start-to-finish — perfect for the CLI (`main.py`), but it can't be
paused, resumed, or single-stepped, which the dashboard's Simulation
Controls (Stage 5.7) require.

`LiveSimulator` re-uses exactly the same building blocks as `Simulator`
(BatteryPack, SafetyMonitor, CoulombCounter, OCVEstimator,
HybridSOCEstimator, BalancingController, SOHEstimator) and exposes a single
`.step()` method that advances the simulation by one `dt`. The dashboard
calls `.step()` once per animation frame, so Start / Pause / Resume / Reset
map directly onto whether the app keeps calling `.step()` on reruns.

Nothing in the existing Phase 1-4 code is modified.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from models.pack import BatteryPack
from simulation.safety import SafetyMonitor
from estimation.coulomb_counter import CoulombCounter
from estimation.ocv_estimator import OCVEstimator
from estimation.soc_estimator import HybridSOCEstimator
from estimation.metrics import SOCMetrics
from balancing.controller import BalancingController
from soh.estimator import SOHEstimator


@dataclass
class SimConfig:
    """All user-tunable parameters from the Configuration Panel (Stage 5.6)."""
    battery_type: str = "Li-Ion"
    series: int = 12
    parallel: int = 4
    capacity: float = 3.0
    variability: float = 2.0
    ambient_temp: float = 25.0
    initial_soc: float = 1.0

    current: float = 15.0
    duration: float = 3600.0
    mode: str = "discharge"
    dt: float = 5.0

    balancing_enabled: bool = True
    balance_threshold_v: float = 0.050
    balancing_current_a: float = 0.20

    soh_enabled: bool = True
    rated_capacity_ah: float = 3.0
    rated_resistance_ohm: float = 0.050
    cycle_life: int = 1000

    overvoltage_limit: float = 4.25
    undervoltage_limit: float = 2.75
    overtemp_limit: float = 55.0
    overcurrent_limit: float = 50.0

    current_error_pct: float = 0.0
    voltage_error_pct: float = 0.0


class LiveSimulator:
    """A BMS simulation that can be advanced one tick at a time."""

    def __init__(self, cfg: SimConfig):
        self.cfg = cfg

        self.pack = BatteryPack(
            battery_type=cfg.battery_type,
            series=cfg.series,
            parallel=cfg.parallel,
            capacity=cfg.capacity,
            ambient_temperature=cfg.ambient_temp,
            variability=cfg.variability,
            initial_soc=cfg.initial_soc,
        )

        self.safety = SafetyMonitor(
            overvoltage_limit=cfg.overvoltage_limit,
            undervoltage_limit=cfg.undervoltage_limit,
            overtemp_limit=cfg.overtemp_limit,
            overcurrent_limit=cfg.overcurrent_limit,
        )

        self.cc = CoulombCounter(
            initial_soc=cfg.initial_soc,
            capacity_ah=self.pack.pack_capacity,
            current_error_pct=cfg.current_error_pct,
        )
        self.ocv_est = OCVEstimator(
            chemistry=cfg.battery_type,
            series_cells=cfg.series,
            voltage_error_pct=cfg.voltage_error_pct,
        )
        self.hybrid = HybridSOCEstimator(
            initial_soc=cfg.initial_soc,
            capacity_ah=self.pack.pack_capacity,
            series_cells=cfg.series,
            chemistry=cfg.battery_type,
            ocv_blend_alpha=0.15,
            ocv_correction_every=max(1, int(300 / cfg.dt)),
            current_error_pct=cfg.current_error_pct,
            voltage_error_pct=cfg.voltage_error_pct,
        )
        self.metrics_hybrid = SOCMetrics("Hybrid Estimator")

        self.balancing_controller = BalancingController(
            series_count=cfg.series,
            enabled=cfg.balancing_enabled,
            balance_threshold_v=cfg.balance_threshold_v,
            balancing_current_a=cfg.balancing_current_a,
        )

        self.soh_est = SOHEstimator(
            rated_capacity_ah=cfg.rated_capacity_ah,
            rated_resistance_ohm=cfg.rated_resistance_ohm,
            cycle_life=cfg.cycle_life,
            apply_aging_to_pack=False,
            log_every_n_steps=max(1, int(60 / cfg.dt)),
        ) if cfg.soh_enabled else None

        self.rows: List[dict] = []
        self.fault_history: List = []
        self.t: float = 0.0
        self.stop_reason: str = "Not started"
        self.finished: bool = False

    # ------------------------------------------------------------------
    @property
    def effective_current(self) -> float:
        return -self.cfg.current if self.cfg.mode == "charge" else self.cfg.current

    # ------------------------------------------------------------------
    def step(self) -> Optional[dict]:
        """Advance one `dt`. Returns the new row dict, or None once finished."""
        if self.finished:
            return None

        cfg = self.cfg
        eff = self.effective_current

        self.pack.step(eff, cfg.dt)
        self.t += cfg.dt
        stats = self.pack.statistics(eff)

        cell_i = eff / self.pack.P
        cell_volts = [
            sum(self.pack.cells[s][p].terminal_voltage(cell_i) for p in range(self.pack.P)) / self.pack.P
            for s in range(self.pack.S)
        ]
        action = self.balancing_controller.step(self.t, cell_volts, self.pack.cells, cfg.dt)
        stats = self.pack.statistics(eff)  # re-read after balancing, matches engine.py

        pv = stats["pack_voltage"]
        true_soc = stats["avg_soc"]
        soc_cc = self.cc.update(eff, cfg.dt)
        soc_ocv = self.ocv_est.estimate(pv)
        soc_hybrid = self.hybrid.update(eff, pv, cfg.dt, self.t)
        self.metrics_hybrid.add(self.t, true_soc, soc_hybrid)

        soh_snap = None
        if self.soh_est:
            ah_step = abs(eff) * cfg.dt / 3600.0
            soh_snap = self.soh_est.update(
                soc=true_soc, ah_step=ah_step,
                avg_temp_c=stats["pack_temp"], time_s=self.t, pack=self.pack,
            )

        new_faults = self.safety.check(stats, self.t, cfg.mode)
        self.fault_history.extend(new_faults)
        fault_codes = "|".join(f.code for f in new_faults) if new_faults else "OK"

        snap = self.balancing_controller.monitor.latest
        delta_v = snap.delta_v if snap else 0.0
        min_cv = snap.min_voltage if snap else stats["min_cell_voltage"]
        max_cv = snap.max_voltage if snap else stats["max_cell_voltage"]
        avg_cv = snap.avg_voltage if snap else stats["avg_cell_voltage"]

        row = {
            "time_s": round(self.t, 1),
            "pack_voltage_V": round(pv, 4),
            "pack_current_A": round(eff, 4),
            "true_soc_pct": round(true_soc * 100, 3),
            "cc_soc_pct": round(soc_cc * 100, 3),
            "ocv_soc_pct": round(soc_ocv * 100, 3),
            "hybrid_soc_pct": round(soc_hybrid * 100, 3),
            "pack_temp_C": round(stats["pack_temp"], 3),
            "max_temp_C": round(stats["max_temp"], 3),
            "min_cell_V": round(min_cv, 4),
            "max_cell_V": round(max_cv, 4),
            "avg_cell_V": round(avg_cv, 4),
            "delta_v_mV": round(delta_v * 1000, 2),
            "balance_active": int(action.active),
            "balanced_cells": ",".join(str(i + 1) for i in action.targeted_cells),
            "energy_wasted_j": round(action.energy_wasted_j, 4),
            "cycle_count": round(self.soh_est.equiv_cycles, 4) if self.soh_est else 0.0,
            "soh_pct": round(self.soh_est.soh_pct, 3) if self.soh_est else 100.0,
            "remaining_capacity_ah": round(self.soh_est.remaining_capacity, 5) if self.soh_est else self.pack.cell_capacity,
            "internal_resistance_mohm": round(self.soh_est.internal_resistance * 1000, 4)
                if self.soh_est else self.pack.cells[0][0].resistance * 1000,
            "health_label": self.soh_est.health_label if self.soh_est else "N/A",
            "fault_codes": fault_codes,
        }
        self.rows.append(row)

        if self.safety.trip:
            self.finished = True
            self.stop_reason = f"Safety trip at t={self.t:.0f}s"
        elif self.t >= cfg.duration:
            self.finished = True
            self.stop_reason = "Duration completed"

        return row

    # ------------------------------------------------------------------
    def cell_table(self) -> List[dict]:
        """Per-cell snapshot for the Cell Monitoring page (Stage 5.5)."""
        eff = self.effective_current
        cell_i = eff / self.pack.P
        out = []
        idx = 1
        for s in range(self.pack.S):
            for p in range(self.pack.P):
                c = self.pack.cells[s][p]
                out.append({
                    "cell": idx,
                    "series_pos": s + 1,
                    "parallel_pos": p + 1,
                    "voltage_V": round(c.terminal_voltage(cell_i), 4),
                    "temperature_C": round(c.temperature, 2),
                    "soc_pct": round(c.soc * 100, 2),
                })
                idx += 1
        return out

    def latest_action(self):
        return self.balancing_controller.last_action

    def latest_snapshot(self):
        return self.balancing_controller.monitor.latest

    # ------------------------------------------------------------------
    def summary_dict(self) -> dict:
        """Stage 5.12 — data backing the Final Report page."""
        if not self.rows:
            return {}
        last = self.rows[-1]
        bc = self.balancing_controller
        dv_all = bc.delta_v_series()
        return {
            "battery_type": self.cfg.battery_type,
            "configuration": f"{self.cfg.series}S{self.cfg.parallel}P",
            "stop_reason": self.stop_reason,
            "elapsed_s": self.t,
            "true_soc_pct": last.get("true_soc_pct"),
            "hybrid_soc_pct": last.get("hybrid_soc_pct"),
            "hybrid_mae_pct": round(self.metrics_hybrid.mae() * 100, 4) if self.rows else 0.0,
            "pack_voltage_V": last.get("pack_voltage_V"),
            "initial_delta_v_mV": round(dv_all[0] * 1000, 2) if dv_all else 0.0,
            "final_delta_v_mV": round(dv_all[-1] * 1000, 2) if dv_all else 0.0,
            "balance_ticks": sum(bc.balancing_active_flags()),
            "soh_pct": last.get("soh_pct"),
            "equiv_cycles": last.get("cycle_count"),
            "remaining_capacity_ah": last.get("remaining_capacity_ah"),
            "internal_resistance_mohm": last.get("internal_resistance_mohm"),
            "health_label": last.get("health_label"),
            "max_temp_C": max(r["max_temp_C"] for r in self.rows),
            "fault_count": len(self.fault_history),
            "faults": "None" if not self.fault_history else ", ".join(
                sorted({f.code for f in self.fault_history})
            ),
        }
