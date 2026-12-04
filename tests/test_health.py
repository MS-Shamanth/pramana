import numpy as np
from conftest import still_samples

from pramana.config import CameraHealthConfig, MicHealthConfig, PhoneHealthConfig
from pramana.health import (
    CameraHealthMonitor,
    Debouncer,
    MicHealthMonitor,
    PhoneHealthMonitor,
)
from pramana.types import AudioChunk, MotionSample, Status

FPS = 15.0


def run_camera(monitor, frames, t0=0.0):
    statuses = []
    for k, frame in enumerate(frames):
        monitor.update(frame, t0 + k / FPS)
        statuses.append(monitor.current())
    return statuses


def test_debouncer_needs_consecutive_updates():
    d = Debouncer(raise_after=3, lower_after=5)
    assert [d.update(Status.FAILED) for _ in range(3)] == [Status.OK, Status.OK, Status.FAILED]
    assert [d.update(Status.OK) for _ in range(5)][-1] == Status.OK
    d.update(Status.FAILED)
    assert d.update(Status.OK) == Status.OK  # a single bad update never changes the level


def test_camera_ok_then_covered_then_recovers(scene):
    monitor = CameraHealthMonitor(CameraHealthConfig(), FPS)
    healthy = run_camera(monitor, [scene(i) for i in range(45)])
    assert healthy[-1].status == Status.OK

    covered = np.full((480, 640, 3), 6, np.uint8)  # finger over the lens: dark and uniform
    statuses = run_camera(monitor, [covered] * 15, t0=3.0)
    first_failed = next(k for k, h in enumerate(statuses) if h.status == Status.FAILED)
    assert first_failed / FPS <= 1.0  # pass check: reported within 1 second
    assert "blocked" in statuses[-1].reasons and "dark" in statuses[-1].reasons

    recovered = run_camera(monitor, [scene(100 + i) for i in range(15)], t0=4.0)
    assert recovered[-1].status == Status.OK


def test_camera_frozen_and_blurred(scene):
    import cv2

    monitor = CameraHealthMonitor(CameraHealthConfig(), FPS)
    run_camera(monitor, [scene(i) for i in range(45)])
    frozen = run_camera(monitor, [scene(999)] * 30, t0=3.0)
    assert frozen[-1].status == Status.FAILED and frozen[-1].reasons == ("frozen",)
    assert frozen[10].status == Status.OK  # identical frames only count after 1 second

    monitor = CameraHealthMonitor(CameraHealthConfig(), FPS)
    run_camera(monitor, [scene(i) for i in range(45)])
    blurred = [cv2.GaussianBlur(scene(200 + i), (0, 0), 10) for i in range(10)]
    assert run_camera(monitor, blurred, t0=3.0)[-1].reasons == ("blurred",)


def test_camera_timeout_when_frames_stop(scene):
    monitor = CameraHealthMonitor(CameraHealthConfig(), FPS)
    run_camera(monitor, [scene(i) for i in range(15)])  # last frame at 0.93 s
    assert monitor.tick(1.2) is None  # 0.27 s without frames is normal jitter
    late = 14 / FPS + CameraHealthConfig().timeout_s + 0.05
    failed = monitor.tick(late)
    assert failed.status == Status.FAILED
    assert monitor.current().reasons == ("no_frames",)
    # dated when the timeout was reached (last frame + timeout), not when the tick noticed it,
    # so a live run and its replay agree whatever their tick times
    assert abs(failed.since - (14 / FPS + CameraHealthConfig().timeout_s)) < 1e-9
    assert monitor.status_at(1.0) == Status.OK and monitor.status_at(late) == Status.FAILED


def chunk(start, samples, rate=16000):
    return AudioChunk(start, start / rate, samples.astype(np.int16))


def run_mic(monitor, blocks, start=0):
    for block in blocks:
        monitor.update(chunk(start, block))
        start += len(block)
    return monitor.current(), start


def test_microphone_silence_noise_and_clipping():
    rng = np.random.default_rng(0)
    quiet = [rng.normal(0, 30, 800) for _ in range(120)]  # about -60 dBFS room noise
    monitor = MicHealthMonitor(MicHealthConfig(), 16000)
    health, pos = run_mic(monitor, quiet)
    assert health.status == Status.OK

    health, pos = run_mic(monitor, [np.zeros(800)] * 12, pos)  # muted: exact digital silence
    assert health.status == Status.FAILED and health.reasons == ("silent",)

    health, pos = run_mic(monitor, quiet[:20], pos)
    assert health.status == Status.OK

    loud = [np.clip(rng.normal(0, 3000, 800), -32768, 32767) for _ in range(120)]
    health, pos = run_mic(monitor, loud, pos)
    assert health.status == Status.DEGRADED and "noisy" in health.reasons

    monitor = MicHealthMonitor(MicHealthConfig(), 16000)
    clipped = [np.clip(rng.normal(0, 30000, 800), -32768, 32767) for _ in range(30)]
    health, _ = run_mic(monitor, clipped)
    assert "clipping" in health.reasons


def test_phone_disconnected_until_connected_then_timeout():
    monitor = PhoneHealthMonitor(PhoneHealthConfig(), 60.0)
    assert monitor.current().reasons == ("disconnected",)
    monitor.set_connected(True, 0.0)
    for s in still_samples(0.0, 3.0, flat=False):
        monitor.update(s)
    assert monitor.current().status == Status.OK
    assert monitor.tick(3.9).reasons == ("no_data",)
    monitor.set_connected(False, 4.0)
    assert monitor.current().reasons == ("disconnected",)


def test_phone_stuck_readings_fail_only_after_5_seconds():
    monitor = PhoneHealthMonitor(PhoneHealthConfig(), 60.0)
    monitor.set_connected(True, 0.0)
    for k in range(360):
        t = k / 60
        monitor.update(MotionSample(k, t, t, t, (0.1, 9.8, 0.2), None, None))
        if k == 120:  # 2 s of identical readings: a still phone can do this
            assert monitor.current().status != Status.FAILED
    assert monitor.current().reasons == ("stuck",)
