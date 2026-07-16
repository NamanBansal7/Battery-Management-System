"""
Stage 6.2 — Fault Diagnosis & Classification
================================================
Turns raw per-tick pack statistics + SOH state into classified faults:

    - Sensor failure          : implausible / frozen / discontinuous readings
    - Cell imbalance trend    : ΔV growing over time (not just a snapshot)
    - Thermal instability     : delegated to ThermalRunawayMonitor
    - Capacity degradation    : SOH falling faster than the aging model expects
    - Internal short indication: rapid, unexplained voltage sag + local heating
                                 on a specific cell/branch

This module classifies severity (INFO/WARNING/CRITICAL) and returns a
list of DiagnosticFault records the health monitor & report generator
can consume.
"""
from __future__ import annotations
from collections import deque
from dataclasses import dataclass, field
from typing import Deque, List, Optional


@dataclass
class DiagnosticFault:
    time_s:   float
    code:     str
    severity: str     # INFO / WARNING / CRITICAL
    message:  str


class FaultClassifier:
    """
    Parameters
    ----------
    imbalance_trend_window : int    ticks over which ΔV trend is evaluated
    imbalance_trend_mv     : float  mV growth over the window considered a trend
    soh_drop_window        : int    ticks over which SOH slope is evaluated
    soh_drop_pct_per_hr     : float unexpected SOH %/hour drop considered degradation
    short_dv_drop_v         : float sudden per-tick cell voltage sag flagged as possible short
    short_temp_delta_c      : float paired local temperature rise for short confirmation
    """

    def __init__(self, imbalance_trend_window: int = 20, imbalance_trend_mv: float = 15.0,
                 soh_drop_window: int = 60, soh_drop_pct_per_hr: float = 8.0,
                 short_dv_drop_v: float = 0.15, short_temp_delta_c: float = 3.0):
        self.imb_window   = imbalance_trend_window
        self.imb_trend_mv = imbalance_trend_mv
        self.soh_window    = soh_drop_window
        self.soh_drop_rate = soh_drop_pct_per_hr
        self.short_dv      = short_dv_drop_v
        self.short_dtemp   = short_temp_delta_c

        self._dv_hist:  Deque[float] = deque(maxlen=imbalance_trend_window)
        self._soh_hist: Deque[tuple] = deque(maxlen=soh_drop_window)   # (t, soh)
        self._last_min_cell_v: Optional[float] = None
        self._last_max_temp:   Optional[float] = None
        self._last_reading: Optional[float] = None
        self._frozen_count = 0

        self.faults: List[DiagnosticFault] = []

    # ------------------------------------------------------------------
    def check(self, time_s: float, stats: dict, soh_pct: Optional[float],
              dt: float) -> List[DiagnosticFault]:
        new: List[DiagnosticFault] = []

        # 1. Sensor failure — frozen or implausible voltage reading
        v = stats.get("pack_voltage")
        if v is not None:
            if self._last_reading is not None and abs(v - self._last_reading) < 1e-9:
                self._frozen_count += 1
                if self._frozen_count == 5:
                    new.append(DiagnosticFault(time_s, "SENSOR_FROZEN", "WARNING",
                                                "Pack voltage reading has not changed for 5 ticks — possible stuck sensor."))
            else:
                self._frozen_count = 0
            if v <= 0 or v > 2000:
                new.append(DiagnosticFault(time_s, "SENSOR_IMPLAUSIBLE", "CRITICAL",
                                            f"Implausible pack voltage reading: {v:.2f} V"))
            self._last_reading = v

        # 2. Cell imbalance trend (growing ΔV, not just a single snapshot)
        dv_mV = stats.get("delta_v_mV")
        if dv_mV is None:
            min_v, max_v = stats.get("min_cell_voltage"), stats.get("max_cell_voltage")
            if min_v is not None and max_v is not None:
                dv_mV = (max_v - min_v) * 1000
        if dv_mV is not None:
            self._dv_hist.append(dv_mV)
            if len(self._dv_hist) == self.imb_window:
                growth = self._dv_hist[-1] - self._dv_hist[0]
                if growth > self.imb_trend_mv:
                    new.append(DiagnosticFault(time_s, "IMBALANCE_TREND", "WARNING",
                                                f"Cell imbalance growing: ΔV +{growth:.1f} mV over last {self.imb_window} ticks."))

        # 3. Capacity degradation — SOH dropping faster than expected
        if soh_pct is not None:
            self._soh_hist.append((time_s, soh_pct))
            if len(self._soh_hist) == self.soh_window:
                t0, s0 = self._soh_hist[0]
                t1, s1 = self._soh_hist[-1]
                hours = max(1e-6, (t1 - t0) / 3600.0)
                drop_per_hr = (s0 - s1) / hours
                if drop_per_hr > self.soh_drop_rate:
                    new.append(DiagnosticFault(time_s, "CAPACITY_DEGRADATION", "WARNING",
                                                f"SOH falling at {drop_per_hr:.2f} %/hr — faster than expected aging."))

        # 4. Internal short indication — sudden voltage sag + local heat
        min_v = stats.get("min_cell_voltage")
        max_t = stats.get("max_temp")
        if min_v is not None and self._last_min_cell_v is not None:
            drop = self._last_min_cell_v - min_v
            temp_rise = 0.0 if max_t is None or self._last_max_temp is None else (max_t - self._last_max_temp)
            if drop > self.short_dv and temp_rise > self.short_dtemp:
                new.append(DiagnosticFault(time_s, "POSSIBLE_INTERNAL_SHORT", "CRITICAL",
                                            f"Sudden cell sag {drop*1000:.0f} mV with local heating "
                                            f"(+{temp_rise:.1f}°C) — possible internal short."))
        self._last_min_cell_v = min_v
        self._last_max_temp = max_t

        self.faults.extend(new)
        return new

    def reset(self) -> None:
        self._dv_hist.clear(); self._soh_hist.clear()
        self._last_min_cell_v = None; self._last_max_temp = None
        self._last_reading = None; self._frozen_count = 0
        self.faults.clear()

    def report(self) -> str:
        if not self.faults:
            return "  No diagnostic faults classified."
        lines = [f"  Diagnostic faults: {len(self.faults)}"]
        for f in self.faults[-20:]:
            lines.append(f"    [{f.severity:8s}] t={f.time_s:7.0f}s  {f.code:<24} {f.message}")
        return "\n".join(lines)
