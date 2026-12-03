"""The demo script tells the story the video relies on (synthetic perception inputs)."""

from pramana.learn.dataset import step_intervals
from pramana.learn.synthetic import synthetic_session
from pramana.protocols import PROTOCOLS, protocol_summary
from pramana.scene import SceneEngine
from pramana.types import Status

KIND = {"camera": "v", "microphone": "a", "phone": "m"}


def play_demo():
    records, events = synthetic_session(7, "demo")
    steps = {s["id"]: s for s in PROTOCOLS["demo"]["steps"]}
    engine, failed = SceneEngine(), set()
    stream = sorted(records, key=lambda r: r["t"])
    i, t, by_step, revalidations = 0, 0.5, {}, []
    for _start, stop, step_id, _labels in step_intervals(events):
        for sensor, kind in steps[step_id]["failures"].items():
            (failed.add if kind else failed.discard)(sensor)
        while t < stop:
            while i < len(stream) and stream[i]["t"] <= t:
                if not any(KIND[s] == stream[i]["k"] for s in failed):
                    engine.add(stream[i])
                i += 1
            health = {s: (Status.FAILED if s in failed else Status.OK) for s in KIND}
            revalidations += [(step_id, r) for r in engine.update(t, health) if r["k"] == "r"]
            by_step.setdefault(step_id, []).append(
                {k: (f.status, f.value) for k, f in engine.facts.items()}
            )
            t = round(t + 0.5, 6)
    return by_step, revalidations, engine.scoreboard


def test_protocol_steps_are_valid():
    for name, p in protocol_summary().items():
        assert p["total_s"] == sum(s["seconds"] for s in p["steps"]), name
        for s in p["steps"]:
            assert set(s["labels"]) >= {"at_desk", "typing", "speaking", "movement"}
            for sensor, kind in s["failures"].items():
                assert sensor in KIND and (kind is None or isinstance(kind, str))


def test_demo_story():
    by_step, revalidations, _ = play_demo()
    camera_off = by_step["demo_camera_off"][4:]  # after a couple of seconds
    assert all(s["typing"][0] == "inferred" and s["at_desk"] == ("inferred", "yes")
               for s in camera_off)  # fmt: skip
    assert all(s["speaking"][0] == "observed" for s in camera_off)  # the microphone still hears

    # Blind, Pramana still works out from the phone that you walked away...
    assert by_step["demo_walk_blind"][-1]["at_desk"] == ("inferred", "no")
    assert by_step["demo_walk_blind"][-1]["movement"] == ("observed", "walking")
    # ...and the returning camera confirms it
    back = {r["state"]: r for step, r in revalidations if step == "demo_camera_back"}
    assert back["at_desk"]["confirmed"] and back["at_desk"]["claimed"] == "no"
    assert all(r["confirmed"] for r in back.values())

    mic_off = by_step["demo_mic_off"]
    assert mic_off[-1]["speaking"][0] == "unknown"  # speech cannot be inferred without audio
    assert all(s["at_desk"][0] == "observed" for s in mic_off)  # the camera still sees
    # the microphone returns and corrects what was only remembered ("quiet")
    corrected = {r["state"]: r for step, r in revalidations if step == "demo_mic_back"}
    assert not corrected["speaking"]["confirmed"] and corrected["speaking"]["observed"] == "yes"

    phone_off = by_step["demo_phone_off"][4:]
    assert all(s["movement"] == ("observed", "still") for s in phone_off)  # the camera sees it


def test_scoreboard_counts_both_sides_of_every_check():
    """The recovery scoreboard: Pramana's claims and the last reading, checked the same way."""
    _, revalidations, board = play_demo()
    checks = [r for _, r in revalidations]
    mine = board["pramana"]
    assert mine["right"] == sum(r["confirmed"] for r in checks)
    assert mine["wrong"] == sum(not r["confirmed"] for r in checks)
    # while the camera was off you walked away: the camera's last reading ("at the desk") was
    # wrong, and Pramana's inference from the phone ("away") was right
    walk = next(r for _, r in revalidations if r["state"] == "at_desk")
    assert walk["kept"] == "yes" and walk["kept_right"] is False and walk["confirmed"]
    assert board["changed"]["caught"] >= 1
    total = board["last_reading"]["right"] + board["last_reading"]["wrong"]
    assert total == mine["right"] + mine["wrong"] + mine["cannot_tell"]
