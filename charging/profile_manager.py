"""
Stage 6.5 — Charging Profile Manager
========================================
Registry of named charging strategies. Each profile exposes a uniform
`.command(state) -> ChargeCommand` interface (state is a dict of the
current pack readings), so the simulator/optimizer can swap strategies
without special-casing.
"""
from __future__ import annotations
from typing import Callable, Dict

from charging.cc_cv import CCProfile, CCCVProfile, ChargeCommand
from charging.fast_charge import FastChargeProfile


class EcoProfile:
    """Gentle charging: low, constant C-rate, prioritizes battery longevity over speed."""
    def __init__(self, capacity_ah: float, target_voltage_v: float, c_rate: float = 0.3):
        self.cccv = CCCVProfile(cc_current_a=c_rate * capacity_ah,
                                 target_voltage_v=target_voltage_v,
                                 cutoff_current_a=0.02 * capacity_ah, cv_tau_s=900.0)

    def reset(self):
        self.cccv.reset()

    def command(self, state: dict) -> ChargeCommand:
        return self.cccv.command(state["pack_voltage"], state["time_s"])


class AdaptiveProfileWrapper:
    """Wraps FastChargeProfile with the uniform state-dict interface."""
    def __init__(self, fast: FastChargeProfile):
        self.fast = fast

    def reset(self):
        pass

    def command(self, state: dict) -> ChargeCommand:
        return self.fast.command(state["soc"], state["pack_voltage"], state["pack_temp"],
                                  state.get("soh_pct", 100.0))


class CCCVWrapper:
    def __init__(self, cccv: CCCVProfile):
        self.cccv = cccv

    def reset(self):
        self.cccv.reset()

    def command(self, state: dict) -> ChargeCommand:
        return self.cccv.command(state["pack_voltage"], state["time_s"])


class CCWrapper:
    def __init__(self, cc: CCProfile):
        self.cc = cc

    def reset(self):
        pass

    def command(self, state: dict) -> ChargeCommand:
        return self.cc.command(state["pack_voltage"])


class ChargingProfileManager:
    """
    Builds and stores all named profiles for a given pack spec so callers
    can select ("cc" | "cc_cv" | "fast" | "eco" | "adaptive") by name.
    """
    def __init__(self, capacity_ah: float, target_voltage_v: float):
        self.capacity_ah = capacity_ah
        self.target_v = target_voltage_v

        cc_current = 0.5 * capacity_ah
        self.profiles: Dict[str, object] = {
            "cc":    CCWrapper(CCProfile(cc_current, target_voltage_v)),
            "cc_cv": CCCVWrapper(CCCVProfile(cc_current, target_voltage_v, cutoff_current_a=0.05 * capacity_ah)),
            "fast":  AdaptiveProfileWrapper(FastChargeProfile(capacity_ah, target_voltage_v)),
            "eco":   EcoProfile(capacity_ah, target_voltage_v),
        }

    def get(self, name: str):
        if name not in self.profiles:
            raise ValueError(f"Unknown charging profile '{name}'. Choices: {list(self.profiles)}")
        return self.profiles[name]

    def names(self):
        return list(self.profiles.keys())
