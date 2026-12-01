"""Motion data from the phone page: clock synchronisation and sample decoding."""

from __future__ import annotations

import math
import threading
from collections import deque
from collections.abc import Callable

from .types import MotionSample


class ClockSync:
    """Estimates the offset between the phone's clock and the laptop's clock (NTP-style).

    The laptop sends its time t0; the phone replies with its own time tp; the reply arrives at t2.
    Assuming equal delays both ways, offset = tp - (t0 + t2) / 2, accurate to half the round trip.
    The exchange with the shortest round trip among recent ones is used.
    """

    def __init__(self, keep: int = 30) -> None:
        self._exchanges: deque[tuple[float, float]] = deque(maxlen=keep)
        self.offset: float | None = None
        self.rtt: float | None = None

    @property
    def ready(self) -> bool:
        return self.offset is not None

    def add(self, t0: float, tp: float, t2: float) -> None:
        rtt = t2 - t0
        if not (0.0 <= rtt <= 2.0) or not math.isfinite(tp):
            return
        self._exchanges.append((rtt, tp - (t0 + t2) / 2))
        self.rtt, self.offset = min(self._exchanges)

    def to_laptop(self, tp: float) -> float:
        if self.offset is None:
            raise RuntimeError("clock not synchronised yet")
        return tp - self.offset


def _vec(row: list, start: int) -> tuple[float, float, float] | None:
    values = row[start : start + 3]
    if len(values) < 3 or any(v is None for v in values):
        return None
    return (float(values[0]), float(values[1]), float(values[2]))


class PhoneHub:
    """Tracks the connected phone and converts its motion batches into MotionSamples.

    A batch is ``{"type": "motion", "s": [[seq, tp_ms, gx, gy, gz, ax, ay, az, ra, rb, rg], ...]}``
    where g is acceleration including gravity, a is acceleration without gravity (may be null) and
    r is the rotation rate in deg/s (may be null). Times are converted to the laptop clock.
    """

    def __init__(
        self,
        on_samples: Callable[[list[MotionSample]], None],
        on_connection: Callable[[bool, float], None],
    ) -> None:
        self.on_samples = on_samples
        self.on_connection = on_connection
        self._lock = threading.Lock()
        self._connection = 0
        self.connected = False
        self.clock = ClockSync()
        self.device: dict = {}
        self.received = 0
        self.dropped_unsynced = 0
        self.sequence_gaps = 0
        self._last_seq: int | None = None
        self._last_t = -math.inf

    def connect(self, t: float) -> int:
        with self._lock:
            self._connection += 1
            self.connected = True
            self.clock = ClockSync()
            self.device = {}
            self._last_seq = None
            self._last_t = -math.inf
            connection = self._connection
        self.on_connection(True, t)
        return connection

    def disconnect(self, connection: int, t: float) -> None:
        with self._lock:
            if connection != self._connection or not self.connected:
                return  # an older connection that was already replaced
            self.connected = False
        self.on_connection(False, t)

    def is_current(self, connection: int) -> bool:
        return connection == self._connection and self.connected

    def on_hello(self, connection: int, info: dict) -> None:
        if self.is_current(connection):
            self.device = {k: info.get(k) for k in ("ua", "secure", "screen")}

    def on_diag(self, connection: int, info: dict) -> dict | None:
        """Store the page's sensor diagnostics; return them if they changed (for logging)."""
        if not self.is_current(connection):
            return None
        keys = ("secure", "deviceMotionEvent", "requestPermission", "requestResult", "permissions",
                "generic", "source", "wake", "visibility")  # fmt: skip
        summary = {k: info.get(k) for k in keys}
        summary["receiving"] = bool(info.get("emitted"))
        summary["motion_events"] = info.get("motionEvents")
        summary["empty_motion_events"] = info.get("emptyMotionEvents")
        summary["generic_readings"] = info.get("genericReadings")
        changed = {k: v for k, v in summary.items() if not k.endswith(("events", "readings"))}
        previous = self.device.get("diag")
        self.device["diag"] = summary
        if previous is None or {k: previous.get(k) for k in changed} != changed:
            return summary
        return None

    def on_pong(self, connection: int, t0: float, tp_ms: float, t2: float) -> None:
        if self.is_current(connection):
            self.clock.add(float(t0), float(tp_ms) / 1000.0, t2)

    def on_motion(self, connection: int, message: dict, arrival: float) -> None:
        if not self.is_current(connection):
            return
        rows = message.get("s") or []
        if not self.clock.ready:
            self.dropped_unsynced += len(rows)
            return
        samples = []
        for row in rows:
            if not isinstance(row, list) or len(row) < 5:
                continue
            seq = int(row[0])
            tp = float(row[1]) / 1000.0
            accg = _vec(row, 2)
            if accg is None:
                continue
            if self._last_seq is not None and seq != self._last_seq + 1:
                self.sequence_gaps += 1
            self._last_seq = seq
            # Phone time -> laptop time, kept strictly increasing (the offset estimate can move by
            # a few milliseconds when a faster round trip is measured).
            t = max(self.clock.to_laptop(tp), self._last_t + 1e-4)
            self._last_t = t
            samples.append(
                MotionSample(
                    seq=seq,
                    t=t,
                    arrival=arrival,
                    tp=tp,
                    accg=accg,
                    acc=_vec(row, 5),
                    rot=_vec(row, 8),
                )  # fmt: skip
            )
        self.received += len(samples)
        if samples:
            self.on_samples(samples)

    def info(self) -> dict:
        return {
            "connected": self.connected,
            "clock_offset_ms": None if self.clock.offset is None else self.clock.offset * 1000,
            "round_trip_ms": None if self.clock.rtt is None else self.clock.rtt * 1000,
            "received": self.received,
            "sequence_gaps": self.sequence_gaps,
            "device": self.device,
        }
