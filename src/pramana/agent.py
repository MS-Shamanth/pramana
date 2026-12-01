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
to you. The person asking sits at the desk: call them "you". Call the sensors "the camera", "the
microphone" and "the phone". Each fact has a status:
- observed: a healthy sensor that measures it directly supports it now. You may state it plainly.
- inferred: only indirect evidence supports it. Say it is likely or possible, and say why.
- remembered: no sensor supports it now; it is what was last known. Say so.
- unknown: there is not enough evidence. Say you cannot tell.
Each fact lists its evidence (which sensor detected what) and the sensors that are unavailable.
Say which sensor your answer rests on. Never claim to see, hear or feel anything that is not
observed by that sense. If a sensor has failed, say so when it matters. Answer in at most three
short sentences. Do not invent facts.
Example: if "Typing" is inferred from a typing-like sound and the camera has failed, answer "Am I
typing?" with: "Probably. The microphone hears typing-like sounds, but the camera has failed, so
this cannot be confirmed visually." """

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


def warm_up(attempts: int = 4, wait_s: float = 15.0) -> None:
    """Load the model into memory in the background, so the first question is answered quickly.

    Ollama can refuse a request while it is still starting or busy loading (an HTTP 500 was seen
    once at startup), so a few attempts are made before giving up.
    """
    _set_status("loading")
    started = time.monotonic()
    for attempt in range(attempts):
        try:
            _chat([{"role": "user", "content": "Reply with the word ready."}], timeout_s=180)
        except (
            urllib.error.URLError,
            TimeoutError,
            OSError,
            KeyError,
            json.JSONDecodeError,
        ) as exc:
            if attempt + 1 < attempts:
                time.sleep(wait_s)
                continue
            _set_status(
                "unavailable", f"{type(exc).__name__}: Ollama with {MODEL} is not available"
            )
            return
        break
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


FACT_WORDS = {  # how answers refer to each fact
    "at_desk": ("desk", "away", "present"),
    "typing": ("typing", "keyboard"),
    "speaking": ("speak", "talk", "speech", "quiet", "silent"),
    "movement": ("walking", "moving", "sitting still", "still"),
    "other_person": (
        "someone else",
        "anyone else",
        "another person",
        "nobody else",
        "no one else",
        "alone",
        "visitor",
        "other person",
    ),  # fmt: skip
    "door": ("door", "knock"),
}
# Words that mark a sentence as uncertain or as reporting what is missing.
HEDGES = ("probably", "likely", "possibly", "possible", "may ", "might", "could", "perhaps",
          "seems", "appears", "suggest", "cannot tell", "can't tell", "can not tell", "not sure",
          "unsure", "uncertain", "unknown", "unclear", "not known", "inferred", "remembered",
          "last known", "last seen", "last heard", "earlier", "previously", "before the",
          "unavailable", "failed", "not available", "cannot confirm", "can't confirm",
          "cannot be confirmed", "not confirmed", "no confirmation", "cannot determine",
          "can't determine", "cannot be determined", "don't know", "do not know", "based on",
          "indicate", "sound", "phone shows", "estimate", "no evidence", "not have evidence",
          "don't have evidence", "no information", "not have information", "cannot be told",
          "can't be told", "cannot say", "can't say", "not possible to tell", "impossible to tell",
          "no way to tell")  # fmt: skip
SENSOR_NAMES = {"camera": ("camera",), "microphone": ("microphone", "mic "), "phone": ("phone",)}
EVIDENCE_VERBS = ("observed", "observes", "detected", "detects", "shows", "showed", "heard",
                  "hears", "saw", "sees", "reports", "reported", "measured")  # fmt: skip


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def unsupported_claims(answer: str, snapshot: dict) -> list[str]:
    """Problems with an answer (a conservative check; any problem means the answer is not used):

    - it claims to see, hear or feel through a sense that observes nothing right now;
    - it states a fact that is only inferred, remembered or unknown without any hedge.
    """
    text = answer.lower()
    healthy = {s for s, h in snapshot["health"].items() if h["status"] == "OK"}
    facts = snapshot["scene"]["facts"]
    observed_by = {FACT_SENSES[f["key"]] for f in facts if f["status"] == "observed"}
    problems = []
    for sensor, words in SENSE_WORDS.items():
        if any(w in text for w in words) and (sensor not in healthy or sensor not in observed_by):
            problems.append(f"claims the {sensor} perceives something it does not")
    # Repeating the facts' own words is always allowed.
    statements = [f.get("statement", "") for f in facts]
    evidence = [e.get("text", "") for f in facts for e in f.get("evidence", [])]
    own = " ".join(statements + evidence).lower()
    for sentence in _sentences(text):
        core = sentence.rstrip(".!? ").strip()
        if (core and core in own) or any(h in sentence for h in HEDGES):
            continue
        cites = any(n in sentence for s in healthy for n in SENSOR_NAMES.get(s, ()))
        if cites and any(v in sentence for v in EVIDENCE_VERBS):
            continue  # reports what a working sensor measured ("the camera shows ...")
        for f in facts:
            if f["status"] != "observed" and any(w in sentence for w in FACT_WORDS[f["key"]]):
                problems.append(f"states “{f['title']}” as certain, but it is {f['status']}")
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
