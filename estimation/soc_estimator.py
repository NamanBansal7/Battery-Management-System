"""
Stage 2.11 — Hybrid SOC Estimator
====================================
Combines Coulomb Counting (real-time tracking) with OCV correction
(periodic drift reset), mirroring practical BMS implementations.

Algorithm:
    1. Every step  → Coulomb counter updates SOC from integrated current
    2. Every N steps (or when |I| < rest_threshold) →
         OCV estimator provides a correction and the CC is nudged
         toward it by a blending factor α

    SOC_hybrid(t) = (1−α)·SOC_cc(t)  +  α·SOC_ocv(t)
                                         ^^^^^^^^^^
                                     applied only when OCV is reliable

Why hybrid?
    - Pure CC drifts unboundedly due to sensor error
    - Pure OCV is unreliable under load (IR drop)
    - Hybrid gets the best of both: continuous tracking + periodic anchoring
"""

from __future__ import annotations
from estimation.coulomb_counter import CoulombCounter
from estimation.ocv_estimator   import OCVEstimator


class HybridSOCEstimator:
    """
    Parameters
    ----------
    initial_soc          : float  0–1
    capacity_ah          : float  Ah   nominal pack capacity
    series_cells         : int         pack S count (for OCV cell voltage)
    chemistry            : str         OCV table key
    ocv_blend_alpha      : float  0–1  how strongly OCV correction pulls CC
                                       0 = pure CC,  1 = pure OCV
    ocv_correction_every : int    steps between OCV corrections
    rest_current_thresh  : float  A    |I| below which OCV is considered valid
    current_error_pct    : float  %    sensor noise applied to CC (Stage 2.10)
    voltage_error_pct    : float  %    sensor noise applied to OCV (Stage 2.10)
    """

    def __init__(
        self,
        initial_soc: float = 1.0,
        capacity_ah: float = 12.0,
        series_cells: int = 12,
        chemistry: str = "Li-Ion",
        ocv_blend_alpha: float = 0.15,
        ocv_correction_every: int = 60,   # every 60 steps ≈ every 5 min at dt=5s
        rest_current_thresh: float = 1.0,
        current_error_pct: float = 0.0,
        voltage_error_pct: float = 0.0,
    ):
        self.cc = CoulombCounter(
            initial_soc      = initial_soc,
            capacity_ah      = capacity_ah,
            current_error_pct = current_error_pct,
        )
        self.ocv = OCVEstimator(
            chemistry         = chemistry,
            series_cells      = series_cells,
            voltage_error_pct = voltage_error_pct,
        )

        self.alpha               = ocv_blend_alpha
        self.correction_every    = ocv_correction_every
        self.rest_thresh         = rest_current_thresh

        self._soc                = float(initial_soc)
        self._step_counter       = 0
        self.last_ocv_soc        = initial_soc
        self.last_correction_t   = 0.0

    # ------------------------------------------------------------------
    def update(self, current: float, pack_voltage: float, dt: float, time_s: float = 0.0) -> float:
        """
        Advance hybrid estimate one step.

        Parameters
        ----------
        current      : float  A   pack current  (+discharge, −charge)
        pack_voltage : float  V   measured pack terminal voltage
        dt           : float  s   time step
        time_s       : float  s   simulation clock (for logging)

        Returns
        -------
        float  hybrid SOC estimate (0–1)
        """
        # Step 1: Coulomb counting (always)
        soc_cc = self.cc.update(current, dt)

        # Step 2: OCV correction (periodically or at rest)
        self._step_counter += 1
        apply_correction = (
            self._step_counter % self.correction_every == 0
            or abs(current) < self.rest_thresh
        )

        if apply_correction:
            soc_ocv = self.ocv.estimate(pack_voltage)
            self.last_ocv_soc      = soc_ocv
            self.last_correction_t = time_s
            # Blend: pull CC toward OCV
            corrected = (1 - self.alpha) * soc_cc + self.alpha * soc_ocv
            # Also nudge the CC internal state so future counts start from corrected value
            self.cc._soc = corrected
            self._soc = corrected
        else:
            self._soc = soc_cc

        return self._soc

    # ------------------------------------------------------------------
    def get_soc(self) -> float:
        return self._soc

    def reset(self, soc: float = 1.0) -> None:
        self._soc = float(soc)
        self.cc.reset(soc)
        self._step_counter = 0

    def __repr__(self) -> str:
        return (
            f"HybridSOCEstimator(SOC={self._soc*100:.2f}%, "
            f"α={self.alpha}, correction_every={self.correction_every}steps)"
        )
