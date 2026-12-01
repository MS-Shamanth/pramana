"""The live runtime: sensor threads, the shared pipeline, recording and the dashboard state."""

from __future__ import annotations

import logging
import queue
import threading
from dataclasses import replace

import cv2
import numpy as np

from . import agent
from .config import Settings
from .failures import FAILURE_KINDS, Episode, FailureInjector
from .imaging import encode_jpeg, jpeg_roundtrip
from .phone import PhoneHub
from .pipeline import SENSORS, Pipeline
from .recording import SessionWriter
from .sensors import CameraSource, MicrophoneSource
from .timebase import now
from .types import AudioChunk, MotionSample, jsonable
from .voice import VoiceInput

log = logging.getLogger(__name__)


# COCO keypoint pairs that make up a stick figure (the same drawing as the dashboard's replay).
BONES = ((0, 1), (0, 2), (1, 3), (2, 4), (5, 6), (5, 7), (7, 9), (6, 8), (8, 10), (5, 11), (6, 12),
         (11, 12), (11, 13), (13, 15), (12, 14), (14, 16))  # fmt: skip
BOX_BGR = (205, 205, 205)  # a quiet off-white box
BONE_BGR = (138, 195, 76)  # the dashboard's "observed" green, #4cc38a
JOINT_BGR = (237, 237, 237)


def draw_people(image: np.ndarray, result) -> np.ndarray:
    """Draw detected people for the preview: a thin box, a track label and the pose skeleton."""
    boxes = result.boxes
    if boxes is None or not len(boxes):
        return image
    xyxy = boxes.xyxy.cpu().numpy().astype(int)
    ids = boxes.id.cpu().numpy().astype(int) if boxes.id is not None else None
    kps = result.keypoints
    kp_xy = kps.xy.cpu().numpy() if kps is not None and len(kps) else None
    kp_conf = kps.conf.cpu().numpy() if kps is not None and kps.conf is not None else None
    overlay = image.copy()
    for j, (x1, y1, x2, y2) in enumerate(xyxy):
        cv2.rectangle(overlay, (x1, y1), (x2, y2), BOX_BGR, 1, cv2.LINE_AA)
        label = f"person {ids[j]}" if ids is not None else "person"
        cv2.putText(overlay, label, (x1 + 8, y1 + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.45, BOX_BGR, 1,
                    cv2.LINE_AA)  # fmt: skip
        if kp_xy is None or kp_conf is None:
            continue
        pts = kp_xy[j]
        ok = kp_conf[j] > 0.5
        for a, b in BONES:
            if ok[a] and ok[b]:
                pa, pb = tuple(map(int, pts[a])), tuple(map(int, pts[b]))
                cv2.line(overlay, pa, pb, BONE_BGR, 2, cv2.LINE_AA)
        for k in range(len(pts)):
            if ok[k]:
                cv2.circle(overlay, tuple(map(int, pts[k])), 3, JOINT_BGR, -1, cv2.LINE_AA)
    return cv2.addWeighted(overlay, 0.9, image, 0.1, 0)


class LiveRuntime:
    """Runs the three live sensor streams through the pipeline.

    Timeline: every timestamp passed to the pipeline is seconds since ``t0``. Starting a recording
    restarts the timeline and resets all processing state, so the recorded session can be
    replayed from scratch with identical results.
    """

    def __init__(
        self,
        settings: Settings,
        *,
        camera: bool = True,
        microphone: bool = True,
        phone: bool = True,
    ) -> None:
        self.settings = settings
        self.enabled = {"camera": camera, "microphone": microphone, "phone": phone}
        self.vision = self.audio = None
        if camera:
            from .perception.vision import VisionPerception

            self.vision = VisionPerception(settings.vision, settings.paths.models)
            self.vision.warmup(settings.camera.height, settings.camera.width)
        if microphone:
            from .perception.audio import AudioPerception

            self.audio = AudioPerception(settings.audio)
            self.audio.warmup()
        self.injector = FailureInjector(on_change=self._on_failure_change)
        self.pipeline = Pipeline(settings, self.vision, self.audio, self.injector, self._on_record)
        self.voice: VoiceInput | None = None
        if microphone:
            self.voice = VoiceInput()  # Whisper loads on the first spoken question
            self.pipeline.on_heard = self.voice.feed
        self.t0 = now()
        self.writer: SessionWriter | None = None
        self._frame_index = 0
        self._audio_origin: int | None = None
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._frame_queue: queue.Queue = queue.Queue(maxsize=2)
        self._audio_queue: queue.Queue = queue.Queue()
        self._motion_queue: queue.Queue = queue.Queue()
        self.frames_dropped = 0
        self.preview_clients = 0
        self._preview: bytes | None = None
        self._preview_lock = threading.Lock()
        self.phone_url: str | None = None
        self.current_step: dict | None = None  # the guided-recording step running now
        # A timeout tick and a timeline restart never interleave: without this, a tick computed
        # just before a recording starts (on the old timeline) could run just after it, jumping
        # the scene engine and the timeouts minutes ahead on the new timeline (seen in s1).
        self._timeline_lock = threading.Lock()

        self.camera = CameraSource(settings.camera, self._enqueue_frame) if camera else None
        self.microphone = (
            MicrophoneSource(settings.audio, self._enqueue_audio) if microphone else None
        )
        self.phone = PhoneHub(self._enqueue_motion, self._on_phone_connection) if phone else None

    # ----- lifecycle ----------------------------------------------------------------------
    def start(self) -> None:
        workers = [("ticks", self._tick_loop)]
        if self.camera:
            workers.append(("vision", self._vision_loop))
        if self.microphone:
            workers.append(("audio", self._audio_loop))
        if self.phone:
            workers.append(("motion", self._motion_loop))
        for name, target in workers:
            thread = threading.Thread(target=target, name=name, daemon=True)
            thread.start()
            self._threads.append(thread)
        if self.camera:
            self.camera.start()
        if self.microphone:
            self.microphone.start()

    def stop(self) -> None:
        if self.writer is not None:
            self.stop_recording()
        self._stop.set()
        if self.camera:
            self.camera.stop()
        if self.microphone:
            self.microphone.stop()
        for thread in self._threads:
            thread.join(timeout=3)

    def _rel(self, t_abs: float) -> float:
        return t_abs - self.t0

    # ----- sensor callbacks (sensor threads) ------------------------------------------------
    def _enqueue_frame(self, image: np.ndarray, t_abs: float) -> None:
        try:
            self._frame_queue.put_nowait((image, t_abs))
        except queue.Full:
            # Perception is behind: drop the oldest frame so the view stays current.
            try:
                self._frame_queue.get_nowait()
                self.frames_dropped += 1
            except queue.Empty:
                pass
            self._frame_queue.put_nowait((image, t_abs))

    def _enqueue_audio(self, samples: np.ndarray, start_abs: int, t_abs: float) -> None:
        self._audio_queue.put((samples, start_abs, t_abs))

    def _enqueue_motion(self, samples: list[MotionSample]) -> None:
        for s in samples:
            self._motion_queue.put(s)

    def _on_phone_connection(self, connected: bool, t_abs: float) -> None:
        with self.pipeline.locks["phone"]:
            t = max(self._rel(t_abs), 0.0)
            if self.writer:
                self.writer.add_event(t, "phone_connected" if connected else "phone_disconnected")
            self.pipeline.on_phone_connection(connected, t)
        log.info("phone %s", "connected" if connected else "disconnected")

    # ----- workers ----------------------------------------------------------------------
    def _vision_loop(self) -> None:
        quality = self.settings.camera.jpeg_quality
        while not self._stop.is_set():
            try:
                image, t_abs = self._frame_queue.get(timeout=0.2)
            except queue.Empty:
                continue
            with self.pipeline.locks["camera"]:
                t = self._rel(t_abs)
                if t < 0:
                    continue  # captured before the timeline restarted
                decoded, jpeg = jpeg_roundtrip(image, quality)
                index = self._frame_index
                self._frame_index += 1
                if self.writer:
                    self.writer.add_frame(index, t, jpeg)
                perceived = self.pipeline.on_frame(decoded, t, index)
            if self.preview_clients > 0:
                self._update_preview(perceived)

    def _audio_loop(self) -> None:
        while not self._stop.is_set():
            try:
                samples, start_abs, t_abs = self._audio_queue.get(timeout=0.2)
            except queue.Empty:
                continue
            with self.pipeline.locks["microphone"]:
                t = self._rel(t_abs)
                if t < 0:
                    continue
                if self._audio_origin is None:
                    self._audio_origin = start_abs
                chunk = AudioChunk(start_abs - self._audio_origin, t, samples)
                if self.writer:
                    self.writer.add_audio(chunk)
                self.pipeline.on_audio(chunk)

    def _motion_loop(self) -> None:
        while not self._stop.is_set():
            try:
                s = self._motion_queue.get(timeout=0.2)
            except queue.Empty:
                continue
            with self.pipeline.locks["phone"]:
                local = replace(s, t=self._rel(s.t), arrival=self._rel(s.arrival))
                if local.t < 0:
                    continue
                if self.writer:
                    self.writer.add_motion(local)
                self.pipeline.on_motion(local)

    def _tick_loop(self) -> None:
        while not self._stop.wait(self.settings.tick_s):
            with self._timeline_lock:  # the time is read and used on the same timeline
                self.pipeline.tick(self._rel(now()))

    # ----- outputs ----------------------------------------------------------------------
    def _on_record(self, record: dict) -> None:
        writer = self.writer
        if writer is not None:
            writer.add_output(record)
        if record.get("k") == "h":
            log.info("health %s -> %s %s", record["sensor"], record["status"], record["reasons"])
        elif record.get("k") == "r":
            log.info(
                "revalidation %s: claimed %s (%s), observed %s -> %s",
                record["state"],
                record["claimed"],
                record["claimed_status"],
                record["observed"],
                "confirmed" if record["confirmed"] else "contradicted",
            )

    def _on_failure_change(self, event: str, episode: Episode) -> None:
        if self.writer:
            self.writer.add_event(
                episode.t_end if event == "failure_end" else episode.t_start,
                event,
                sensor=episode.sensor,
                kind=episode.kind,
                params=episode.params,
            )

    # ----- control ----------------------------------------------------------------------
    def annotate(self, kind: str, **data) -> float | None:
        """Write an event (for example a guided-recording step) at the current session time."""
        writer = self.writer
        if writer is None:
            return None
        t = self._rel(now())
        writer.add_event(t, kind, **data)
        return t

    def set_failure(self, sensor: str, kind: str | None, params: dict | None = None) -> None:
        if sensor not in FAILURE_KINDS:
            raise ValueError(f"unknown sensor {sensor}")
        if kind is None:
            self.injector.request_stop(sensor)
        else:
            self.injector.request_start(sensor, kind, params)

    def _all_locks(self):
        return [self.pipeline.locks[s] for s in SENSORS]

    def start_recording(self, name: str | None = None) -> str:
        with self._timeline_lock:  # lock order: timeline, then the sensors (as in a tick)
            return self._start_recording(name)

    def _start_recording(self, name: str | None) -> str:
        locks = self._all_locks()
        for lock in locks:
            lock.acquire()
        try:
            if self.writer is not None:
                raise RuntimeError("already recording")
            self.current_step = None
            self.t0 = now()
            self._frame_index = 0
            self._audio_origin = None
            self.pipeline.reset()
            meta = {
                "settings": jsonable(_settings_summary(self.settings)),
                "sensors": self.enabled,
                "camera_actual": self.camera.actual if self.camera else None,
                "microphone": self.microphone.device_name if self.microphone else None,
            }
            self.writer = SessionWriter(
                self.settings.paths.sessions, name, meta, self.settings.audio.sample_rate
            )
            if self.phone and self.phone.connected:
                self.writer.add_event(0.0, "phone_connected")
                self.pipeline.on_phone_connection(True, 0.0)
        finally:
            for lock in reversed(locks):
                lock.release()
        log.info("recording to %s", self.writer.dir)
        return str(self.writer.dir)

    def stop_recording(self) -> str | None:
        locks = self._all_locks()
        for lock in locks:
            lock.acquire()
        try:
            writer, self.writer = self.writer, None
        finally:
            for lock in reversed(locks):
                lock.release()
        if writer is None:
            return None
        path = writer.close()
        log.info("recording saved: %s", path)
        return str(path)

    # ----- dashboard ----------------------------------------------------------------------
    def _update_preview(self, perceived: np.ndarray | None) -> None:
        if perceived is None:
            image = np.zeros((self.settings.camera.height, self.settings.camera.width, 3), np.uint8)
            cv2.putText(image, "NO FRAMES (dropout)", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.9,
                        (60, 60, 230), 2)  # fmt: skip
        elif self.vision is not None and self.vision.last_result is not None:
            image = draw_people(perceived.copy(), self.vision.last_result)
        else:
            image = perceived.copy()
        data = encode_jpeg(image, 80)  # the dashboards draw the camera's health themselves
        with self._preview_lock:
            self._preview = data

    def _tts_info(self) -> dict:
        """Which voice speaks answers; the .env file is re-read at most every 5 s."""
        from . import tts

        t = now()
        cached = getattr(self, "_tts_cache", None)
        if cached is None or t - cached[0] > 5.0:
            self._tts_cache = (t, tts.info())
        return self._tts_cache[1]

    def preview_jpeg(self) -> bytes | None:
        with self._preview_lock:
            return self._preview

    def snapshot(self) -> dict:
        t = self._rel(now())
        writer = self.writer
        latest = self.pipeline.latest
        vision = latest.get("vision")
        if vision is not None:
            vision = {k: v for k, v in vision.items() if k != "persons"} | {
                "people": [{"id": p["id"], "conf": p["conf"]} for p in vision.get("persons", [])],
                "latency_ms": self.vision.last_latency_ms if self.vision else None,
            }
        audio = latest.get("audio")
        if audio is not None and self.audio is not None:
            audio = audio | {"latency_ms": self.audio.last_latency_ms}
        return jsonable(
            {
                "t": t,
                "enabled": self.enabled,
                "health": {s: h.to_dict() for s, h in self.pipeline.health().items()},
                "vision": vision,
                "audio": audio,
                "motion": latest.get("motion"),
                "scene": self.pipeline.scene_snapshot() | {"models": self.pipeline.scene_models},
                "failures": self.injector.active_kinds(),
                "failure_kinds": FAILURE_KINDS,
                "phone": (self.phone.info() | {"url": self.phone_url}) if self.phone else None,
                "recording": (
                    {"dir": str(writer.dir), "elapsed_s": t, "counts": dict(writer.counts)}
                    if writer
                    else None
                ),
                "frames_dropped": self.frames_dropped,
                "assistant": dict(agent.status),
                "voice": self.voice.info() if self.voice else None,
                "tts": self._tts_info(),
                "step": self.current_step if writer else None,  # guided recording, if any
            }
        )


def _settings_summary(settings: Settings) -> dict:
    from dataclasses import asdict

    summary = asdict(settings)
    summary.pop("paths", None)
    return summary
