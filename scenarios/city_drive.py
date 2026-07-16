"""Stage 6.6 — City Drive: frequent stop-and-go, variable moderate current."""
from scenarios.base import ScenarioSegment, ScenarioSpec

def build(base_current_a: float = 15.0, cycles: int = 12) -> ScenarioSpec:
    segments = []
    for i in range(cycles):
        segments.append(ScenarioSegment(60,  base_current_a * 1.6, label=f"accel_{i}"))
        segments.append(ScenarioSegment(120, base_current_a * 0.7, label=f"cruise_{i}"))
        segments.append(ScenarioSegment(30,  base_current_a * -0.3, label=f"regen_brake_{i}"))
        segments.append(ScenarioSegment(45,  base_current_a * 0.1, label=f"idle_{i}"))
    return ScenarioSpec(
        name="city_drive",
        description="Stop-and-go city driving: frequent acceleration, braking regen, and idling.",
        segments=segments,
        recommended_chemistry="NMC",
    )
