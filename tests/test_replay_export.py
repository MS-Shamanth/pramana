"""The demo replay tells the same story as the live demo and holds no images or audio."""

import json

from pramana.mcp_server import summarise_changes
from pramana.replay_export import export_synthetic


def frame_at(replay, t):
    return next(f for f in replay["frames"] if abs(f["t"] - t) < 1e-6)


def test_synthetic_demo_replay_follows_the_script():
    replay = export_synthetic("demo", seed=7)
    assert replay["meta"]["synthetic"] is True
    first = [s["id"] for s in replay["steps"]][:4]
    assert first == ["demo_type", "demo_camera_off", "demo_walk_blind", "demo_camera_back"]
    fact = lambda f, key: next(x for x in f["facts"] if x["key"] == key)  # noqa: E731

    normal, camera_off = frame_at(replay, 10.0), frame_at(replay, 30.0)
    assert fact(normal, "at_desk")["status"] == "observed"
    assert camera_off["health"]["camera"]["status"] == "FAILED"
    assert camera_off["failures"]["camera"] == "blackout"
    assert fact(camera_off, "at_desk")["status"] == "inferred"  # phone and typing sounds
    assert camera_off["vision"] is None  # nothing drawn while the camera is failed

    left = fact(frame_at(replay, 62.0), "at_desk")  # walked away while the camera was off
    assert (left["status"], left["value"]) == ("inferred", "no")
    checks = frame_at(replay, 70.0)["revalidations"]
    assert any(r["state"] == "at_desk" and r["confirmed"] for r in checks)

    mic_off = frame_at(replay, 105.0)
    assert fact(mic_off, "speaking")["status"] == "unknown"  # speech is audio-only

    # R2: a failed sensor's evidence counts for nothing; a recovered one regains trust gradually
    assert camera_off["reliability"]["camera"]["weight"] == 0
    assert frame_at(replay, 10.0)["reliability"]["camera"]["weight"] == 1
    times = (66.0, 66.5, 67.0, 68.5)  # the camera returns 0.6 s after its failure ends at 65 s
    trust = [frame_at(replay, t)["reliability"]["camera"]["trust"] for t in times]
    assert trust == [0.5, 0.625, 0.75, 1.0]

    text = json.dumps(replay)
    assert "jpeg" not in text and "samples" not in text  # no images or audio in a replay


def test_change_summary_lists_health_and_fact_changes():
    points = [
        {"t": 1.0, "health": {"camera": "OK"},
         "facts": {"at_desk": {"status": "observed", "value": "yes", "p": 0.9}}},
        {"t": 1.5, "health": {"camera": "FAILED"},
         "facts": {"at_desk": {"status": "inferred", "value": "yes", "p": 0.8}}},
    ]  # fmt: skip
    assert summarise_changes(points, 60) == [
        "1.5 s: camera OK -> FAILED",
        "1.5 s: at_desk yes (observed) -> yes (inferred)",
    ]
    assert summarise_changes([], 60) == []
