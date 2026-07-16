"""
Stage 6.10 — Performance Metrics helpers
============================================
Small utilities for timing a callable and (best-effort) measuring its
peak memory usage, used by the validation framework to report
execution time and memory usage for each subsystem under test.
"""
from __future__ import annotations
import time, tracemalloc
from dataclasses import dataclass
from typing import Any, Callable, Tuple


@dataclass
class PerfResult:
    wall_time_s:   float
    peak_memory_kb: float
    result:         Any


def measure(fn: Callable, *args, **kwargs) -> PerfResult:
    tracemalloc.start()
    t0 = time.perf_counter()
    result = fn(*args, **kwargs)
    elapsed = time.perf_counter() - t0
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return PerfResult(wall_time_s=round(elapsed, 5), peak_memory_kb=round(peak / 1024, 2), result=result)
