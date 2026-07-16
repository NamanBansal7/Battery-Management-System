"""Stage 6.6 — Hot Weather: elevated ambient temperature accelerates aging & risks thermal limits."""
from scenarios.base import ScenarioSegment, ScenarioSpec

def build(base_current_a: float = 15.0, duration_s: float = 3600.0, ambient_c: float = 45.0) -> ScenarioSpec:
    segments = [
        ScenarioSegment(duration_s, base_current_a, ambient_c=ambient_c, label="hot_steady_state"),
    ]
    return ScenarioSpec(
        name="hot_weather",
        description=f"Sustained operation at {ambient_c:.0f}°C ambient — tests thermal management & aging.",
        segments=segments,
        recommended_chemistry="LFP",
    )
