"""
Stage 6.2 — Anomaly Detector
==============================
Rolling-window statistical anomaly detection over voltage, temperature,
SOC and SOH signals. Flags any reading whose z-score (deviation from the
recent rolling mean, in units of rolling std-dev) exceeds a threshold,
plus simple rate-of-change spikes that a pure z-score can miss early on.
"""
from __future__ import annotations
from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Dict, List, Optional
import math


@dataclass
class Anomaly:
    time_s:   float
    signal:   str
    value:    float
    z_score:  float
    message:  str


class RollingWindow:
    """Fixed-size rolling window with running mean/std."""
    def __init__(self, size: int = 30):
        self.size = size
        self.buf: Deque[float] = deque(maxlen=size)

    def push(self, x: float) -> None:
        self.buf.append(x)

    def mean(self) -> float:
        return sum(self.buf) / len(self.buf) if self.buf else 0.0

    def std(self) -> float:
        if len(self.buf) < 2:
            return 0.0
        m = self.mean()
        var = sum((x - m) ** 2 for x in self.buf) / (len(self.buf) - 1)
        return math.sqrt(var)

    def z_score(self, x: float) -> float:
        s = self.std()
        if s < 1e-9:
            return 0.0
        return (x - self.mean()) / s

    def is_full(self) -> bool:
        return len(self.buf) >= max(5, self.size // 2)


class AnomalyDetector:
    """
    Tracks one rolling window per monitored signal and flags outliers.

    Parameters
    ----------
    window_size    : int    ticks kept in the rolling window
    z_threshold    : float  |z| above which a reading is flagged
    rate_threshold : dict   optional per-signal absolute rate-of-change limits
    """

    def __init__(self, window_size: int = 30, z_threshold: float = 3.5,
                 rate_threshold: Optional[Dict[str, float]] = None):
        self.window_size = window_size
        self.z_threshold = z_threshold
        self.rate_threshold = rate_threshold or {
            "pack_temp_C": 2.0,      # °C per tick jump considered abrupt
            "pack_voltage_V": 5.0,   # V per tick
        }
        self._windows: Dict[str, RollingWindow] = {}
        self._last_value: Dict[str, float] = {}
        self.anomalies: List[Anomaly] = []

    def _window(self, signal: str) -> RollingWindow:
        if signal not in self._windows:
            self._windows[signal] = RollingWindow(self.window_size)
        return self._windows[signal]

    def update(self, time_s: float, readings: Dict[str, float]) -> List[Anomaly]:
        """Feed one tick of {signal_name: value} readings; returns new anomalies."""
        new: List[Anomaly] = []
        for signal, value in readings.items():
            win = self._window(signal)
            if win.is_full():
                z = win.z_score(value)
                if abs(z) >= self.z_threshold:
                    new.append(Anomaly(
                        time_s=time_s, signal=signal, value=value, z_score=round(z, 2),
                        message=f"{signal} statistical outlier (z={z:.2f})"))

            prev = self._last_value.get(signal)
            limit = self.rate_threshold.get(signal)
            if prev is not None and limit is not None and abs(value - prev) > limit:
                new.append(Anomaly(
                    time_s=time_s, signal=signal, value=value, z_score=float('nan'),
                    message=f"{signal} abrupt change {prev:.3f} → {value:.3f}"))

            win.push(value)
            self._last_value[signal] = value

        self.anomalies.extend(new)
        return new

    def reset(self) -> None:
        self._windows.clear()
        self._last_value.clear()
        self.anomalies.clear()

    def report(self) -> str:
        if not self.anomalies:
            return "  No anomalies detected."
        lines = [f"  Anomalies detected: {len(self.anomalies)}"]
        for a in self.anomalies[-20:]:
            lines.append(f"    t={a.time_s:7.0f}s  {a.message}")
        return "\n".join(lines)
