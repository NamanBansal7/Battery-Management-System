"""Stage 6.6 — Scenario Library registry: name -> builder function."""
from scenarios import city_drive, highway_drive, fast_charge, cold_weather, hot_weather, heavy_load

SCENARIO_LIBRARY = {
    "city_drive":     city_drive.build,
    "highway_drive":  highway_drive.build,
    "fast_charge":    fast_charge.build,
    "cold_weather":   cold_weather.build,
    "hot_weather":    hot_weather.build,
    "heavy_load":     heavy_load.build,
}


def get_scenario(name: str, **kwargs):
    if name not in SCENARIO_LIBRARY:
        raise ValueError(f"Unknown driving scenario '{name}'. Choices: {list(SCENARIO_LIBRARY)}")
    return SCENARIO_LIBRARY[name](**kwargs)
