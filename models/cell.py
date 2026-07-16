"""
BatteryCell — single electrochemical cell model.
OCV-SOC curve: sigmoid-exponential blend approximating real Li-Ion behaviour.

Stage 6.1: the cell now supports selectable Equivalent Circuit Models
(Ideal / Rint / Thevenin) via `model_type`. Default remains "rint",
which reproduces the exact Phase 1-5 behaviour (fully backward compatible).
"""
import math, random
from models.ecm import get_model, ECMState

def _gauss(mu, sigma):
    if sigma == 0: return mu
    u, v = 1 - random.random(), random.random()
    return mu + sigma * math.sqrt(-2*math.log(u)) * math.cos(2*math.pi*v)

class BatteryCell:
    def __init__(self, nominal_voltage=3.7, max_voltage=4.2, min_voltage=2.8,
                 capacity=3.0, resistance=0.05, temperature=25.0, variability=0.0,
                 model_type="rint", r1=0.02, c1=2000.0):
        s = variability / 100.0
        self.vnom     = _gauss(nominal_voltage, nominal_voltage * s * 0.5)
        self.vmax     = max_voltage
        self.vmin     = min_voltage
        self.capacity = max(0.01, _gauss(capacity,   capacity   * s))
        self.resistance = max(1e-6, _gauss(resistance, resistance * s))
        self.temperature = temperature
        self.soc      = 1.0

        # Stage 6.1 — Equivalent Circuit Model selection
        self.model_type = model_type.lower()
        self.model      = get_model(self.model_type)
        self.r1, self.c1 = r1, c1          # Thevenin RC-branch parameters
        self.ecm_state   = ECMState()

    def ocv(self, soc=None):
        s = max(0.0, min(1.0, soc if soc is not None else self.soc))
        exp_term = (1 - math.exp(-5*s)) / (1 - math.exp(-5))
        return self.vmin + (self.vmax - self.vmin) * (0.10*s + 0.70*exp_term + 0.20*math.sqrt(s))

    def terminal_voltage(self, current):
        v = self.model.terminal_voltage(self.ocv(), current, self.resistance, self.ecm_state)
        return max(self.vmin, min(self.vmax, v))

    def step(self, current, dt, thermal_coefficient=0.15, cooling_factor=0.02, ambient_temp=25.0):
        delta_ah = current * dt / 3600.0
        self.soc = max(0.0, min(1.0, self.soc - delta_ah / self.capacity))
        joule    = (current**2) * self.resistance * dt * thermal_coefficient
        cooling  = cooling_factor * (self.temperature - ambient_temp) * dt
        self.temperature += joule - cooling
        # Stage 6.1 — advance ECM dynamic state (no-op for ideal/rint)
        self.model.step(current, dt, self.r1, self.c1, self.ecm_state)
