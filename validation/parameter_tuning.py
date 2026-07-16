"""
Stage 6.11 — Parameter Optimization Module
==============================================
Lets users tune key physical/model parameters:
    thermal_coefficient, cooling_factor, balance_threshold_v,
    rated_resistance_ohm, capacity_fade_rate, current_error_pct (sensor noise)

and automatically searches for values that minimize a target objective
(default: keep the pack within a temperature limit while minimizing
SOC estimation error) using a simple, dependency-free coordinate-descent
grid search — appropriate for a handful of parameters without needing
scipy.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Tuple

from models.pack import BatteryPack
from simulation.engine import Simulator


@dataclass
class TuningResult:
    best_params: Dict[str, float]
    best_score:  float
    history:     List[Tuple[Dict[str, float], float]] = field(default_factory=list)


DEFAULT_SEARCH_SPACE = {
    "thermal_coefficient": [0.05, 0.10, 0.15, 0.20, 0.30],
    "cooling_factor":      [0.01, 0.02, 0.04, 0.06],
    "balance_threshold_v": [0.01, 0.02, 0.05, 0.08],
}


def default_objective(sim: Simulator) -> float:
    """
    Lower is better. Penalizes:
      - max pack temperature above 45°C
      - final SOC estimation error (hybrid MAE)
      - excess balancing energy waste
    """
    if not sim._rows:
        return float("inf")
    max_temp = max(r["max_temp_C"] for r in sim._rows)
    temp_penalty = max(0.0, max_temp - 45.0) * 2.0
    soc_error = sim.metrics_hybrid.mae() * 100
    waste_penalty = sim.balancing_controller.balancer.total_energy_j / 1000.0
    return temp_penalty + soc_error + waste_penalty


class ParameterOptimizer:
    def __init__(self, base_cfg: Dict, objective: Callable[[Simulator], float] = default_objective,
                 search_space: Dict[str, List[float]] = None):
        self.base_cfg = base_cfg
        self.objective = objective
        self.search_space = search_space or DEFAULT_SEARCH_SPACE

    def _run(self, params: Dict[str, float]) -> Simulator:
        cfg = dict(self.base_cfg)
        pack = BatteryPack(
            battery_type=cfg.get("battery_type", "Li-Ion"), series=cfg.get("series", 12),
            parallel=cfg.get("parallel", 4), capacity=cfg.get("capacity", 3.0),
            variability=cfg.get("variability", 2.0), initial_soc=cfg.get("initial_soc", 1.0),
        )
        sim = Simulator(
            pack=pack, current=cfg.get("current", 15.0), duration=cfg.get("duration", 1200.0),
            mode=cfg.get("mode", "discharge"), verbose=False,
            thermal_coefficient=params.get("thermal_coefficient", cfg.get("therm_coeff", 0.15)),
            cooling_factor=params.get("cooling_factor", cfg.get("cooling", 0.02)),
            balance_threshold_v=params.get("balance_threshold_v", cfg.get("balance_threshold_v", 0.05)),
        )
        sim.run()
        return sim

    def grid_search(self) -> TuningResult:
        """Exhaustive grid search — fine for a handful of parameters/values."""
        keys = list(self.search_space.keys())
        combos = self._cartesian(keys)
        history = []
        best_params, best_score = None, float("inf")
        for combo in combos:
            sim = self._run(combo)
            score = self.objective(sim)
            history.append((combo, score))
            if score < best_score:
                best_score, best_params = score, combo
        return TuningResult(best_params=best_params or {}, best_score=best_score, history=history)

    def _cartesian(self, keys: List[str]) -> List[Dict[str, float]]:
        combos = [{}]
        for k in keys:
            new_combos = []
            for c in combos:
                for v in self.search_space[k]:
                    nc = dict(c); nc[k] = v
                    new_combos.append(nc)
            combos = new_combos
        return combos

    def report(self, result: TuningResult) -> str:
        lines = ["", "  ── Parameter Optimization Result ────────────────────",
                  f"  Best score   : {result.best_score:.4f}"]
        for k, v in result.best_params.items():
            lines.append(f"    {k:<22}: {v}")
        lines.append(f"  Evaluated {len(result.history)} parameter combinations")
        lines.append("  ──────────────────────────────────────────────────────")
        return "\n".join(lines)
