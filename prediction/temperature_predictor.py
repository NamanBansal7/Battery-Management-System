"""
Stage 6.4 — Predictive Thermal Management: Temperature Predictor
====================================================================
Forecasts pack temperature `horizon_s` seconds into the future given
the current load and ambient temperature, using the same first-order
thermal physics as models/cell.py (Joule heating minus Newton cooling):

    dT/dt = k_therm * I^2 * R  -  k_cool * (T - T_ambient)

This is solved analytically (it's a linear ODE) rather than by
re-running the full pack simulation, so it's cheap enough to call every
tick for closed-loop predictive cooling control.
"""
from __future__ import annotations
import math
from dataclasses import dataclass
from typing import List


@dataclass
class TemperatureForecast:
    horizon_s: float
    predicted_temp_c: float
    will_exceed_limit: bool
    time_to_limit_s: float | None   # None if never reached within horizon


class TemperaturePredictor:
    """
    Parameters
    ----------
    resistance          : Ω     effective series resistance driving Joule heating
    thermal_coefficient  : same units as used in BatteryCell.step
    cooling_factor       : same units as used in BatteryCell.step
    """
    def __init__(self, resistance: float = 0.05, thermal_coefficient: float = 0.15,
                 cooling_factor: float = 0.02):
        self.r = resistance
        self.k_therm = thermal_coefficient
        self.k_cool = cooling_factor

    def forecast(self, current_temp_c: float, load_current_a: float, ambient_temp_c: float,
                 horizon_s: float = 300.0, limit_c: float = 55.0, n_samples: int = 50) -> TemperatureForecast:
        """
        Assumes constant load current over the horizon (worst-case / nowcast
        assumption — appropriate for a short predictive-control horizon).

        Steady-state temperature (as t → ∞):
            T_ss = T_ambient + (k_therm * I^2 * R) / k_cool
        Exponential approach with rate k_cool:
            T(t) = T_ss + (T0 - T_ss) * exp(-k_cool * t)
        """
        heat_rate = self.k_therm * (load_current_a ** 2) * self.r   # °C generated per second at full rate
        if self.k_cool <= 1e-9:
            # No cooling term modeled — degrade gracefully to linear extrapolation
            predicted = current_temp_c + heat_rate * horizon_s
            time_to_limit = None
            if heat_rate > 0 and predicted > limit_c:
                time_to_limit = max(0.0, (limit_c - current_temp_c) / heat_rate)
            return TemperatureForecast(horizon_s, round(predicted, 2), predicted > limit_c, time_to_limit)

        t_ss = ambient_temp_c + heat_rate / self.k_cool
        predicted = t_ss + (current_temp_c - t_ss) * math.exp(-self.k_cool * horizon_s)

        time_to_limit = None
        will_exceed = False
        if t_ss > limit_c and (current_temp_c < limit_c):
            # Solve T(t) = limit  ->  t = -ln((limit - T_ss)/(T0 - T_ss)) / k_cool
            ratio = (limit_c - t_ss) / (current_temp_c - t_ss)
            if 0 < ratio < 1:
                t_hit = -math.log(ratio) / self.k_cool
                if t_hit <= horizon_s:
                    time_to_limit = round(t_hit, 1)
                    will_exceed = True
        elif current_temp_c >= limit_c:
            will_exceed = True
            time_to_limit = 0.0
        elif predicted > limit_c:
            will_exceed = True

        return TemperatureForecast(horizon_s, round(predicted, 2), will_exceed, time_to_limit)

    def recommend_cooling(self, current_temp_c: float, load_current_a: float, ambient_temp_c: float,
                           horizon_s: float = 120.0, limit_c: float = 55.0, margin_c: float = 5.0) -> str:
        """Stage 6.4 deliverable — Predictive Cooling Controller decision."""
        fc = self.forecast(current_temp_c, load_current_a, ambient_temp_c, horizon_s, limit_c)
        if fc.will_exceed_limit:
            return (f"PRE-COOL NOW — predicted {fc.predicted_temp_c:.1f}°C within {horizon_s:.0f}s "
                    f"(limit {limit_c:.1f}°C" + (f", breach in {fc.time_to_limit_s:.0f}s" if fc.time_to_limit_s else "") + ")")
        elif fc.predicted_temp_c > limit_c - margin_c:
            return f"INCREASE COOLING — predicted {fc.predicted_temp_c:.1f}°C approaching limit ({limit_c:.1f}°C)"
        return f"NORMAL — predicted {fc.predicted_temp_c:.1f}°C within safe margin"
