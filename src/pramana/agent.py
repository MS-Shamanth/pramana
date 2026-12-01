"""Ask Pramana: answers questions about the scene from its facts only (P1 feature).

A local language model (Gemma 4 through Ollama) receives the current facts, sensor health and
recent recovery checks as its only context, and must answer from them. A checker then rejects
any answer that claims to see, hear or feel something the facts do not support as observed, and
falls back to the facts' own statements. Without Ollama, the same fallback answers directly.
"""

from __future__ import annotations

import json
import re
import threading
import time
import urllib.error
import urllib.request

OLLAMA = "http://127.0.0.1:11434"
MODEL = "gemma4:e2b"
KEEP_ALIVE = "60m"  # keep the model in GPU memory between questions during a demo

SYSTEM = """You are Pramana, an assistant that describes a workspace using ONLY the facts given
to you. "You" in a question means the person at the desk. Each fact has a status:
- observed: a healthy sensor that measures it directly supports it now. You may state it plainly.
- inferred: only indirect evidence supports it. Say it is likely or possible, and say why.
- remembered: no sensor supports it now; it is what was last known. Say so.
- unknown: there is not enough evidence. Say you cannot tell.
Each fact lists its evidence (which sensor detected what) and the sensors that are unavailable.
Say which sensor your answer rests on. Never claim to see, hear or feel anything that is not
observed by that sense. If a sensor has failed, say so when it matters. Answer in at most three
short sentences. Do not invent facts."""

# The language model's state, shown on the dashboard: unknown, loading, ready or unavailable.
status = {"model": MODEL, "state": "unknown", "detail": ""}
_status_lock = threading.Lock()


def _set_status(state: str, detail: str = "") -> None:
    with _status_lock:
        status.update(state=state, detail=detail)


def _chat(messages: list[dict], timeout_s: float) -> str:
    payload = {
        "model": MODEL,
        "stream": False,
        "think": False,  # Gemma 4 can reason before answering; 15 times more tokens, no gain here
        "keep_alive": KEEP_ALIVE,
        "options": {"temperature": 0.2, "num_ctx": 4096},
        "messages": messages,
    }
    request = urllib.request.Request(
        f"{OLLAMA}/api/chat", data=json.dumps(payload).encode(), method="POST",
        headers={"Content-Type": "application/json"},
    )  # fmt: skip
    with urllib.request.urlopen(request, timeout=timeout_s) as response:
        return json.loads(response.read())["message"]["content"].strip()


def warm_up() -> None:
    """Load the model into memory in the background, so the first question is answered quickly."""
    _set_status("loading")
    started = time.monotonic()
    try:
        _chat([{"role": "user", "content": "Reply with the word ready."}], timeout_s=180)
    except (urllib.error.URLError, TimeoutError, OSError, KeyError, json.JSONDecodeError) as exc:
        _set_status("unavailable", f"{type(exc).__name__}: Ollama with {MODEL} is not available")
        return
    _set_status("ready", f"loaded in {time.monotonic() - started:.0f} s")


SENSE_WORDS = {
    "camera": ("i see", "i can see", "i'm seeing", "i am seeing", "visible", "i watch"),
    "microphone": ("i hear", "i can hear", "i'm hearing", "i am hearing"),
    "phone": ("i feel", "i can feel"),
}
FACT_SENSES = {  # which sense directly observes each fact
    "at_desk": "camera",
    "typing": "camera",
    "speaking": "microphone",
    "movement": "phone",
    "other_person": "camera",
    "door": "microphone",
}


def context(snapshot: dict) -> str:
    facts = [
        {
            "fact": f["title"],
            "value": f["value"],
            "status": f["status"],
            "probability": round(f["probability"], 2),
            "statement": f["statement"],
            "evidence": [f"{e['sensor']}: {e['text']}" for e in f.get("evidence", [])],
            "unavailable_sensors": f.get("unavailable", []),
        }
        for f in snapshot["scene"]["facts"]
    ]
    health = {
        s: {"status": h["status"], "reasons": h["reasons"]} for s, h in snapshot["health"].items()
    }
    checks = [
        {"fact": r["title"], "claimed": r["claimed"], "observed": r["observed"],
         "confirmed": r["confirmed"]}
        for r in snapshot["scene"].get("revalidations", [])[-3:]
    ]  # fmt: skip
    return json.dumps({"facts": facts, "sensors": health, "recent_checks": checks}, indent=1)


def unsupported_claims(answer: str, snapshot: dict) -> list[str]:
    """Sentences that claim a sense the facts do not support (a conservative check)."""
    text = answer.lower()
    healthy = {s for s, h in snapshot["health"].items() if h["status"] == "OK"}
    observed_by = {
        FACT_SENSES[f["key"]] for f in snapshot["scene"]["facts"] if f["status"] == "observed"
    }
    problems = []
    for sensor, words in SENSE_WORDS.items():
        if any(w in text for w in words) and (sensor not in healthy or sensor not in observed_by):
            problems.append(f"claims the {sensor} perceives something it does not")
    return problems


def fallback_answer(question: str, snapshot: dict) -> str:
    """Answer from the facts' own statements, picking the facts the question mentions."""
    q = question.lower()
    keywords = {
        "at_desk": ("desk", "here", "sitting", "seat", "present", "away", "see me"),
        "typing": ("typing", "type", "keyboard"),
        "speaking": ("speak", "talk", "speech", "voice", "hear"),
        "movement": ("moving", "move", "walk", "still"),
        "other_person": ("someone", "anyone", "person", "people", "visitor", "else"),
        "door": ("door", "knock"),
    }
    facts = snapshot["scene"]["facts"]
    chosen = [f for f in facts if any(k in q for k in keywords.get(f["key"], ()))] or facts[:3]
    failed = [s for s, h in snapshot["health"].items() if h["status"] == "FAILED"]
    lines = [f["statement"] for f in chosen]
    if failed and "fail" not in " ".join(lines).lower():
        lines.append(f"Currently failed: {', '.join(failed)}.")
    return " ".join(lines)


def ask(question: str, snapshot: dict, timeout_s: float = 30.0) -> dict:
    """Answer a question; returns the answer, where it came from, and any rejected draft."""
    question = question.strip()[:500]
    if status["state"] == "loading":
        timeout_s = max(timeout_s, 120.0)  # the first load from disk takes about a minute
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"Facts:\n{context(snapshot)}\n\nQuestion: {question}"},
    ]
    started = time.monotonic()
    try:
        draft = _chat(messages, timeout_s)
    except (urllib.error.URLError, TimeoutError, OSError, KeyError, json.JSONDecodeError) as exc:
        return {"answer": fallback_answer(question, snapshot), "source": "facts",
                "note": f"language model unavailable ({type(exc).__name__})"}  # fmt: skip
    _set_status("ready")
    seconds = round(time.monotonic() - started, 1)
    draft = re.sub(r"<think>.*?</think>", "", draft, flags=re.S).strip()
    problems = unsupported_claims(draft, snapshot)
    if problems:
        return {"answer": fallback_answer(question, snapshot), "source": "facts",
                "rejected": draft, "problems": problems, "seconds": seconds}  # fmt: skip
    return {"answer": draft, "source": MODEL, "seconds": seconds}
