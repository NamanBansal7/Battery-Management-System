"""Stage 6.6 — Heavy Load: sustained high current draw (towing / heavy cargo / industrial duty cycle)."""
from scenarios.base import ScenarioSegment, ScenarioSpec

def build(base_current_a: float = 15.0, duration_s: float = 3600.0, load_multiplier: float = 2.5) -> ScenarioSpec:
    segments = [
        ScenarioSegment(duration_s, base_current_a * load_multiplier, label="heavy_sustained_load"),
    ]
    return ScenarioSpec(
        name="heavy_load",
        description=f"Sustained heavy load at {load_multiplier:.1f}x nominal current.",
        segments=segments,
        recommended_chemistry="LFP",
    )
