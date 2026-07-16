"""
Stage 3.5 — Balancing Controller
==================================
Orchestrates the full cell-balancing pipeline:

    VoltageMonitor  →  ImbalanceDetector  →  PassiveBalancer

Responsibilities:
    1. Accept per-tick cell voltage readings from the simulator.
    2. Pass them through the detector to decide if balancing is needed.
    3. If so, invoke the passive balancer to bleed high cells.
    4. Return a BalancingAction record for the logger.

Stage 3.6: The simulator calls controller.step() once per tick.
Stage 3.10: All tunable parameters surface here as constructor args.

Configuration (Stage 3.10):
    enabled            : bool   master on/off switch
    balance_threshold_v: float  V     ΔV trigger (e.g. 0.050 = 50 mV)
    balancing_current_a: float  A     per-cell bleed current
    check_interval_s   : float  s     minimum time between detector checks
"""

from __future__ import annotations
from typing import List, Optional

from balancing.detector         import VoltageMonitor, ImbalanceDetector, VoltageSnapshot
from balancing.passive_balancer import PassiveBalancer, BalancingAction


class BalancingController:
    """
    Parameters
    ----------
    enabled              : bool   master switch
    balance_threshold_v  : float  V   ΔV trigger
    balancing_current_a  : float  A   bypass current per cell
    check_interval_s     : float  s   detector check cadence
    max_cells_at_once    : int        hardware channel limit
    series_count         : int        pack S (passed to monitor)
    """

    def __init__(
        self,
        series_count:         int   = 12,
        enabled:              bool  = True,
        balance_threshold_v:  float = 0.050,
        balancing_current_a:  float = 0.20,
        check_interval_s:     float = 5.0,
        max_cells_at_once:    int   = 4,
    ):
        self.enabled   = enabled
        self.threshold = balance_threshold_v

        # Sub-components
        self.monitor  = VoltageMonitor(series_count)
        self.detector = ImbalanceDetector(
            balance_threshold_v = balance_threshold_v,
            check_interval_s    = check_interval_s,
        )
        self.balancer = PassiveBalancer(
            balancing_current_a = balancing_current_a,
            max_cells_at_once   = max_cells_at_once,
        )

        # Action history (for logger / visualizer)
        self._actions:     List[BalancingAction] = []
        self._last_action: Optional[BalancingAction] = None

    # ------------------------------------------------------------------
    def step(
        self,
        time_s:        float,
        cell_voltages: List[float],   # one per series position (branch-averaged)
        pack_cells,                   # pack.cells[s][p]
        dt:            float,
    ) -> BalancingAction:
        """
        One full controller cycle.

        Stage 3.6 — called from Simulator.run() once per tick.

        Parameters
        ----------
        time_s        : simulation clock
        cell_voltages : per-series average terminal voltages
        pack_cells    : pack.cells  (mutated in place by balancer)
        dt            : time step (s)

        Returns
        -------
        BalancingAction  (active=False if balancing not needed/disabled)
        """
        # 1. Monitor
        snap = self.monitor.update(time_s, cell_voltages)

        # 2. Detect
        if not self.enabled:
            action = BalancingAction(time_s=time_s, active=False,
                                     delta_v_before=snap.delta_v)
            self._record(action, snap)
            return action

        needs_balance = self.detector.check(snap)

        # 3. Balance
        if needs_balance:
            action = self.balancer.balance_step(
                snap       = snap,
                pack_cells = pack_cells,
                dt         = dt,
                threshold  = self.threshold,
                time_s     = time_s,
            )
        else:
            action = BalancingAction(time_s=time_s, active=False,
                                     delta_v_before=snap.delta_v)

        self._record(action, snap)
        return action

    # ------------------------------------------------------------------
    def _record(self, action: BalancingAction, snap: VoltageSnapshot) -> None:
        action.delta_v_before = snap.delta_v
        self._actions.append(action)
        self._last_action = action

    # ------------------------------------------------------------------
    @property
    def actions(self) -> List[BalancingAction]:
        return self._actions

    @property
    def last_action(self) -> Optional[BalancingAction]:
        return self._last_action

    def balancing_active_flags(self) -> List[bool]:
        return [a.active for a in self._actions]

    def delta_v_series(self) -> List[float]:
        return [a.delta_v_before for a in self._actions]

    def reset(self) -> None:
        self.monitor.reset()
        self.detector.reset()
        self.balancer.reset()
        self._actions.clear()
        self._last_action = None

    # ------------------------------------------------------------------
    def performance_report(self) -> str:
        """Stage 3.9 — performance evaluation."""
        if not self._actions:
            return "No balancing data."

        dv_series = self.delta_v_series()
        active    = [a for a in self._actions if a.active]
        dv_start  = dv_series[0]    if dv_series else 0
        dv_end    = dv_series[-1]   if dv_series else 0
        dv_max    = max(dv_series)  if dv_series else 0
        dv_avg    = sum(dv_series) / len(dv_series) if dv_series else 0

        targeted  = sum(len(a.targeted_cells) for a in active)
        t_start   = next((a.time_s for a in self._actions if a.active), None)
        t_end     = self._actions[-1].time_s if self._actions else 0

        lines = [
            "  ── Balancing Performance Report ─────────────────",
            f"  Initial ΔV          : {dv_start*1000:.1f} mV",
            f"  Final   ΔV          : {dv_end*1000:.1f} mV",
            f"  ΔV reduction        : {(dv_start-dv_end)*1000:.1f} mV  "
              f"({(1-dv_end/max(dv_start,1e-9))*100:.1f}% improvement)",
            f"  Max ΔV observed     : {dv_max*1000:.1f} mV",
            f"  Mean ΔV             : {dv_avg*1000:.1f} mV",
            f"  Balancing ticks     : {len(active)}",
            f"  Total cell-bleed ops: {targeted}",
            f"  Energy wasted       : {self.balancer.total_energy_j:.3f} J "
              f"({self.balancer.total_energy_j/3600:.5f} Wh)",
            f"  Charge bled total   : {self.balancer.total_charge_ah:.5f} Ah",
            "  ──────────────────────────────────────────────────",
        ]
        if t_start is not None:
            lines.insert(5, f"  Balancing started   : t={t_start:.0f} s")
        return "\n".join(lines)
