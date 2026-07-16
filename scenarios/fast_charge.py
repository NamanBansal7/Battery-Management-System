"""Stage 6.6 — Fast Charge scenario: high-current charge from low SOC (charging library, negative current)."""
from scenarios.base import ScenarioSegment, ScenarioSpec

def build(base_current_a: float = 15.0, duration_s: float = 2400.0) -> ScenarioSpec:
    segments = [
        ScenarioSegment(duration_s * 0.4, -base_current_a * 2.0, label="fast_cc_bulk"),
        ScenarioSegment(duration_s * 0.3, -base_current_a * 1.2, label="fast_cc_taper1"),
        ScenarioSegment(duration_s * 0.3, -base_current_a * 0.4, label="cv_taper"),
    ]
    return ScenarioSpec(
        name="fast_charge",
        description="Multi-step fast-charge scenario: aggressive bulk current tapering toward CV.",
        segments=segments,
        recommended_chemistry="NMC",
    )
