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


def test_without_a_language_model_the_answer_comes_from_the_facts(monkeypatch):
    monkeypatch.setattr(agent, "OLLAMA", "http://127.0.0.1:9")  # nothing listens there
    result = ask("Is anyone talking?", snapshot(), timeout_s=2)
    assert result["source"] == "facts"
    assert "Nobody is speaking." in result["answer"]
