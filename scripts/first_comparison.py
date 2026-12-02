"""First comparison on real data: one guided session, starting (rule-based) evidence models.

Nothing is trained, so no session needs to be held out, and the full-input baseline (B3), which
needs training data, is left out. Each condition removes one sensor's records for the middle 70%
of the session, as in `pramana evaluate`. Writes docs/results/first_session.{json,md}.
    uv run python scripts/first_comparison.py [session]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pramana.config import Settings
from pramana.learn.calibration import cross_fitted
from pramana.learn.experiments import CONDITIONS, evaluate_session
from pramana.learn.pipeline import clean_records
from pramana.protocols import GUARD_S
from pramana.recording import SessionReader
from pramana.scene.evidence import DEFAULT_MODELS
from pramana.types import jsonable

OUT = Path(__file__).resolve().parents[1] / "docs" / "results"
METHODS = (("pramana", "Pramana"), ("last_observation", "B1 last observation"),
           ("equal_weight", "B2 equal weights"))  # fmt: skip
NAMES = {"normal": "All sensors", "camera_failure": "Camera failed",
         "audio_failure": "Microphone failed", "motion_failure": "Phone failed"}  # fmt: skip
STATES = ("at_desk", "typing", "speaking", "movement")  # the states this script varies


def cell(m: dict | None) -> str:
    if not m:
        return "–"
    acc = m.get("balanced_accuracy")
    return f"{acc:.2f}" if acc is not None else f"{m['accuracy']:.2f}*"


def main() -> int:
    settings = Settings()
    name = sys.argv[1] if len(sys.argv) > 1 else "20261201-210819-s1"
    path = settings.paths.sessions / name
    events = SessionReader(path).events()
    records = clean_records(path, settings)
    result = evaluate_session(name, records, events, DEFAULT_MODELS, None, GUARD_S)
    calibration = {c: cross_fitted({name: result["conditions"][c].pop("_groups")})
                   for c in CONDITIONS}  # fmt: skip

    lines = [
        f"# First comparison on real data: session {name.split('-')[-1]}",
        "",
        "One guided workspace session (351 s) recorded on the build laptop with the webcam, the "
        "raw microphone array and an Android phone in a pocket. The phone stopped sending at "
        "128 s (its screen turned off), so the phone saw only the first four steps. Evidence "
        "models are the starting rules; nothing was trained. Each failure condition removes one "
        "sensor for the middle 70% of the session and scores that span. Cells are balanced "
        "accuracy (an asterisk marks plain accuracy where the span holds only one value).",
        "",
        "**These are development numbers, not a held-out test.** After a first run on this "
        "session, the typing-sound thresholds, the weight of hands at desk height and the camera "
        "movement thresholds were adjusted to what this session showed (see PROGRESS.md, Day 2). "
        "The held-out results come from `pramana evaluate` on new sessions.",
        "",
    ]
    for state in STATES:
        lines += [f"### {state.replace('_', ' ').capitalize()}", "",
                  "| Method | " + " | ".join(NAMES[c] for c in CONDITIONS) + " |",
                  "|---" * (len(CONDITIONS) + 1) + "|"]  # fmt: skip
        for key, label in METHODS:
            cells = [
                cell(result["conditions"][c]["methods"].get(key, {}).get(state)) for c in CONDITIONS
            ]
            lines.append(f"| {label} | " + " | ".join(cells) + " |")
        honest = []
        for c in CONDITIONS:
            m = result["conditions"][c]["methods"]["pramana"].get(state, {})
            if "coverage" in m:
                honest.append(f"{NAMES[c].lower()}: decided {m['coverage']:.0%} of the time, "
                              f"right {m['accuracy_when_decided']:.0%} of those")  # fmt: skip
        lines += ["", "Pramana " + "; ".join(honest) + ".", ""]
    lines += ["### Confident mistakes", "",
              "Share of scored steps where a method was wrong while claiming 80% or more, summed "
              "over the four states above (lower is better). Balanced accuracy cannot show this, "
              "because it scores an honest \"unknown\" by the value it leans towards.", "",
              "| Method | " + " | ".join(NAMES[c] for c in CONDITIONS) + " |",
              "|---" * (len(CONDITIONS) + 1) + "|"]  # fmt: skip
    for key, label in METHODS:
        cells = []
        for c in CONDITIONS:
            scores = result["conditions"][c]["methods"].get(key, {})
            rates = [scores[s]["confident_wrong"] for s in STATES if s in scores]
            cells.append(f"{sum(rates) / len(rates):.1%}" if rates else "–")
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    lines.append("")
    errors = {NAMES[c]: result["conditions"][c]["status_errors"] for c in CONDITIONS}
    lines += ["### Honesty", "",
              "Status errors (a fact labelled observed without a healthy sensor that observes it): "
              + ", ".join(f"{k.lower()} {v}" for k, v in errors.items()) + ".", "",
              "| Condition | Predictions | ECE | Brier |", "|---|---|---|---|"]  # fmt: skip
    for c in CONDITIONS:
        b = calibration[c]["before"]
        if b["n"]:
            lines.append(f"| {NAMES[c]} | {b['n']} | {b['ece']:.3f} | {b['brier']:.3f} |")
    lines += ["", "ECE: expected calibration error of Pramana's probabilities (lower is "
              "better). One session is too little to fit and test a temperature, so none is "
              "applied.", ""]  # fmt: skip

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "first_session.md").write_text("\n".join(lines), encoding="utf-8")
    keep = {"session": name, "conditions": result["conditions"], "calibration": calibration}
    (OUT / "first_session.json").write_text(json.dumps(jsonable(keep), indent=1), encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
