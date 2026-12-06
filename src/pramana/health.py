"""Sensor health: for each sensor, is it working (OK), degraded or failed, and why.

Every check is computed from the signal itself (brightness, image structure, frame differences,
sound level, sample rate, timing), so it works the same way on live data and on recordings.
"""

from __future__ import annotations

import math
import threading
from collections import deque

import cv2
import numpy as np

from .config import CameraHealthConfig, MicHealthConfig, PhoneHealthConfig
from .types import AudioChunk, Health, MotionSample, Status

INT16_FULL_SCALE = 32768.0


def _timeout_time(last: float | None, timeout_s: float, t: float) -> float:
    """When a stream that last delivered at ``last`` timed out (no later than ``t``)."""
    if last is None or t - last <= timeout_s:
        return t
    return last + timeout_s


class Debouncer:
    """Reports a new level only after the raw level has held for several updates in a row.

    Getting worse needs ``raise_after`` updates; getting better needs ``lower_after`` updates,
    so a sensor that flickers between states is not reported as healthy too early.
    """

    def __init__(self, raise_after: int, lower_after: int) -> None:
        self.raise_after = raise_after
        self.lower_after = lower_after
        self.level = Status.OK
        self._history: deque[Status] = deque(maxlen=max(raise_after, lower_after))

    def update(self, raw: Status) -> Status:
        self._history.append(raw)
        recent = list(self._history)
        if len(recent) >= self.raise_after:
            sustained = min(recent[-self.raise_after :])
            if sustained > self.level:
                self.level = Status(sustained)
        if len(recent) >= self.lower_after:
            worst = max(recent[-self.lower_after :])
            if worst < self.level:
                self.level = Status(worst)
        return self.level


class _Monitor:
    """Shared bookkeeping: debounced status, timeout handling and change detection."""

    sensor = "sensor"

    def __init__(self, raise_after: int, lower_after: int) -> None:
        self._debounce = Debouncer(raise_after, lower_after)
        self._reasons: dict[Status, tuple[str, ...]] = {s: () for s in Status}
        self._forced: str | None = None  # a timeout or disconnection overrides the signal checks
        self._status = Status.OK
        self._status_reasons: tuple[str, ...] = ()
        self._since = 0.0
        self.stats: dict[str, float | None] = {}
        # (time, status) of recent changes, so the status at a past moment can be looked up:
        # the scene engine uses the health at each step's own time, which is the same in a live
        # run and its replay, rather than the health at the moment the step is computed.
        self._changes: deque[tuple[float, Status]] = deque([(-math.inf, Status.OK)], maxlen=64)
        # Guards only _changes, and nothing else is ever locked while it is held, so the scene
        # engine can read it from any thread without lock-order deadlocks.
        self._changes_lock = threading.Lock()

    def status_at(self, t: float) -> Status:
        with self._changes_lock:
            changes = list(self._changes)
        status = changes[0][1]
        for t_change, s in changes:
            if t_change > t:
                break
            status = s
        return status

    def _evaluate(self, raw: Status, reasons: tuple[str, ...], t: float) -> Health | None:
        self._reasons[raw] = reasons
        level = self._debounce.update(raw)
        return self._publish(level, t)

    def _publish(self, level: Status, t: float) -> Health | None:
        if self._forced is not None:
            status, reasons = Status.FAILED, (self._forced,)
        else:
            status, reasons = level, (self._reasons[level] if level != Status.OK else ())
        changed = status != self._status
        self._status, self._status_reasons = status, reasons
        if changed:
            self._since = t
            with self._changes_lock:
                self._changes.append((t, status))
            return self.current()
        return None

    def current(self) -> Health:
        return Health(
            self.sensor, self._status, self._status_reasons, self._since, dict(self.stats)
        )


class CameraHealthMonitor(_Monitor):
    """Detects a dark, covered, frozen, blurred or stalled camera."""

    sensor = "camera"

    def __init__(self, cfg: CameraHealthConfig, target_fps: float) -> None:
        super().__init__(cfg.raise_after, cfg.lower_after)
        self.cfg = cfg
        self.target_fps = target_fps
        self._prev_small: np.ndarray | None = None
        self._last_t: float | None = None
        self._first_t: float | None = None
        self._frozen_since: float | None = None
        self._frame_times: deque[float] = deque()
        self._healthy_sharpness: deque[float] = deque(maxlen=150)

    def update(self, image: np.ndarray, t: float) -> Health | None:
        cfg = self.cfg
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
        small = cv2.resize(gray, (320, 240), interpolation=cv2.INTER_AREA)
        thumb = cv2.resize(small, (16, 12), interpolation=cv2.INTER_AREA)
        mean = float(small.mean())
        thumb_std = float(thumb.std())  # large-scale structure; sensor noise averages out
        # Sharpness: strength of the strongest edges (95th percentile of the Laplacian after a
        # light blur), divided by the image contrast so that dimming alone does not look blurred.
        smooth = cv2.GaussianBlur(small.astype(np.float32), (0, 0), 0.7)
        laplacian = np.abs(cv2.Laplacian(smooth, cv2.CV_32F)).ravel()
        k = int(0.95 * laplacian.size)
        edges = float(np.partition(laplacian, k)[k])
        sharpness = edges / max(float(small.std()), 1.0)

        diff = None
        if self._prev_small is not None:
            diff = float(np.abs(small.astype(np.int16) - self._prev_small.astype(np.int16)).mean())
            if diff == 0.0:
                if self._frozen_since is None:
                    self._frozen_since = self._last_t
            else:
                self._frozen_since = None
        frozen_for = t - self._frozen_since if self._frozen_since is not None else 0.0

        self._frame_times.append(t)
        while self._frame_times and self._frame_times[0] < t - 2.0:
            self._frame_times.popleft()
        if self._first_t is None:
            self._first_t = t
        fps = None
        if t - self._first_t >= 2.0 and len(self._frame_times) >= 2:
            fps = (len(self._frame_times) - 1) / max(t - self._frame_times[0], 1e-6)

        baseline = (
            float(np.median(self._healthy_sharpness))
            if len(self._healthy_sharpness) >= 15
            else None
        )

        failed: list[str] = []
        if thumb_std < cfg.blocked_std:
            failed.append("blocked")
        if mean < cfg.dark_mean:
            failed.append("dark")
        if not failed and frozen_for >= cfg.frozen_s:
            failed.append("frozen")
        degraded: list[str] = []
        if not failed:
            if mean < cfg.dim_mean:
                degraded.append("dim")
            if thumb_std < cfg.low_contrast_std:
                degraded.append("low_contrast")
            if baseline is not None and sharpness < cfg.blur_ratio * baseline:
                degraded.append("blurred")
            if (baseline is not None and sharpness > cfg.noise_ratio * baseline
                    and diff is not None and diff >= cfg.noise_min_diff):  # fmt: skip
                degraded.append("noisy")
            if fps is not None and fps < cfg.low_fps_ratio * self.target_fps:
                degraded.append("low_fps")

        if failed:
            raw, reasons = Status.FAILED, tuple(failed)
        elif degraded:
            raw, reasons = Status.DEGRADED, tuple(degraded)
        else:
            raw, reasons = Status.OK, ()
            self._healthy_sharpness.append(sharpness)

        self._prev_small = small
        self._last_t = t
        self._forced = None  # a frame arrived, so any "no frames" timeout is over
        self.stats = {
            "brightness": mean,
            "structure": thumb_std,
            "sharpness": sharpness,
            "sharpness_baseline": baseline,
            "frame_diff": diff,
            "frozen_s": frozen_for,
            "fps": fps,
        }
        return self._evaluate(raw, reasons, t)

    def tick(self, t: float) -> Health | None:
        last = self._last_t
        if last is None or t - last > self.cfg.timeout_s:
            if last is not None or t > self.cfg.timeout_s:
                self._forced = "no_frames"
        # A timeout is dated when it became true (last frame + timeout), not when a tick noticed
        # it, so a live run and its replay agree on it.
        return self._publish(self._debounce.level, _timeout_time(last, self.cfg.timeout_s, t))


class MicHealthMonitor(_Monitor):
    """Detects a silent (muted), clipping, noisy or stalled microphone."""

    sensor = "microphone"

    def __init__(self, cfg: MicHealthConfig, sample_rate: int) -> None:
        super().__init__(cfg.raise_after, cfg.lower_after)
        self.cfg = cfg
        self.rate = sample_rate
        self._levels: deque[tuple[float, float]] = deque()  # (time, level in dBFS), last 5 s
        self._clips: deque[tuple[float, int, int]] = deque()  # (time, clipped, samples), last 1 s
        self._silent_since: float | None = None
        self._healthy_floor: deque[float] = deque(maxlen=200)
        self._last_end: float | None = None

    def update(self, chunk: AudioChunk) -> Health | None:
        cfg = self.cfg
        x = chunk.samples.astype(np.float32)
        n = len(x)
        t_end = chunk.t + n / self.rate
        rms = float(np.sqrt(np.mean(x * x))) if n else 0.0
        level = 20.0 * math.log10(rms / INT16_FULL_SCALE) if rms > 0 else -120.0
        clipped = int(np.count_nonzero(np.abs(x) >= 32700))

        self._levels.append((t_end, level))
        while self._levels and self._levels[0][0] < t_end - cfg.floor_window_s:
            self._levels.popleft()
        self._clips.append((t_end, clipped, n))
        while self._clips and self._clips[0][0] < t_end - 1.0:
            self._clips.popleft()

        if level < cfg.silent_dbfs:
            if self._silent_since is None:
                self._silent_since = chunk.t
        else:
            self._silent_since = None
        silent_for = t_end - self._silent_since if self._silent_since is not None else 0.0

        floor = float(np.percentile([lv for _, lv in self._levels], 10))
        total = sum(c[2] for c in self._clips)
        clip_fraction = sum(c[1] for c in self._clips) / total if total else 0.0
        healthy = float(np.median(self._healthy_floor)) if len(self._healthy_floor) >= 40 else None

        if silent_for >= cfg.silent_s:
            raw, reasons = Status.FAILED, ("silent",)
        else:
            degraded = []
            if clip_fraction > cfg.clip_fraction:
                degraded.append("clipping")
            reference = max(healthy, cfg.noisy_reference_min_dbfs) if healthy is not None else None
            if floor > cfg.noisy_floor_dbfs or (
                reference is not None and floor > reference + cfg.noisy_margin_db
            ):
                degraded.append("noisy")
            raw = Status.DEGRADED if degraded else Status.OK
            reasons = tuple(degraded)
            if raw == Status.OK and silent_for == 0.0:
                self._healthy_floor.append(floor)

        self._last_end = t_end
        self._forced = None
        self.stats = {
            "level_dbfs": level,
            "noise_floor_dbfs": floor,
            "healthy_floor_dbfs": healthy,
            "clipped_fraction": clip_fraction,
            "silent_s": silent_for,
        }
        return self._evaluate(raw, reasons, chunk.t)

    def tick(self, t: float) -> Health | None:
        last = self._last_end
        if last is None or t - last > self.cfg.timeout_s:
            if last is not None or t > self.cfg.timeout_s:
                self._forced = "no_audio"
        return self._publish(self._debounce.level, _timeout_time(last, self.cfg.timeout_s, t))


class PhoneHealthMonitor(_Monitor):
    """Detects a disconnected, silent, stuck, slow or delayed phone motion stream."""

    sensor = "phone"

    def __init__(self, cfg: PhoneHealthConfig, expected_hz: float) -> None:
        super().__init__(cfg.raise_after, cfg.lower_after)
        self.cfg = cfg
        self.expected_hz = expected_hz
        self._connected = False
        self._connected_at: float | None = None
        self._forced = "disconnected"
        self._status, self._status_reasons = Status.FAILED, ("disconnected",)
        self._changes = deque([(-math.inf, Status.FAILED)], maxlen=64)
        self._times: deque[float] = deque()  # sample times in the last 2 s
        self._lags: deque[tuple[float, float]] = deque()  # (time, arrival lag) in the last 1 s
        self._last_values: tuple | None = None
        self._same_count = 0
        self._last_arrival: float | None = None
        self._carried: bool | None = None

    def set_connected(self, connected: bool, t: float) -> Health | None:
        self._connected = connected
        self._connected_at = t if connected else None
        self._last_arrival = t if connected else self._last_arrival
        self._times.clear()
        self._lags.clear()
        self._forced = None if connected else "disconnected"
        return self._publish(self._debounce.level, t)

    def set_carried(self, carried: bool | None) -> None:
        self._carried = carried

    def update(self, s: MotionSample) -> Health | None:
        cfg = self.cfg
        values = (s.accg, s.acc, s.rot)
        if values == self._last_values:
            self._same_count += 1
        else:
            self._same_count = 0
        self._last_values = values

        self._times.append(s.t)
        while self._times and self._times[0] < s.t - 2.0:
            self._times.popleft()
        self._lags.append((s.t, s.arrival - s.t))
        while self._lags and self._lags[0][0] < s.t - 1.0:
            self._lags.popleft()

        connected_for = s.arrival - self._connected_at if self._connected_at is not None else 0.0
        rate = len(self._times) / 2.0 if connected_for >= 2.5 else None
        lag = float(np.median([lag for _, lag in self._lags]))
        magnitude = (
            math.sqrt(sum(v * v for v in s.accg)) if all(map(math.isfinite, s.accg)) else math.inf
        )

        if self._same_count + 1 >= cfg.stuck_samples:
            raw, reasons = Status.FAILED, ("stuck",)
        else:
            degraded = []
            if not math.isfinite(magnitude) or magnitude > cfg.max_accel:
                degraded.append("bad_values")
            if rate is not None and rate < cfg.low_rate_ratio * self.expected_hz:
                degraded.append("low_rate")
            if lag > cfg.delayed_s:
                degraded.append("delayed")
            if self._carried is False:
                degraded.append("not_carried")
            raw = Status.DEGRADED if degraded else Status.OK
            reasons = tuple(degraded)

        self._last_arrival = s.arrival
        if self._connected:
            self._forced = None
        self.stats = {"rate_hz": rate, "lag_s": lag, "accel_magnitude": magnitude}
        return self._evaluate(raw, reasons, s.t)

    def tick(self, t: float) -> Health | None:
        if not self._connected:
            self._forced = "disconnected"
        elif self._last_arrival is None or t - self._last_arrival > self.cfg.timeout_s:
            self._forced = "no_data"
        when = _timeout_time(self._last_arrival, self.cfg.timeout_s, t) if self._connected else t
        return self._publish(self._debounce.level, when)
