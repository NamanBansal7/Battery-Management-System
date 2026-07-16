"""
Stage 6.5 — CC and CC-CV Charging Algorithms
================================================
CC   (Constant Current): charge at a fixed current until the pack
     reaches its target voltage, then stop.

CC-CV (Constant Current - Constant Voltage): the standard Li-Ion
     charging algorithm.
        Phase 1 (CC): charge at fixed current until pack voltage
                      reaches the target (e.g. 4.20V/cell × S).
        Phase 2 (CV): hold voltage constant, letting current taper
                      off exponentially until it drops below a
                      cutoff (e.g. C/20), at which point charging
                      is complete.
"""
from __future__ import annotations
from dataclasses import dataclass


@dataclass
class ChargeCommand:
    current_a: float      # commanded pack current (positive = charging magnitude)
    phase:     str        # "CC" or "CV" or "DONE"
    done:      bool = False


class CCProfile:
    """Simple constant-current profile — stops at target voltage."""
    def __init__(self, current_a: float, target_voltage_v: float):
        self.current_a = current_a
        self.target_v = target_voltage_v

    def command(self, pack_voltage: float, pack_current_capability: float = None) -> ChargeCommand:
        if pack_voltage >= self.target_v:
            return ChargeCommand(0.0, "DONE", done=True)
        return ChargeCommand(self.current_a, "CC")


class CCCVProfile:
    """
    Parameters
    ----------
    cc_current_a      : A   bulk charge current (Phase 1)
    target_voltage_v  : V   pack voltage at which CV phase begins
    cutoff_current_a  : A   CV-phase current below which charging stops (e.g. C/20)
    cv_tau_s          : s   time-constant governing the CV current taper
    """
    def __init__(self, cc_current_a: float, target_voltage_v: float,
                 cutoff_current_a: float, cv_tau_s: float = 600.0):
        self.cc_current_a     = cc_current_a
        self.target_v         = target_voltage_v
        self.cutoff_current_a = cutoff_current_a
        self.cv_tau_s         = cv_tau_s
        self._cv_start_t      = None
        self._phase           = "CC"

    def reset(self) -> None:
        self._cv_start_t = None
        self._phase = "CC"

    def command(self, pack_voltage: float, time_s: float) -> ChargeCommand:
        if self._phase == "DONE":
            return ChargeCommand(0.0, "DONE", done=True)

        if self._phase == "CC":
            if pack_voltage >= self.target_v:
                self._phase = "CV"
                self._cv_start_t = time_s
            else:
                return ChargeCommand(self.cc_current_a, "CC")

        # CV phase: exponential current taper toward zero
        elapsed = time_s - (self._cv_start_t or time_s)
        import math
        i = self.cc_current_a * math.exp(-elapsed / self.cv_tau_s)
        if i <= self.cutoff_current_a:
            self._phase = "DONE"
            return ChargeCommand(0.0, "DONE", done=True)
        return ChargeCommand(i, "CV")
