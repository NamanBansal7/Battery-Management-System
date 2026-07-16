"""
Stage 6.2 & 6.4 — Thermal Runaway Risk Model
================================================
Thermal runaway is a self-accelerating failure mode: as temperature
rises, the rate of internal heat generation increases faster than the
rate of cooling, which raises temperature further. This module doesn't
simulate the full electro-chemistry — instead it tracks two practical
early-warning signals used in real BMS designs:

    1. Absolute temperature vs. chemistry-specific danger thresholds
    2. Rate of temperature rise (dT/dt) — a fast climb is dangerous
       even below the absolute threshold, because it indicates the
       cooling system is losing the race against heat generation.

Risk score combines both into a single 0-100 scale.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional

# Chemistry-specific thresholds (°C): (watch, danger, critical)
THRESHOLDS = {
    "Li-Ion": (45.0, 60.0, 80.0),
    "NMC":    (45.0, 58.0, 75.0),
    "LFP":    (55.0, 70.0, 90.0),   # LFP is materially safer / more stable
    "NiMH":   (50.0, 65.0, 85.0),
}


@dataclass
class ThermalRiskSnapshot:
    time_s:        float
    temperature_c: float
    rate_c_per_min: float
    risk_score:    float   # 0-100
    level:         str     # NORMAL / WATCH / DANGER / CRITICAL


class ThermalRunawayMonitor:
    def __init__(self, chemistry: str = "Li-Ion", dt: float = 5.0):
        self.watch, self.danger, self.critical = THRESHOLDS.get(chemistry, THRESHOLDS["Li-Ion"])
        self.dt = dt
        self._last_temp: Optional[float] = None
        self.history: List[ThermalRiskSnapshot] = []

    def update(self, time_s: float, temperature_c: float) -> ThermalRiskSnapshot:
        rate_per_s = 0.0 if self._last_temp is None else (temperature_c - self._last_temp) / self.dt
        rate_per_min = rate_per_s * 60.0
        self._last_temp = temperature_c

        # Absolute-temperature component (0-70 of the score)
        if temperature_c <= self.watch:
            temp_score = 70.0 * max(0.0, temperature_c / self.watch) * 0.3
        elif temperature_c <= self.danger:
            frac = (temperature_c - self.watch) / (self.danger - self.watch)
            temp_score = 25.0 + 35.0 * frac
        elif temperature_c <= self.critical:
            frac = (temperature_c - self.danger) / (self.critical - self.danger)
            temp_score = 60.0 + 30.0 * frac
        else:
            temp_score = 100.0

        # Rate-of-rise component (0-30 of the score); >2 °C/min is a strong signal
        rate_score = min(30.0, max(0.0, rate_per_min / 2.0 * 30.0))

        risk = min(100.0, temp_score + rate_score)

        if temperature_c >= self.critical or risk >= 90:
            level = "CRITICAL"
        elif temperature_c >= self.danger or risk >= 70:
            level = "DANGER"
        elif temperature_c >= self.watch or risk >= 40:
            level = "WATCH"
        else:
            level = "NORMAL"

        snap = ThermalRiskSnapshot(time_s=time_s, temperature_c=round(temperature_c, 2),
                                    rate_c_per_min=round(rate_per_min, 3),
                                    risk_score=round(risk, 1), level=level)
        self.history.append(snap)
        return snap

    def reset(self) -> None:
        self._last_temp = None
        self.history.clear()

    def worst(self) -> Optional[ThermalRiskSnapshot]:
        return max(self.history, key=lambda s: s.risk_score) if self.history else None
