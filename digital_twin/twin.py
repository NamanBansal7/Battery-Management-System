"""
Stage 6.12 — Digital Twin Framework
======================================
Runs a virtual (simulated) battery pack alongside a "real" data stream
and compares them tick-by-tick. For now the "real" stream is itself a
simulated pack (optionally with different variability/noise, to stand
in for real sensor imperfection) — but the ingestion interface is
designed so a real data source can be swapped in later:

    CAN Bus / Raspberry Pi / ESP32 / Hardware-in-the-loop (HIL)

simply need to call `twin.ingest_real_reading(time_s, voltage, current,
temperature)` instead of `twin.step_real_from_sim(...)`. Nothing else
in the comparison/reporting pipeline needs to change.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Callable, List, Optional

from models.pack import BatteryPack


@dataclass
class TwinComparison:
    time_s:            float
    real_voltage:       float
    virtual_voltage:    float
    voltage_delta:      float
    real_temp:          Optional[float]
    virtual_temp:        Optional[float]
    temp_delta:          Optional[float]
    real_soc:            Optional[float]
    virtual_soc:          Optional[float]
    soc_delta:            Optional[float]


class DigitalTwin:
    """
    Parameters
    ----------
    virtual_pack : BatteryPack   the "golden" simulated reference model
    """
    def __init__(self, virtual_pack: BatteryPack, dt: float = 5.0,
                 thermal_coefficient: float = 0.15, cooling_factor: float = 0.02):
        self.virtual_pack = virtual_pack
        self.dt = dt
        self.thermal_coefficient = thermal_coefficient
        self.cooling_factor = cooling_factor
        self.history: List[TwinComparison] = []
        self._real_reading: Optional[dict] = None

    # ---- Future real-hardware ingestion point --------------------------
    def ingest_real_reading(self, time_s: float, voltage: float, current: float,
                             temperature: float, soc: Optional[float] = None) -> None:
        """
        Call this from a live data source (CAN bus / Raspberry Pi / ESP32 /
        HIL rig) once real hardware is wired in. Storing the raw reading
        here keeps compare_tick() identical regardless of data origin.
        """
        self._real_reading = dict(time_s=time_s, voltage=voltage, current=current,
                                   temperature=temperature, soc=soc)

    def step_real_from_sim(self, current_a: float) -> dict:
        """
        Stand-in "real" data source for now: advances a second BatteryPack
        instance one tick and treats it as if it were live sensor data.
        Replace calls to this method with ingest_real_reading(...) once
        real hardware is connected — the rest of the twin is unaffected.
        """
        raise NotImplementedError("Use a separate 'real' BatteryPack and call ingest_real_reading().")

    # ---------------------------------------------------------------------
    def step_virtual(self, current_a: float) -> dict:
        self.virtual_pack.step(current_a, self.dt, self.thermal_coefficient, self.cooling_factor)
        return self.virtual_pack.statistics(current_a)

    def compare_tick(self, virtual_current_a: float) -> TwinComparison:
        """Advances the virtual twin one tick and compares it to the latest ingested real reading."""
        v_stats = self.step_virtual(virtual_current_a)
        real = self._real_reading or {}
        time_s = real.get("time_s", len(self.history) * self.dt)

        v_voltage = v_stats["pack_voltage"]
        r_voltage = real.get("voltage", v_voltage)
        v_temp = v_stats["pack_temp"]
        r_temp = real.get("temperature")
        v_soc = v_stats["avg_soc"]
        r_soc = real.get("soc")

        cmp = TwinComparison(
            time_s=time_s,
            real_voltage=r_voltage, virtual_voltage=v_voltage, voltage_delta=round(r_voltage - v_voltage, 4),
            real_temp=r_temp, virtual_temp=v_temp,
            temp_delta=None if r_temp is None else round(r_temp - v_temp, 3),
            real_soc=r_soc, virtual_soc=v_soc,
            soc_delta=None if r_soc is None else round((r_soc - v_soc) * 100, 3),
        )
        self.history.append(cmp)
        return cmp

    def drift_report(self) -> str:
        if not self.history:
            return "  No twin comparison data yet."
        v_deltas = [abs(c.voltage_delta) for c in self.history]
        lines = [
            "  ── Digital Twin Drift Report ────────────────────────",
            f"  Ticks compared        : {len(self.history)}",
            f"  Mean |voltage delta|  : {sum(v_deltas)/len(v_deltas):.4f} V",
            f"  Max  |voltage delta|  : {max(v_deltas):.4f} V",
        ]
        temp_deltas = [abs(c.temp_delta) for c in self.history if c.temp_delta is not None]
        if temp_deltas:
            lines.append(f"  Mean |temp delta|     : {sum(temp_deltas)/len(temp_deltas):.3f} °C")
        soc_deltas = [abs(c.soc_delta) for c in self.history if c.soc_delta is not None]
        if soc_deltas:
            lines.append(f"  Mean |SOC delta|      : {sum(soc_deltas)/len(soc_deltas):.3f} %")
        lines.append("  ──────────────────────────────────────────────────────")
        return "\n".join(lines)


def run_demo_twin(current_a: float = 15.0, duration_s: float = 1800.0, dt: float = 5.0,
                   real_variability: float = 6.0, virtual_variability: float = 2.0,
                   **pack_kwargs) -> DigitalTwin:
    """
    Demonstration wiring: a "real" pack (higher cell-to-cell variability,
    standing in for manufacturing tolerance / sensor imprecision that a
    perfectly-specified virtual model wouldn't have) feeds readings into
    the twin via the same ingest_real_reading() interface real hardware
    will use later.
    """
    real_pack    = BatteryPack(variability=real_variability, **pack_kwargs)
    virtual_pack = BatteryPack(variability=virtual_variability, **pack_kwargs)
    twin = DigitalTwin(virtual_pack, dt=dt)

    t = 0.0
    while t < duration_s:
        real_pack.step(current_a, dt)
        t += dt
        r_stats = real_pack.statistics(current_a)
        twin.ingest_real_reading(t, r_stats["pack_voltage"], current_a, r_stats["pack_temp"], r_stats["avg_soc"])
        twin.compare_tick(current_a)
    return twin
