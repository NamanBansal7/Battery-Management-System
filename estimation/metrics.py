"""
Stages 2.5 & 2.9 — SOC Estimation Metrics
===========================================
Computes accuracy metrics for any SOC estimator against ground truth.

Metrics:
    MAE   Mean Absolute Error
    RMSE  Root Mean Square Error
    MaxE  Maximum absolute error
    ME    Mean signed error (bias: + = over-estimate, − = under-estimate)

Usage:
    metrics = SOCMetrics()
    for t, true_soc, est_soc in zip(times, true_socs, est_socs):
        metrics.add(t, true_soc, est_soc)
    report = metrics.report("Coulomb Counter")
"""

from __future__ import annotations
import math
from typing import List, Tuple


class SOCMetrics:
    """Accumulates (time, true_soc, estimated_soc) triples and computes accuracy."""

    def __init__(self, name: str = "estimator"):
        self.name = name
        self._records: List[Tuple[float, float, float]] = []

    # ------------------------------------------------------------------
    def add(self, time_s: float, true_soc: float, estimated_soc: float) -> None:
        self._records.append((time_s, true_soc, estimated_soc))

    # ------------------------------------------------------------------
    @property
    def errors(self) -> List[float]:
        """Absolute errors at each recorded step."""
        return [abs(t - e) for _, t, e in self._records]

    @property
    def signed_errors(self) -> List[float]:
        return [(e - t) for _, t, e in self._records]

    @property
    def times(self) -> List[float]:
        return [r[0] for r in self._records]

    @property
    def true_socs(self) -> List[float]:
        return [r[1] for r in self._records]

    @property
    def estimated_socs(self) -> List[float]:
        return [r[2] for r in self._records]

    # ------------------------------------------------------------------
    def mae(self) -> float:
        """Mean Absolute Error."""
        if not self._records: return 0.0
        return sum(self.errors) / len(self._records)

    def rmse(self) -> float:
        """Root Mean Square Error."""
        if not self._records: return 0.0
        return math.sqrt(sum(e**2 for e in self.errors) / len(self._records))

    def max_error(self) -> float:
        """Maximum absolute error."""
        if not self._records: return 0.0
        return max(self.errors)

    def mean_error(self) -> float:
        """Mean signed error (bias)."""
        if not self._records: return 0.0
        return sum(self.signed_errors) / len(self._records)

    def final_error(self) -> float:
        """Absolute error at the last recorded step."""
        if not self._records: return 0.0
        _, t, e = self._records[-1]
        return abs(t - e)

    # ------------------------------------------------------------------
    def report(self, title: str = None) -> str:
        t = title or self.name
        return "\n".join([
            f"  {'─'*36}",
            f"  Estimator    : {t}",
            f"  Data points  : {len(self._records)}",
            f"  MAE          : {self.mae()*100:.4f} %",
            f"  RMSE         : {self.rmse()*100:.4f} %",
            f"  Max Error    : {self.max_error()*100:.4f} %",
            f"  Mean Error   : {self.mean_error()*100:+.4f} % (bias)",
            f"  Final Error  : {self.final_error()*100:.4f} %",
            f"  {'─'*36}",
        ])

    def reset(self) -> None:
        self._records.clear()

    def __len__(self) -> int:
        return len(self._records)


# ── Convenience: compare multiple estimators ──────────────────────────
def comparison_table(metrics_list: List[SOCMetrics]) -> str:
    """Format a side-by-side comparison of multiple estimators."""
    col = 18
    header = f"  {'Estimator':<{col}} {'MAE%':>8} {'RMSE%':>8} {'MaxErr%':>9} {'Bias%':>9} {'FinalErr%':>10}"
    sep    = "  " + "─" * (col + 46)
    rows   = [header, sep]
    for m in metrics_list:
        rows.append(
            f"  {m.name:<{col}} "
            f"{m.mae()*100:8.4f} "
            f"{m.rmse()*100:8.4f} "
            f"{m.max_error()*100:9.4f} "
            f"{m.mean_error()*100:+9.4f} "
            f"{m.final_error()*100:10.4f}"
        )
    return "\n".join(rows)
