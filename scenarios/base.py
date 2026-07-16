"""
Stage 6.6 — Scenario Library scaffolding
============================================
A "scenario" is a sequence of ScenarioSegments — each segment holds a
constant current (and optionally a changed ambient temperature) for a
duration. VariableLoadRunner steps a BatteryPack through the whole
sequence, reusing the Phase 1-4 physics (pack.step / pack.statistics)
and the Phase 1 SafetyMonitor, and logs rows compatible with the
existing CSV/plot utilities.
"""
from __future__ import annotations
import csv, os
from dataclasses import dataclass, field
from typing import Callable, List, Optional

from models.pack import BatteryPack
from simulation.safety import SafetyMonitor


@dataclass
class ScenarioSegment:
    duration_s:  float
    current_a:   float           # + discharge, - charge
    ambient_c:   Optional[float] = None   # None = keep previous ambient
    label:       str = ""


@dataclass
class ScenarioSpec:
    name: str
    description: str
    segments: List[ScenarioSegment]
    recommended_chemistry: str = "Li-Ion"


class VariableLoadRunner:
    """
    Minimal simulation loop for time-varying current profiles (driving
    scenarios). Intentionally simpler than simulation.engine.Simulator —
    no SOC estimators/balancing — so scenario definitions stay light and
    fast to iterate on; SOH/diagnostics can be layered on top via the
    `on_tick` callback.
    """
    def __init__(self, pack: BatteryPack, dt: float = 5.0,
                 overvoltage_limit: float = 4.25, undervoltage_limit: float = 2.75,
                 overtemp_limit: float = 60.0, overcurrent_limit: float = 200.0,
                 thermal_coefficient: float = 0.15, cooling_factor: float = 0.02,
                 on_tick: Optional[Callable] = None):
        self.pack = pack
        self.dt = dt
        self.thermal_coefficient = thermal_coefficient
        self.cooling_factor = cooling_factor
        self.safety = SafetyMonitor(overvoltage_limit, undervoltage_limit, overtemp_limit, overcurrent_limit)
        self.on_tick = on_tick
        self.rows: List[dict] = []
        self.stop_reason = "not started"

    def run(self, segments: List[ScenarioSegment]) -> None:
        t = 0.0
        for seg in segments:
            if seg.ambient_c is not None:
                self.pack.ambient_temperature = seg.ambient_c
            seg_elapsed = 0.0
            while seg_elapsed < seg.duration_s:
                self.pack.step(seg.current_a, self.dt, self.thermal_coefficient, self.cooling_factor)
                t += self.dt; seg_elapsed += self.dt
                stats = self.pack.statistics(seg.current_a)
                mode = "charge" if seg.current_a < 0 else "discharge"
                faults = self.safety.check(stats, t, mode)
                row = {
                    "time_s": round(t, 1),
                    "segment": seg.label,
                    "pack_voltage_V": round(stats["pack_voltage"], 4),
                    "pack_current_A": round(seg.current_a, 4),
                    "avg_soc_pct": round(stats["avg_soc"] * 100, 3),
                    "pack_temp_C": round(stats["pack_temp"], 3),
                    "max_temp_C": round(stats["max_temp"], 3),
                    "ambient_C": round(self.pack.ambient_temperature, 2),
                    "fault_codes": "|".join(f.code for f in faults) if faults else "OK",
                }
                self.rows.append(row)
                if self.on_tick:
                    self.on_tick(t, stats, faults, seg)
                if self.safety.trip:
                    self.stop_reason = f"Safety trip at t={t:.0f}s during '{seg.label}'"
                    return
        self.stop_reason = "Scenario completed"

    def save_csv(self, path: str) -> str:
        if not self.rows: return path
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(self.rows[0].keys()))
            w.writeheader(); w.writerows(self.rows)
        return os.path.abspath(path)
