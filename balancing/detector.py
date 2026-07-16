"""
Stages 3.2 & 3.3 — Voltage Monitor + Imbalance Detector
==========================================================

VoltageMonitor
--------------
Ingests per-series-position cell voltages each tick and computes:
    max_voltage   – highest cell in the series string
    min_voltage   – lowest cell in the series string
    avg_voltage   – mean across all series cells
    delta_v       – spread = max − min  (the key imbalance signal)
    cell_index    – which cell index is highest / lowest

ImbalanceDetector
-----------------
Wraps VoltageMonitor and applies a configurable threshold:

    if delta_v > balance_threshold_v  →  BALANCING REQUIRED

Threshold is configurable in V (default 0.050 V = 50 mV).

Stage 3.10: threshold and check_interval are both user-configurable.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Optional


# ── Data container ────────────────────────────────────────────────────
@dataclass
class VoltageSnapshot:
    """One-tick voltage statistics for the series string."""
    time_s:        float
    cell_voltages: List[float]           # one entry per series position
    max_voltage:   float = 0.0
    min_voltage:   float = 0.0
    avg_voltage:   float = 0.0
    delta_v:       float = 0.0
    max_cell_idx:  int   = -1
    min_cell_idx:  int   = -1
    imbalance:     bool  = False         # True if delta_v > threshold

    def __post_init__(self):
        if not self.cell_voltages:
            return
        self.max_voltage  = max(self.cell_voltages)
        self.min_voltage  = min(self.cell_voltages)
        self.avg_voltage  = sum(self.cell_voltages) / len(self.cell_voltages)
        self.delta_v      = self.max_voltage - self.min_voltage
        self.max_cell_idx = self.cell_voltages.index(self.max_voltage)
        self.min_cell_idx = self.cell_voltages.index(self.min_voltage)


# ── Stage 3.2 — Voltage Monitor ──────────────────────────────────────
class VoltageMonitor:
    """
    Collects cell voltages every simulation step and provides
    current + historical snapshots.

    Parameters
    ----------
    series_count : int   number of cells in series (S)
    """

    def __init__(self, series_count: int):
        self.S = series_count
        self._history: List[VoltageSnapshot] = []
        self._latest:  Optional[VoltageSnapshot] = None

    # ------------------------------------------------------------------
    def update(self, time_s: float, cell_voltages: List[float]) -> VoltageSnapshot:
        """
        Record one tick.  Returns the new VoltageSnapshot.

        Parameters
        ----------
        time_s        : float       simulation clock
        cell_voltages : List[float] one voltage per series position
                                    (averaged across parallel branches)
        """
        snap = VoltageSnapshot(time_s=time_s, cell_voltages=list(cell_voltages))
        self._history.append(snap)
        self._latest = snap
        return snap

    # ------------------------------------------------------------------
    @property
    def latest(self) -> Optional[VoltageSnapshot]:
        return self._latest

    @property
    def history(self) -> List[VoltageSnapshot]:
        return self._history

    def delta_v_history(self) -> List[float]:
        return [s.delta_v for s in self._history]

    def reset(self) -> None:
        self._history.clear()
        self._latest = None

    # ------------------------------------------------------------------
    def report_latest(self) -> str:
        if not self._latest:
            return "No data yet."
        s = self._latest
        lines = [f"  Voltage Monitor @ t={s.time_s:.0f}s"]
        for i, v in enumerate(s.cell_voltages):
            tag = " ← MAX" if i == s.max_cell_idx else (" ← MIN" if i == s.min_cell_idx else "")
            lines.append(f"    Cell {i+1:>2} : {v:.4f} V{tag}")
        lines += [
            f"  Max  : {s.max_voltage:.4f} V  (cell {s.max_cell_idx+1})",
            f"  Min  : {s.min_voltage:.4f} V  (cell {s.min_cell_idx+1})",
            f"  Avg  : {s.avg_voltage:.4f} V",
            f"  ΔV   : {s.delta_v*1000:.1f} mV",
        ]
        return "\n".join(lines)


# ── Stage 3.3 — Imbalance Detector ───────────────────────────────────
class ImbalanceDetector:
    """
    Stateful imbalance detector with configurable threshold.

    Parameters
    ----------
    balance_threshold_v  : float  V    trigger if delta_v > this
    check_interval_s     : float  s    minimum time between checks
                                       (Stage 3.10 — avoids chatter)
    """

    def __init__(
        self,
        balance_threshold_v: float = 0.050,   # 50 mV default
        check_interval_s:    float = 5.0,
    ):
        self.threshold      = balance_threshold_v
        self.check_interval = check_interval_s

        self._last_check_t: float = -999.0
        self._imbalanced:   bool  = False
        self.event_count:   int   = 0          # total imbalance detections

    # ------------------------------------------------------------------
    def check(self, snap: VoltageSnapshot) -> bool:
        """
        Evaluate the latest snapshot.

        Returns True if an imbalance is detected this tick.
        Respects check_interval so we don't fire every single dt.
        """
        if snap.time_s - self._last_check_t < self.check_interval:
            return self._imbalanced

        self._last_check_t = snap.time_s
        was_imbalanced     = self._imbalanced
        self._imbalanced   = snap.delta_v > self.threshold
        snap.imbalance     = self._imbalanced

        if self._imbalanced and not was_imbalanced:
            self.event_count += 1   # rising-edge event

        return self._imbalanced

    # ------------------------------------------------------------------
    @property
    def is_imbalanced(self) -> bool:
        return self._imbalanced

    def reset(self) -> None:
        self._last_check_t = -999.0
        self._imbalanced   = False
        self.event_count   = 0
