"""
Stage 6.5 — Adaptive Charging Manager
=========================================
Automatically selects a charging strategy given the pack's current
State of Health, temperature, and chemistry — the Stage 6.5 deliverable.

Selection policy (simple, explainable decision table — easy to tune):

    SOH < 80%              → "eco"   (protect a badly degraded pack)
    pack_temp > 40°C        → "cc_cv" (avoid aggressive fast-charge current
                                       while thermally stressed)
    chemistry == "LFP"      → "fast"  (LFP tolerates high C-rates well)
    otherwise, SOH >= 95%   → "fast"  (healthy pack, maximize charge speed)
    otherwise               → "cc_cv" (balanced default)
"""
from __future__ import annotations
from dataclasses import dataclass

from charging.profile_manager import ChargingProfileManager
from charging.cc_cv import ChargeCommand


@dataclass
class ChargingDecision:
    profile_name: str
    reason: str


class AdaptiveChargingManager:
    def __init__(self, capacity_ah: float, target_voltage_v: float):
        self.manager = ChargingProfileManager(capacity_ah, target_voltage_v)
        self._active_name = None

    def select_profile(self, soh_pct: float, pack_temp_c: float, chemistry: str) -> ChargingDecision:
        if soh_pct < 80.0:
            return ChargingDecision("eco", f"SOH {soh_pct:.1f}% is degraded — protecting cell longevity.")
        if pack_temp_c > 40.0:
            return ChargingDecision("cc_cv", f"Pack temperature {pack_temp_c:.1f}°C elevated — avoiding aggressive fast-charge current.")
        if chemistry.upper() == "LFP":
            return ChargingDecision("fast", "LFP chemistry tolerates high C-rates well.")
        if soh_pct >= 95.0:
            return ChargingDecision("fast", f"SOH {soh_pct:.1f}% healthy — maximizing charge speed.")
        return ChargingDecision("cc_cv", "Balanced default strategy.")

    def command(self, state: dict) -> tuple[ChargeCommand, ChargingDecision]:
        decision = self.select_profile(state.get("soh_pct", 100.0), state.get("pack_temp", 25.0),
                                        state.get("chemistry", "Li-Ion"))
        if decision.profile_name != self._active_name:
            self._active_name = decision.profile_name
        profile = self.manager.get(decision.profile_name)
        return profile.command(state), decision

    def reset(self):
        self._active_name = None
        for p in self.manager.profiles.values():
            p.reset()
