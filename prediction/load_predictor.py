"""
Load Predictor
================
Lightweight short-horizon current-demand forecaster used by the
predictive thermal controller and the digital twin. Uses a rolling
linear-trend (least-squares) fit over the recent window — enough to
anticipate a ramp without the cost/complexity of a full time-series model.
"""
from __future__ import annotations
from collections import deque
from typing import Deque, List, Tuple


class LoadPredictor:
    def __init__(self, window_size: int = 20):
        self.window_size = window_size
        self._t: Deque[float] = deque(maxlen=window_size)
        self._i: Deque[float] = deque(maxlen=window_size)

    def update(self, time_s: float, current_a: float) -> None:
        self._t.append(time_s)
        self._i.append(current_a)

    def _fit(self) -> Tuple[float, float]:
        """Returns (slope, intercept) of I(t) via least squares."""
        n = len(self._t)
        if n < 2:
            last = self._i[-1] if self._i else 0.0
            return 0.0, last
        tm = sum(self._t) / n
        im = sum(self._i) / n
        num = sum((t - tm) * (i - im) for t, i in zip(self._t, self._i))
        den = sum((t - tm) ** 2 for t in self._t) or 1e-9
        slope = num / den
        intercept = im - slope * tm
        return slope, intercept

    def predict(self, horizon_s: float) -> float:
        """Predicted current at `horizon_s` seconds into the future."""
        if not self._t:
            return 0.0
        slope, intercept = self._fit()
        future_t = self._t[-1] + horizon_s
        return slope * future_t + intercept

    def moving_average(self) -> float:
        return sum(self._i) / len(self._i) if self._i else 0.0

    def reset(self) -> None:
        self._t.clear(); self._i.clear()
