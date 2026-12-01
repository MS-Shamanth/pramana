"""Data types shared by sensors, perception, health checks, recording and replay.

All times are seconds on the session timeline: the laptop's monotonic clock minus the moment
the session (or recording) started.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import IntEnum
from typing import Any

import numpy as np

Vec3 = tuple[float, float, float]


class Status(IntEnum):
    """Health of one sensor. Higher values are worse."""

    OK = 0
    DEGRADED = 1
    FAILED = 2


@dataclass(slots=True)
class Health:
    sensor: str
    status: Status
    reasons: tuple[str, ...]
    since: float
    stats: dict[str, float | None]

    def to_record(self) -> dict[str, Any]:
        return {
            "k": "h",
            "sensor": self.sensor,
            "t": self.since,
            "status": self.status.name,
            "reasons": list(self.reasons),
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.name,
            "reasons": list(self.reasons),
            "since": self.since,
            "stats": jsonable(self.stats),
        }


@dataclass(slots=True)
class AudioChunk:
    start: int  # index of the first sample on the session timeline
    t: float  # time of the first sample
    samples: np.ndarray  # int16, mono

    @property
    def end(self) -> int:
        return self.start + len(self.samples)


@dataclass(slots=True)
class MotionSample:
    seq: int  # sample counter from the phone page
    t: float  # when the phone measured it (converted to the laptop clock)
    arrival: float  # when it reached the laptop
    tp: float  # phone clock reading, seconds
    accg: Vec3  # acceleration including gravity, m/s^2
    acc: Vec3 | None  # acceleration without gravity, m/s^2 (not every phone provides it)
    rot: Vec3 | None  # rotation rate alpha, beta, gamma in deg/s


def jsonable(value: Any) -> Any:
    """Convert numpy values and non-finite floats so the result is valid JSON."""
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    if isinstance(value, np.ndarray):
        return jsonable(value.tolist())
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        f = float(value)
        return f if math.isfinite(f) else None
    return value
