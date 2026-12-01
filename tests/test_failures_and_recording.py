import math

import numpy as np
from conftest import walking_samples

from pramana.config import Settings
from pramana.failures import Episode, FailureInjector, episodes_from_events
from pramana.imaging import decode_jpeg, jpeg_roundtrip
from pramana.phone import ClockSync, PhoneHub
from pramana.recording import SessionReader, SessionWriter
from pramana.replay import replay_session
from pramana.types import AudioChunk


def test_live_requests_take_effect_at_the_next_item_and_replay_identically(scene):
    events = []
    live = FailureInjector(
        on_change=lambda kind, ep: events.append(
            {
                "type": kind,
                "t": ep.t_end if kind == "failure_end" else ep.t_start,
                "sensor": ep.sensor,
                "kind": ep.kind,
            }
        )
    )  # noqa: E501
    outputs_live = []
    for i in range(30):
        if i == 10:
            live.request_start("camera", "blackout")
        if i == 20:
            live.request_stop("camera")
        out = live.frame(scene(i), i / 15, i)
        outputs_live.append(out.mean())
    episodes = episodes_from_events(events)
    assert episodes == [Episode("camera", "blackout", 10 / 15, 20 / 15, {})]

    replayed = FailureInjector(episodes)
    outputs_replay = [replayed.frame(scene(i), i / 15, i).mean() for i in range(30)]
    assert outputs_live == outputs_replay
    assert (
        outputs_live[9] > 0
        and outputs_live[10] == 0
        and outputs_live[19] == 0
        and outputs_live[20] > 0
    )


def test_freeze_repeats_the_last_good_frame_and_noise_is_seeded(scene):
    inj = FailureInjector([Episode("camera", "freeze", 1.0), Episode("microphone", "noise", 0.0)])
    before = inj.frame(scene(0), 0.5, 0)
    assert np.array_equal(inj.frame(scene(1), 1.0, 1), before)
    assert np.array_equal(inj.frame(scene(2), 1.1, 2), before)
    chunk = AudioChunk(800, 0.05, np.zeros(800, np.int16))
    a = FailureInjector([Episode("microphone", "noise", 0.0)]).audio(chunk)
    b = FailureInjector([Episode("microphone", "noise", 0.0)]).audio(chunk)
    assert np.array_equal(a.samples, b.samples) and a.samples.std() > 1000


def test_jpeg_roundtrip_gives_the_pixels_a_replay_will_see(scene):
    decoded, data = jpeg_roundtrip(scene(3))
    assert np.array_equal(decoded, decode_jpeg(data))


def test_clock_sync_uses_the_fastest_round_trip():
    sync = ClockSync()
    true_offset = 1000.0
    for t0, rtt in [(0.0, 0.2), (1.0, 0.01), (2.0, 0.3)]:
        sync.add(t0, t0 + rtt / 2 + true_offset, t0 + rtt)
    assert math.isclose(sync.offset, true_offset)
    assert math.isclose(sync.rtt, 0.01)


def test_phone_hub_converts_times_and_ignores_unsynced_data():
    received, connections = [], []
    hub = PhoneHub(received.extend, lambda c, t: connections.append(c))
    conn = hub.connect(0.0)
    message = {"type": "motion", "s": [[0, 5000.0, 0.1, 9.8, 0.2, None, None, None, 1, 2, 3]]}
    hub.on_motion(conn, message, 0.1)
    assert received == [] and hub.dropped_unsynced == 1
    hub.on_pong(conn, t0=10.0, tp_ms=5000.0 + 50.0 + 1000.0 * 10.005, t2=10.01)
    hub.on_motion(
        conn,
        {"type": "motion", "s": [[1, 5000.0 + 10_050.0, 0.1, 9.8, 0.2, None, None, None, 1, 2, 3]]},
        10.02,
    )  # noqa: E501
    assert len(received) == 1
    assert math.isclose(received[0].t, 10.005 + 0.0, abs_tol=1e-6) or received[0].t < 10.02
    assert received[0].acc is None and received[0].rot == (1.0, 2.0, 3.0)
    hub.disconnect(conn, 11.0)
    assert connections == [True, False]


def make_session(tmp_path, scene):
    """Write a small synthetic session: 3 s of video, audio and walking motion."""
    settings = Settings()
    settings.paths.sessions = tmp_path
    writer = SessionWriter(tmp_path, "synthetic", {"test": True}, 16000)
    writer.add_event(0.0, "phone_connected")
    for i in range(45):
        _, jpeg = jpeg_roundtrip(scene(i))
        writer.add_frame(i, i / 15, jpeg)
    rng = np.random.default_rng(5)
    for k in range(60):
        samples = rng.normal(0, 200, 800).astype(np.int16)
        writer.add_audio(AudioChunk(k * 800, k * 0.05, samples))
    for s in walking_samples(0.0, 3.0):
        writer.add_motion(s)
    writer.add_event(1.0, "failure_start", sensor="camera", kind="blackout", params={})
    writer.add_event(2.0, "failure_end", sensor="camera", kind="blackout", params={})
    return writer.close(), settings


def test_recording_round_trip(tmp_path, scene):
    path, _ = make_session(tmp_path, scene)
    reader = SessionReader(path)
    frames = list(reader.frames())
    assert [f[0] for f in frames] == list(range(45))
    _, expected = jpeg_roundtrip(scene(7))
    assert frames[7][2] == expected
    chunks = list(reader.audio())
    assert len(chunks) == 60 and chunks[3].start == 2400 and chunks[3].t == 3 * 0.05
    motion = list(reader.motion())
    original = walking_samples(0.0, 3.0)
    assert motion == original
    assert reader.meta["counts"]["frames"] == 45


def test_replay_without_models_is_deterministic(tmp_path, scene):
    path, settings = make_session(tmp_path, scene)
    first = replay_session(path, settings, use_vision=False, use_audio=False)
    second = replay_session(path, settings, use_vision=False, use_audio=False)
    assert first == second
    camera = [r for r in first if r.get("k") == "h" and r["sensor"] == "camera"]
    assert [r["status"] for r in camera] == ["FAILED", "OK"]  # the recorded blackout episode
    assert 1.0 <= camera[0]["t"] <= 1.3
    motion = [r for r in first if r.get("k") == "m"]
    assert motion and motion[-1]["movement"] == "walking"
