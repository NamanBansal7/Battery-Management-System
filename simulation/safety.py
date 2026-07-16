"""SafetyMonitor — OVP / UVP / OTP / OCP fault detection."""
from dataclasses import dataclass
from typing import List

@dataclass
class Fault:
    code: str; level: str; message: str; time_s: float

class SafetyMonitor:
    def __init__(self, overvoltage_limit=4.25, undervoltage_limit=2.75,
                 overtemp_limit=55.0, overcurrent_limit=50.0):
        self.ovv=overvoltage_limit; self.unv=undervoltage_limit
        self.otp=overtemp_limit;   self.ocp=overcurrent_limit
        self.fault_log: List[Fault] = []; self.trip=False

    def check(self, stats, time_s, mode="discharge"):
        new = []
        if abs(stats["pack_current"]) > self.ocp:
            new.append(Fault("OCP","ERROR",f"Overcurrent {abs(stats['pack_current']):.1f}A>{self.ocp:.1f}A",time_s)); self.trip=True
        if stats["max_temp"] > self.otp:
            lvl="ERROR" if stats["max_temp"]>self.otp+5 else "WARNING"
            new.append(Fault("OTP",lvl,f"Overtemp {stats['max_temp']:.1f}°C>{self.otp:.1f}°C",time_s))
            if lvl=="ERROR": self.trip=True
        if mode=="discharge" and stats["min_cell_voltage"]<self.unv:
            lvl="ERROR" if stats["min_cell_voltage"]<self.unv-0.05 else "WARNING"
            new.append(Fault("UVP",lvl,f"Undervoltage {stats['min_cell_voltage']:.3f}V<{self.unv:.3f}V",time_s))
            if lvl=="ERROR": self.trip=True
        if mode=="charge" and stats["max_cell_voltage"]>self.ovv:
            lvl="ERROR" if stats["max_cell_voltage"]>self.ovv+0.05 else "WARNING"
            new.append(Fault("OVP",lvl,f"Overvoltage {stats['max_cell_voltage']:.3f}V>{self.ovv:.3f}V",time_s))
            if lvl=="ERROR": self.trip=True
        if stats["avg_soc"]<=0.001 and mode=="discharge":
            new.append(Fault("SOC","WARNING","Fully depleted",time_s)); self.trip=True
        if stats["avg_soc"]>=0.999 and mode=="charge":
            new.append(Fault("SOC","WARNING","Fully charged",time_s)); self.trip=True
        self.fault_log.extend(new); return new

    def reset(self): self.fault_log.clear(); self.trip=False

    def report(self):
        if not self.fault_log: return "No faults recorded."
        lines=["Safety Monitor Report","-"*40]
        for f in self.fault_log:
            lines.append(f"  [{f.level:7s}] t={f.time_s:6.0f}s  {f.code}  {f.message}")
        return "\n".join(lines)
