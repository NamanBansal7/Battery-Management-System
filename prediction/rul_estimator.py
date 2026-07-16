"""
Stage 6.3 — Remaining Useful Life (RUL) Prediction
======================================================
Given the current SOH trajectory (from the Phase-4 AgingModel/SOHEstimator)
and an observed usage rate (equivalent cycles per day), estimates:

    - Remaining equivalent cycles to end-of-life (80% SOH by default)
    - Remaining capacity at end-of-life
    - Estimated calendar time to replacement
"""
from __future__ import annotations
from dataclasses import dataclass

from soh.estimator import SOHEstimator


@dataclass
class RULEstimate:
    current_soh_pct:      float
    eol_soh_pct:           float
    remaining_cycles:      float
    remaining_capacity_ah: float
    cycles_per_day:        float
    estimated_days_to_eol: float
    estimated_replacement_note: str


class RULEstimator:
    def __init__(self, soh_estimator: SOHEstimator, eol_soh_pct: float = 80.0):
        self.est = soh_estimator
        self.eol_soh_pct = eol_soh_pct

    def estimate(self, cycles_per_day: float) -> RULEstimate:
        remaining_cycles = self.est.cycles_to_eol(self.eol_soh_pct)
        eol_capacity = self.est.model.C0 * (self.eol_soh_pct / 100.0)

        if cycles_per_day <= 0 or remaining_cycles == float("inf"):
            days = float("inf")
            note = "Usage rate unknown or zero — cannot project calendar time."
        else:
            days = remaining_cycles / cycles_per_day
            note = (f"At {cycles_per_day:.2f} equivalent cycles/day, "
                    f"replacement is expected in ~{days:.0f} days "
                    f"(~{days/30.44:.1f} months).")

        return RULEstimate(
            current_soh_pct       = round(self.est.soh_pct, 3),
            eol_soh_pct            = self.eol_soh_pct,
            remaining_cycles       = round(remaining_cycles, 1) if remaining_cycles != float("inf") else remaining_cycles,
            remaining_capacity_ah  = round(eol_capacity, 4),
            cycles_per_day         = cycles_per_day,
            estimated_days_to_eol  = round(days, 1) if days != float("inf") else days,
            estimated_replacement_note = note,
        )

    def summary(self, cycles_per_day: float) -> str:
        r = self.estimate(cycles_per_day)
        lines = [
            "",
            "  ── Remaining Useful Life (RUL) ──────────────────────",
            f"  Current SOH              : {r.current_soh_pct:.2f}%",
            f"  End-of-life threshold     : {r.eol_soh_pct:.1f}%",
            f"  Remaining equiv. cycles   : {r.remaining_cycles}",
            f"  Capacity at EOL           : {r.remaining_capacity_ah:.3f} Ah",
            f"  {r.estimated_replacement_note}",
            "  ──────────────────────────────────────────────────────",
        ]
        return "\n".join(lines)
