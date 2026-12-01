"""Replay a recorded session through the same pipeline that processed it live."""

from __future__ import annotations

import heapq
import itertools
from collections.abc import Callable, Iterator
from pathlib import Path

from .config import Settings
from .failures import Episode, FailureInjector, episodes_from_events
from .imaging import decode_jpeg
from .perception.audio import AudioPerception
from .perception.vision import VisionPerception
from .pipeline import Pipeline
from .recording import SessionReader


def replay_session(
    session: str | Path,
    settings: Settings | None = None,
    *,
    vision: VisionPerception | None = None,
    audio: AudioPerception | None = None,
    use_vision: bool = True,
    use_audio: bool = True,
    episodes: list[Episode] | None = None,
    on_progress: Callable[[float, float], None] | None = None,
) -> list[dict]:
    """Return the perception and health records produced by replaying ``session``.

    By default the failure episodes recorded with the session are applied again. Pass
    ``episodes`` to inject a different set (used by the experiments). Models can be passed in to
    reuse them across several replays; they are reset first.
    """
    settings = settings or Settings()
    reader = SessionReader(session)
    if episodes is None:
        episodes = episodes_from_events(reader.events())
    if use_vision and vision is None:
        vision = VisionPerception(settings.vision, settings.paths.models)
        vision.warmup(settings.camera.height, settings.camera.width)
    if use_audio and audio is None:
        audio = AudioPerception(settings.audio)
        audio.warmup()

    records: list[dict] = []
    pipeline = Pipeline(
        settings,
        vision if use_vision else None,
        audio if use_audio else None,
        FailureInjector([Episode.from_dict(e.to_dict()) for e in episodes]),
        sink=records.append,
    )

    rate = settings.audio.sample_rate
    order = itertools.count()

    def frames() -> Iterator[tuple]:
        for index, t, jpeg in reader.frames():
            yield (t, next(order), "frame", (index, t, jpeg))

    def audio_chunks() -> Iterator[tuple]:
        for chunk in reader.audio():
            # A chunk becomes available once its last sample has been captured.
            yield (chunk.t + len(chunk.samples) / rate, next(order), "audio", chunk)

    def motion() -> Iterator[tuple]:
        for s in reader.motion():
            yield (s.arrival, next(order), "motion", s)

    def connections() -> Iterator[tuple]:
        for e in reader.events():
            if e["type"] in ("phone_connected", "phone_disconnected"):
                yield (e["t"], next(order), "connection", e["type"] == "phone_connected")

    duration = reader.duration
    tick_s = settings.tick_s

    def ticks() -> Iterator[tuple]:
        for k in itertools.count(1):
            t = k * tick_s
            if t > duration + tick_s:
                return
            yield (t, next(order), "tick", t)

    stream = heapq.merge(connections(), frames(), audio_chunks(), motion(), ticks())
    for key, _, kind, payload in stream:
        if kind == "frame":
            index, t, jpeg = payload
            pipeline.on_frame(decode_jpeg(jpeg), t, index)
        elif kind == "audio":
            pipeline.on_audio(payload)
        elif kind == "motion":
            pipeline.on_motion(payload)
        elif kind == "connection":
            pipeline.on_phone_connection(payload, key)
        elif kind == "tick":
            pipeline.tick(payload)
            if on_progress is not None:
                on_progress(payload, duration)
    return records
