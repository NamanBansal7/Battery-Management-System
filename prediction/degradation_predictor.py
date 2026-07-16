"""
Stage 6.3 — Degradation Predictor
====================================
Wraps the Phase-4 AgingModel to project SOH forward in either
cycle-space or wall-clock time, without needing to actually run
the physics simulation forward.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import List

from soh.aging_model import AgingModel


@dataclass
class DegradationPoint:
    cycles: float
    soh_pct: float


class DegradationPredictor:
    def __init__(self, aging_model: AgingModel):
        self.model = aging_model

    def project_curve(self, horizon_cycles: float, n_points: int = 20) -> List[DegradationPoint]:
        """SOH at `n_points` evenly spaced cycle counts from now to +horizon_cycles."""
        cur = self.model.snapshots[-1].cycle_count if self.model.snapshots else 0.0
        pts = []
        for i in range(n_points + 1):
            c = cur + horizon_cycles * i / n_points
            pts.append(DegradationPoint(cycles=round(c, 1), soh_pct=round(self.model.project_soh(c), 3)))
        return pts

    def project_time_series(self, avg_cycles_per_day: float, horizon_days: int) -> List[DegradationPoint]:
        """Project SOH assuming a steady average daily equivalent-cycle rate."""
        cur = self.model.snapshots[-1].cycle_count if self.model.snapshots else 0.0
        pts = []
        for day in range(horizon_days + 1):
            c = cur + avg_cycles_per_day * day
            pts.append(DegradationPoint(cycles=round(c, 1), soh_pct=round(self.model.project_soh(c), 3)))
        return pts

    def table(self, horizon_cycles: float = 1000, n_points: int = 10) -> str:
        pts = self.project_curve(horizon_cycles, n_points)
        lines = ["  Cycles    Projected SOH", "  " + "-" * 28]
        for p in pts:
            lines.append(f"  {p.cycles:>7.0f}   {p.soh_pct:>6.2f}%")
        return "\n".join(lines)
