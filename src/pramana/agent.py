"""Ask Pramana: answers questions about the scene from its facts only (P1 feature).

A local language model (Gemma 4 through Ollama) receives the current facts, sensor health and
recent recovery checks as its only context, and must answer from them. A checker then rejects
any answer that claims to see, hear or feel something the facts do not support as observed, and
falls back to the facts' own statements. Without Ollama, the same fallback answers directly.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

OLLAMA = "http://127.0.0.1:11434"
MODEL = "gemma4:e2b"

SYSTEM = """You are Pramana, an assistant that describes a workspace using ONLY the facts given
to you. Each fact has a status:
- observed: a healthy sensor that measures it directly supports it now. You may state it plainly.
- inferred: only indirect evidence supports it. Say it is likely or possible, and say why.
- remembered: no sensor supports it now; it is what was last known. Say so.
- unknown: there is not enough evidence. Say you cannot tell.
Never claim to see, hear or feel anything that is not observed by that sense. If a sensor has
failed, say so when it matters. Answer in at most three short sentences. Do not invent facts."""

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


def ask(question: str, snapshot: dict, model: str = MODEL, timeout_s: float = 30.0) -> dict:
    """Answer a question; returns the answer, where it came from, and any rejected draft."""
    question = question.strip()[:500]
    payload = {
        "model": model,
        "stream": False,
        "options": {"temperature": 0.2, "num_ctx": 4096},
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"Facts:\n{context(snapshot)}\n\nQuestion: {question}"},
        ],
    }
    request = urllib.request.Request(
        f"{OLLAMA}/api/chat", data=json.dumps(payload).encode(), method="POST",
        headers={"Content-Type": "application/json"},
    )  # fmt: skip
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            draft = json.loads(response.read())["message"]["content"].strip()
    except (urllib.error.URLError, TimeoutError, KeyError, json.JSONDecodeError) as exc:
        return {"answer": fallback_answer(question, snapshot), "source": "facts",
                "note": f"language model unavailable ({type(exc).__name__})"}  # fmt: skip
    draft = re.sub(r"<think>.*?</think>", "", draft, flags=re.S).strip()
    problems = unsupported_claims(draft, snapshot)
    if problems:
        return {"answer": fallback_answer(question, snapshot), "source": "facts",
                "rejected": draft, "problems": problems}  # fmt: skip
    return {"answer": draft, "source": model}
