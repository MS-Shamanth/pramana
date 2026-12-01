"""Cut sample streams into overlapping windows on a fixed grid.

Window boundaries depend only on sample indices (audio) or sample times (motion), never on
when data happened to arrive, so live runs and replays produce exactly the same windows.
"""

from __future__ import annotations

import math

import numpy as np

from ..types import MotionSample


class AudioWindower:
    """Yields windows of ``window`` samples that end at multiples of ``hop`` samples.

    A gap in the stream (missing samples) restarts the buffer: no window ever spans missing audio.
    """

    def __init__(self, window: int, hop: int) -> None:
        if window <= 0 or hop <= 0:
            raise ValueError("window and hop must be positive")
        self.window = window
        self.hop = hop
        self._buf = np.zeros(0, dtype=np.int16)
        self._buf_start = 0  # stream index of _buf[0]
        self._next_end = window

    def _grid_ceil(self, index: int) -> int:
        return -(-index // self.hop) * self.hop

    def push(self, start: int, samples: np.ndarray) -> list[tuple[int, np.ndarray]]:
        """Add a chunk starting at stream index ``start``; return completed (end, window) pairs."""
        buf_end = self._buf_start + len(self._buf)
        if start == buf_end:
            self._buf = np.concatenate([self._buf, samples])
        elif start > buf_end or start < self._buf_start:
            # Gap (or a restarted stream): start over so no window covers missing samples.
            self._buf = samples.copy()
            self._buf_start = start
            self._next_end = max(self._next_end, self._grid_ceil(start + self.window))
        else:
            # Overlapping chunk: keep only the part after what we already have.
            self._buf = np.concatenate([self._buf, samples[buf_end - start :]])

        windows: list[tuple[int, np.ndarray]] = []
        buf_end = self._buf_start + len(self._buf)
        while self._next_end <= buf_end:
            first = self._next_end - self.window - self._buf_start
            if first >= 0:
                windows.append((self._next_end, self._buf[first : first + self.window].copy()))
            self._next_end += self.hop

        keep_from = self._next_end - self.window
        if keep_from > self._buf_start:
            cut = min(keep_from - self._buf_start, len(self._buf))
            self._buf = self._buf[cut:]
            self._buf_start += cut
        return windows


class MotionWindower:
    """Groups motion samples into windows of ``window_s`` seconds ending every ``hop_s`` seconds.

    A window is complete once a sample at or after its end time arrives (samples arrive in time
    order over the WebSocket). Windows with fewer than ``min_samples`` samples are skipped.
    """

    def __init__(self, window_s: float, hop_s: float, min_samples: int) -> None:
        self.window = window_s
        self.hop = hop_s
        self.min_samples = min_samples
        self._samples: list[MotionSample] = []
        self._next_end = window_s

    def push(self, s: MotionSample) -> list[tuple[float, list[MotionSample]]]:
        windows: list[tuple[float, list[MotionSample]]] = []
        while self._next_end <= s.t:
            if not self._samples:
                # Nothing buffered (start of stream or after a gap): jump the grid forward.
                end = math.ceil(s.t / self.hop) * self.hop
                self._next_end = max(self._next_end, end if end > s.t else end + self.hop)
                break
            lo = self._next_end - self.window
            current = sorted((x for x in self._samples if lo <= x.t < self._next_end), key=_time)
            if len(current) >= self.min_samples:
                windows.append((self._next_end, current))
            self._next_end += self.hop
            lo = self._next_end - self.window
            self._samples = [x for x in self._samples if x.t >= lo]
        if s.t >= self._next_end - self.window:
            self._samples.append(s)
        return windows


def _time(s: MotionSample) -> float:
    return s.t
