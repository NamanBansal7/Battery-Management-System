"""Stage 6.6 — Cold Weather: reduced ambient temperature raises effective internal resistance stress."""
from scenarios.base import ScenarioSegment, ScenarioSpec

def build(base_current_a: float = 15.0, duration_s: float = 3600.0, ambient_c: float = -10.0) -> ScenarioSpec:
    segments = [
        ScenarioSegment(300, base_current_a * 1.3, ambient_c=ambient_c, label="cold_start_load"),
        ScenarioSegment(duration_s - 300, base_current_a, label="cold_steady_state"),
    ]
    return ScenarioSpec(
        name="cold_weather",
        description=f"Operation at {ambient_c:.0f}°C ambient — cold-start current spike then steady load.",
        segments=segments,
        recommended_chemistry="LFP",
    )
