"""
Stage 2.3 — Coulomb Counter
============================
Baseline SOC estimator using Coulomb counting (current integration).

Physics:
    SOC(t) = SOC(t-1)  −  (I × Δt) / (3600 × C_nominal)

Advantages:
    - Simple, fast, no OCV curve needed
    - Accurate in the short term when current sensor is clean

Disadvantages:
    - Accumulates drift over time (open-loop)
    - Any sensor error compounds with every step
    - No self-correction mechanism

Stage 2.10: Optional sensor noise is applied here to simulate
            real-world current measurement error (±%).
"""

class CoulombCounter:
    """
    Parameters
    ----------
    initial_soc       : float  0–1   starting SOC estimate
    capacity_ah       : float  Ah    nominal pack capacity used for integration
    coulombic_efficiency : float     charge efficiency (<1 for charge; 1.0 for discharge)
    current_error_pct : float  %     Gaussian noise on measured current (Stage 2.10)
    """

    def __init__(
        self,
        initial_soc: float = 1.0,
        capacity_ah: float = 12.0,
        coulombic_efficiency: float = 1.0,
        current_error_pct: float = 0.0,
    ):
        self._soc                 = float(initial_soc)
        self.capacity_ah          = capacity_ah
        self.coulombic_efficiency = coulombic_efficiency
        self.current_error_pct    = current_error_pct

        # Accumulated charge consumed (Ah) — useful for debugging
        self.charge_consumed_ah: float = 0.0

    # ------------------------------------------------------------------
    def _add_current_noise(self, current: float) -> float:
        """Simulate ±current_error_pct% sensor noise (Stage 2.10)."""
        if self.current_error_pct == 0:
            return current
        import random, math
        u, v = 1 - random.random(), random.random()
        z = math.sqrt(-2 * math.log(u)) * math.cos(2 * math.pi * v)
        noise_factor = 1.0 + z * (self.current_error_pct / 100.0)
        return current * noise_factor

    # ------------------------------------------------------------------
    def update(self, current: float, dt: float) -> float:
        """
        Advance the SOC estimate by one time step.

        Parameters
        ----------
        current : float  A   pack current  (+discharge, −charge)
        dt      : float  s   time step

        Returns
        -------
        float  updated SOC estimate (0–1)
        """
        measured_current = self._add_current_noise(current)

        # Apply coulombic efficiency for charging
        if measured_current < 0:
            effective = measured_current * self.coulombic_efficiency
        else:
            effective = measured_current

        delta_ah = effective * dt / 3600.0
        self.charge_consumed_ah += delta_ah
        self._soc = max(0.0, min(1.0, self._soc - delta_ah / self.capacity_ah))
        return self._soc

    # ------------------------------------------------------------------
    def get_soc(self) -> float:
        return self._soc

    def reset(self, soc: float = 1.0) -> None:
        self._soc = float(soc)
        self.charge_consumed_ah = 0.0

    def __repr__(self) -> str:
        return (
            f"CoulombCounter(SOC={self._soc*100:.2f}%, "
            f"consumed={self.charge_consumed_ah:.3f}Ah, "
            f"noise={self.current_error_pct}%)"
        )
