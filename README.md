# Battery Pack Simulator

A physics-based battery pack simulator built in Python that models electrical and thermal behavior of rechargeable battery packs.

The simulator supports configurable battery chemistries, series/parallel pack configurations, charge and discharge scenarios, safety monitoring, data logging, and visualization.

## Features

* Battery cell modeling
* Series and parallel battery pack configurations
* Charge and discharge simulation
* Open Circuit Voltage (OCV) based voltage modeling
* Internal resistance voltage drop modeling
* Thermal simulation
* Cell-to-cell variability
* Safety monitoring

  * Over Voltage Protection (OVP)
  * Under Voltage Protection (UVP)
  * Over Temperature Protection (OTP)
  * Over Current Protection (OCP)
* CSV data logging
* Automatic visualization using Matplotlib
* Support for multiple battery chemistries:

  * Li-Ion
  * LFP
  * NMC
  * NiMH

## Project Structure

```text
battery-pack-simulator/

├── models/
│   ├── cell.py
│   └── pack.py
│
├── simulation/
│   ├── engine.py
│   ├── safety.py
│   └── logger.py
│
├── utils/
│   └── visualizer.py
│
├── output/
│
├── requirements.txt
└── main.py
```

## Installation

Clone the repository:

```bash
git clone https://github.com/yourusername/battery-pack-simulator.git
cd battery-pack-simulator
```

Install dependencies:

```bash
pip install -r requirements.txt
```

## Usage

Run the default simulation:

```bash
python main.py
```

Run a charging scenario:

```bash
python main.py --scenario charge
```

Run a custom battery pack:

```bash
python main.py --current 30 --duration 1800 --series 16 --parallel 2
```

## Example Output

```text
Pack Voltage : 44.10 V
Pack Current : 40.00 A
Average SOC  : 91.23 %
Pack Temp    : 57.30 °C
Max Temp     : 60.28 °C
Fault Status : OTP
```

## Output Files

The simulator generates:

* CSV logs containing simulation data
* Voltage plots
* Temperature plots
* Current plots
* SOC plots

## Physics Models

### Voltage Model

Terminal voltage is calculated using:

V_terminal = OCV(SOC) − I × R_internal

### SOC Model

SOC is updated using Coulomb Counting.

### Thermal Model

Heat generation is modeled using:

I²R losses and ambient cooling effects.

## Future Roadmap

* SOC Estimation Module
* OCV-based SOC Estimation
* Cell Balancing
* SOH Estimation
* Streamlit Dashboard
* Battery Aging Simulation

## License

MIT License

## Example Outputs

<img width="1607" height="1121" alt="sim_charge_plots" src="https://github.com/user-attachments/assets/3347b1e1-81fe-424b-a0c6-175173968b91" />

<img width="1604" height="1121" alt="sim_discharge_plots" src="https://github.com/user-attachments/assets/d1b48f15-536b-4f1c-8a42-7e77c32ab13d" />
