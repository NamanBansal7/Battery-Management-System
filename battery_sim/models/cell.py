"""
Stage 2 — BatteryCell Model
----------------------------
Models a single electrochemical cell with:
  - Configurable chemistry / voltage window
  - Realistic OCV-SOC curve (sigmoid-exponential blend)
  - Voltage sag under load via internal resistance
  - Thermal dynamics (I²R heating + ambient cooling)
  - Optional cell-to-cell variability via Gaussian spread
"""

import random
import math


def _gauss(mu: float, sigma: float) -> float:
    """Box-Muller Gaussian sample (no external deps)."""
    if sigma == 0:
        return mu
    u = 1 - random.random()
    v = random.random()
    z = math.sqrt(-2 * math.log(u)) * math.cos(2 * math.pi * v)
    return mu + sigma * z


class BatteryCell:
    """
    Single battery cell model.

    Parameters
    ----------
    nominal_voltage : float  – V   open-circuit voltage at ~50 % SOC
    max_voltage     : float  – V   fully-charged voltage (charge cutoff)
    min_voltage     : float  – V   fully-discharged voltage (discharge cutoff)
    capacity        : float  – Ah  rated capacity at C/5
    resistance      : float  – Ω   DC internal resistance
    temperature     : float  – °C  initial / ambient temperature
    variability     : float  – %   ±Gaussian spread applied to cap / R / Vnom
    """

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def __init__(
        self,
        nominal_voltage: float = 3.7,
        max_voltage: float = 4.2,
        min_voltage: float = 2.8,
        capacity: float = 3.0,
        resistance: float = 0.05,
        temperature: float = 25.0,
        variability: float = 0.0,
    ):
        spread = variability / 100.0

        # Stage 8: each instance gets slightly different parameters
        self.vnom = _gauss(nominal_voltage, nominal_voltage * spread * 0.5)
        self.vmax = max_voltage
        self.vmin = min_voltage
        self.capacity = max(0.01, _gauss(capacity, capacity * spread))
        self.resistance = max(1e-6, _gauss(resistance, resistance * spread))

        self.temperature: float = temperature   # °C
        self.soc: float = 1.0                   # 0.0 – 1.0

    # ------------------------------------------------------------------
    # Electrochemical model
    # ------------------------------------------------------------------
    def ocv(self, soc: float = None) -> float:
        """
        Open-Circuit Voltage as a smooth function of SOC.
        Blends a sigmoid, an exponential saturation, and a sqrt term
        to approximate real Li-Ion OCV curves.
        """
        s = max(0.0, min(1.0, soc if soc is not None else self.soc))
        exp_term = (1 - math.exp(-5 * s)) / (1 - math.exp(-5))
        return self.vmin + (self.vmax - self.vmin) * (
            0.10 * s
            + 0.70 * exp_term
            + 0.20 * math.sqrt(s)
        )

    def terminal_voltage(self, current: float) -> float:
        """
        Terminal voltage under load.

        V_terminal = OCV(SOC) − I × R_internal

        Positive current  = discharge (conventional)
        Negative current  = charge
        """
        v = self.ocv() - current * self.resistance
        return max(self.vmin, min(self.vmax, v))

    # ------------------------------------------------------------------
    # Time-step update
    # ------------------------------------------------------------------
    def step(
        self,
        current: float,
        dt: float,
        thermal_coefficient: float = 0.15,
        cooling_factor: float = 0.02,
        ambient_temp: float = 25.0,
    ) -> None:
        """
        Advance cell state by dt seconds.

        SOC update  : Coulomb counting  (+ = discharge, − = charge)
        Temperature : I²R Joule heating − Newton cooling
        """
        # --- SOC ---
        delta_ah = current * dt / 3600.0
        self.soc = max(0.0, min(1.0, self.soc - delta_ah / self.capacity))

        # --- Thermal (Stage 7) ---
        joule_heat = (current ** 2) * self.resistance * dt * thermal_coefficient
        cooling    = cooling_factor * (self.temperature - ambient_temp) * dt
        self.temperature += joule_heat - cooling

    # ------------------------------------------------------------------
    # Representation
    # ------------------------------------------------------------------
    def __repr__(self) -> str:
        return (
            f"BatteryCell(Vnom={self.vnom:.3f}V, "
            f"cap={self.capacity:.3f}Ah, "
            f"R={self.resistance:.4f}Ω, "
            f"SOC={self.soc*100:.1f}%, "
            f"T={self.temperature:.1f}°C)"
        )
