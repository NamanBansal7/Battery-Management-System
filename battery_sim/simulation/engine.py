"""
Stage 5, 6, 7 — Simulation Engine
-----------------------------------
Drives the pack through a charge or discharge cycle.

  - Stage 5 : main time-step loop
  - Stage 6 : voltage dynamics via OCV − I·R model in BatteryPack
  - Stage 7 : thermal dynamics via I²R heating + Newton cooling in BatteryCell

Usage
-----
    from models.pack       import BatteryPack
    from simulation.engine import Simulator

    pack = BatteryPack(battery_type="Li-Ion", series=12, parallel=4)
    sim  = Simulator(pack=pack, current=15, duration=3600)
    sim.run()
    sim.save_csv("output/my_run.csv")
    sim.plot()
"""

from __future__ import annotations
import time as _time
from typing import Callable, Optional

from models.pack         import BatteryPack
from simulation.safety   import SafetyMonitor
from simulation.logger   import DataLogger


class Simulator:
    """
    Main simulation engine.

    Parameters
    ----------
    pack                  : BatteryPack  – fully constructed pack object
    current               : float        – A  (pack-level)
    duration              : float        – seconds
    mode                  : str          – "discharge" | "charge"
    dt                    : float        – simulation time step (s)  default 5
    thermal_coefficient   : float        – °C per (A²·s) Joule heating scale
    cooling_factor        : float        – °C/s per °C above ambient (Newton cooling)
    overvoltage_limit     : float        – V  per cell
    undervoltage_limit    : float        – V  per cell
    overtemp_limit        : float        – °C
    overcurrent_limit     : float        – A  pack
    log_interval          : int          – log every N seconds
    verbose               : bool         – print progress to stdout
    on_tick               : callable     – optional callback(time_s, stats, faults)
    """

    def __init__(
        self,
        pack: BatteryPack,
        current: float = 15.0,
        duration: float = 3600.0,
        mode: str = "discharge",
        dt: float = 5.0,
        thermal_coefficient: float = 0.15,
        cooling_factor: float = 0.02,
        overvoltage_limit: float = 4.25,
        undervoltage_limit: float = 2.75,
        overtemp_limit: float = 55.0,
        overcurrent_limit: float = 50.0,
        log_interval: int = 5,
        verbose: bool = True,
        on_tick: Optional[Callable] = None,
    ):
        self.pack    = pack
        self.current = abs(current)   # always positive; sign applied by mode
        self.duration = duration
        self.mode    = mode.lower()
        self.dt      = dt

        self.thermal_coefficient = thermal_coefficient
        self.cooling_factor      = cooling_factor

        self.safety = SafetyMonitor(
            overvoltage_limit   = overvoltage_limit,
            undervoltage_limit  = undervoltage_limit,
            overtemp_limit      = overtemp_limit,
            overcurrent_limit   = overcurrent_limit,
        )
        self.logger    = DataLogger(log_interval=log_interval)
        self.verbose   = verbose
        self.on_tick   = on_tick

        # Results filled by run()
        self._ran         = False
        self.elapsed_s    = 0.0
        self.stop_reason  = "not started"

    # ------------------------------------------------------------------
    # Effective current (sign convention)
    # ------------------------------------------------------------------
    @property
    def _effective_current(self) -> float:
        """Positive = discharge; negative = charge."""
        if self.mode == "charge":
            return -self.current
        return self.current

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """
        Execute the simulation.

        The loop:
          1. Advance pack by dt seconds
          2. Compute pack statistics
          3. Check safety faults
          4. Log data
          5. Print progress (if verbose)
          6. Break on fault trip or time limit
        """
        self.safety.reset()
        self.logger.reset()

        effective_current = self._effective_current
        t = 0.0
        wall_start = _time.perf_counter()

        if self.verbose:
            print(self.pack.summary())
            print(f"\n  Mode        : {self.mode.upper()}")
            print(f"  Current     : {self.current:.1f} A")
            print(f"  Duration    : {self.duration:.0f} s")
            print(f"  Time step   : {self.dt:.1f} s")
            print("  " + "-" * 42)
            print(f"  {'Time':>6}  {'Pack V':>8}  {'SOC':>6}  {'Temp':>7}  {'Status'}")
            print("  " + "-" * 42)

        while t < self.duration:
            # ── Stage 5 / 6 / 7: advance physics ─────────────────────
            self.pack.step(
                pack_current        = effective_current,
                dt                  = self.dt,
                thermal_coefficient = self.thermal_coefficient,
                cooling_factor      = self.cooling_factor,
            )
            t += self.dt

            # ── Stage 9: statistics ───────────────────────────────────
            stats = self.pack.statistics(effective_current)

            # ── Stage 10: safety ──────────────────────────────────────
            new_faults = self.safety.check(stats, time_s=t, mode=self.mode)
            fault_codes = [f.code for f in new_faults]

            # ── Stage 11: logging ─────────────────────────────────────
            self.logger.record(t, stats, fault_codes)

            # ── User callback ─────────────────────────────────────────
            if self.on_tick:
                self.on_tick(t, stats, new_faults)

            # ── Verbose progress (every 60 s sim-time) ────────────────
            if self.verbose and (t % 60 < self.dt or new_faults):
                status = ", ".join(f"{f.level}: {f.code}" for f in new_faults) if new_faults else "OK"
                print(
                    f"  {t:6.0f}s  "
                    f"{stats['pack_voltage']:8.3f}V  "
                    f"{stats['avg_soc']*100:5.1f}%  "
                    f"{stats['pack_temp']:6.1f}°C  "
                    f"{status}"
                )

            # ── Safety trip → stop ────────────────────────────────────
            if self.safety.trip:
                self.stop_reason = f"Safety trip at t={t:.0f}s"
                break
        else:
            self.stop_reason = "Duration completed"

        self.elapsed_s = t
        self._ran = True
        wall_elapsed = _time.perf_counter() - wall_start

        if self.verbose:
            print("  " + "-" * 42)
            print(f"\n  Simulation finished: {self.stop_reason}")
            print(f"  Sim time elapsed  : {self.elapsed_s:.0f} s")
            print(f"  Wall-clock time   : {wall_elapsed:.2f} s")
            print(f"  Data points logged: {len(self.logger)}")
            if self.safety.fault_log:
                print("\n" + self.safety.report())

    # ------------------------------------------------------------------
    # Convenience helpers
    # ------------------------------------------------------------------
    def save_csv(self, path: str = "output/simulation_log.csv") -> str:
        """Save logged data to CSV. Returns file path."""
        if not self._ran:
            raise RuntimeError("Run sim.run() before saving.")
        saved = self.logger.save_csv(path)
        if self.verbose:
            print(f"\n  CSV saved → {saved}")
        return saved

    def plot(self, save_path: str = "output/simulation_plots.png") -> None:
        """Stage 12 — delegate to the Visualizer."""
        from utils.visualizer import Visualizer
        viz = Visualizer(self.logger.data)
        viz.plot_all(save_path=save_path, show=True)

    def summary_dict(self) -> dict:
        """Final-state summary as a plain dict (useful for testing)."""
        if not self._ran:
            return {}
        last = self.logger.data[-1] if self.logger.data else {}
        return {
            "stop_reason":   self.stop_reason,
            "elapsed_s":     self.elapsed_s,
            "final_soc_pct": last.get("avg_soc_pct", None),
            "final_pack_V":  last.get("pack_voltage_V", None),
            "final_temp_C":  last.get("pack_temp_C", None),
            "fault_count":   len(self.safety.fault_log),
        }
