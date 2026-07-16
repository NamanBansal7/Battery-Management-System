"""
Stage 6.2 — Battery Diagnostic Engine
========================================
Unified entry point combining:

    AnomalyDetector      — statistical outlier detection
    FaultClassifier       — rule-based fault diagnosis/classification
    ThermalRunawayMonitor — thermal instability early warning

The Simulator (or any external caller) feeds one tick of pack
statistics per call to `.update(...)`; the engine returns everything
new that fired this tick and keeps a running diagnostic log for the
final report.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from diagnostics.anomaly_detector import AnomalyDetector, Anomaly
from diagnostics.fault_classifier import FaultClassifier, DiagnosticFault
from diagnostics.thermal_runaway import ThermalRunawayMonitor, ThermalRiskSnapshot


@dataclass
class DiagnosticTick:
    time_s:    float
    anomalies: List[Anomaly]
    faults:    List[DiagnosticFault]
    thermal:   ThermalRiskSnapshot


class BatteryDiagnosticEngine:
    def __init__(self, chemistry: str = "Li-Ion", dt: float = 5.0,
                 anomaly_window: int = 30, z_threshold: float = 3.5):
        self.anomaly_detector = AnomalyDetector(window_size=anomaly_window, z_threshold=z_threshold)
        self.fault_classifier = FaultClassifier()
        self.thermal_monitor   = ThermalRunawayMonitor(chemistry=chemistry, dt=dt)
        self.ticks: List[DiagnosticTick] = []

    def update(self, time_s: float, stats: dict, soh_pct: Optional[float], dt: float) -> DiagnosticTick:
        readings = {
            "pack_voltage_V": stats.get("pack_voltage", 0.0),
            "pack_temp_C":    stats.get("pack_temp", 0.0),
            "avg_soc":        stats.get("avg_soc", 0.0),
        }
        anomalies = self.anomaly_detector.update(time_s, readings)
        faults    = self.fault_classifier.check(time_s, stats, soh_pct, dt)
        thermal   = self.thermal_monitor.update(time_s, stats.get("max_temp", stats.get("pack_temp", 25.0)))

        tick = DiagnosticTick(time_s=time_s, anomalies=anomalies, faults=faults, thermal=thermal)
        self.ticks.append(tick)
        return tick

    def reset(self) -> None:
        self.anomaly_detector.reset()
        self.fault_classifier.reset()
        self.thermal_monitor.reset()
        self.ticks.clear()

    # ------------------------------------------------------------------
    def summary(self) -> str:
        worst_thermal = self.thermal_monitor.worst()
        lines = [
            "",
            "  ╔════════════════════════════════════════════════════╗",
            "  ║          Battery Diagnostic Engine Report          ║",
            "  ╚════════════════════════════════════════════════════╝",
            "",
            self.anomaly_detector.report(),
            "",
            self.fault_classifier.report(),
            "",
            f"  Peak thermal risk score : {worst_thermal.risk_score if worst_thermal else 0:.1f}/100 "
            f"({worst_thermal.level if worst_thermal else 'N/A'})",
            f"  Peak temperature        : {worst_thermal.temperature_c if worst_thermal else 0:.1f} °C",
            "",
        ]
        return "\n".join(lines)

    def critical_count(self) -> int:
        return sum(1 for t in self.ticks for f in t.faults if f.severity == "CRITICAL") + \
               sum(1 for t in self.ticks if t.thermal.level == "CRITICAL")
