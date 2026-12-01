"""Live capture from the webcam and the microphone."""

from __future__ import annotations

import logging
import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

import cv2
import numpy as np

from .config import AudioConfig, CameraConfig
from .timebase import now

log = logging.getLogger(__name__)

BACKENDS = {"dshow": cv2.CAP_DSHOW, "msmf": cv2.CAP_MSMF, "any": cv2.CAP_ANY}


class CameraSource:
    """Reads webcam frames on a thread and hands them on at the processing frame rate.

    ``on_frame(image, t)`` receives the raw BGR frame and its capture time (laptop clock). If the
    camera disappears, the source keeps trying to reopen it; the health check reports the gap.
    """

    def __init__(self, cfg: CameraConfig, on_frame: Callable[[np.ndarray, float], None]) -> None:
        self.cfg = cfg
        self.on_frame = on_frame
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.opened = False
        self.actual: dict[str, float] = {}

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="camera", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)

    def _open(self) -> cv2.VideoCapture | None:
        cfg = self.cfg
        cap = cv2.VideoCapture(cfg.index, BACKENDS[cfg.backend])
        if not cap.isOpened():
            cap.release()
            return None
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, cfg.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cfg.height)
        cap.set(cv2.CAP_PROP_FPS, cfg.capture_fps)
        self.actual = {
            "width": cap.get(cv2.CAP_PROP_FRAME_WIDTH),
            "height": cap.get(cv2.CAP_PROP_FRAME_HEIGHT),
            "fps": cap.get(cv2.CAP_PROP_FPS),
        }
        return cap

    def _run(self) -> None:
        period = 1.0 / self.cfg.process_fps
        slack = 0.5 / self.cfg.capture_fps
        while not self._stop.is_set():
            cap = self._open()
            if cap is None:
                self.opened = False
                log.warning("camera %s could not be opened; retrying", self.cfg.index)
                self._stop.wait(1.0)
                continue
            self.opened = True
            log.info("camera opened: %s", self.actual)
            last_emit = -1e9
            while not self._stop.is_set():
                ok, frame = cap.read()
                t = now()
                if not ok or frame is None:
                    log.warning("camera read failed; reopening")
                    break
                if t - last_emit >= period - slack:
                    last_emit = t
                    self.on_frame(frame, t)
            cap.release()
            self.opened = False


@dataclass
class InputChoice:
    index: int | None
    rate: int  # capture rate; converted to the processing rate by an integer factor
    channels: int
    description: str


def choose_microphone(cfg: AudioConfig) -> InputChoice:
    """Pick the microphone input.

    Windows (MME, DirectSound and WASAPI) applies the laptop's noise suppression, which on this
    hardware turns a quiet room into near-digital silence and removes non-speech sounds. The
    kernel-streaming (WDM-KS) path delivers the unprocessed microphone array, so it is preferred.
    """
    import sounddevice as sd

    devices = sd.query_devices()
    apis = sd.query_hostapis()

    def describe(i: int) -> str:
        return f"{devices[i]['name']} ({apis[devices[i]['hostapi']]['name']})"

    def usable_rate(d: dict) -> int:
        native = int(d["default_samplerate"])
        return native if native % cfg.sample_rate == 0 else cfg.sample_rate

    if cfg.device is not None:
        if isinstance(cfg.device, int) or str(cfg.device).isdigit():
            i = int(cfg.device)
        else:
            matches = [
                i for i, d in enumerate(devices)
                if str(cfg.device).lower() in d["name"].lower() and d["max_input_channels"] > 0
            ]  # fmt: skip
            if not matches:
                raise ValueError(f"no microphone matches {cfg.device!r}")
            i = matches[0]
        d = devices[i]
        return InputChoice(i, usable_rate(d), min(2, d["max_input_channels"]), describe(i))

    if cfg.prefer_raw:
        candidates = [
            i for i, d in enumerate(devices)
            if apis[d["hostapi"]]["name"] == "Windows WDM-KS"
            and "microphone" in d["name"].lower()
            and d["max_input_channels"] > 0
            and int(d["default_samplerate"]) % cfg.sample_rate == 0
            and int(d["default_samplerate"]) > cfg.sample_rate
        ]  # fmt: skip
        candidates.sort(key=lambda i: (not devices[i]["name"].startswith("Microphone Array 1"), i))
        for i in candidates:
            d = devices[i]
            rate, channels = int(d["default_samplerate"]), min(2, d["max_input_channels"])
            try:
                sd.check_input_settings(device=i, samplerate=rate, channels=channels, dtype="int16")
            except Exception:  # noqa: BLE001 - try the next candidate
                continue
            return InputChoice(i, rate, channels, describe(i) + ", unprocessed")
    default = sd.default.device[0]
    index = int(default) if default is not None and int(default) >= 0 else None
    name = sd.query_devices(kind="input")["name"]
    return InputChoice(index, cfg.sample_rate, 1, f"{name} (Windows default input)")


class Decimator:
    """Low-pass filters and keeps every n-th sample, continuously across chunk boundaries."""

    def __init__(self, factor: int, rate_in: int) -> None:
        from scipy.signal import firwin

        self.factor = factor
        self.taps = firwin(121, 0.45 * rate_in / factor, fs=rate_in)
        self.state = np.zeros(len(self.taps) - 1)
        self.consumed = 0

    def __call__(self, x: np.ndarray) -> np.ndarray:
        from scipy.signal import lfilter

        y, self.state = lfilter(self.taps, 1.0, x, zi=self.state)
        first = (-self.consumed) % self.factor
        self.consumed += len(x)
        return y[first :: self.factor]


class MicrophoneSource:
    """Captures audio and delivers 16 kHz mono int16 chunks.

    ``on_chunk(samples, start, t)`` receives each chunk, the stream index of its first sample and
    that sample's time. Times follow the sample clock, re-anchored if they drift from the laptop
    clock by more than 100 ms (for example after a buffer overflow).
    """

    def __init__(
        self, cfg: AudioConfig, on_chunk: Callable[[np.ndarray, int, float], None]
    ) -> None:
        self.cfg = cfg
        self.on_chunk = on_chunk
        self._queue: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self._stream = None
        self._thread: threading.Thread | None = None
        self.overflows = 0
        self.reanchors = 0
        self.device_name: str | None = None
        self.choice: InputChoice | None = None

    def start(self) -> None:
        import sounddevice as sd

        cfg = self.cfg
        self.choice = choose_microphone(cfg)
        factor = self.choice.rate // cfg.sample_rate
        self._decimate = Decimator(factor, self.choice.rate) if factor > 1 else None
        self._stream = sd.InputStream(
            samplerate=self.choice.rate,
            channels=self.choice.channels,
            dtype="int16",
            blocksize=cfg.chunk_samples * factor,
            device=self.choice.index,
            callback=self._callback,
        )
        self.device_name = self.choice.description
        self._thread = threading.Thread(target=self._run, name="microphone", daemon=True)
        self._thread.start()
        self._stream.start()
        log.info("microphone opened: %s at %d Hz", self.device_name, self.choice.rate)

    def stop(self) -> None:
        self._stop.set()
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
        self._queue.put(None)
        if self._thread:
            self._thread.join(timeout=3)

    def _callback(self, indata, frames, time_info, status) -> None:  # PortAudio thread
        self._queue.put((indata.copy(), now(), bool(status.input_overflow)))

    def _to_output(self, raw: np.ndarray) -> np.ndarray:
        """Mix channels to mono and convert to the processing rate as int16."""
        mono = raw.astype(np.float64).mean(axis=1) if raw.shape[1] > 1 else raw[:, 0]
        if self._decimate is not None:
            mono = self._decimate(np.asarray(mono, dtype=np.float64))
        return np.clip(np.round(mono), -32768, 32767).astype(np.int16)

    def _run(self) -> None:
        rate = self.cfg.sample_rate
        capture_rate = self.choice.rate if self.choice else rate
        count = 0
        anchor: float | None = None
        while not self._stop.is_set():
            item = self._queue.get()
            if item is None:
                return
            raw, received, overflow = item
            if overflow:
                self.overflows += 1
            samples = self._to_output(raw)
            measured_start = received - len(raw) / capture_rate
            if anchor is None or abs((anchor + count / rate) - measured_start) > 0.1:
                if anchor is not None:
                    self.reanchors += 1
                anchor = measured_start - count / rate
            self.on_chunk(samples, count, anchor + count / rate)
            count += len(samples)


def wait_until(predicate: Callable[[], bool], timeout_s: float) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return predicate()
