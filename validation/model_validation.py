"""
Stage 6.10 — Model Validation Framework
===========================================
Runs a battery of sanity/accuracy checks against every major subsystem
(battery model, SOC estimator, SOH estimator, balancing, fault
detection, dashboard data contract) and reports pass/fail plus
accuracy, execution time, prediction error, and memory usage.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Callable, List

from models.pack import BatteryPack
from simulation.engine import Simulator
from validation.performance_metrics import measure, PerfResult


@dataclass
class ValidationCheck:
    name:      str
    passed:    bool
    detail:    str
    perf:      PerfResult = None


class ValidationFramework:
    def __init__(self):
        self.checks: List[ValidationCheck] = []

    # ------------------------------------------------------------------
    def _run_short_sim(self, **overrides) -> Simulator:
        pack = BatteryPack(series=4, parallel=1, capacity=3.0, variability=1.0)
        cfg = dict(current=10.0, duration=600.0, mode="discharge", verbose=False)
        cfg.update(overrides)
        sim = Simulator(pack=pack, **cfg)
        sim.run()
        return sim

    # ------------------------------------------------------------------
    def validate_battery_model(self) -> ValidationCheck:
        def run():
            pack = BatteryPack(series=1, parallel=1, capacity=3.0, variability=0.0)
            v_full = pack.cells[0][0].ocv(1.0)
            v_empty = pack.cells[0][0].ocv(0.0)
            return v_full, v_empty

        perf = measure(run)
        v_full, v_empty = perf.result
        check = ValidationCheck("Battery Model (OCV monotonicity)", bool(v_full > v_empty),
                                 f"OCV(soc=1)={v_full:.3f}V > OCV(soc=0)={v_empty:.3f}V", perf)
        self.checks.append(check)
        return check

    def validate_soc_estimator(self) -> ValidationCheck:
        def run():
            sim = self._run_short_sim(current_error_pct=0.0, voltage_error_pct=0.0)
            return sim.metrics_hybrid.mae()

        perf = measure(run)
        mae = perf.result
        ok = mae < 0.05   # < 5% MAE under clean-sensor conditions
        check = ValidationCheck("SOC Estimator accuracy", ok, f"Hybrid SOC MAE = {mae*100:.3f}% (threshold 5%)", perf)
        self.checks.append(check)
        return check

    def validate_soh_estimator(self) -> ValidationCheck:
        def run():
            sim = self._run_short_sim(soh_enabled=True)
            return sim.soh_est.soh_pct

        perf = measure(run)
        soh = perf.result
        ok = 0.0 <= soh <= 100.0
        check = ValidationCheck("SOH Estimator bounds", ok, f"SOH after short run = {soh:.3f}% (must be in [0,100])", perf)
        self.checks.append(check)
        return check

    def validate_balancing(self) -> ValidationCheck:
        def run():
            sim = self._run_short_sim(balancing_enabled=True, balance_threshold_v=0.01)
            dv = sim.balancing_controller.delta_v_series()
            return dv

        perf = measure(run)
        dv = perf.result
        ok = len(dv) > 0
        detail = f"ΔV samples recorded: {len(dv)}" if ok else "No balancing data recorded"
        check = ValidationCheck("Balancing subsystem", ok, detail, perf)
        self.checks.append(check)
        return check

    def validate_fault_detection(self) -> ValidationCheck:
        def run():
            sim = self._run_short_sim(current=500.0, overcurrent_limit=50.0)
            return len(sim.safety.fault_log) > 0 and sim.safety.trip

        perf = measure(run)
        ok = bool(perf.result)
        check = ValidationCheck("Fault Detection (forced overcurrent)", ok,
                                 "Overcurrent condition correctly tripped safety monitor" if ok
                                 else "Safety monitor failed to trip on forced overcurrent", perf)
        self.checks.append(check)
        return check

    def validate_dashboard_contract(self) -> ValidationCheck:
        """Checks the CSV row schema the dashboard depends on hasn't broken."""
        def run():
            sim = self._run_short_sim()
            required = {"time_s", "pack_voltage_V", "pack_current_A", "true_soc_pct",
                        "soh_pct", "fault_codes"}
            row = sim._rows[-1] if sim._rows else {}
            return required.issubset(row.keys())

        perf = measure(run)
        ok = bool(perf.result)
        check = ValidationCheck("Dashboard data contract", ok,
                                 "All required CSV fields present" if ok else "Missing required CSV fields", perf)
        self.checks.append(check)
        return check

    # ------------------------------------------------------------------
    def run_all(self) -> List[ValidationCheck]:
        self.checks.clear()
        self.validate_battery_model()
        self.validate_soc_estimator()
        self.validate_soh_estimator()
        self.validate_balancing()
        self.validate_fault_detection()
        self.validate_dashboard_contract()
        return self.checks

    def report(self) -> str:
        lines = ["", "  ╔════════════════════════════════════════════════════╗",
                 "  ║           Validation Framework Report              ║",
                 "  ╚════════════════════════════════════════════════════╝", ""]
        n_pass = sum(1 for c in self.checks if c.passed)
        for c in self.checks:
            status = "PASS" if c.passed else "FAIL"
            lines.append(f"  [{status}] {c.name}")
            lines.append(f"         {c.detail}")
            if c.perf:
                lines.append(f"         time={c.perf.wall_time_s*1000:.2f}ms  mem={c.perf.peak_memory_kb:.1f}KB")
        lines.append("")
        lines.append(f"  Result: {n_pass}/{len(self.checks)} checks passed")
        return "\n".join(lines)
