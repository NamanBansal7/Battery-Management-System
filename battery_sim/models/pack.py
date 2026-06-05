"""
Stage 3 & 4 — BatteryPack Model
---------------------------------
Constructs a Series × Parallel cell matrix.

Series (S)   – cells are stacked; voltages ADD, capacity unchanged.
Parallel (P) – cells are in parallel; capacities ADD, voltage unchanged.

Supported configurations:
  12S1P  – 12 cells in series, single string
  12S4P  – 12 cells in series × 4 parallel strings
  24S2P  – 24 cells in series × 2 parallel strings
"""

from __future__ import annotations
from typing import List
from models.cell import BatteryCell


# Chemistry presets ─────────────────────────────────────────────────────
CHEMISTRY = {
    "Li-Ion": dict(nominal_voltage=3.70, max_voltage=4.20, min_voltage=2.80, resistance=0.050),
    "LFP":    dict(nominal_voltage=3.20, max_voltage=3.65, min_voltage=2.50, resistance=0.040),
    "NMC":    dict(nominal_voltage=3.65, max_voltage=4.20, min_voltage=2.75, resistance=0.045),
    "NiMH":   dict(nominal_voltage=1.20, max_voltage=1.45, min_voltage=0.90, resistance=0.030),
}


class BatteryPack:
    """
    S×P battery pack — a 2-D matrix of BatteryCell objects.

    Cell indexing:  cells[s][p]
        s = series position   (0 … S-1)
        p = parallel branch   (0 … P-1)

    Parameters
    ----------
    battery_type        : str   – chemistry preset key  (overrides V / R if given)
    series              : int   – number of series cells  (S)
    parallel            : int   – number of parallel branches  (P)
    nominal_voltage     : float – override cell nominal voltage (V)
    max_voltage         : float – override cell max voltage (V)
    min_voltage         : float – override cell min voltage (V)
    capacity            : float – cell capacity (Ah)
    resistance          : float – override cell internal resistance (Ω)
    ambient_temperature : float – starting / ambient temperature (°C)
    variability         : float – cell-to-cell spread (%)
    initial_soc         : float – pack starting SOC (0–1)
    """

    def __init__(
        self,
        battery_type: str = "Li-Ion",
        series: int = 12,
        parallel: int = 4,
        nominal_voltage: float = None,
        max_voltage: float = None,
        min_voltage: float = None,
        capacity: float = 3.0,
        resistance: float = None,
        ambient_temperature: float = 25.0,
        variability: float = 2.0,
        initial_soc: float = 1.0,
    ):
        self.S = series
        self.P = parallel
        self.ambient_temperature = ambient_temperature
        self.variability = variability

        # Resolve chemistry
        chem = CHEMISTRY.get(battery_type, CHEMISTRY["Li-Ion"])
        v_nom = nominal_voltage if nominal_voltage is not None else chem["nominal_voltage"]
        v_max = max_voltage     if max_voltage     is not None else chem["max_voltage"]
        v_min = min_voltage     if min_voltage     is not None else chem["min_voltage"]
        r_int = resistance      if resistance      is not None else chem["resistance"]

        self.cell_capacity  = capacity
        self.cell_vnom      = v_nom

        # Build S×P cell matrix  (Stage 3)
        self.cells: List[List[BatteryCell]] = [
            [
                BatteryCell(
                    nominal_voltage=v_nom,
                    max_voltage=v_max,
                    min_voltage=v_min,
                    capacity=capacity,
                    resistance=r_int,
                    temperature=ambient_temperature,
                    variability=variability,
                )
                for _ in range(parallel)
            ]
            for _ in range(series)
        ]

        # Apply initial SOC to all cells
        for row in self.cells:
            for cell in row:
                cell.soc = max(0.0, min(1.0, initial_soc))

    # ------------------------------------------------------------------
    # Stage 4 — Pack Parameters
    # ------------------------------------------------------------------
    @property
    def pack_voltage_ocv(self) -> float:
        """Nominal OCV: sum of series-string OCV values (using branch 0)."""
        return sum(self.cells[s][0].ocv() for s in range(self.S))

    @property
    def pack_capacity(self) -> float:
        """Total capacity = cell capacity × parallel branches (Ah)."""
        return self.cell_capacity * self.P

    @property
    def pack_energy(self) -> float:
        """Energy (Wh) = pack OCV × pack capacity."""
        return self.pack_voltage_ocv * self.pack_capacity

    # ------------------------------------------------------------------
    # Under-load pack voltage
    # ------------------------------------------------------------------
    def pack_voltage(self, pack_current: float) -> float:
        """
        Terminal voltage under load.
        Each parallel group sees  I_cell = I_pack / P.
        Pack voltage = sum of series groups.
        """
        cell_current = pack_current / self.P
        return sum(self.cells[s][0].terminal_voltage(cell_current) for s in range(self.S))

    # ------------------------------------------------------------------
    # Per-step update
    # ------------------------------------------------------------------
    def step(
        self,
        pack_current: float,
        dt: float,
        thermal_coefficient: float = 0.15,
        cooling_factor: float = 0.02,
    ) -> None:
        """Advance every cell in the pack by dt seconds."""
        cell_current = pack_current / self.P
        for row in self.cells:
            for cell in row:
                cell.step(
                    current=cell_current,
                    dt=dt,
                    thermal_coefficient=thermal_coefficient,
                    cooling_factor=cooling_factor,
                    ambient_temp=self.ambient_temperature,
                )

    # ------------------------------------------------------------------
    # Stage 9 — Pack Statistics
    # ------------------------------------------------------------------
    def statistics(self, pack_current: float) -> dict:
        """Return a snapshot of pack-level and cell-level statistics."""
        cell_current = pack_current / self.P
        all_cells    = [cell for row in self.cells for cell in row]

        voltages  = [self.cells[s][0].terminal_voltage(cell_current) for s in range(self.S)]
        socs      = [c.soc       for c in all_cells]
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
            "min_temp":         min(temps),
            "cell_voltages":    voltages,
            "cell_temps":       [c.temperature for c in all_cells],
        }

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------
    def summary(self) -> str:
        lines = [
            "=" * 44,
            f"  Battery Pack  {self.S}S{self.P}P",
            "=" * 44,
            f"  Series cells   : {self.S}",
            f"  Parallel cells : {self.P}",
            f"  Total cells    : {self.S * self.P}",
            f"  Pack Voltage   : {self.pack_voltage_ocv:.2f} V",
            f"  Pack Capacity  : {self.pack_capacity:.2f} Ah",
            f"  Pack Energy    : {self.pack_energy:.2f} Wh",
            f"  Ambient Temp   : {self.ambient_temperature:.1f} °C",
            f"  Variability    : ±{self.variability:.1f} %",
            "=" * 44,
        ]
        return "\n".join(lines)

    def __repr__(self) -> str:
        return (
            f"BatteryPack({self.S}S{self.P}P, "
            f"V={self.pack_voltage_ocv:.1f}V, "
            f"C={self.pack_capacity:.1f}Ah, "
            f"E={self.pack_energy:.0f}Wh)"
        )
