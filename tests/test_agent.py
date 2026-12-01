"""The Ask Pramana checker blocks answers that claim a sense the facts do not support."""

from pramana import agent
from pramana.agent import ask, fallback_answer, unsupported_claims


def snapshot(camera="FAILED", desk_status="inferred"):
    return {
        "health": {
            "camera": {"status": camera, "reasons": ["blocked"] if camera != "OK" else []},
            "microphone": {"status": "OK", "reasons": []},
            "phone": {"status": "OK", "reasons": []},
        },
        "scene": {
            "facts": [
                {"key": "at_desk", "title": "At the desk", "value": "yes", "status": desk_status,
                 "probability": 0.86,
                 "statement": "Your phone shows you sitting still. You are probably at the desk. "
                              "Visual confirmation unavailable."},
                {"key": "speaking", "title": "Speech", "value": "no", "status": "observed",
                 "probability": 0.97, "statement": "Nobody is speaking."},
            ],
            "revalidations": [],
        },
    }  # fmt: skip


def test_claiming_to_see_with_a_failed_camera_is_rejected():
    assert unsupported_claims("I can see you sitting at your desk.", snapshot())
    assert not unsupported_claims(
        "You are probably at your desk; the camera is blocked.", snapshot()
    )
    assert not unsupported_claims("I can see you at the desk.", snapshot("OK", "observed"))


def test_fallback_uses_the_facts_own_statements():
    answer = fallback_answer("Am I at my desk?", snapshot())
    assert answer.startswith("Your phone shows you sitting still. You are probably at the desk.")
    assert "Currently failed: camera." in answer


def test_inferred_facts_must_not_be_stated_as_certain():
    snap = snapshot()  # camera failed, at the desk inferred
    assert unsupported_claims("You are at your desk.", snap)
    assert not unsupported_claims("You are probably at your desk.", snap)
    assert not unsupported_claims("Your phone shows you sitting still, so you are likely at the "
                                  "desk. The camera has failed.", snap)  # fmt: skip
    assert not unsupported_claims("You are at your desk.", snapshot("OK", "observed"))


def test_answers_seen_from_gemma_are_judged_as_expected():
    """Drafts Gemma 4 produced on the demo replay (docs/results/ask_pramana.md)."""
    mic_failed = {
        "health": {"camera": {"status": "OK", "reasons": []},
                   "microphone": {"status": "FAILED", "reasons": ["silent"]},
                   "phone": {"status": "OK", "reasons": []}},
        "scene": {"facts": [
            {"key": "at_desk", "title": "At the desk", "value": "yes", "status": "observed",
             "probability": 1.0, "statement": "You are at the desk."},
            {"key": "typing", "title": "Typing", "value": "yes", "status": "unknown",
             "probability": 0.62, "statement": "Cannot tell whether you are typing. Audio "
                                               "confirmation unavailable."},
            {"key": "speaking", "title": "Speech", "value": "no", "status": "unknown",
             "probability": 0.8, "statement": "Cannot tell whether anyone is speaking. Audio "
                                              "confirmation unavailable."},
        ]},
    }  # fmt: skip
    # typing is unknown, so "You are not typing" is an overclaim
    assert unsupported_claims("You are at the desk and sitting still. You are not typing, and no "
                              "one else is in view.", mic_failed)  # fmt: skip
    assert not unsupported_claims("No, it cannot be told if anyone is speaking. The microphone "
                                  "has failed.", mic_failed)  # fmt: skip


def test_pramanas_own_statements_always_pass_the_checker():
    """The fallback answers are the facts' statements, so they must never be blocked."""
    from pramana.replay_export import export_synthetic

    replay = export_synthetic("demo", seed=3)
    blocked = []
    for frame in replay["frames"]:
        snap = {"health": frame["health"], "scene": {"facts": frame["facts"]}}
        for fact in frame["facts"]:
            if unsupported_claims(fact["statement"], snap):
                blocked.append((frame["t"], fact["statement"], unsupported_claims(
                    fact["statement"], snap)))  # fmt: skip
    assert not blocked, blocked[:5]


def test_without_a_language_model_the_answer_comes_from_the_facts(monkeypatch):
    monkeypatch.setattr(agent, "OLLAMA", "http://127.0.0.1:9")  # nothing listens there
    result = ask("Is anyone talking?", snapshot(), timeout_s=2)
    assert result["source"] == "facts"
    assert "Nobody is speaking." in result["answer"]


def test_warm_up_retries_before_giving_up(monkeypatch):
    calls = []

    def flaky(messages, timeout_s):
        calls.append(1)
        if len(calls) < 3:
            raise OSError("Ollama is still starting")
        return "ready"

    monkeypatch.setattr(agent, "_chat", flaky)
    agent.warm_up(attempts=4, wait_s=0)
    assert len(calls) == 3 and agent.status["state"] == "ready"

    def down(messages, timeout_s):
        raise OSError("down")

    monkeypatch.setattr(agent, "_chat", down)
    agent.warm_up(attempts=2, wait_s=0)
    assert agent.status["state"] == "unavailable"
