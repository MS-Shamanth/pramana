"""The demo replay tells the same story as the live demo and holds no images or audio."""

import json

from pramana.mcp_server import summarise_changes
from pramana.replay_export import export_synthetic


def frame_at(replay, t):
    return next(f for f in replay["frames"] if abs(f["t"] - t) < 1e-6)


def test_synthetic_demo_replay_follows_the_script():
    replay = export_synthetic("demo", seed=7)
    assert replay["meta"]["synthetic"] is True
    assert [s["id"] for s in replay["steps"]][:3] == ["demo_type", "demo_camera_off",
                                                     "demo_camera_back"]  # fmt: skip
    status = lambda f, key: next(x["status"] for x in f["facts"] if x["key"] == key)  # noqa: E731

    normal, camera_off = frame_at(replay, 10.0), frame_at(replay, 30.0)
    assert status(normal, "at_desk") == "observed"
    assert camera_off["health"]["camera"]["status"] == "FAILED"
    assert camera_off["failures"]["camera"] == "blackout"
    assert status(camera_off, "at_desk") == "inferred"  # from the phone and typing sounds
    assert camera_off["vision"] is None  # nothing drawn while the camera is failed
    assert any(r["confirmed"] for r in frame_at(replay, 50.0)["revalidations"])

    mic_off = frame_at(replay, 75.0)
    assert status(mic_off, "speaking") == "unknown"  # speech is audio-only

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
