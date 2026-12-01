"""One clock for every sensor stream."""

import time


def now() -> float:
    """Seconds on the laptop's high-resolution monotonic clock (QueryPerformanceCounter)."""
    return time.perf_counter()
