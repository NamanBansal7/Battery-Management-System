"""
Stage 10 — Safety Monitor
--------------------------
Checks per-tick pack statistics against configurable thresholds.
Returns a list of Fault objects; an empty list means all-clear.

Fault types:
  OVP  – Over-Voltage Protection
  UVP  – Under-Voltage Protection
  OTP  – Over-Temperature Protection
  OCP  – Over-Current Protection
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import List


@dataclass
class Fault:
    code:    str    # "OVP" | "UVP" | "OTP" | "OCP"
    level:   str    # "WARNING" | "ERROR"
    message: str
    time_s:  float


class SafetyMonitor:
    """
    Stateful safety monitor.

    Parameters
    ----------
    overvoltage_limit    : float – V   per cell (default 4.25)
    undervoltage_limit   : float – V   per cell (default 2.75)
    overtemp_limit       : float – °C  pack average (default 55)
    overcurrent_limit    : float – A   pack current (default 50)
    """

    def __init__(
        self,
        overvoltage_limit:   float = 4.25,
        undervoltage_limit:  float = 2.75,
        overtemp_limit:      float = 55.0,
        overcurrent_limit:   float = 50.0,
    ):
        self.ovv  = overvoltage_limit
        self.unv  = undervoltage_limit
        self.otp  = overtemp_limit
        self.ocp  = overcurrent_limit

        self.fault_log: List[Fault] = []
        self.trip = False          # True = simulation should halt

    # ------------------------------------------------------------------
    def check(self, stats: dict, time_s: float, mode: str = "discharge") -> List[Fault]:
        """
        Evaluate safety conditions from a statistics snapshot.
        Returns list of new faults found this tick.
        """
        new_faults: List[Fault] = []

        # OCP — overcurrent (both modes)
        if abs(stats["pack_current"]) > self.ocp:
            f = Fault(
                code="OCP", level="ERROR",
                message=(
                    f"Overcurrent — pack {abs(stats['pack_current']):.1f} A "
                    f"> limit {self.ocp:.1f} A"
                ),
                time_s=time_s,
            )
            new_faults.append(f)
            self.trip = True

        # OTP — overtemperature (both modes)
        if stats["max_temp"] > self.otp:
            level = "ERROR" if stats["max_temp"] > self.otp + 5 else "WARNING"
            f = Fault(
                code="OTP", level=level,
                message=(
                    f"Overtemperature — max cell {stats['max_temp']:.1f} °C "
                    f"> limit {self.otp:.1f} °C"
                ),
                time_s=time_s,
            )
            new_faults.append(f)
            if level == "ERROR":
                self.trip = True

        # UVP — undervoltage (discharge only)
        if mode == "discharge" and stats["min_cell_voltage"] < self.unv:
            level = "ERROR" if stats["min_cell_voltage"] < self.unv - 0.05 else "WARNING"
            f = Fault(
                code="UVP", level=level,
                message=(
                    f"Undervoltage — min cell {stats['min_cell_voltage']:.3f} V "
                    f"< limit {self.unv:.3f} V"
                ),
                time_s=time_s,
            )
            new_faults.append(f)
            if level == "ERROR":
                self.trip = True

        # OVP — overvoltage (charge only)
        if mode == "charge" and stats["max_cell_voltage"] > self.ovv:
            level = "ERROR" if stats["max_cell_voltage"] > self.ovv + 0.05 else "WARNING"
            f = Fault(
                code="OVP", level=level,
                message=(
                    f"Overvoltage — max cell {stats['max_cell_voltage']:.3f} V "
                    f"> limit {self.ovv:.3f} V"
                ),
                time_s=time_s,
            )
            new_faults.append(f)
            if level == "ERROR":
                self.trip = True

        # SOC boundary events (informational, not a trip unless severe)
        if stats["avg_soc"] <= 0.001 and mode == "discharge":
            new_faults.append(Fault(
                code="SOC", level="WARNING",
                message="Battery fully depleted — SOC ≈ 0 %",
                time_s=time_s,
            ))
            self.trip = True

        if stats["avg_soc"] >= 0.999 and mode == "charge":
            new_faults.append(Fault(
                code="SOC", level="WARNING",
                message="Battery fully charged — SOC ≈ 100 %",
                time_s=time_s,
            ))
            self.trip = True

        self.fault_log.extend(new_faults)
        return new_faults

    def reset(self) -> None:
        self.fault_log.clear()
        self.trip = False

    def report(self) -> str:
        if not self.fault_log:
            return "Safety Monitor: No faults recorded."
        lines = ["Safety Monitor Report", "-" * 36]
        for f in self.fault_log:
            lines.append(f"  [{f.level:7s}] t={f.time_s:6.0f}s  {f.code}  {f.message}")
        return "\n".join(lines)
