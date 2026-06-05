"""
Stage 11 — Data Logger
-----------------------
Accumulates simulation snapshots in memory and writes a CSV file
at the end of (or during) the simulation.

CSV columns:
  time_s, pack_voltage_V, pack_current_A, avg_soc_pct,
  pack_temp_C, max_temp_C, min_cell_V, max_cell_V,
  avg_cell_V, fault_codes
"""

from __future__ import annotations
import csv
import os
from typing import List, Optional


_HEADER = [
    "time_s",
    "pack_voltage_V",
    "pack_current_A",
    "avg_soc_pct",
    "pack_temp_C",
    "max_temp_C",
    "min_cell_V",
    "max_cell_V",
    "avg_cell_V",
    "fault_codes",
]


class DataLogger:
    """
    Parameters
    ----------
    log_interval : int  – log every N simulation seconds (default 1)
    """

    def __init__(self, log_interval: int = 1):
        self.log_interval = log_interval
        self._rows: List[dict] = []
        self._next_log: float = 0.0

    # ------------------------------------------------------------------
    def record(self, time_s: float, stats: dict, fault_codes: List[str]) -> bool:
        """
        Optionally add a row at this time step.
        Returns True if a row was added.
        """
        if time_s < self._next_log:
            return False

        self._rows.append({
            "time_s":         round(time_s, 1),
            "pack_voltage_V": round(stats["pack_voltage"], 4),
            "pack_current_A": round(stats["pack_current"], 4),
            "avg_soc_pct":    round(stats["avg_soc"] * 100, 2),
            "pack_temp_C":    round(stats["pack_temp"], 3),
            "max_temp_C":     round(stats["max_temp"], 3),
            "min_cell_V":     round(stats["min_cell_voltage"], 4),
            "max_cell_V":     round(stats["max_cell_voltage"], 4),
            "avg_cell_V":     round(stats["avg_cell_voltage"], 4),
            "fault_codes":    "|".join(fault_codes) if fault_codes else "OK",
        })
        self._next_log = time_s + self.log_interval
        return True

    # ------------------------------------------------------------------
    def save_csv(self, path: str = "output/simulation_log.csv") -> str:
        """Write accumulated data to CSV; returns absolute path written."""
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=_HEADER)
            writer.writeheader()
            writer.writerows(self._rows)
        return os.path.abspath(path)

    # ------------------------------------------------------------------
    @property
    def data(self) -> List[dict]:
        return list(self._rows)

    def columns(self, key: str) -> list:
        """Extract a single column by key."""
        return [r[key] for r in self._rows]

    def reset(self) -> None:
        self._rows.clear()
        self._next_log = 0.0

    def __len__(self) -> int:
        return len(self._rows)
