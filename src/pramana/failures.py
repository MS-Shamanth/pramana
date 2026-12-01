"""Failure injection: break a sensor on purpose, identically in live runs and in replays.

A failure episode applies to every item of one sensor stream whose timestamp lies in
[t_start, t_end). In a live run, a start or stop request takes effect at the next item of that
stream, and that item's timestamp is stored, so replaying the recorded episodes reproduces the
same effect on exactly the same frames, audio chunks and motion samples.
"""

from __future__ import annotations

import math
import threading
from collections.abc import Callable
from dataclasses import dataclass, field, replace

import cv2
import numpy as np

from .types import AudioChunk, MotionSample

FAILURE_KINDS: dict[str, tuple[str, ...]] = {
    "camera": ("blackout", "freeze", "blur", "dim", "noise", "dropout"),
    "microphone": ("silence", "noise", "clip", "dropout"),
    "phone": ("dropout", "freeze", "noise", "delay"),
}


@dataclass
class Episode:
    sensor: str
    kind: str
    t_start: float
    t_end: float = math.inf
    params: dict = field(default_factory=dict)

    def covers(self, t: float) -> bool:
        return self.t_start <= t < self.t_end

    def to_dict(self) -> dict:
        return {
            "sensor": self.sensor,
            "kind": self.kind,
            "t_start": self.t_start,
            "t_end": None if math.isinf(self.t_end) else self.t_end,
            "params": self.params,
        }

    @classmethod
    def from_dict(cls, d: dict) -> Episode:
        t_end = d.get("t_end")
        return cls(
            d["sensor"],
            d["kind"],
            float(d["t_start"]),
            math.inf if t_end is None else float(t_end),
            dict(d.get("params") or {}),
        )


def episodes_from_events(events: list[dict]) -> list[Episode]:
    """Rebuild failure episodes from a recording's event log."""
    episodes: list[Episode] = []
    open_by_sensor: dict[str, Episode] = {}
    for e in events:
        if e.get("type") == "failure_start":
            ep = Episode(
                e["sensor"], e["kind"], float(e["t"]), math.inf, dict(e.get("params") or {})
            )
            episodes.append(ep)
            open_by_sensor[e["sensor"]] = ep
        elif e.get("type") == "failure_end" and e["sensor"] in open_by_sensor:
            open_by_sensor.pop(e["sensor"]).t_end = float(e["t"])
    return episodes


class FailureInjector:
    def __init__(
        self,
        episodes: list[Episode] | None = None,
        seed: int = 0,
        on_change: Callable[[str, Episode], None] | None = None,
    ) -> None:
        for ep in episodes or []:
            if ep.sensor not in FAILURE_KINDS or ep.kind not in FAILURE_KINDS[ep.sensor]:
                raise ValueError(f"unknown failure {ep.sensor}/{ep.kind}")
        self.episodes: list[Episode] = list(episodes or [])
        self.seed = seed
        self.on_change = on_change
        self._pending: dict[str, tuple[str, str, dict] | tuple[str]] = {}
        self._lock = threading.Lock()
        self._last_good_frame: np.ndarray | None = None
        self._frozen_frame: np.ndarray | None = None
        self._last_good_motion: MotionSample | None = None

    # ----- live control -------------------------------------------------------------------
    def request_start(self, sensor: str, kind: str, params: dict | None = None) -> None:
        if sensor not in FAILURE_KINDS or kind not in FAILURE_KINDS[sensor]:
            raise ValueError(f"unknown failure {sensor}/{kind}")
        with self._lock:
            self._pending[sensor] = ("start", kind, dict(params or {}))

    def request_stop(self, sensor: str) -> None:
        with self._lock:
            self._pending[sensor] = ("stop",)

    def reset(self) -> None:
        """Start a new timeline. Failures that were on stay on, from the next item onwards."""
        with self._lock:
            for ep in self.episodes:
                if math.isinf(ep.t_end) and ep.sensor not in self._pending:
                    self._pending[ep.sensor] = ("start", ep.kind, dict(ep.params))
            self.episodes = []
        self._last_good_frame = self._frozen_frame = self._last_good_motion = None

    def active_kinds(self) -> dict[str, str | None]:
        """Failure currently switched on for each sensor (for the dashboard)."""
        with self._lock:
            state = {s: None for s in FAILURE_KINDS}
            for ep in self.episodes:
                if math.isinf(ep.t_end):
                    state[ep.sensor] = ep.kind
            for sensor, request in self._pending.items():
                state[sensor] = request[1] if request[0] == "start" else None
        return state

    def _resolve(self, sensor: str, t: float) -> None:
        with self._lock:
            request = self._pending.pop(sensor, None)
        if request is None:
            return
        for ep in self.episodes:
            if ep.sensor == sensor and math.isinf(ep.t_end) and ep.t_start <= t:
                ep.t_end = t
                if self.on_change:
                    self.on_change("failure_end", ep)
        if request[0] == "start":
            _, kind, params = request
            ep = Episode(sensor, kind, t, math.inf, params)
            self.episodes.append(ep)
            if self.on_change:
                self.on_change("failure_start", ep)

    def active(self, sensor: str, t: float) -> Episode | None:
        if self._pending:
            self._resolve(sensor, t)
        for ep in reversed(self.episodes):
            if ep.sensor == sensor and ep.covers(t):
                return ep
        return None

    def _rng(self, *key: int) -> np.random.Generator:
        return np.random.default_rng([self.seed, *key])

    # ----- effects ------------------------------------------------------------------------
    def frame(self, image: np.ndarray, t: float, index: int) -> np.ndarray | None:
        ep = self.active("camera", t)
        if ep is None:
            self._last_good_frame = image
            self._frozen_frame = None
            return image
        kind = ep.kind
        if kind == "dropout":
            return None
        if kind == "blackout":
            return np.zeros_like(image)
        if kind == "freeze":
            if self._frozen_frame is None:
                base = self._last_good_frame if self._last_good_frame is not None else image
                self._frozen_frame = base.copy()
            return self._frozen_frame.copy()
        if kind == "blur":
            return cv2.GaussianBlur(image, (0, 0), float(ep.params.get("sigma", 8.0)))
        noise = self._rng(0, index).normal(0.0, 1.0, image.shape)
        if kind == "dim":
            scale = float(ep.params.get("scale", 0.3))
            return np.clip(image * scale + 2.0 * noise, 0, 255).astype(np.uint8)
        if kind == "noise":
            sigma = float(ep.params.get("sigma", 35.0))
            return np.clip(image + sigma * noise, 0, 255).astype(np.uint8)
        raise ValueError(kind)

    def audio(self, chunk: AudioChunk) -> AudioChunk | None:
        ep = self.active("microphone", chunk.t)
        if ep is None:
            return chunk
        kind = ep.kind
        if kind == "dropout":
            return None
        if kind == "silence":
            samples = np.zeros_like(chunk.samples)
        elif kind == "noise":
            rms = 10 ** (float(ep.params.get("dbfs", -20.0)) / 20) * 32768
            noise = self._rng(1, chunk.start).normal(0.0, rms, len(chunk.samples))
            samples = np.clip(chunk.samples + noise, -32768, 32767).astype(np.int16)
        elif kind == "clip":
            # Overdriven input: +60 dB pushes even a quiet room's noise into hard clipping.
            gain = float(ep.params.get("gain", 1000.0))
            samples = np.clip(chunk.samples.astype(np.float32) * gain, -32768, 32767)
            samples = samples.astype(np.int16)
        else:
            raise ValueError(kind)
        return AudioChunk(chunk.start, chunk.t, samples)

    def motion(self, s: MotionSample) -> MotionSample | None:
        ep = self.active("phone", s.t)
        if ep is None:
            self._last_good_motion = s
            return s
        kind = ep.kind
        if kind == "dropout":
            return None
        if kind == "freeze":
            last = self._last_good_motion or s
            return replace(s, accg=last.accg, acc=last.acc, rot=last.rot)
        if kind == "noise":
            rng = self._rng(2, s.seq)
            accel_sigma = float(ep.params.get("accel_sigma", 2.0))
            rot_sigma = float(ep.params.get("rot_sigma", 30.0))

            def jitter(v, sigma):
                return (
                    None
                    if v is None
                    else tuple(float(x) for x in np.add(v, rng.normal(0, sigma, 3)))
                )

            return replace(
                s,
                accg=jitter(s.accg, accel_sigma),
                acc=jitter(s.acc, accel_sigma),
                rot=jitter(s.rot, rot_sigma),
            )
        if kind == "delay":
            return replace(s, arrival=s.arrival + float(ep.params.get("seconds", 1.5)))
        raise ValueError(kind)
