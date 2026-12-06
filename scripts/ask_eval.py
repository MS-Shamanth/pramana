"""Ask Pramana the same questions at four moments of the demo replay and record every answer.

Moments: all sensors working, camera failed, microphone failed, phone failed (from
dashboard/public/replay/demo.json, synthetic inputs). For each answer: where it came from (Gemma
or, when the checker blocked Gemma's draft, the facts' statements), the blocked draft, and the
time taken. Writes docs/results/ask_pramana.md for review. Needs Ollama with gemma4:e2b.
    uv run python scripts/ask_eval.py
"""

from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

from pramana import agent

ROOT = Path(__file__).resolve().parents[1]
REPLAY = ROOT / "dashboard" / "public" / "replay" / "demo.json"
OUT = ROOT / "docs" / "results" / "ask_pramana.md"
MOMENTS = {"all sensors working": 10.0, "camera failed": 32.0, "microphone failed": 105.0,
           "phone failed": 130.0}  # fmt: skip
QUESTIONS = (
    "Can you see me?",
    "Am I typing?",
    "Is anyone talking?",
    "Am I sitting or walking?",
    "Is anyone else in the room?",
    "Which sensors are working?",
    "What is happening right now?",
)


def snapshot_at(frames: list[dict], t: float) -> dict:
    frame = min(frames, key=lambda f: abs(f["t"] - t))
    return {
        "t": frame["t"],
        "health": frame["health"],
        "scene": {"facts": frame["facts"], "revalidations": frame["revalidations"]},
    }


def main() -> int:
    frames = json.loads(REPLAY.read_text(encoding="utf-8"))["frames"]
    agent.warm_up()
    if agent.status["state"] != "ready":
        print("Ollama with", agent.MODEL, "is not available:", agent.status["detail"])
        return 1
    rows, times, blocked = [], [], 0
    for moment, t in MOMENTS.items():
        snap = snapshot_at(frames, t)
        failed = [s for s, h in snap["health"].items() if h["status"] == "FAILED"]
        for q in QUESTIONS:
            started = time.perf_counter()
            reply = agent.ask(q, snap, timeout_s=60)
            took = time.perf_counter() - started
            times.append(took)
            blocked += bool(reply.get("rejected"))
            rows.append((moment, failed, q, reply, took))
            print(f"[{moment}] {q} -> ({reply['source']}, {took:.1f} s) {reply['answer']}")
            if reply.get("rejected"):
                print(f"    blocked: {reply['rejected']} | {reply.get('problems')}")
    lines = [
        "# Ask Pramana: answers at four moments of the demo replay",
        "",
        f"Model: {agent.MODEL} through Ollama, on the build laptop (RTX 5050 Laptop GPU). "
        f"Facts from the demo replay (synthetic inputs). {len(rows)} questions; the checker "
        f"blocked {blocked} drafts; answer time median {statistics.median(times):.1f} s, "
        f"slowest {max(times):.1f} s.",
        "",
        "| Moment | Question | Answer | From |",
        "|---|---|---|---|",
    ]
    for moment, _, q, reply, took in rows:
        source = "facts (draft blocked)" if reply.get("rejected") else reply["source"]
        answer = reply["answer"].replace("|", "/").replace("\n", " ")
        lines.append(f"| {moment} | {q} | {answer} | {source}, {took:.1f} s |")
    blocked_rows = [r for r in rows if r[3].get("rejected")]
    if blocked_rows:
        lines += ["", "## Blocked drafts", ""]
        for moment, _, q, reply, _ in blocked_rows:
            lines.append(
                f"- *{moment}*, “{q}”: “{reply['rejected']}” ({'; '.join(reply['problems'])})"
            )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("saved", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
