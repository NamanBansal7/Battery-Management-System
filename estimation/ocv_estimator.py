"""
Stages 2.7 & 2.8 — OCV-SOC Lookup + Interpolation
=====================================================
Estimates SOC purely from the measured terminal voltage using
an OCV-SOC lookup table and linear interpolation between entries.

OCV table for Li-Ion (default):
    4.20V → 100%   (fully charged)
    4.05V →  90%
    3.93V →  80%
    3.83V →  70%
    3.75V →  60%
    3.68V →  50%
    3.61V →  40%
    3.53V →  30%
    3.43V →  20%
    3.28V →  10%
    3.00V →   0%   (fully discharged)

Advantages:
    - Self-correcting — no drift accumulation
    - Works at rest (during current-off periods)

Disadvantages:
    - OCV ≠ terminal voltage under load (IR drop distorts reading)
    - Flat OCV curve regions (LFP) reduce resolution
    - Requires current to be near-zero for accuracy

Stage 2.10: Optional voltage sensor noise (±%) is supported.
"""

from __future__ import annotations
from typing import List, Tuple

# ── Default OCV tables ─────────────────────────────────────────────────
OCV_TABLES = {
    "Li-Ion": [
        (4.20, 1.00), (4.05, 0.90), (3.93, 0.80), (3.83, 0.70),
        (3.75, 0.60), (3.68, 0.50), (3.61, 0.40), (3.53, 0.30),
        (3.43, 0.20), (3.28, 0.10), (3.00, 0.00),
    ],
    "LFP": [
        (3.65, 1.00), (3.40, 0.90), (3.33, 0.80), (3.30, 0.70),
        (3.28, 0.60), (3.27, 0.50), (3.26, 0.40), (3.25, 0.30),
        (3.20, 0.20), (3.10, 0.10), (2.50, 0.00),
    ],
    "NMC": [
        (4.20, 1.00), (4.08, 0.90), (3.97, 0.80), (3.87, 0.70),
        (3.79, 0.60), (3.72, 0.50), (3.65, 0.40), (3.57, 0.30),
        (3.47, 0.20), (3.32, 0.10), (2.75, 0.00),
    ],
    "NiMH": [
        (1.45, 1.00), (1.35, 0.90), (1.30, 0.80), (1.28, 0.70),
        (1.26, 0.60), (1.25, 0.50), (1.24, 0.40), (1.22, 0.30),
        (1.18, 0.20), (1.10, 0.10), (0.90, 0.00),
    ],
}


class OCVEstimator:
    """
    OCV-SOC estimator with linear interpolation.

    Parameters
    ----------
    chemistry         : str    key into OCV_TABLES
    custom_table      : list   [(voltage, soc), ...] overrides chemistry table
    series_cells      : int    pack series count (divides pack voltage → cell voltage)
    voltage_error_pct : float  % Gaussian noise on voltage measurement (Stage 2.10)
    """

    def __init__(
        self,
        chemistry: str = "Li-Ion",
        custom_table: List[Tuple[float, float]] = None,
        series_cells: int = 1,
        voltage_error_pct: float = 0.0,
    ):
        raw = custom_table if custom_table else OCV_TABLES.get(chemistry, OCV_TABLES["Li-Ion"])
        # Sort descending by voltage (high V → high SOC)
        self._table: List[Tuple[float, float]] = sorted(raw, key=lambda x: x[0], reverse=True)
        self.series_cells     = series_cells
        self.voltage_error_pct = voltage_error_pct
        self._last_soc: float = 1.0

    # ------------------------------------------------------------------
    def _add_voltage_noise(self, voltage: float) -> float:
        if self.voltage_error_pct == 0:
            return voltage
        import random, math
        u, v = 1 - random.random(), random.random()
        z = math.sqrt(-2 * math.log(u)) * math.cos(2 * math.pi * v)
        return voltage * (1.0 + z * (self.voltage_error_pct / 100.0))

    # ------------------------------------------------------------------
    def estimate(self, pack_voltage: float) -> float:
        """
        Estimate SOC from pack (terminal) voltage.

        The function divides pack voltage by series_cells to get the
        per-cell average voltage, then interpolates the OCV table.
        Under load this will be pessimistic (IR drop lowers terminal V).

        Parameters
        ----------
        pack_voltage : float  V   measured pack terminal voltage

        Returns
        -------
        float  SOC estimate  (0–1)
        """
        cell_v = self._add_voltage_noise(pack_voltage) / max(1, self.series_cells)
        soc    = self._interpolate(cell_v)
        self._last_soc = soc
        return soc

    # ------------------------------------------------------------------
    def _interpolate(self, cell_voltage: float) -> float:
        """Linear interpolation between OCV table entries (Stage 2.8)."""
        # Clamp to table bounds
        if cell_voltage >= self._table[0][0]:
            return self._table[0][1]
        if cell_voltage <= self._table[-1][0]:
            return self._table[-1][1]

        for i in range(len(self._table) - 1):
            v_hi, s_hi = self._table[i]
            v_lo, s_lo = self._table[i + 1]
            if v_lo <= cell_voltage <= v_hi:
                t = (cell_voltage - v_lo) / (v_hi - v_lo)
                return s_lo + t * (s_hi - s_lo)

        return self._table[-1][1]   # fallback

    # ------------------------------------------------------------------
    def get_soc(self) -> float:
        return self._last_soc

    def lookup_table(self) -> List[Tuple[float, float]]:
        """Return a copy of the sorted OCV table."""
        return list(self._table)

    def __repr__(self) -> str:
        return (
            f"OCVEstimator(SOC={self._last_soc*100:.2f}%, "
            f"S={self.series_cells}, noise={self.voltage_error_pct}%)"
        )
