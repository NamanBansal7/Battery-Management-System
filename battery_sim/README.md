# Battery Pack Simulator

A complete, physics-based battery pack simulation in pure Python.
Models voltage dynamics, thermal behaviour, cell variability, safety
faults, and generates CSV logs and Matplotlib plots.

---

## Project Structure

```
battery_sim/
├── main.py                   ← entry point  (run this)
├── requirements.txt
├── models/
│   ├── cell.py               ← Stage 2 : BatteryCell
│   └── pack.py               ← Stage 3/4: BatteryPack
├── simulation/
│   ├── engine.py             ← Stage 5/6/7: Simulator
│   ├── safety.py             ← Stage 10 : SafetyMonitor
│   └── logger.py             ← Stage 11 : DataLogger
├── utils/
│   └── visualizer.py         ← Stage 12 : Visualizer (Matplotlib)
└── output/                   ← CSV + PNG files written here
```

---

## Install

```bash
pip install matplotlib          # only external dependency
```

---

## Quick Start

```bash
# default 12S4P Li-Ion, 15 A discharge for 1 hour
python main.py

# CC charge scenario from 15% SOC
python main.py --scenario charge

# custom override
python main.py --current 30 --duration 1800 --series 16 --parallel 2

# LFP 16S2P 100 Ah pack
python main.py --scenario lfp
```

---

## Usage in Your Own Code

```python
from models.pack       import BatteryPack
from simulation.engine import Simulator

# ── Build pack ─────────────────────────────────────────────────────
pack = BatteryPack(
    battery_type = "Li-Ion",   # "Li-Ion" | "LFP" | "NMC" | "NiMH"
    series       = 12,          # S
    parallel     = 4,           # P
    capacity     = 3.0,         # Ah per cell
    variability  = 2.0,         # ± % cell-to-cell spread
    initial_soc  = 1.0,         # 0.0 – 1.0
)

# ── Run simulation ─────────────────────────────────────────────────
sim = Simulator(
    pack     = pack,
    current  = 15,              # A  (pack level)
    duration = 3600,            # seconds
    mode     = "discharge",     # "discharge" | "charge"
)

sim.run()

# ── Outputs ────────────────────────────────────────────────────────
sim.save_csv("output/my_run.csv")
sim.plot("output/my_plots.png")

print(sim.summary_dict())
```

---

## Chemistry Presets

| Key      | Vnom  | Vmax  | Vmin  | R (Ω) |
|----------|-------|-------|-------|--------|
| `Li-Ion` | 3.70V | 4.20V | 2.80V | 0.050 |
| `LFP`    | 3.20V | 3.65V | 2.50V | 0.040 |
| `NMC`    | 3.65V | 4.20V | 2.75V | 0.045 |
| `NiMH`   | 1.20V | 1.45V | 0.90V | 0.030 |

---

## Pack Configuration Examples

| Config  | Series | Parallel | Pack Voltage | Pack Capacity |
|---------|--------|----------|-------------|--------------|
| 12S1P   | 12     | 1        | 44.4 V      | 3.0 Ah       |
| 12S4P   | 12     | 4        | 44.4 V      | 12.0 Ah      |
| 24S2P   | 24     | 2        | 88.8 V      | 6.0 Ah       |
| 16S2P   | 16     | 2        | 57.6 V      | 6.0 Ah       |

---

## Simulator Parameters

| Parameter             | Default | Description                              |
|-----------------------|---------|------------------------------------------|
| `current`             | 15 A    | Pack-level charge/discharge current       |
| `duration`            | 3600 s  | Simulation time window                   |
| `mode`                | discharge | `"discharge"` or `"charge"`            |
| `dt`                  | 5 s     | Time step resolution                     |
| `thermal_coefficient` | 0.15    | I²R heat scale (°C per A²·s)            |
| `cooling_factor`      | 0.02    | Newton cooling rate (°C/s per ΔT)       |
| `overvoltage_limit`   | 4.25 V  | OVP threshold per cell                   |
| `undervoltage_limit`  | 2.75 V  | UVP threshold per cell                   |
| `overtemp_limit`      | 55 °C   | OTP threshold                            |
| `overcurrent_limit`   | 50 A    | OCP threshold                            |
| `log_interval`        | 5 s     | CSV logging resolution                   |

---

## Outputs

### CSV columns (`output/simulation_log.csv`)
```
time_s, pack_voltage_V, pack_current_A, avg_soc_pct,
pack_temp_C, max_temp_C, min_cell_V, max_cell_V, avg_cell_V, fault_codes
```

### Plots (`output/simulation_plots.png`)
- Pack Voltage + cell voltage band  vs Time
- Pack Temperature + max cell temp  vs Time
- Pack Current                       vs Time
- State of Charge                    vs Time

---

## Physics Model

**Voltage**
```
V_terminal = OCV(SOC) − I × R_internal
OCV(SOC)   = Vmin + (Vmax − Vmin) × [0.1·s + 0.7·f(s) + 0.2·√s]
```
where `f(s) = (1 − e^(−5s)) / (1 − e^(−5))` — sigmoid saturation term.

**SOC (Coulomb counting)**
```
ΔSOC = − (I × Δt) / (3600 × C_cell)
```

**Thermal**
```
ΔT = I² × R × Δt × k_therm  −  k_cool × (T − T_amb) × Δt
```

**Cell variability**  
Each cell's `capacity`, `resistance`, and `Vnom` are sampled from
`Normal(μ, σ)` where `σ = μ × (variability% / 100)`.

---

## Safety Faults

| Code | Trigger                              | Level   |
|------|--------------------------------------|---------|
| OVP  | Max cell voltage > limit (charge)    | WARNING → ERROR |
| UVP  | Min cell voltage < limit (discharge) | WARNING → ERROR |
| OTP  | Max cell temperature > limit         | WARNING → ERROR |
| OCP  | Pack current > limit                 | ERROR   |
| SOC  | SOC hits 0% or 100%                 | WARNING (trip) |

---

## Requirements

- Python ≥ 3.8
- `matplotlib` ≥ 3.5 (optional — plots skipped if not installed)
- No other external dependencies
