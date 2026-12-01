import cv2
import numpy as np
import pytest

from pramana.types import MotionSample


@pytest.fixture
def scene():
    """A function returning a realistic-looking frame: large-scale structure plus sensor noise."""
    rng = np.random.default_rng(42)
    base = rng.integers(30, 220, (12, 16, 3)).astype(np.uint8)
    base = cv2.resize(base, (640, 480), interpolation=cv2.INTER_CUBIC).astype(np.float32)
    edges = np.zeros((480, 640, 3), np.float32)
    edges[::40, :, :] = 60  # some sharp lines, so blur is measurable
    edges[:, ::40, :] = 60

    def make(i: int) -> np.ndarray:
        noise = np.random.default_rng(i).normal(0, 3, base.shape)
        return np.clip(base + edges + noise, 0, 255).astype(np.uint8)

    return make


def walking_samples(t0: float, seconds: float, hz: float = 60.0, step_hz: float = 1.8):
    """Phone in a pocket while walking: periodic vertical acceleration on top of gravity."""
    out = []
    n = int(seconds * hz)
    rng = np.random.default_rng(1)
    for k in range(n):
        t = t0 + k / hz
        bounce = 3.0 * np.sin(2 * np.pi * step_hz * t)
        lin = (0.3 * rng.normal(), bounce + 0.3 * rng.normal(), 0.3 * rng.normal())
        accg = (lin[0], 9.81 + lin[1], lin[2])
        rot = tuple(float(x) for x in rng.normal(0, 20, 3))
        out.append(MotionSample(k, t, t + 0.05, t, accg, lin, rot))
    return out


def still_samples(t0: float, seconds: float, hz: float = 60.0, flat: bool = True, seq0: int = 0):
    """Phone lying on a table (flat) or still in a pocket (upright), with sensor noise only."""
    out = []
    n = int(seconds * hz)
    rng = np.random.default_rng(2)
    for k in range(n):
        t = t0 + k / hz
        lin = tuple(float(x) for x in rng.normal(0, 0.01, 3))
        accg = (lin[0], lin[1], 9.81 + lin[2]) if flat else (lin[0], 9.81 + lin[1], lin[2])
        rot = tuple(float(x) for x in rng.normal(0, 0.1, 3))
        out.append(MotionSample(seq0 + k, t, t + 0.05, t, accg, lin, rot))
    return out
