"""
BatteryPack — S×P cell matrix.
Series adds voltage; Parallel adds capacity.
"""
from models.cell import BatteryCell

CHEMISTRY = {
    "Li-Ion": dict(nominal_voltage=3.70, max_voltage=4.20, min_voltage=2.80, resistance=0.050),
    "LFP":    dict(nominal_voltage=3.20, max_voltage=3.65, min_voltage=2.50, resistance=0.040),
    "NMC":    dict(nominal_voltage=3.65, max_voltage=4.20, min_voltage=2.75, resistance=0.045),
    "NiMH":   dict(nominal_voltage=1.20, max_voltage=1.45, min_voltage=0.90, resistance=0.030),
}

class BatteryPack:
    def __init__(self, battery_type="Li-Ion", series=12, parallel=4,
                 nominal_voltage=None, max_voltage=None, min_voltage=None,
                 capacity=3.0, resistance=None, ambient_temperature=25.0,
                 variability=2.0, initial_soc=1.0,
                 model_type="rint", r1=0.02, c1=2000.0):
        self.S = series; self.P = parallel
        self.ambient_temperature = ambient_temperature
        c = CHEMISTRY.get(battery_type, CHEMISTRY["Li-Ion"])
        vn = nominal_voltage or c["nominal_voltage"]
        vx = max_voltage     or c["max_voltage"]
        vm = min_voltage     or c["min_voltage"]
        ri = resistance      or c["resistance"]
        self.cell_capacity = capacity
        self.cell_vnom     = vn
        self.model_type    = model_type
        self.cells = [[BatteryCell(vn,vx,vm,capacity,ri,ambient_temperature,variability,
                                    model_type=model_type, r1=r1, c1=c1)
                       for _ in range(parallel)] for _ in range(series)]
        for row in self.cells:
            for cell in row: cell.soc = max(0.0, min(1.0, initial_soc))

    @property
    def pack_voltage_ocv(self):
        return sum(self.cells[s][0].ocv() for s in range(self.S))

    @property
    def pack_capacity(self):
        return self.cell_capacity * self.P

    @property
    def pack_energy(self):
        return self.pack_voltage_ocv * self.pack_capacity

    def pack_voltage(self, pack_current):
        ci = pack_current / self.P
        return sum(self.cells[s][0].terminal_voltage(ci) for s in range(self.S))

    def step(self, pack_current, dt, thermal_coefficient=0.15, cooling_factor=0.02):
        ci = pack_current / self.P
        for row in self.cells:
            for cell in row:
                cell.step(ci, dt, thermal_coefficient, cooling_factor, self.ambient_temperature)

    def statistics(self, pack_current):
        ci = pack_current / self.P
        all_cells = [c for row in self.cells for c in row]
        voltages  = [self.cells[s][0].terminal_voltage(ci) for s in range(self.S)]
        socs      = [c.soc for c in all_cells]
        temps     = [c.temperature for c in all_cells]
        return {
            "pack_voltage":     sum(voltages),
            "pack_current":     pack_current,
            "avg_cell_voltage": sum(voltages) / self.S,
            "min_cell_voltage": min(voltages),
            "max_cell_voltage": max(voltages),
            "avg_soc":          sum(socs) / len(socs),
            "pack_temp":        sum(temps) / len(temps),
            "max_temp":         max(temps),
            "cell_voltages":    voltages,
            "cell_temps":       [c.temperature for c in all_cells],
        }

    def summary(self):
        return "\n".join([
            "="*44, f"  Battery Pack  {self.S}S{self.P}P", "="*44,
            f"  Total cells    : {self.S*self.P}",
            f"  Pack Voltage   : {self.pack_voltage_ocv:.2f} V",
            f"  Pack Capacity  : {self.pack_capacity:.2f} Ah",
            f"  Pack Energy    : {self.pack_energy:.2f} Wh",
            f"  Ambient Temp   : {self.ambient_temperature:.1f} °C", "="*44,
        ])
