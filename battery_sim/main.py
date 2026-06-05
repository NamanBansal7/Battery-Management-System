"""
Battery Pack Simulator — main entry point
==========================================

Demonstrates the exact usage pattern from the project spec:

    pack = BatteryPack(battery_type="Li-Ion", series=12, parallel=4)
    sim  = Simulator(pack=pack, current=15, duration=3600)
    sim.run()

Then saves CSV and plots.

Run:
    python main.py
    python main.py --mode charge --current 10 --soc 20
"""

import argparse
import sys
import os

# Make sure local packages resolve regardless of cwd
sys.path.insert(0, os.path.dirname(__file__))

from models.pack         import BatteryPack
from simulation.engine   import Simulator


# ──────────────────────────────────────────────────────────────────────
# Preset scenarios
# ──────────────────────────────────────────────────────────────────────
SCENARIOS = {
    "default": dict(
        battery_type="Li-Ion", series=12, parallel=4,
        capacity=3.0, variability=2.0,
        current=15, duration=3600, mode="discharge",
        initial_soc=1.0,
    ),
    "heavy": dict(
        battery_type="Li-Ion", series=12, parallel=4,
        capacity=3.0, variability=3.0,
        current=40, duration=1800, mode="discharge",
        initial_soc=1.0,
    ),
    "charge": dict(
        battery_type="Li-Ion", series=12, parallel=4,
        capacity=3.0, variability=2.0,
        current=8, duration=7200, mode="charge",
        initial_soc=0.15,
    ),
    "lfp": dict(
        battery_type="LFP", series=16, parallel=2,
        capacity=100.0, variability=1.5,
        current=50, duration=3600, mode="discharge",
        initial_soc=1.0,
    ),
}


# ──────────────────────────────────────────────────────────────────────
def run_scenario(cfg: dict) -> None:
    """Build pack + simulator from a config dict and run it."""

    # ── Stage 3 — Build pack ──────────────────────────────────────────
    pack = BatteryPack(
        battery_type        = cfg.get("battery_type",  "Li-Ion"),
        series              = cfg.get("series",        12),
        parallel            = cfg.get("parallel",       4),
        capacity            = cfg.get("capacity",      3.0),
        ambient_temperature = cfg.get("ambient_temp",  25.0),
        variability         = cfg.get("variability",   2.0),
        initial_soc         = cfg.get("initial_soc",   1.0),
    )

    # ── Stage 5–10 — Build simulator ─────────────────────────────────
    sim = Simulator(
        pack                = pack,
        current             = cfg.get("current",       15.0),
        duration            = cfg.get("duration",    3600.0),
        mode                = cfg.get("mode",       "discharge"),
        dt                  = cfg.get("dt",            5.0),
        thermal_coefficient = cfg.get("therm_coeff",   0.15),
        cooling_factor      = cfg.get("cooling",       0.02),
        overvoltage_limit   = cfg.get("ovv",           4.25),
        undervoltage_limit  = cfg.get("unv",           2.75),
        overtemp_limit      = cfg.get("otp",          55.0),
        overcurrent_limit   = cfg.get("ocp",          50.0),
        log_interval        = cfg.get("log_interval",   5),
        verbose             = True,
    )

    # ── Run ───────────────────────────────────────────────────────────
    sim.run()

    # ── Stage 11 — Save CSV ───────────────────────────────────────────
    csv_path = f"output/sim_{cfg.get('mode','discharge')}.csv"
    sim.save_csv(csv_path)

    # ── Stage 12 — Plot ───────────────────────────────────────────────
    plot_path = f"output/sim_{cfg.get('mode','discharge')}_plots.png"
    sim.plot(save_path=plot_path)

    # Final summary
    s = sim.summary_dict()
    print("\n  Final Summary")
    print("  " + "-" * 30)
    for k, v in s.items():
        print(f"  {k:<20}: {v}")


# ──────────────────────────────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────────────────────────────
def parse_args():
    p = argparse.ArgumentParser(description="Battery Pack Simulator")
    p.add_argument("--scenario",  default="default",
                   choices=list(SCENARIOS.keys()),
                   help="Named preset scenario")
    p.add_argument("--mode",      default=None,    choices=["charge","discharge"])
    p.add_argument("--current",   type=float,      default=None)
    p.add_argument("--duration",  type=float,      default=None)
    p.add_argument("--series",    type=int,        default=None)
    p.add_argument("--parallel",  type=int,        default=None)
    p.add_argument("--soc",       type=float,      default=None,
                   help="Initial SOC 0–100 %%")
    p.add_argument("--chemistry", default=None,
                   choices=["Li-Ion","LFP","NMC","NiMH"])
    return p.parse_args()


if __name__ == "__main__":
    args = parse_args()

    cfg = dict(SCENARIOS[args.scenario])   # copy preset

    # CLI overrides
    if args.mode:     cfg["mode"]        = args.mode
    if args.current:  cfg["current"]     = args.current
    if args.duration: cfg["duration"]    = args.duration
    if args.series:   cfg["series"]      = args.series
    if args.parallel: cfg["parallel"]    = args.parallel
    if args.soc:      cfg["initial_soc"] = args.soc / 100.0
    if args.chemistry:cfg["battery_type"]= args.chemistry

    run_scenario(cfg)
