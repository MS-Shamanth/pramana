"""What each sensor perceived in every step of a guided recording, against the step's labels.

A check before training: is the person seen at the desk, are typing and speech heard when they
should be, does the phone show walking during the walk. It then scores the starting (rule-based)
scene engine on the session under each sensor-failure condition. The replay it needs is cached
in the session folder, where `pramana train` reuses it.
    uv run python scripts/session_report.py <session name or folder>
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

from pramana.config import Settings
from pramana.learn.dataset import step_intervals
from pramana.learn.experiments import evaluate_session
from pramana.learn.pipeline import clean_records
from pramana.protocols import GUARD_S
from pramana.recording import SessionReader
from pramana.scene.evidence import DEFAULT_MODELS


def mean(values) -> float | None:
    values = [float(v) for v in values if v is not None]
    return float(np.mean(values)) if values else None


def pct(v: float | None) -> str:
    return "   -" if v is None else f"{100 * v:4.0f}"


def main() -> int:
    settings = Settings()
    path = Path(sys.argv[1])
    if not path.exists():
        path = settings.paths.sessions / sys.argv[1]
    events = SessionReader(path).events()
    print(f"Replaying {path.name} with no injected failures (cached for training)...", flush=True)
    records = clean_records(path, settings)
    by_kind = {k: [r for r in records if r.get("k") == k] for k in ("v", "a", "m")}

    print("\nPer step, after the 3 s guard. Camera: % of frames with a person at the desk, "
          "hands at keyboard height. Sound: mean probability. Phone: motion windows and % "
          "walking / carried.\n")  # fmt: skip
    head = (f"{'step':<13}{'label':<26}| {'desk%':>5} {'hands%':>6} | {'typing':>6} {'speech':>6}"
            f" {'steps':>6} | {'phone':>5} {'walk%':>5} {'carr%':>5}")  # fmt: skip
    print(head)
    print("-" * len(head))
    for start, stop, step, labels in step_intervals(events):
        a, b = start + GUARD_S, stop
        v = [r for r in by_kind["v"] if a <= r["t"] < b]
        au = [r for r in by_kind["a"] if a <= r["t"] < b]
        m = [r for r in by_kind["m"] if a <= r["t"] < b]
        label = ("desk " if labels["at_desk"] else "away ") + ("type " if labels["typing"] else "")
        label += ("talk " if labels["speaking"] else "") + labels["movement"]
        label += "" if labels["carried"] else " table"
        desk = mean(r.get("primary") is not None for r in v)
        hands = mean(bool(r.get("hands_low")) for r in v if r.get("primary") is not None)
        typing = mean(r["groups"].get("typing") for r in au)
        speech = mean(r["groups"].get("speech") for r in au)
        steps = mean(r["groups"].get("footsteps") for r in au)
        walk = mean(r.get("movement") == "walking" for r in m)
        carried = mean(r.get("carried") for r in m if r.get("carried") is not None)
        print(f"{step:<13}{label:<26}| {pct(desk):>5} {pct(hands):>6} | {pct(typing):>6} "
              f"{pct(speech):>6} {pct(steps):>6} | {len(m):>5} {pct(walk):>5} "
              f"{pct(carried):>5}")  # fmt: skip

    result = evaluate_session(path.name, records, events, DEFAULT_MODELS, None, GUARD_S)
    print(
        "\nStarting (rule-based) engine on this session: accuracy when it decides / share of "
        "steps decided (not unknown). Failure conditions remove the sensor for the middle 70%.\n"
    )
    for condition, c in result["conditions"].items():
        scores = c["methods"]["pramana"]
        cells = []
        for state, s in scores.items():
            acc = s.get("accuracy_when_decided")
            cov = s.get("coverage")
            cells.append(f"{state} {pct(acc).strip()}%/{pct(cov).strip()}%")
        print(f"{condition:<15} {'  '.join(cells)}   status errors {c['status_errors']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
