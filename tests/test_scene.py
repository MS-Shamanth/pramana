"""Scene engine: evidence status, statements, memory and revalidation on scripted inputs."""

import numpy as np

from pramana.scene import SceneEngine
from pramana.scene.engine import stationary, transition_matrix
from pramana.scene.states import STATE_BY_KEY
from pramana.types import Status

OK, DEG, FAIL = Status.OK, Status.DEGRADED, Status.FAILED


def frame(t, present=True, people=1, hands_low=True, motion=0.05):
    return {
        "k": "v", "t": t, "n": people if present else max(people - 1, 0),
        "primary": 1 if present else None, "facing_camera": present, "hands_low": hands_low,
        "hand_near_face": False, "motion": motion if present else None,
    }  # fmt: skip


def sound(t, **groups):
    base = {"speech": 0.01, "typing": 0.01, "clicking": 0.01, "footsteps": 0.01, "door": 0.01,
            "knock": 0.01}  # fmt: skip
    return {"k": "a", "t": t, "groups": {**base, **groups}}


def motion(t, movement="still", carried=True):
    return {"k": "m", "t": t, "movement": movement, "carried": carried}


def run(engine, seconds, start=0.0, health=None, vision=None, audio=None, phone=None):
    """Feed scripted perception for ``seconds``; return the facts after every grid step."""
    health = health or {"camera": OK, "microphone": OK, "phone": OK}
    history = []
    t = start
    while t < start + seconds - 1e-9:
        t = round(t + 0.1, 6)
        if vision is not None and health["camera"] != FAIL:
            engine.add(frame(t, **vision))
        if audio is not None and health["microphone"] != FAIL and abs(t * 2 - round(t * 2)) < 1e-6:
            engine.add(sound(t, **audio))
        if phone is not None and health["phone"] != FAIL and abs(t * 2 - round(t * 2)) < 1e-6:
            engine.add(motion(t, **phone))
        for record in engine.maybe_update(t, health):
            if record["k"] == "s":
                history.append(dict(engine.facts))  # Fact objects are new every step
    return history


def test_transition_rows_sum_to_one_and_the_long_run_share_is_stable():
    for spec in STATE_BY_KEY.values():
        m = transition_matrix(spec, 0.5)
        assert np.allclose(m.sum(axis=1), 1.0)
        pi = stationary(m)
        assert np.allclose(pi @ m, pi, atol=1e-9) and np.isclose(pi.sum(), 1.0)
        # a value that lasts longer takes a larger share of time
        assert np.argmax(pi) == int(np.argmax(np.array(spec.dwell_s) * np.array(spec.prior)))


def test_everything_observed_with_all_sensors():
    engine = SceneEngine()
    run(engine, 6, vision={}, audio={"typing": 0.8}, phone={})
    facts = engine.facts
    assert facts["at_desk"].status == "observed" and facts["at_desk"].value == "yes"
    assert facts["typing"].status == "observed" and facts["typing"].value == "yes"
    assert facts["speaking"].status == "observed" and facts["speaking"].value == "no"
    assert facts["movement"].status == "observed" and facts["movement"].value == "still"
    assert facts["typing"].statement == "You are typing."


def test_camera_failure_makes_typing_inferred_with_an_honest_statement():
    engine = SceneEngine()
    run(engine, 6, vision={}, audio={"typing": 0.8}, phone={})
    health = {"camera": FAIL, "microphone": OK, "phone": OK}
    run(engine, 3, start=6.0, health=health, audio={"typing": 0.8}, phone={})
    typing = engine.facts["typing"]
    assert typing.status == "inferred" and typing.value == "yes"
    assert typing.statement.startswith("Typing-like sound detected. Someone is")
    assert typing.statement.endswith("typing nearby. Visual confirmation unavailable.")
    desk = engine.facts["at_desk"]
    assert desk.status == "inferred" and desk.value == "yes"  # phone still + activity heard
    assert desk.statement.endswith("Visual confirmation unavailable.")


def test_never_observed_without_a_healthy_direct_sensor():
    engine = SceneEngine()
    run(engine, 4, vision={}, audio={"speech": 0.9}, phone={})
    for health in (
        {"camera": FAIL, "microphone": OK, "phone": OK},
        {"camera": OK, "microphone": FAIL, "phone": OK},
        {"camera": DEG, "microphone": DEG, "phone": OK},
    ):
        history = run(engine, 4, start=engine.next_t, health=health, vision={},
                      audio={"speech": 0.9}, phone={})  # fmt: skip
        for facts in history:
            for key, fact in facts.items():
                spec = STATE_BY_KEY[key]
                ok = {s for s, st in health.items() if st == OK}
                if fact.status == "observed":
                    assert any(d <= ok for d in spec.direct), (key, health)


def test_speech_becomes_unknown_when_the_microphone_fails():
    engine = SceneEngine()
    run(engine, 5, vision={}, audio={"speech": 0.9}, phone={})
    assert engine.facts["speaking"].status == "observed"
    history = run(engine, 40, start=5.0, health={"camera": OK, "microphone": FAIL, "phone": OK},
                  vision={}, phone={})  # fmt: skip
    statuses = [h["speaking"].status for h in history]
    assert statuses[0] in ("remembered", "unknown")
    assert statuses[-1] == "unknown"  # speech only lasts seconds: memory runs out
    assert engine.facts["speaking"].statement.startswith("Cannot tell whether anyone is speaking.")


def test_memory_fades_at_the_states_own_pace():
    engine = SceneEngine()
    run(engine, 5, vision={}, audio={}, phone={})
    all_failed = {"camera": FAIL, "microphone": FAIL, "phone": FAIL}
    history = run(engine, 400, start=5.0, health=all_failed)
    desk = [h["at_desk"] for h in history]
    speech = [h["speaking"] for h in history]
    # At-the-desk lasts minutes, speech seconds: the desk memory stays decisive far longer.
    first_unknown = lambda seq: next(i for i, f in enumerate(seq) if f.status == "unknown")  # noqa: E731
    assert first_unknown(speech) < first_unknown(desk)
    assert desk[0].status == "remembered"
    widths = [f.interval[1] - f.interval[0] for f in desk[:20]]
    assert widths == sorted(widths)  # the interval only widens without evidence


def test_revalidation_when_the_camera_returns():
    engine = SceneEngine()
    run(engine, 5, vision={}, audio={"typing": 0.8}, phone={})
    run(engine, 5, start=5.0, health={"camera": FAIL, "microphone": OK, "phone": OK},
        audio={"typing": 0.8}, phone={})  # fmt: skip
    run(engine, 4, start=10.0, vision={}, audio={"typing": 0.8}, phone={})
    results = {r["state"]: r for r in engine.revalidations}
    assert results["at_desk"]["confirmed"] and results["typing"]["confirmed"]

    engine = SceneEngine()
    run(engine, 5, vision={}, audio={"typing": 0.8}, phone={})
    run(engine, 5, start=5.0, health={"camera": FAIL, "microphone": OK, "phone": OK},
        audio={"typing": 0.8}, phone={})  # fmt: skip
    run(engine, 4, start=10.0, vision={"present": False}, audio={}, phone={})
    results = {r["state"]: r for r in engine.revalidations}
    assert results["at_desk"]["confirmed"] is False  # claimed "yes", camera now sees nobody


def test_phone_on_the_table_gives_no_motion_evidence():
    engine = SceneEngine()
    run(engine, 5, health={"camera": FAIL, "microphone": FAIL, "phone": OK},
        phone={"movement": "still", "carried": False})  # fmt: skip
    assert engine.facts["movement"].status in ("remembered", "unknown")
    assert not engine.facts["movement"].evidence


def test_fact_history_detail_shows_how_each_sensor_bore_on_each_value():
    """The dashboard's fact history: every value's probability and each sensor's evidence."""
    engine = SceneEngine()
    run(engine, 5, health={"camera": FAIL, "microphone": OK, "phone": OK},
        audio={}, phone={"movement": "walking"})  # fmt: skip
    t, detail = engine.details[-1]
    desk = detail["at_desk"]
    assert set(desk["pv"]) == {"yes", "no"} and abs(sum(desk["pv"].values()) - 1) < 0.01
    ev = dict(desk["ev"])
    assert "camera" not in ev  # failed: no evidence
    # walking is evidence against "at the desk": 0 for the favoured value "no", below 0 for "yes"
    yes, no = ev["phone"]
    assert no == 0 and yes < 0
    # the recorded scene record stays compact
    assert "pv" not in engine.facts["at_desk"].compact()


def test_a_box_without_a_face_or_shoulders_is_not_someone_at_the_desk():
    """s2, 3 December: something near the lens was taken for a person filling the image."""
    from pramana.scene.evidence import Observations

    obs = Observations()
    for i in range(5):
        obs.add({**frame(i * 0.1), "face_visible": False, "shoulders_visible": False})
    assert obs.at(0.45).vision.present == 0.0
    obs = Observations()
    for i in range(5):
        obs.add({**frame(i * 0.1), "face_visible": False, "shoulders_visible": True})
    assert obs.at(0.45).vision.present == 1.0  # turned away, shoulders still seen
