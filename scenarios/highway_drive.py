"""Stage 6.6 — Highway Drive: sustained high, steady current with a hill-climb spike."""
from scenarios.base import ScenarioSegment, ScenarioSpec

def build(base_current_a: float = 15.0, duration_s: float = 3600.0) -> ScenarioSpec:
    segments = [
        ScenarioSegment(300, base_current_a * 1.8, label="merge_accel"),
        ScenarioSegment(duration_s * 0.6, base_current_a * 1.2, label="steady_cruise"),
        ScenarioSegment(300, base_current_a * 2.2, label="hill_climb"),
        ScenarioSegment(max(60, duration_s * 0.4 - 600), base_current_a * 1.1, label="cruise_resume"),
    ]
    return ScenarioSpec(
        name="highway_drive",
        description="Sustained high-speed highway driving with a hill-climb load spike.",
        segments=segments,
        recommended_chemistry="NMC",
    )
