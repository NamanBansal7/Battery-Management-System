# BMS Dashboard (Phase 5)

A Streamlit dashboard on top of the Phase 1-4 battery simulation engine —
configure a pack, run a simulation live, and monitor pack/cell behaviour,
SOC/SOH, balancing, and faults in real time.

## Setup

```bash
cd battery_sim
pip install -r requirements.txt
```

## Run

```bash
streamlit run dashboard/app.py
```

Then open the URL Streamlit prints (usually http://localhost:8501).

## Pages

| Page | Stages | What it does |
|---|---|---|
| **Overview** | 5.3, 5.4 | Live summary cards (chemistry, voltage, current, SOC, SOH, temp, fault status) + real-time voltage/current/SOC/SOH/temperature charts. |
| **Cell Monitor** | 5.5, 5.10 | Per-cell voltage/temp/SOC table with highest-voltage / lowest-voltage / hottest-cell highlighting, plus the cell-balancing view (max/min/ΔV, balancing status, currently-balanced cells). |
| **Simulation Controls** | 5.6, 5.7, 5.8 | Battery configuration panel (chemistry, S/P, current, duration, ambient temp, balancing & SOH params); Start / Pause / Resume / Reset controls; live fault monitor (OVP/UVP/OTP/OCP) with history. |
| **Reports** | 5.9, 5.11, 5.12 | Health analytics (remaining capacity, cycle count, SOH trend, capacity loss, internal resistance, optional multi-cycle SOH-vs-cycles run), CSV/PNG/summary/report export, and the final battery-pack report. |

## How it works

`simulation.engine.Simulator.run()` runs a scenario to completion in one
blocking call, which is great for the CLI but can't be paused or resumed
from a UI. `dashboard/sim_runner.py` re-uses the exact same building blocks
(`BatteryPack`, `SafetyMonitor`, `CoulombCounter`, `OCVEstimator`,
`HybridSOCEstimator`, `BalancingController`, `SOHEstimator`) inside a
`LiveSimulator` class with a single `.step()` method, so the dashboard can
advance the simulation one tick per animation frame and freely pause/resume.
None of the existing Phase 1-4 files were modified.

Only one Streamlit page executes per rerun, so every page ends with a call
to `dashboard.utils.auto_step_and_rerun()` — whichever page you're looking
at is the one that advances the simulation, so charts stay live no matter
which tab is open.
