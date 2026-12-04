"""Motion features from the phone's accelerometer and gyroscope.

The phone measures its own movement, which is the movement of whoever carries it. These features
describe the carrier (still, moving, walking) and whether the phone seems to be carried at all.
The movement labels here are simple rules for live display; trained classifiers replace them once
labelled recordings exist.
"""

from __future__ import annotations

import math
from collections import deque

import numpy as np
from scipy.signal import find_peaks

from ..config import MotionConfig
from ..types import MotionSample
from .windows import MotionWindower

RESAMPLE_HZ = 50.0


def motion_features(samples: list[MotionSample]) -> dict:
    """Features of one window of motion samples (already sorted by time)."""
    t = np.array([s.t for s in samples])
    g = np.array([s.accg for s in samples], dtype=float)
    has_linear = all(s.acc is not None for s in samples)
    linear = np.array([s.acc for s in samples], dtype=float) if has_linear else g - g.mean(axis=0)
    has_rotation = all(s.rot is not None for s in samples)
    rotation = np.array([s.rot for s in samples], dtype=float) if has_rotation else None

    g_mag = np.linalg.norm(g, axis=1)
    lin_mag = np.linalg.norm(linear, axis=1)
    span = float(t[-1] - t[0])

    gravity = g.mean(axis=0)
    gravity_norm = float(np.linalg.norm(gravity))
    tilt = None  # angle between gravity and the screen's normal: 0 = lying flat, 90 = upright
    if gravity_norm > 1e-6:
        tilt = math.degrees(math.acos(min(1.0, abs(gravity[2]) / gravity_norm)))
    half = len(samples) // 2
    tilt_change = None
    if half >= 2:
        first, second = g[:half].mean(axis=0), g[half:].mean(axis=0)
        denom = np.linalg.norm(first) * np.linalg.norm(second)
        if denom > 1e-6:
            tilt_change = math.degrees(math.acos(float(np.clip(first @ second / denom, -1.0, 1.0))))

    # Periodicity: walking gives a strong rhythm in the acceleration magnitude at 1.2-2.8 Hz.
    step_hz, rhythm, steps = None, 0.0, 0
    if span >= 1.0:
        tt = np.arange(t[0], t[-1], 1.0 / RESAMPLE_HZ)
        y = np.interp(tt, t, g_mag)
        y = y - y.mean()
        spectrum = np.abs(np.fft.rfft(y * np.hanning(len(y)), n=512)) ** 2
        freqs = np.fft.rfftfreq(512, 1.0 / RESAMPLE_HZ)
        band = (freqs >= 0.6) & (freqs <= 3.5)
        total = spectrum[freqs >= 0.3].sum()
        if total > 0 and band.any():
            step_hz = float(freqs[band][np.argmax(spectrum[band])])
            rhythm = float(spectrum[band].sum() / total)
        peaks, _ = find_peaks(y, height=1.0, distance=int(0.3 * RESAMPLE_HZ))
        steps = int(len(peaks))

    lin_rms = float(np.sqrt(np.mean(lin_mag**2)))
    rot_rms = float(np.sqrt(np.mean(np.sum(rotation**2, axis=1)))) if rotation is not None else None

    if steps >= 2 and step_hz is not None and 1.2 <= step_hz <= 2.8 and lin_rms > 0.8:
        movement = "walking"
    elif lin_rms > 0.25 or (rot_rms is not None and rot_rms > 25.0):
        movement = "moving"
    else:
        movement = "still"

    return {
        "n": len(samples),
        "rate_hz": (len(samples) - 1) / span if span > 0 else None,
        "lin_rms": lin_rms,
        "lin_std": float(lin_mag.std()),
        "lin_max": float(lin_mag.max()),
        "g_mean": float(g_mag.mean()),
        "g_std": float(g_mag.std()),
        "rot_rms": rot_rms,
        "tilt_deg": tilt,
        "tilt_change_deg": tilt_change,
        "step_hz": step_hz,
        "rhythm": rhythm,
        "steps": steps,
        "linear_from_phone": has_linear,
        "movement": movement,
    }


class CarriedDetector:
    """Guesses whether the phone is being carried, from a longer history of windows.

    A phone lying on a table is flat and nearly still for a while; a phone in a trouser pocket
    is far from flat. The first thresholds (std 0.05 m/s², rotation 0.8 °/s, 20 s) never fired
    in the recorded sessions: typing on the same table shakes a flat phone to a linear std of
    about 0.08 m/s² (s2, s3). In a pocket the tilt stayed above 35° in every window, so flatness
    carries the decision and the shaking limits are looser.
    """

    UNTOUCHED_LIN_STD = 0.3  # m/s², typing on the table stays well below
    UNTOUCHED_ROT_RMS = 5.0  # °/s
    FLAT_DEG = 15.0

    def __init__(self, history_s: float) -> None:
        self.history_s = history_s
        self._windows: deque[tuple[float, bool]] = deque()

    def update(self, t: float, f: dict) -> bool | None:
        untouched = (
            f["lin_std"] < self.UNTOUCHED_LIN_STD
            and (f["rot_rms"] is None or f["rot_rms"] < self.UNTOUCHED_ROT_RMS)
            and f["tilt_deg"] is not None
            and f["tilt_deg"] < self.FLAT_DEG
        )
        self._windows.append((t, untouched))
        while self._windows and self._windows[0][0] < t - self.history_s:
            self._windows.popleft()
        if t - self._windows[0][0] < self.history_s * 0.9:
            return None  # not enough history yet
        return not all(u for _, u in self._windows)


class MotionPerception:
    """Computes motion features every 0.5 seconds over 2-second windows."""

    def __init__(self, cfg: MotionConfig) -> None:
        self.cfg = cfg
        self.reset()

    def reset(self) -> None:
        cfg = self.cfg
        min_samples = int(cfg.min_fraction * cfg.expected_hz * cfg.window_s)
        self.windower = MotionWindower(cfg.window_s, cfg.hop_s, min_samples)
        self.carried = CarriedDetector(cfg.carried_history_s)

    def process(self, s: MotionSample) -> list[dict]:
        records = []
        for end, window in self.windower.push(s):
            f = motion_features(window)
            f["carried"] = self.carried.update(end, f)
            records.append({"k": "m", "t": end, **f})
        return records
