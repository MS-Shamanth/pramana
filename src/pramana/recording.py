"""Recording sessions to disk and reading them back for replay.

A session folder contains:

- ``meta.json``: settings, start time, counts and duration.
- ``video.bin`` and ``video.jsonl``: the exact JPEG bytes of every frame that perception saw, with
  its index, time, byte offset and length. Live perception runs on the decoded JPEG too, so a
  replay sees pixel-identical frames.
- ``audio.wav`` and ``audio.jsonl``: 16 kHz int16 audio and the start sample and time of each chunk.
- ``motion.jsonl``: phone samples with their measurement time, arrival time and phone clock.
- ``events.jsonl``: failure episodes, phone connections and notes.
- ``outputs.jsonl``: perception and health records produced live, for the replay comparison.

Raw recordings contain the participant's face and voice and stay in ``data/`` (never committed).
"""

from __future__ import annotations

import json
import queue
import re
import threading
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import numpy as np
import soundfile as sf

from .types import AudioChunk, MotionSample, jsonable

FORMAT_VERSION = 1


def _dumps(obj: dict) -> str:
    return json.dumps(jsonable(obj), separators=(",", ":"))


class SessionWriter:
    def __init__(self, sessions_dir: Path, name: str | None, meta: dict, sample_rate: int) -> None:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        safe = re.sub(r"[^A-Za-z0-9_-]+", "-", name or "").strip("-")[:40]
        self.dir = sessions_dir / (f"{stamp}-{safe}" if safe else stamp)
        self.dir.mkdir(parents=True, exist_ok=False)
        self.sample_rate = sample_rate
        self.meta = {
            "format": FORMAT_VERSION,
            "name": name,
            "started_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            **meta,
        }
        self.counts = {"frames": 0, "audio_samples": 0, "motion": 0, "events": 0, "outputs": 0}
        self.last_t = 0.0
        self._write_meta()
        self._queue: queue.Queue = queue.Queue()
        self._video = open(self.dir / "video.bin", "wb")
        self._video_index = open(self.dir / "video.jsonl", "w", encoding="utf-8")
        self._audio = sf.SoundFile(
            self.dir / "audio.wav", "w", samplerate=sample_rate, channels=1, subtype="PCM_16"
        )
        self._audio_index = open(self.dir / "audio.jsonl", "w", encoding="utf-8")
        self._motion = open(self.dir / "motion.jsonl", "w", encoding="utf-8")
        self._events = open(self.dir / "events.jsonl", "w", encoding="utf-8")
        self._outputs = open(self.dir / "outputs.jsonl", "w", encoding="utf-8")
        self._video_offset = 0
        self._wav_offset = 0
        self._thread = threading.Thread(target=self._run, name="recorder", daemon=True)
        self._thread.start()

    def _write_meta(self) -> None:
        meta = {**self.meta, "counts": self.counts, "duration_s": self.last_t}
        (self.dir / "meta.json").write_text(json.dumps(jsonable(meta), indent=2), encoding="utf-8")

    # Called from sensor threads: only enqueue, so capture is never blocked by disk writes.
    def add_frame(self, index: int, t: float, jpeg: bytes) -> None:
        self._queue.put(("frame", index, t, jpeg))

    def add_audio(self, chunk: AudioChunk) -> None:
        self._queue.put(("audio", chunk))

    def add_motion(self, s: MotionSample) -> None:
        self._queue.put(("motion", s))

    def add_event(self, t: float, type_: str, **data) -> None:
        self._queue.put(("event", {"t": t, "type": type_, **data}))

    def add_output(self, record: dict) -> None:
        self._queue.put(("output", record))

    def _run(self) -> None:
        while True:
            item = self._queue.get()
            if item is None:
                return
            kind = item[0]
            if kind == "frame":
                _, index, t, jpeg = item
                self._video.write(jpeg)
                line = {"i": index, "t": t, "o": self._video_offset, "n": len(jpeg)}
                self._video_index.write(_dumps(line) + "\n")
                self._video_offset += len(jpeg)
                self.counts["frames"] += 1
                self.last_t = max(self.last_t, t)
            elif kind == "audio":
                chunk: AudioChunk = item[1]
                self._audio.write(chunk.samples)
                line = {
                    "s": chunk.start,
                    "n": len(chunk.samples),
                    "t": chunk.t,
                    "w": self._wav_offset,
                }
                self._audio_index.write(_dumps(line) + "\n")
                self._wav_offset += len(chunk.samples)
                self.counts["audio_samples"] += len(chunk.samples)
                self.last_t = max(self.last_t, chunk.t + len(chunk.samples) / self.sample_rate)
            elif kind == "motion":
                s: MotionSample = item[1]
                line = {
                    "q": s.seq, "t": s.t, "a": s.arrival, "p": s.tp,
                    "g": s.accg, "l": s.acc, "r": s.rot,
                }  # fmt: skip
                self._motion.write(_dumps(line) + "\n")
                self.counts["motion"] += 1
                self.last_t = max(self.last_t, s.arrival)
            elif kind == "event":
                self._events.write(_dumps(item[1]) + "\n")
                self.counts["events"] += 1
            elif kind == "output":
                self._outputs.write(_dumps(item[1]) + "\n")
                self.counts["outputs"] += 1

    def close(self) -> Path:
        self._queue.put(None)
        self._thread.join()
        for f in (self._video, self._video_index, self._audio_index, self._motion):
            f.close()
        self._events.close()
        self._outputs.close()
        self._audio.close()
        self.meta["stopped_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        self._write_meta()
        return self.dir


def _read_jsonl(path: Path) -> Iterator[dict]:
    if not path.exists():
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


class SessionReader:
    def __init__(self, path: str | Path) -> None:
        self.dir = Path(path)
        meta_path = self.dir / "meta.json"
        if not meta_path.exists():
            raise FileNotFoundError(f"not a Pramana session folder: {self.dir}")
        self.meta = json.loads(meta_path.read_text(encoding="utf-8"))

    @property
    def duration(self) -> float:
        return float(self.meta.get("duration_s") or 0.0)

    def frames(self) -> Iterator[tuple[int, float, bytes]]:
        path = self.dir / "video.bin"
        if not path.exists():
            return
        with open(path, "rb") as video:
            for line in _read_jsonl(self.dir / "video.jsonl"):
                video.seek(line["o"])
                yield line["i"], line["t"], video.read(line["n"])

    def audio(self) -> Iterator[AudioChunk]:
        path = self.dir / "audio.wav"
        if not path.exists():
            return
        samples, _ = sf.read(path, dtype="int16", always_2d=False)
        samples = np.asarray(samples, dtype=np.int16)
        for line in _read_jsonl(self.dir / "audio.jsonl"):
            w, n = line["w"], line["n"]
            yield AudioChunk(line["s"], line["t"], samples[w : w + n].copy())

    def motion(self) -> Iterator[MotionSample]:
        for line in _read_jsonl(self.dir / "motion.jsonl"):
            yield MotionSample(
                seq=line["q"],
                t=line["t"],
                arrival=line["a"],
                tp=line["p"],
                accg=tuple(line["g"]),
                acc=tuple(line["l"]) if line["l"] is not None else None,
                rot=tuple(line["r"]) if line["r"] is not None else None,
            )

    def events(self) -> list[dict]:
        return list(_read_jsonl(self.dir / "events.jsonl"))

    def outputs(self) -> list[dict]:
        return list(_read_jsonl(self.dir / "outputs.jsonl"))


def list_sessions(sessions_dir: Path) -> list[Path]:
    if not sessions_dir.exists():
        return []
    return sorted(p for p in sessions_dir.iterdir() if (p / "meta.json").exists())
