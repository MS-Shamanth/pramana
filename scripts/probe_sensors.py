"""Quick check of this laptop's webcam and microphone. Nothing is saved or sent anywhere.

Opens the camera for a few seconds and the microphone for a few seconds, then prints frame rate,
brightness, detected people, sound levels and the top sound classes.

Run with:  uv run python scripts/probe_sensors.py
"""

from __future__ import annotations

import os
import sys
import time

import cv2
import numpy as np

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("HF_HUB_OFFLINE", "1")

from pramana.config import Settings  # noqa: E402
from pramana.health import CameraHealthMonitor, MicHealthMonitor  # noqa: E402
from pramana.sensors import BACKENDS  # noqa: E402
from pramana.types import AudioChunk  # noqa: E402

settings = Settings()


def probe_camera(seconds: float = 4.0) -> None:
    from pramana.imaging import jpeg_roundtrip
    from pramana.perception.vision import VisionPerception

    vision = VisionPerception(settings.vision, settings.paths.models)
    vision.warmup()
    for backend in ("dshow", "msmf"):
        started = time.perf_counter()
        cap = cv2.VideoCapture(settings.camera.index, BACKENDS[backend])
        if not cap.isOpened():
            print(f"camera [{backend}]: could not open")
            continue
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        cap.set(cv2.CAP_PROP_FPS, 30)
        opened = time.perf_counter() - started
        monitor = CameraHealthMonitor(settings.health.camera, 30.0)
        times, brightness, structure, sharpness, people, latencies = [], [], [], [], [], []
        shape = None
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            ok, frame = cap.read()
            if not ok:
                break
            t = time.perf_counter()
            times.append(t)
            shape = frame.shape
            decoded, _ = jpeg_roundtrip(frame)
            monitor.update(decoded, t)
            brightness.append(monitor.stats["brightness"])
            structure.append(monitor.stats["structure"])
            sharpness.append(monitor.stats["sharpness"])
            if len(times) % 3 == 0:
                record = vision.process(decoded, t, len(times))
                people.append(record["n"])
                latencies.append(vision.last_latency_ms)
        cap.release()
        fps = (len(times) - 1) / (times[-1] - times[0]) if len(times) > 1 else 0
        health = monitor.current()
        print(
            f"camera [{backend}]: opened in {opened:.1f} s, frame {shape}, {fps:.1f} fps, "
            f"brightness {np.median(brightness):.0f}, structure {np.median(structure):.1f}, "
            f"sharpness {np.median(sharpness):.2f}, people seen {max(people, default=0)}, "
            f"YOLO {np.median(latencies):.1f} ms, health {health.status.name} {health.reasons}"
        )
        return
    print("camera: no backend could open camera", settings.camera.index)


def probe_microphone(seconds: float = 4.0) -> None:
    from pramana.perception.audio import AudioPerception
    from pramana.sensors import MicrophoneSource

    rate = settings.audio.sample_rate
    chunks = []
    source = MicrophoneSource(settings.audio, lambda s, start, t: chunks.append((s, start, t)))
    source.start()
    time.sleep(seconds)
    source.stop()
    samples = np.concatenate([c[0] for c in chunks])
    span = chunks[-1][2] - chunks[0][2] + len(chunks[-1][0]) / rate
    sizes = sorted({len(c[0]) for c in chunks})
    print(
        f"microphone: {source.device_name} at {source.choice.rate} Hz -> {rate} Hz; "
        f"{len(chunks)} chunks of {sizes} samples, {len(samples) / span:.0f} samples/s, "
        f"overflows {source.overflows}, re-anchors {source.reanchors}"
    )
    monitor = MicHealthMonitor(settings.health.mic, rate)
    levels = []
    for k in range(0, len(samples) - 800 + 1, 800):
        monitor.update(AudioChunk(k, k / rate, samples[k : k + 800]))
        levels.append(monitor.stats["level_dbfs"])
    zero_chunks = sum(1 for k in range(0, len(samples), 800) if not samples[k : k + 800].any())
    print(
        f"microphone: level dBFS min {min(levels):.1f}, 10th pct {np.percentile(levels, 10):.1f}, "
        f"median {np.median(levels):.1f}, max {max(levels):.1f}; all-zero chunks {zero_chunks}; "
        f"health {monitor.current().status.name} {monitor.current().reasons}"
    )
    perception = AudioPerception(settings.audio)
    probs, _ = perception.classify(samples[-settings.audio.window_samples :])
    top = np.argsort(probs)[::-1][:5]
    print(
        "microphone: top sounds in the last 2 s:",
        [(perception.labels[i], round(float(probs[i]), 3)) for i in top],
    )


if __name__ == "__main__":
    which = sys.argv[1:] or ["camera", "microphone"]
    if "camera" in which:
        probe_camera()
    if "microphone" in which:
        probe_microphone()
