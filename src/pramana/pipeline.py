"""The processing path shared by live sessions and replays.

Each sensor stream goes through the same steps: failure injection, health check, perception.
The live runtime and the replay both call this class, so a recording replays through exactly
the code that processed it live.
"""

from __future__ import annotations

import heapq
import itertools
import threading
from collections import deque
from collections.abc import Callable

import numpy as np

from .config import Settings
from .failures import FailureInjector
from .health import CameraHealthMonitor, MicHealthMonitor, PhoneHealthMonitor
from .learn.models import load_models
from .perception.audio import AudioPerception
from .perception.motion import MotionPerception
from .perception.vision import VisionPerception
from .scene import SceneEngine
from .types import AudioChunk, Health, MotionSample, Status

SENSORS = ("camera", "microphone", "phone")


class Pipeline:
    def __init__(
        self,
        settings: Settings,
        vision: VisionPerception | None,
        audio: AudioPerception | None,
        injector: FailureInjector,
        sink: Callable[[dict], None] | None = None,
    ) -> None:
        self.settings = settings
        self.vision = vision
        self.audio = audio
        self.motion = MotionPerception(settings.motion)
        self.injector = injector
        self.sink = sink
        # Receives the audio the pipeline perceives (after failure injection); used live for
        # spoken questions. It only reads, so it cannot change any output.
        self.on_heard: Callable[[np.ndarray], None] | None = None
        # One lock per stream: the stream's worker and the timeout ticks never run at once.
        self.locks = {s: threading.RLock() for s in SENSORS}
        self._scene_lock = threading.Lock()
        learned = settings.paths.models / "scene" / "learned.json"
        # The microphone models were trained on the raw microphone array. The shared Windows
        # input (live --shared-mic) is noise-suppressed, so its sound features look different and
        # the trained models misread them (a silent room read as typing, Day 6): use the rules.
        skip = () if settings.audio.prefer_raw else ("microphone",)
        self.scene = SceneEngine(models=load_models(learned, skip) if learned.exists() else None)
        self.scene_models = "learned" if learned.exists() else "starting"
        self._delayed: list[tuple[float, int, MotionSample]] = []
        self._order = itertools.count()
        self.reset(restart_failures=False)  # keep a replay's failure schedule

    def reset(self, restart_failures: bool = True) -> None:
        """Fresh perception state and health monitors, as at the start of a session.

        With ``restart_failures`` (used when a live recording starts), failures that are switched
        on stay on but are re-timed on the new timeline.
        """
        h, s = self.settings.health, self.settings
        with self.locks["camera"], self.locks["microphone"], self.locks["phone"]:
            self.camera_health = CameraHealthMonitor(h.camera, s.camera.process_fps)
            self.mic_health = MicHealthMonitor(h.mic, s.audio.sample_rate)
            self.phone_health = PhoneHealthMonitor(h.phone, s.motion.expected_hz)
            if self.vision:
                self.vision.reset()
            if self.audio:
                self.audio.reset()
            self.motion.reset()
            if restart_failures:
                self.injector.reset()
            self._delayed.clear()
            self.latest: dict[str, dict | None] = {"vision": None, "audio": None, "motion": None}
            with self._scene_lock:
                self.scene.reset()
                self.history: deque[dict] = deque(maxlen=240)  # 2 minutes at 0.5 s

    def _emit(self, record: dict | None) -> None:
        if record is None:
            return
        if record.get("k") in ("v", "a", "m"):
            with self._scene_lock:
                self.scene.add(record)
        if self.sink is not None:
            self.sink(record)

    def _emit_health(self, health: Health | None) -> None:
        if health is not None:
            self._emit(health.to_record())

    # ----- streams ------------------------------------------------------------------------
    def on_frame(self, image: np.ndarray, t: float, index: int) -> np.ndarray | None:
        """Process one camera frame. Returns the frame as perceived (after injected failures)."""
        with self.locks["camera"]:
            perceived = self.injector.frame(image, t, index)
            if perceived is None:
                return None
            self._emit_health(self.camera_health.update(perceived, t))
            if self.vision is not None:
                record = self.vision.process(perceived, t, index)
                self.latest["vision"] = record
                self._emit(record)
            return perceived

    def on_audio(self, chunk: AudioChunk) -> None:
        with self.locks["microphone"]:
            perceived = self.injector.audio(chunk)
            if perceived is None:
                return
            if self.on_heard is not None:
                self.on_heard(perceived.samples)
            self._emit_health(self.mic_health.update(perceived))
            if self.audio is not None:
                for record in self.audio.process(perceived):
                    self.latest["audio"] = record
                    self._emit(record)

    def on_motion(self, sample: MotionSample) -> None:
        with self.locks["phone"]:
            perceived = self.injector.motion(sample)
            if perceived is None:
                return
            if perceived.arrival > sample.arrival:  # injected delay: deliver later, from tick()
                heapq.heappush(self._delayed, (perceived.arrival, next(self._order), perceived))
                return
            self._deliver_motion(perceived)

    def _deliver_motion(self, s: MotionSample) -> None:
        self._emit_health(self.phone_health.update(s))
        for record in self.motion.process(s):
            self.phone_health.set_carried(record.get("carried"))
            self.latest["motion"] = record
            self._emit(record)

    def on_phone_connection(self, connected: bool, t: float) -> None:
        with self.locks["phone"]:
            self._emit_health(self.phone_health.set_connected(connected, t))

    def tick(self, t: float) -> None:
        """Check for streams that went quiet, and release delayed motion samples that are due."""
        with self.locks["camera"]:
            self._emit_health(self.camera_health.tick(t))
        with self.locks["microphone"]:
            self._emit_health(self.mic_health.tick(t))
        with self.locks["phone"]:
            while self._delayed and self._delayed[0][0] <= t:
                self._deliver_motion(heapq.heappop(self._delayed)[2])
            self._emit_health(self.phone_health.tick(t))
        monitors = {"camera": self.camera_health, "microphone": self.mic_health,
                    "phone": self.phone_health}  # fmt: skip

        def health_at(step_t: float) -> dict[str, Status]:
            """Each sensor's health at a step's own time (identical live and in replay).

            Takes no sensor lock: the stream workers hold a sensor lock while they wait for the
            scene lock, so taking one here, under the scene lock, could deadlock.
            """
            return {sensor: m.status_at(step_t) for sensor, m in monitors.items()}

        with self._scene_lock:
            records = self.scene.maybe_update(t, health_at)
            details = dict(self.scene.details)
            for record in records:
                if record["k"] == "s":
                    statuses = health_at(record["t"])
                    detail = details.get(record["t"], {})
                    self.history.append(
                        {
                            "t": record["t"],
                            "health": {s: st.name for s, st in statuses.items()},
                            "facts": {
                                k: {
                                    "status": f["st"],
                                    "value": f["v"],
                                    "p": f["p"],
                                    **detail.get(k, {}),
                                }  # fmt: skip
                                for k, f in record["facts"].items()
                            },
                        }
                    )
        for record in records:
            if self.sink is not None:
                self.sink(record)

    def history_points(self) -> list[dict]:
        """The last two minutes of sensor health and fact status (for the dashboard timeline)."""
        with self._scene_lock:
            return list(self.history)

    def scene_snapshot(self) -> dict:
        with self._scene_lock:
            return self.scene.snapshot()

    def health(self) -> dict[str, Health]:
        result = {}
        for sensor, monitor in (
            ("camera", self.camera_health),
            ("microphone", self.mic_health),
            ("phone", self.phone_health),
        ):
            with self.locks[sensor]:
                result[sensor] = monitor.current()
        return result
