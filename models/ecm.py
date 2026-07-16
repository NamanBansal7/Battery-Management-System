"""
Stage 6.1 — Equivalent Circuit Models (ECM)
==============================================
Adds selectable battery electrical models of increasing fidelity.

    Ideal Model
        V_terminal = OCV
        (no losses — theoretical upper bound, useful as a baseline)

    Rint Model  (used implicitly by Phases 1-5)
        V_terminal = OCV − I × R0
        (single series resistance — captures instantaneous IR drop only)

    Thevenin Model (1-RC network)
        OCV ── R0 ──┬── R1 ‖ C1 ──── V_terminal
                    │
        V_terminal = OCV − I×R0 − V1
        dV1/dt = −V1/(R1·C1) + I/C1

        The RC branch models polarization / diffusion voltage — the
        "settling" behaviour seen when current changes suddenly
        (voltage doesn't jump instantly to its final value, it decays
        exponentially toward it with time constant τ = R1·C1).

Selectable via BatteryCell(model_type=...):
    "ideal"     Stage 6.1 baseline
    "rint"      default — matches Phase 1-5 behaviour exactly
    "thevenin"  adds RC polarization dynamics
"""
from __future__ import annotations
from dataclasses import dataclass


@dataclass
class ECMState:
    """Extra state carried by higher-fidelity models (e.g. RC voltage)."""
    v1: float = 0.0   # polarization voltage across the RC branch (V)


class EquivalentCircuitModel:
    """Base class — all models expose the same two-method interface."""
    name = "base"

    def terminal_voltage(self, ocv: float, current: float, r0: float, state: ECMState) -> float:
        raise NotImplementedError

    def step(self, current: float, dt: float, r1: float, c1: float, state: ECMState) -> None:
        """Advance any internal dynamic state (RC voltage, etc.)."""
        return None


class IdealModel(EquivalentCircuitModel):
    """Stage 6.1 — no losses. V_terminal = OCV."""
    name = "ideal"

    def terminal_voltage(self, ocv, current, r0, state):
        return ocv


class RintModel(EquivalentCircuitModel):
    """Stage 6.1 — single internal resistance. V_terminal = OCV − I·R0."""
    name = "rint"

    def terminal_voltage(self, ocv, current, r0, state):
        return ocv - current * r0


class TheveninModel(EquivalentCircuitModel):
    """
    Stage 6.1 — 1-RC Thevenin model.
    V_terminal = OCV − I·R0 − V1
    V1 relaxes toward I·R1 with time constant τ = R1·C1.
    """
    name = "thevenin"

    def terminal_voltage(self, ocv, current, r0, state):
        return ocv - current * r0 - state.v1

    def step(self, current, dt, r1, c1, state):
        tau = max(1e-6, r1 * c1)
        # Analytic exponential update (stable for any dt, unlike Euler):
        # V1(t+dt) = V1(t)*exp(-dt/tau) + I*R1*(1 - exp(-dt/tau))
        decay = pow(2.718281828459045, -dt / tau)
        v1_inf = current * r1
        state.v1 = state.v1 * decay + v1_inf * (1 - decay)


MODELS = {
    "ideal":    IdealModel(),
    "rint":     RintModel(),
    "thevenin": TheveninModel(),
}


def get_model(model_type: str = "rint") -> EquivalentCircuitModel:
    m = MODELS.get(model_type.lower())
    if m is None:
        raise ValueError(f"Unknown ECM model_type '{model_type}'. Choices: {list(MODELS)}")
    return m
