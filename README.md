# Battery Pack Simulator — Phase 1 + Phase 2

Complete battery pack simulation with physics-based cell modelling (Phase 1)
and three SOC estimation methods with error analysis (Phase 2).

---

## Project Structure

```
battery_sim/
├── main.py                       ← entry point
├── requirements.txt              ← just matplotlib
│
├── models/
│   ├── cell.py                   ← BatteryCell (OCV, IR drop, thermal)
│   └── pack.py                   ← BatteryPack (S×P matrix, chemistry presets)
│
├── simulation/
│   ├── engine.py                 ← Simulator (main loop + Phase 2 integration)
│   └── safety.py                 ← SafetyMonitor (OVP/UVP/OTP/OCP)
│
├── estimation/                   ← Phase 2 — SOC Estimation
│   ├── coulomb_counter.py        ← Stage 2.3  Coulomb counting
│   ├── ocv_estimator.py          ← Stage 2.7/8 OCV lookup + interpolation
│   ├── soc_estimator.py          ← Stage 2.11 Hybrid (CC + OCV correction)
│   └── metrics.py                ← Stage 2.5/9 MAE / RMSE / bias
│
├── utils/
│   └── visualizer.py             ← Stage 2.6/12 6-panel Matplotlib figure
│
└── output/                       ← CSV logs + PNG plots written here
```

---

## Install

```bash
pip install matplotlib
```

---

## Quick Start

```bash
# Default 12S4P Li-Ion, 15 A discharge, 1 hour
python main.py

# CC charge from 15% SOC
python main.py --scenario charge

# Stage 2.10 — sensor noise causes SOC drift
python main.py --scenario noise

# Stage 2.9 — compare clean vs noisy estimator accuracy
python main.py --scenario compare

# LFP 16S2P 100 Ah
python main.py --scenario lfp

# Custom
python main.py --current 20 --series 16 --parallel 2 --soc 80 --i-noise 1.5
```

---

## Programmatic Usage

```python
from models.pack       import BatteryPack
from simulation.engine import Simulator

pack = BatteryPack(
    battery_type = "Li-Ion",
    series       = 12,
    parallel     = 4,
    capacity     = 3.0,        # Ah per cell
    variability  = 2.0,        # ± % cell spread
    initial_soc  = 1.0,
)

sim = Simulator(
    pack                = pack,
    current             = 15,           # A
    duration            = 3600,         # s
    mode                = "discharge",
    current_error_pct   = 1.0,          # Stage 2.10 sensor noise
    voltage_error_pct   = 0.5,
    chemistry           = "Li-Ion",     # OCV table key
)

sim.run()
sim.save_csv("output/my_run.csv")
sim.plot("output/my_plots.png")
print(sim.summary_dict())
```

---

## Phase 2 — SOC Estimation Methods

### Stage 2.3 — Coulomb Counter
Integrates current over time:

```
SOC(t) = SOC(t-1) − (I × Δt) / (3600 × C)
```

Best method for short-term tracking with a calibrated sensor.
Drifts slowly when sensor has noise.

### Stage 2.7/2.8 — OCV Estimator
Looks up SOC from pack terminal voltage using an OCV-SOC table
with linear interpolation between entries:

```
V_cell = V_pack / S
SOC ← interpolate(OCV_table, V_cell)
```

Accurate only at rest (no load), because IR drop artificially
lowers terminal voltage during discharge.

### Stage 2.11 — Hybrid Estimator
Combines both: Coulomb counting runs every step; OCV correction
is applied periodically (every ~5 min) or when current is low:

```
SOC_hybrid = (1−α)·SOC_cc  +  α·SOC_ocv
```

Beats both pure methods for sustained accuracy.

---

## Stage 2.10 — Sensor Noise & Drift

Use `--scenario noise` or set `current_error_pct` / `voltage_error_pct`
to inject Gaussian noise onto the measured signals. This demonstrates
how Coulomb counting drifts even with small (±1%) sensor inaccuracy,
and why hybrid correction matters in real BMS designs.

---

## Stage 2.9 — Accuracy Comparison Table

Printed automatically after every run:

```
Estimator              MAE%    RMSE%   MaxErr%     Bias%  FinalErr%
────────────────────────────────────────────────────────────────────
Coulomb Counter      0.0690   0.1006    0.7057   +0.0414     0.0904
OCV Estimator        7.1754   8.3553   13.9967   +2.4515     0.0904
Hybrid Estimator     2.2962   2.9269    5.1658   +2.0266     0.0904
```

---

## CSV Columns

```
time_s              simulation clock
pack_voltage_V      terminal pack voltage under load
pack_current_A      pack current (+ discharge, − charge)
true_soc_pct        ground-truth SOC from simulator
cc_soc_pct          Coulomb Counter estimate
ocv_soc_pct         OCV Estimator estimate
hybrid_soc_pct      Hybrid Estimator estimate
cc_error_pct        |true − cc|
ocv_error_pct       |true − ocv|
hybrid_error_pct    |true − hybrid|
pack_temp_C         average cell temperature
max_temp_C          hottest cell temperature
min_cell_V          weakest series cell
max_cell_V          strongest series cell
fault_codes         OK | OVP | UVP | OTP | OCP | SOC
```

---

## Plot Panels (6-panel figure)

| Panel | Content |
|-------|---------|
| 1 | Pack voltage + cell voltage band |
| 2 | True SOC vs CC / OCV / Hybrid estimates |
| 3 | Absolute SOC error per estimator |
| 4 | Pack temperature + max cell temp |
| 5 | Pack current |
| 6 | Cumulative error profile (filled area) |

---

## Chemistry Presets

| Key      | Vnom  | Vmax  | Vmin  | R(Ω)  |
|----------|-------|-------|-------|--------|
| Li-Ion   | 3.70V | 4.20V | 2.80V | 0.050 |
| LFP      | 3.20V | 3.65V | 2.50V | 0.040 |
| NMC      | 3.65V | 4.20V | 2.75V | 0.045 |
| NiMH     | 1.20V | 1.45V | 0.90V | 0.030 |

---

## Physics Model

**Voltage:** `V_terminal = OCV(SOC) − I × R_internal`

**OCV curve:** `OCV = Vmin + (Vmax−Vmin) × [0.1s + 0.7·f(s) + 0.2·√s]`
where `f(s) = (1−e^(−5s))/(1−e^(−5))`

**SOC (Coulomb counting):** `ΔSOC = −(I·Δt)/(3600·C)`

**Thermal:** `ΔT = I²·R·Δt·k_therm − k_cool·(T−T_amb)·Δt`

**Cell variability:** each cell's C, R, Vnom drawn from `Normal(μ, σ)`
where `σ = μ × variability%`

---

## Phase 6 — Advanced BMS Intelligence & Digital Twin

Phase 6 evolves the project from a simulation tool into a Battery
Management System Digital Twin Platform: diagnostics, prediction,
intelligent charging, driving scenarios, energy analytics,
chemistry benchmarking, automated reporting, model validation,
parameter optimization, and a digital twin framework.

### New packages

```
diagnostics/    anomaly_detector.py, fault_classifier.py, thermal_runaway.py, health_monitor.py
prediction/     rul_estimator.py, degradation_predictor.py, temperature_predictor.py, load_predictor.py
charging/       cc_cv.py, fast_charge.py, charging_optimizer.py, profile_manager.py
analytics/      efficiency.py, energy_analysis.py, benchmark.py, report_generator.py
scenarios/      base.py, city_drive.py, highway_drive.py, fast_charge.py,
                cold_weather.py, hot_weather.py, heavy_load.py, library.py
validation/     model_validation.py, parameter_tuning.py, performance_metrics.py
digital_twin/   twin.py
models/ecm.py   Ideal / Rint / Thevenin Equivalent Circuit Models (Stage 6.1)
```

### Stage-by-stage CLI reference

| Stage | Deliverable | Command |
|-------|-------------|---------|
| 6.1 | Equivalent Circuit Models | `--ecm-model {ideal,rint,thevenin}` |
| 6.2 | Battery Diagnostic Engine | `--diagnostics` |
| 6.3 | RUL Prediction | `--rul --cycles-per-day 2` |
| 6.4 | Predictive Cooling Controller | `prediction/temperature_predictor.py` (`TemperaturePredictor.recommend_cooling`) |
| 6.5 | Adaptive Charging Manager | `--charging-profile {cc,cc_cv,fast,eco,adaptive}` |
| 6.6 | Scenario Library | `--driving-scenario {city_drive,highway_drive,fast_charge,cold_weather,hot_weather,heavy_load}` |
| 6.7 | Energy Analytics Module | `analytics/energy_analysis.py`, `analytics/efficiency.py` |
| 6.8 | Battery Comparison Tool | `--benchmark` |
| 6.9 | Professional Report Generator | `--report` (exports `output/report.{json,csv,pdf}`) |
| 6.10 | Validation Framework | `--validate` |
| 6.11 | Parameter Optimization Module | `--optimize-params` |
| 6.12 | Digital Twin Framework | `--twin` |

### Examples

```bash
# Stage 6.1 — richer electrical model (RC polarization dynamics)
python main.py --ecm-model thevenin

# Stage 6.2 + 6.3 — run with live diagnostics and project remaining life
python main.py --diagnostics --rul --cycles-per-day 2

# Stage 6.5 — charge a partially-depleted pack with the adaptive manager
python main.py --charging-profile adaptive

# Stage 6.6 — simulate a stop-and-go city drive cycle
python main.py --driving-scenario city_drive

# Stage 6.8 — compare all four chemistries on an identical duty cycle
python main.py --benchmark

# Stage 6.9 — generate a full engineering report (PDF + CSV + JSON)
python main.py --report

# Stage 6.10 — run the full subsystem validation suite
python main.py --validate

# Stage 6.11 — auto-tune thermal/cooling/balancing parameters
python main.py --optimize-params

# Stage 6.12 — compare a virtual twin against a noisier "real" pack
python main.py --twin
```

### Digital Twin — future hardware integration

`digital_twin/twin.py`'s `DigitalTwin.ingest_real_reading(time_s, voltage,
current, temperature, soc)` is the single integration point for live
data. Swap the current simulated stand-in (`run_demo_twin`) for a reader
that pulls from CAN Bus, a Raspberry Pi/ESP32 sensor rig, or a
Hardware-in-the-Loop (HIL) bench — `compare_tick()` and the drift
report work unchanged once real readings are pushed in.

