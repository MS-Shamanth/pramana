"""Token usage and latency of Ask Pramana for three representative scenarios (for the deck).

    uv run python scripts/token_usage.py

Sends the same prompt Ask Pramana sends (system prompt + the facts at one moment of the demo
replay + the question) to Gemma 4 E2B through Ollama, and reads Ollama's own counters: prompt
tokens, answer tokens and timings. Each scenario is run three times after a warm-up; the median
is reported. Writes docs/results/token_usage.md. Needs Ollama with gemma4:e2b.
"""

# ruff: noqa: E501
from __future__ import annotations

import json
import statistics
import sys
import time
import urllib.request
from pathlib import Path

from pramana import agent

ROOT = Path(__file__).resolve().parents[1]
REPLAY = ROOT / "dashboard" / "public" / "replay" / "demo.json"
OUT = ROOT / "docs" / "results" / "token_usage.md"
SCENARIOS = [
    ("All sensors working", 10.0, "What is happening right now?"),
    ("Camera failed", 32.0, "Can you see me?"),
    ("Microphone failed", 105.0, "Is anyone talking?"),
]


def snapshot_at(frames: list[dict], t: float) -> dict:
    frame = min(frames, key=lambda f: abs(f["t"] - t))
    return {"t": frame["t"], "health": frame["health"],
            "scene": {"facts": frame["facts"], "revalidations": frame["revalidations"]}}  # fmt: skip


def chat(messages: list[dict]) -> dict:
    payload = {"model": agent.MODEL, "stream": False, "think": False,
               "keep_alive": agent.KEEP_ALIVE,
               "options": {"temperature": 0.2, "num_ctx": 4096}, "messages": messages}  # fmt: skip
    request = urllib.request.Request(
        f"{agent.OLLAMA}/api/chat", data=json.dumps(payload).encode(), method="POST",
        headers={"Content-Type": "application/json"},
    )  # fmt: skip
    started = time.perf_counter()
    with urllib.request.urlopen(request, timeout=120) as response:
        body = json.loads(response.read())
    body["_wall_s"] = time.perf_counter() - started
    return body


def main() -> int:
    frames = json.loads(REPLAY.read_text(encoding="utf-8"))["frames"]
    agent.warm_up()
    if agent.status["state"] != "ready":
        print("Ollama is not available:", agent.status["detail"])
        return 1
    rows = []
    for name, t, question in SCENARIOS:
        snap = snapshot_at(frames, t)
        messages = [{"role": "system", "content": agent.SYSTEM},
                    {"role": "user",
                     "content": f"Facts:\n{agent.context(snap)}\n\nQuestion: {question}"}]  # fmt: skip
        chat(messages)  # warm-up for this prompt
        runs = [chat(messages) for _ in range(3)]
        med = lambda key, runs=runs: statistics.median(r[key] for r in runs)  # noqa: E731
        answer = runs[0]["message"]["content"].strip().replace("\n", " ")
        if agent.unsupported_claims(answer, snap):  # what Ask Pramana does with this draft
            answer = (
                f'Gemma\'s draft "{answer}" was blocked by the checker; the answer given '
                f'is the facts\' own: "{agent.fallback_answer(question, snap)}"'
            )
        rows.append((name, question, med("prompt_eval_count"), med("eval_count"),
                     med("_wall_s"), med("eval_count") / (med("eval_duration") / 1e9), answer))  # fmt: skip
        print(rows[-1][:6])
    lines = [
        "# Ask Pramana: token usage and latency",
        "",
        f"Model {agent.MODEL} through Ollama on the build laptop (RTX 5050 Laptop GPU, 8 GB), "
        "temperature 0.2, thinking off, context window 4,096 tokens. Facts from the demo replay "
        "(synthetic inputs). Median of three runs after a warm-up; counts are Ollama's own.",
        "",
        "| Scenario | Question | Prompt tokens | Answer tokens | Total | Time | Answer speed |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, q, p, a, s, tps, _ in rows:
        lines.append(f"| {name} | {q} | {p:.0f} | {a:.0f} | {p + a:.0f} | {s:.2f} s | "
                     f"{tps:.0f} tokens/s |")  # fmt: skip
    lines += ["", "Answers (first run, after Ask Pramana's checker):", ""]
    lines += [f"- *{name}*, {q} {answer}" for name, q, *_, answer in rows]
    lines += ["", "No tokens leave the laptop: Gemma runs locally. ElevenLabs receives only the "
              "answer's text (about 100-200 characters) when a key is set."]  # fmt: skip
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
