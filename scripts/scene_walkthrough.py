"""Print what the scene engine says, step by step, through the demo script (synthetic inputs).

Useful for checking statements and status changes before recording the demo video:
    uv run python scripts/scene_walkthrough.py
"""

from __future__ import annotations

from pramana.learn.dataset import step_intervals
from pramana.learn.synthetic import synthetic_session
from pramana.protocols import PROTOCOLS
from pramana.scene import SceneEngine
from pramana.types import Status

FAILURE_RECORDS = {"camera": "v", "microphone": "a", "phone": "m"}


def main() -> None:
    records, events = synthetic_session(7, "demo")
    steps = {s["id"]: s for s in PROTOCOLS["demo"]["steps"]}
    intervals = step_intervals(events)
    engine = SceneEngine()
    stream = sorted(records, key=lambda r: r["t"])
    failed: set[str] = set()
    i, t = 0, 0.5
    end = intervals[-1][1]
    for start, stop, step_id, _ in intervals:
        for sensor, kind in steps[step_id]["failures"].items():
            (failed.add if kind else failed.discard)(sensor)
        print(f"\n=== {start:5.1f} s  {step_id}: {steps[step_id]['text']}")
        print(f"    failed sensors: {', '.join(sorted(failed)) or 'none'}")
        shown = {}
        while t < stop and t <= end:
            while i < len(stream) and stream[i]["t"] <= t:
                r = stream[i]
                i += 1
                if not any(FAILURE_RECORDS[s] == r["k"] for s in failed):
                    engine.add(r)
            health = {s: (Status.FAILED if s in failed else Status.OK) for s in FAILURE_RECORDS}
            for record in engine.update(t, health):
                if record["k"] == "r":
                    verdict = "confirmed" if record["confirmed"] else "contradicted"
                    print(f"    {t:5.1f} s  REVALIDATION {record['title']}: {verdict}")
            for key, fact in engine.facts.items():
                summary = (fact.status, fact.value)
                if shown.get(key) != summary:
                    shown[key] = summary
                    line = f"{fact.title:<14} {fact.status:<10} {fact.probability:4.2f}"
                    print(f"    {t:5.1f} s  {line}  {fact.statement}")
            t = round(t + 0.5, 6)


if __name__ == "__main__":
    main()
