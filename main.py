"""
Battery Management System — Phase 1-6
=========================================
Usage (Phase 1-4):
    python main.py                           # default: discharge + SOH
    python main.py --scenario charge         # charge scenario
    python main.py --scenario aging          # Stage 4.9: 150-cycle aging run
    python main.py --scenario hot            # Stage 4.7: high-temp aging
    python main.py --scenario compare        # Stage 3.9: balancing comparison
    python main.py --no-balance              # turn off balancing
    python main.py --no-soh                  # turn off SOH
    python main.py --current 20 --threshold 30

Usage (Phase 6 — Advanced BMS Intelligence & Digital Twin):
    python main.py --ecm-model thevenin                   # Stage 6.1 ECM selection
    python main.py --diagnostics                          # Stage 6.2 diagnostic engine
    python main.py --rul --cycles-per-day 2               # Stage 6.3 RUL prediction
    python main.py --driving-scenario city_drive           # Stage 6.6 scenario library
    python main.py --charging-profile adaptive --mode charge  # Stage 6.5 adaptive charging
    python main.py --benchmark                             # Stage 6.8 chemistry benchmark
    python main.py --report                                 # Stage 6.9 PDF/CSV/JSON report
    python main.py --validate                               # Stage 6.10 validation framework
    python main.py --optimize-params                        # Stage 6.11 parameter optimization
    python main.py --twin                                    # Stage 6.12 digital twin demo
"""

import argparse, sys, os
sys.path.insert(0, os.path.dirname(__file__))

from models.pack       import BatteryPack
from simulation.engine import Simulator


SCENARIOS = {
    "default": dict(
        battery_type="Li-Ion", series=12, parallel=4, capacity=3.0,
        variability=4.0, current=15, duration=3600, mode="discharge",
        initial_soc=1.0, balancing_enabled=True,  balance_threshold_v=0.050,
        balancing_current_a=0.20, rated_capacity_ah=3.0,
        rated_resistance_ohm=0.050, cycle_life=1000, soh_enabled=True,
        current_error_pct=0.0, voltage_error_pct=0.0,
    ),
    "charge": dict(
        battery_type="Li-Ion", series=12, parallel=4, capacity=3.0,
        variability=3.0, current=8, duration=7200, mode="charge",
        initial_soc=0.20, balancing_enabled=True, balance_threshold_v=0.040,
        balancing_current_a=0.15, rated_capacity_ah=3.0,
        rated_resistance_ohm=0.050, cycle_life=1000, soh_enabled=True,
        current_error_pct=0.0, voltage_error_pct=0.0,
    ),
    "hot": dict(
        battery_type="Li-Ion", series=12, parallel=4, capacity=3.0,
        variability=3.0, current=20, duration=3600, mode="discharge",
        initial_soc=1.0, balancing_enabled=True, balance_threshold_v=0.050,
        balancing_current_a=0.20, rated_capacity_ah=3.0,
        rated_resistance_ohm=0.050, cycle_life=1000, soh_enabled=True,
        ambient_temp=45.0,   # Stage 4.7: elevated temp accelerates aging
        current_error_pct=0.0, voltage_error_pct=0.0,
    ),
    "noise": dict(
        battery_type="Li-Ion", series=12, parallel=4, capacity=3.0,
        variability=3.0, current=15, duration=3600, mode="discharge",
        initial_soc=1.0, balancing_enabled=True, balance_threshold_v=0.050,
        balancing_current_a=0.20, rated_capacity_ah=3.0,
        rated_resistance_ohm=0.050, cycle_life=1000, soh_enabled=True,
        current_error_pct=1.5, voltage_error_pct=0.8,
    ),
    "lfp": dict(
        battery_type="LFP", series=16, parallel=2, capacity=100.0,
        variability=2.0, current=50, duration=3600, mode="discharge",
        initial_soc=1.0, balancing_enabled=True, balance_threshold_v=0.020,
        balancing_current_a=0.50, rated_capacity_ah=100.0,
        rated_resistance_ohm=0.040, cycle_life=3000, soh_enabled=True,
        current_error_pct=0.0, voltage_error_pct=0.0,
    ),
}


def run_scenario(cfg: dict, label: str = "sim", verbose: bool = True,
                  diagnostics: bool = False) -> Simulator:
    pack = BatteryPack(
        battery_type        = cfg.get("battery_type", "Li-Ion"),
        series              = cfg.get("series",       12),
        parallel            = cfg.get("parallel",      4),
        capacity            = cfg.get("capacity",     3.0),
        ambient_temperature = cfg.get("ambient_temp", 25.0),
        variability         = cfg.get("variability",  2.0),
        initial_soc         = cfg.get("initial_soc",  1.0),
        model_type          = cfg.get("model_type",  "rint"),   # Stage 6.1
    )

    diag_engine = None
    on_tick = None
    if diagnostics:
        from diagnostics.health_monitor import BatteryDiagnosticEngine
        diag_engine = BatteryDiagnosticEngine(chemistry=cfg.get("battery_type", "Li-Ion"),
                                               dt=cfg.get("dt", 5.0))

        def on_tick(t, stats, new_faults, soc_cc, soc_ocv, soc_hybrid, action, soh_snap):
            soh_pct = soh_snap.soh_pct if soh_snap else None
            diag_engine.update(t, stats, soh_pct, cfg.get("dt", 5.0))

    sim = Simulator(
        pack                   = pack,
        current                = cfg.get("current",            15.0),
        duration               = cfg.get("duration",         3600.0),
        mode                   = cfg.get("mode",          "discharge"),
        dt                     = cfg.get("dt",                  5.0),
        thermal_coefficient    = cfg.get("therm_coeff",         0.15),
        cooling_factor         = cfg.get("cooling",             0.02),
        overvoltage_limit      = cfg.get("ovv",                 4.25),
        undervoltage_limit     = cfg.get("unv",                 2.75),
        overtemp_limit         = cfg.get("otp",                55.0),
        overcurrent_limit      = cfg.get("ocp",                50.0),
        initial_soc            = cfg.get("initial_soc",         1.0),
        current_error_pct      = cfg.get("current_error_pct",   0.0),
        voltage_error_pct      = cfg.get("voltage_error_pct",   0.0),
        chemistry              = cfg.get("battery_type",    "Li-Ion"),
        balancing_enabled      = cfg.get("balancing_enabled",  True),
        balance_threshold_v    = cfg.get("balance_threshold_v", 0.050),
        balancing_current_a    = cfg.get("balancing_current_a", 0.20),
        soh_enabled            = cfg.get("soh_enabled",         True),
        rated_capacity_ah      = cfg.get("rated_capacity_ah",   3.0),
        rated_resistance_ohm   = cfg.get("rated_resistance_ohm",0.050),
        cycle_life             = cfg.get("cycle_life",        1000),
        capacity_fade_rate     = cfg.get("capacity_fade_rate",  None),
        resistance_growth_rate = cfg.get("resistance_growth_rate", None),
        apply_aging_to_pack    = cfg.get("apply_aging_to_pack", False),
        verbose                = verbose,
        on_tick                = on_tick,
    )

    sim.run()
    sim.save_csv(f"output/{label}.csv")
    sim.plot(save_path=f"output/{label}_plots.png")
    sim.diag_engine = diag_engine   # Stage 6.2 — attach for reporting, may be None
    if diag_engine is not None and verbose:
        print(diag_engine.summary())
    return sim


def run_aging(cfg: dict, n_cycles: int = 150):
    """Stage 4.9 — multi-cycle aging run with aging curves."""
    from soh.analytics import MultiCycleRunner
    from utils.visualizer import plot_aging_curves

    print("\n" + "=" * 60)
    print(f"  Stage 4.9 — Multi-Cycle Aging Run  ({n_cycles} cycles)")
    print("=" * 60)

    runner = MultiCycleRunner(
        battery_type           = cfg.get("battery_type", "Li-Ion"),
        series                 = cfg.get("series",       12),
        parallel               = cfg.get("parallel",      4),
        capacity_ah            = cfg.get("capacity",     3.0),
        variability_pct        = cfg.get("variability",  2.0),
        discharge_current_a    = cfg.get("current",     15.0),
        charge_current_a       = cfg.get("charge_current", 10.0),
        ambient_temp_c         = cfg.get("ambient_temp", 25.0),
        rated_capacity_ah      = cfg.get("rated_capacity_ah", 3.0),
        rated_resistance_ohm   = cfg.get("rated_resistance_ohm", 0.050),
        cycle_life             = cfg.get("cycle_life",   500),   # faster for demo
        n_cycles               = n_cycles,
        balancing_enabled      = cfg.get("balancing_enabled", True),
        verbose                = True,
    )

    history = runner.run()
    runner.to_csv("output/multicycle_aging.csv")
    plot_aging_curves(history, save_path="output/aging_curves.png")
    return history


def run_comparison(base_cfg: dict):
    from balancing.performance import analyse, build_comparison_plots
    print("\n" + "=" * 60 + "\n  Stage 3.9 — Balancing Comparison\n" + "=" * 60)
    cfg_off = dict(base_cfg); cfg_off["balancing_enabled"] = False
    cfg_on  = dict(base_cfg); cfg_on["balancing_enabled"]  = True
    print("\n  [1/2] WITHOUT balancing...")
    s_off = run_scenario(cfg_off, label="compare_no_bal",   verbose=False)
    print(f"  done  ({len(s_off._rows)} rows)")
    print("  [2/2] WITH balancing...")
    s_on  = run_scenario(cfg_on,  label="compare_with_bal", verbose=True)
    print(analyse(s_off._rows, s_on._rows))
    build_comparison_plots(s_off._rows, s_on._rows, "output/balancing_comparison.png")


def run_rul(sim: Simulator, cycles_per_day: float):
    """Stage 6.3 — Remaining Useful Life prediction."""
    from prediction.rul_estimator import RULEstimator
    from prediction.degradation_predictor import DegradationPredictor
    print("\n" + "=" * 60 + "\n  Stage 6.3 — Remaining Useful Life (RUL)\n" + "=" * 60)
    rul = RULEstimator(sim.soh_est)
    print(rul.summary(cycles_per_day))
    print("\n  Projected SOH curve (next 1000 equivalent cycles):")
    print(DegradationPredictor(sim.soh_est.model).table(horizon_cycles=1000, n_points=10))
    return rul.estimate(cycles_per_day)


def run_driving_scenario(name: str, cfg: dict):
    """Stage 6.6 — Driving/charging Scenario Library."""
    from scenarios.library import get_scenario
    from scenarios.base import VariableLoadRunner
    from utils.visualizer import Visualizer

    print("\n" + "=" * 60 + f"\n  Stage 6.6 — Scenario: {name}\n" + "=" * 60)
    spec = get_scenario(name, base_current_a=cfg.get("current", 15.0))
    print(f"  {spec.description}")
    print(f"  Recommended chemistry: {spec.recommended_chemistry}")

    default_soc = 0.20 if name == "fast_charge" else cfg.get("initial_soc", 1.0)
    pack = BatteryPack(
        battery_type=cfg.get("battery_type", spec.recommended_chemistry),
        series=cfg.get("series", 12), parallel=cfg.get("parallel", 4),
        capacity=cfg.get("capacity", 3.0), variability=cfg.get("variability", 2.0),
        initial_soc=default_soc, model_type=cfg.get("model_type", "rint"),
    )
    runner = VariableLoadRunner(pack, dt=cfg.get("dt", 5.0))
    runner.run(spec.segments)
    print(f"  {runner.stop_reason}  |  {len(runner.rows)} rows logged")
    path = runner.save_csv(f"output/scenario_{name}.csv")
    print(f"  CSV → {path}")
    return runner


def run_charging_profile(profile_name: str, cfg: dict):
    """Stage 6.5 — run a named (or adaptive) charging profile to completion."""
    from charging.profile_manager import ChargingProfileManager
    from charging.charging_optimizer import AdaptiveChargingManager
    from models.pack import BatteryPack as _Pack

    print("\n" + "=" * 60 + f"\n  Stage 6.5 — Charging Profile: {profile_name}\n" + "=" * 60)
    pack = _Pack(battery_type=cfg.get("battery_type", "Li-Ion"), series=cfg.get("series", 12),
                 parallel=cfg.get("parallel", 4), capacity=cfg.get("capacity", 3.0),
                 variability=cfg.get("variability", 2.0), initial_soc=cfg.get("charge_initial_soc", 0.20))
    target_v = pack.cell_vnom * pack.S * 1.10   # per-cell ~4.07V charge target (below hard vmax clamp)

    dt = cfg.get("dt", 5.0)
    max_t = max(cfg.get("charge_duration", 7200.0), 7200.0)

    adaptive = profile_name == "adaptive"
    if adaptive:
        manager = AdaptiveChargingManager(pack.pack_capacity, target_v)
    else:
        pm = ChargingProfileManager(pack.pack_capacity, target_v)
        profile = pm.get(profile_name)

    dt = cfg.get("dt", 5.0)
    t = 0.0
    rows = []
    while t < max_t:
        stats = pack.statistics(0.0)
        state = dict(pack_voltage=stats["pack_voltage"], time_s=t, soc=stats["avg_soc"],
                     pack_temp=stats["pack_temp"], soh_pct=100.0, chemistry=cfg.get("battery_type", "Li-Ion"))
        if adaptive:
            cmd, decision = manager.command(state)
        else:
            cmd = profile.command(state)
        if cmd.done:
            print(f"  Charging complete at t={t:.0f}s ({cmd.phase})")
            break
        pack.step(-cmd.current_a, dt)
        t += dt
        rows.append(dict(time_s=t, current_a=cmd.current_a, phase=cmd.phase,
                          pack_voltage=pack.pack_voltage(-cmd.current_a), soc=pack.statistics(-cmd.current_a)["avg_soc"]))
    else:
        print(f"  Duration limit ({max_t:.0f}s) reached before charge completion.")
    print(f"  Ticks simulated: {len(rows)}")
    return rows


def run_benchmark_cmd(cfg: dict):
    """Stage 6.8 — Battery Comparison / Benchmarking Tool."""
    from analytics.benchmark import run_benchmark, comparison_table
    print("\n" + "=" * 60 + "\n  Stage 6.8 — Battery Chemistry Benchmark\n" + "=" * 60)
    results = run_benchmark(series=cfg.get("series", 12), parallel=cfg.get("parallel", 4),
                             capacity_ah=cfg.get("capacity", 3.0), current_a=cfg.get("current", 15.0),
                             duration_s=cfg.get("duration", 3600.0))
    print(comparison_table(results))
    return results


def run_report_cmd(sim: Simulator, rul_estimate=None):
    """Stage 6.9 — Automated professional report (PDF/CSV/JSON)."""
    from analytics.report_generator import ReportGenerator
    print("\n" + "=" * 60 + "\n  Stage 6.9 — Automated Report Generation\n" + "=" * 60)
    gen = ReportGenerator(sim, diagnostics_engine=getattr(sim, "diag_engine", None), rul_estimate=rul_estimate)
    paths = gen.export_all("output/report")
    for fmt, path in paths.items():
        print(f"  {fmt.upper():<5} → {path}")
    return paths


def run_validate_cmd():
    """Stage 6.10 — Model Validation Framework."""
    from validation.model_validation import ValidationFramework
    print("\n" + "=" * 60 + "\n  Stage 6.10 — Validation Framework\n" + "=" * 60)
    vf = ValidationFramework()
    vf.run_all()
    print(vf.report())
    return vf


def run_optimize_cmd(cfg: dict):
    """Stage 6.11 — Parameter Optimization Module."""
    from validation.parameter_tuning import ParameterOptimizer
    print("\n" + "=" * 60 + "\n  Stage 6.11 — Parameter Optimization\n" + "=" * 60)
    opt = ParameterOptimizer(base_cfg=cfg)
    result = opt.grid_search()
    print(opt.report(result))
    return result


def run_twin_cmd(cfg: dict):
    """Stage 6.12 — Digital Twin Framework demo."""
    from digital_twin.twin import run_demo_twin
    print("\n" + "=" * 60 + "\n  Stage 6.12 — Digital Twin\n" + "=" * 60)
    twin = run_demo_twin(current_a=cfg.get("current", 15.0), duration_s=cfg.get("duration", 1800.0),
                          series=cfg.get("series", 12), parallel=cfg.get("parallel", 4),
                          capacity=cfg.get("capacity", 3.0))
    print(twin.drift_report())
    return twin


def parse_args():
    p = argparse.ArgumentParser(description="BMS Simulator — Phase 1-4")
    p.add_argument("--scenario",     default="default",  choices=list(SCENARIOS.keys()))
    p.add_argument("--mode",         default=None,       choices=["charge","discharge"])
    p.add_argument("--current",      type=float,         default=None)
    p.add_argument("--duration",     type=float,         default=None)
    p.add_argument("--series",       type=int,           default=None)
    p.add_argument("--parallel",     type=int,           default=None)
    p.add_argument("--soc",          type=float,         default=None)
    p.add_argument("--chemistry",    default=None)
    p.add_argument("--threshold",    type=float,         default=None, help="mV")
    p.add_argument("--variability",  type=float,         default=None)
    p.add_argument("--cycle-life",   type=int,           default=None)
    p.add_argument("--n-cycles",     type=int,           default=150)
    p.add_argument("--i-noise",      type=float,         default=None)
    p.add_argument("--v-noise",      type=float,         default=None)
    p.add_argument("--no-balance",   action="store_true")
    p.add_argument("--no-soh",       action="store_true")
    p.add_argument("--aging",        action="store_true", help="Multi-cycle aging run")
    p.add_argument("--compare",      action="store_true")

    # ── Phase 6 ────────────────────────────────────────────────────
    p.add_argument("--ecm-model",    default=None, choices=["ideal", "rint", "thevenin"],
                   help="Stage 6.1 — Equivalent Circuit Model")
    p.add_argument("--diagnostics",  action="store_true", help="Stage 6.2 — diagnostic engine")
    p.add_argument("--rul",          action="store_true", help="Stage 6.3 — Remaining Useful Life")
    p.add_argument("--cycles-per-day", type=float, default=1.0, help="usage rate for RUL projection")
    p.add_argument("--driving-scenario", default=None,
                   choices=["city_drive", "highway_drive", "fast_charge", "cold_weather", "hot_weather", "heavy_load"],
                   help="Stage 6.6 — Scenario Library")
    p.add_argument("--charging-profile", default=None, choices=["cc", "cc_cv", "fast", "eco", "adaptive"],
                   help="Stage 6.5 — Intelligent Charging")
    p.add_argument("--benchmark",    action="store_true", help="Stage 6.8 — chemistry benchmark")
    p.add_argument("--report",       action="store_true", help="Stage 6.9 — export PDF/CSV/JSON report")
    p.add_argument("--validate",     action="store_true", help="Stage 6.10 — validation framework")
    p.add_argument("--optimize-params", action="store_true", help="Stage 6.11 — parameter optimization")
    p.add_argument("--twin",         action="store_true", help="Stage 6.12 — digital twin demo")
    return p.parse_args()


if __name__ == "__main__":
    args = parse_args()
    cfg  = dict(SCENARIOS[args.scenario])

    if args.mode:        cfg["mode"]                = args.mode
    if args.current:     cfg["current"]             = args.current
    if args.duration:    cfg["duration"]            = args.duration
    if args.series:      cfg["series"]              = args.series
    if args.parallel:    cfg["parallel"]            = args.parallel
    if args.soc:         cfg["initial_soc"]         = args.soc / 100.0
    if args.chemistry:   cfg["battery_type"]        = args.chemistry
    if args.threshold:   cfg["balance_threshold_v"] = args.threshold / 1000.0
    if args.variability: cfg["variability"]         = args.variability
    if args.cycle_life:  cfg["cycle_life"]          = args.cycle_life
    if args.i_noise is not None: cfg["current_error_pct"] = args.i_noise
    if args.v_noise is not None: cfg["voltage_error_pct"] = args.v_noise
    if args.no_balance:  cfg["balancing_enabled"]   = False
    if args.no_soh:      cfg["soh_enabled"]         = False

    if args.ecm_model:   cfg["model_type"] = args.ecm_model

    # ── Phase 6 standalone commands (don't need a full sim run) ──────
    if args.driving_scenario:
        run_driving_scenario(args.driving_scenario, cfg)
    elif args.charging_profile:
        run_charging_profile(args.charging_profile, cfg)
    elif args.benchmark:
        run_benchmark_cmd(cfg)
    elif args.validate:
        run_validate_cmd()
    elif args.optimize_params:
        run_optimize_cmd(cfg)
    elif args.twin:
        run_twin_cmd(cfg)
    elif args.compare:
        run_comparison(cfg)
    elif args.aging or args.scenario == "aging":
        run_aging(cfg, n_cycles=args.n_cycles)
    else:
        sim = run_scenario(cfg, label=args.scenario, diagnostics=args.diagnostics)
        s   = sim.summary_dict()
        print("\n  ── Summary ──────────────────────────────────────────")
        for k, v in s.items():
            print(f"  {k:<30}: {v}")

        rul_estimate = None
        if args.rul:
            rul_estimate = run_rul(sim, cycles_per_day=args.cycles_per_day)
        if args.report:
            run_report_cmd(sim, rul_estimate=rul_estimate)
