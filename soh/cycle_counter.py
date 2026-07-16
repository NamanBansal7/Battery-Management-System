"""
Stage 4.3 — Cycle Counter
==========================
Tracks charge/discharge cycles using the rainflow-equivalent
DOD (Depth of Discharge) accumulation method, which is more
accurate than simple full-cycle counting.

Two counting modes:
  1. Full-cycle  : counts a cycle every time SOC crosses from
                   above 95% down through below 10% and back.
                   Simple but misses partial cycles.

  2. Throughput  : counts fractional cycles based on total Ah
                   throughput. Every 2 × C_nominal Ah of flow
                   = 1 equivalent full cycle. This is what most
                   real BMS implementations use.

     Equivalent cycles = total_Ah_throughput / (2 × C_nominal)

Both are tracked simultaneously.

Physics note
------------
A "cycle" is defined relative to the nominal capacity C_nominal.
At 500 cycles with a 3 Ah cell, the model expects ~83–85% SOH
(empirical for NMC/Li-Ion chemistry).
"""

from __future__ import annotations


class CycleCounter:
    """
    Parameters
    ----------
    nominal_capacity_ah : float  Ah   rated cell capacity (factory spec)
    soc_full_threshold  : float  0–1  SOC above which the cell is "full"
    soc_empty_threshold : float  0–1  SOC below which the cell is "empty"
    """

    def __init__(
        self,
        nominal_capacity_ah: float = 3.0,
        soc_full_threshold:  float = 0.95,
        soc_empty_threshold: float = 0.10,
    ):
        self.nominal_capacity_ah = nominal_capacity_ah
        self._soc_full  = soc_full_threshold
        self._soc_empty = soc_empty_threshold

        # Throughput-based (fractional) cycle count
        self._total_ah_throughput: float = 0.0

        # Full-cycle state machine
        self._full_cycles:  int  = 0
        self._seen_full:    bool = False   # recently above full threshold
        self._seen_empty:   bool = False   # hit empty since last full

        # History for SOH drift calculations
        self._soc_prev: float = 1.0
        self.cycle_log: list  = []         # (cycle_number, timestamp_s)

    # ------------------------------------------------------------------
    def update(self, soc: float, ah_step: float, time_s: float = 0.0) -> float:
        """
        Advance the cycle counter one simulation step.

        Parameters
        ----------
        soc      : float  current average pack SOC (0–1)
        ah_step  : float  Ah that flowed this step (always positive)
        time_s   : float  simulation clock (for logging)

        Returns
        -------
        float  equivalent full-cycle count (throughput method)
        """
        # Accumulate throughput
        self._total_ah_throughput += abs(ah_step)

        # Full-cycle state machine
        if soc >= self._soc_full:
            if not self._seen_full:
                self._seen_full  = True
                self._seen_empty = False       # reset on fresh full
        elif soc <= self._soc_empty and self._seen_full:
            self._seen_empty = True
        elif soc >= self._soc_full and self._seen_full and self._seen_empty:
            self._full_cycles += 1
            self._seen_empty   = False
            self.cycle_log.append((self._full_cycles, time_s))

        self._soc_prev = soc
        return self.equivalent_cycles

    # ------------------------------------------------------------------
    @property
    def equivalent_cycles(self) -> float:
        """Throughput-based fractional cycle count (primary metric)."""
        return self._total_ah_throughput / (2.0 * self.nominal_capacity_ah)

    @property
    def full_cycles(self) -> int:
        """Integer full charge-discharge cycle count (secondary metric)."""
        return self._full_cycles

    @property
    def total_ah_throughput(self) -> float:
        return self._total_ah_throughput

    def reset(self) -> None:
        self._total_ah_throughput = 0.0
        self._full_cycles  = 0
        self._seen_full    = False
        self._seen_empty   = False
        self._soc_prev     = 1.0
        self.cycle_log.clear()

    def __repr__(self) -> str:
        return (
            f"CycleCounter(equiv={self.equivalent_cycles:.2f} cycles, "
            f"full={self._full_cycles}, "
            f"throughput={self._total_ah_throughput:.3f} Ah)"
        )
