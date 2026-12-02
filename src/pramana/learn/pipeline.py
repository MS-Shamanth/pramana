"""Commands behind ``pramana train`` and ``pramana evaluate``.

1. Every guided recording is replayed once with all sensors healthy; its perception records are
   cached in the session folder (``clean_outputs.jsonl``), so later runs are fast.
2. ``train`` builds labelled examples from the training sessions and fits one evidence model per
   state and sensor (``models/scene/learned.json``).
3. ``evaluate`` holds out each session in turn (leave-one-session-out), trains on the others, and
   runs every condition and method on the held-out session.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from ..config import Settings
from ..protocols import GUARD_S
from ..recording import SessionReader, list_sessions
from ..types import jsonable
from .calibration import cross_fitted
from .dataset import Example, examples_from_records
from .experiments import CONDITIONS, METHODS, FullInput, evaluate_session
from .models import load_models, save_models, train_models

CACHE = "clean_outputs.jsonl"


def guided_sessions(settings: Settings, exclude: tuple[str, ...] = ()) -> list[Path]:
    """Guided recordings, minus any whose name contains one of ``exclude``."""
    out = []
    for path in list_sessions(settings.paths.sessions):
        if any(x in path.name for x in exclude):
            continue
        if any(e.get("type") == "step" for e in SessionReader(path).events()):
            out.append(path)
    return out


def clean_records(session: Path, settings: Settings, vision=None, audio=None) -> list[dict]:
    """Perception records from a replay with no injected failures (cached)."""
    cache = session / CACHE
    if cache.exists():
        return [json.loads(line) for line in cache.read_text(encoding="utf-8").splitlines()]
    from ..replay import replay_session

    records = jsonable(replay_session(session, settings, vision=vision, audio=audio, episodes=[]))
    # Write to a temporary file first: an interrupted run must not leave a partial cache behind.
    partial = cache.with_suffix(".partial")
    with open(partial, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, separators=(",", ":")) + "\n")
    partial.replace(cache)
    return records


def load_examples(sessions: list[Path], settings: Settings) -> dict[str, tuple]:
    """For each session: (records, events, examples)."""
    vision = audio = None
    data = {}
    for path in sessions:
        if not (path / CACHE).exists() and vision is None:
            from ..perception.audio import AudioPerception
            from ..perception.vision import VisionPerception

            vision = VisionPerception(settings.vision, settings.paths.models)
            vision.warmup(settings.camera.height, settings.camera.width)
            audio = AudioPerception(settings.audio)
            audio.warmup()
        records = clean_records(path, settings, vision, audio)
        events = SessionReader(path).events()
        data[path.name] = (records, events, examples_from_records(path.name, records, events))
    return data


def train(settings: Settings, out: Path, exclude: tuple[str, ...] = ()) -> dict:
    sessions = guided_sessions(settings, exclude)
    if not sessions:
        raise SystemExit("No guided recordings yet: record some on http://127.0.0.1:8000/guide")
    data = load_examples(sessions, settings)
    examples: list[Example] = [e for _, _, ex in data.values() for e in ex]
    params, report = train_models(examples)
    save_models(params, out)
    return {"sessions": list(data), "examples": len(examples), "models": report}


def evaluate(
    settings: Settings, exclude: tuple[str, ...] = (), train_only: tuple[str, ...] = ()
) -> dict:
    """Leave one session out. Sessions matching ``train_only`` (for example the session the rules
    were tuned on) are used for training but never held out, so they cannot flatter the scores."""
    sessions = guided_sessions(settings, exclude)
    scored = [p.name for p in sessions if not any(x in p.name for x in train_only)]
    if len(sessions) < 2 or not scored:
        raise SystemExit(
            "Evaluation needs at least two guided recordings, one of them not training-only."
        )
    data = load_examples(sessions, settings)
    results = []
    for held_out in scored:
        training = [e for name, (_, _, ex) in data.items() if name != held_out for e in ex]
        params, _ = train_models(training)
        tmp = settings.paths.models / "scene" / f"_fold_{held_out}.json"
        save_models(params, tmp)
        models = load_models(tmp)
        tmp.unlink()
        records, events, _ = data[held_out]
        results.append(
            evaluate_session(held_out, records, events, models, FullInput(training), GUARD_S)
        )
    calibration = {}
    for condition in CONDITIONS:
        per_session = {f["session"]: f["conditions"][condition].pop("_groups") for f in results}
        calibration[condition] = cross_fitted(per_session)
    return {
        "sessions": scored,
        "train_only": [name for name in data if name not in scored],
        "folds": results,
        "summary": summarise(results),
        "calibration": calibration,
    }


def summarise(folds: list[dict]) -> dict:
    """Mean of each metric over held-out sessions, per condition, method and state."""
    summary: dict = {}
    for condition in CONDITIONS:
        for method in METHODS:
            per_state: dict = {}
            for fold in folds:
                scores = fold["conditions"][condition]["methods"].get(method, {})
                for state, metrics in scores.items():
                    for metric, value in metrics.items():
                        if isinstance(value, (int, float)) and value is not None:
                            per_state.setdefault(state, {}).setdefault(metric, []).append(value)
            summary.setdefault(condition, {})[method] = {
                s: {m: float(np.nanmean(v)) for m, v in metrics.items()}
                for s, metrics in per_state.items()
            }
        summary[condition]["status_errors"] = int(
            sum(f["conditions"][condition]["status_errors"] for f in folds)
        )
    return summary


def markdown_report(result: dict) -> str:
    """Tables of balanced accuracy and Brier score per condition (lower Brier is better)."""
    summary = result["summary"]
    lines = [f"Held-out sessions (leave-one-session-out): {', '.join(result['sessions'])}"]
    if result.get("train_only"):
        lines.append(
            f"Training only, never scored: {', '.join(result['train_only'])} "
            "(the rules were tuned on it)"
        )
    lines.append("")
    for condition in CONDITIONS:
        lines += [f"### {condition.replace('_', ' ').capitalize()}", ""]
        states = sorted({s for m in METHODS for s in summary[condition].get(m, {})})
        lines.append("| Method | " + " | ".join(states) + " |")
        lines.append("|---" * (len(states) + 1) + "|")
        for method in METHODS:
            scores = summary[condition].get(method, {})
            cells = []
            for s in states:
                m = scores.get(s, {})
                acc = m.get("balanced_accuracy", m.get("accuracy"))
                cells.append(
                    "–" if acc is None else f"{acc:.2f} / {m.get('brier', float('nan')):.2f}"
                )
            lines.append(f"| {method} | " + " | ".join(cells) + " |")
        lines += ["", f"Status errors (observed without a healthy direct sensor): "
                  f"{summary[condition]['status_errors']}", ""]  # fmt: skip
    lines.append("Cells: balanced accuracy / Brier score.")
    lines += ["", "### Confident mistakes", "",
              "Share of steps wrong while claiming 80% or more, mean over the states (lower is "
              "better).", "",
              "| Method | " + " | ".join(c.replace("_", " ") for c in CONDITIONS) + " |",
              "|---" * (len(CONDITIONS) + 1) + "|"]  # fmt: skip
    for method in METHODS:
        cells = []
        for condition in CONDITIONS:
            values = [m["confident_wrong"] for m in summary[condition].get(method, {}).values()
                      if "confident_wrong" in m]  # fmt: skip
            cells.append(f"{np.mean(values):.1%}" if values else "–")
        lines.append(f"| {method} | " + " | ".join(cells) + " |")
    calibration = result.get("calibration")
    if calibration:
        lines += ["", "### Calibration of Pramana's probabilities", "",
                  "| Condition | Predictions | ECE | ECE after scaling | Brier | Brier after "
                  "scaling | Temperature |", "|---|---|---|---|---|---|---|"]  # fmt: skip
        for condition in CONDITIONS:
            c = calibration.get(condition)
            if not c or not c["before"]["n"]:
                continue
            b, a = c["before"], c["after"]
            lines.append(f"| {condition.replace('_', ' ')} | {b['n']} | {b['ece']:.3f} | "
                         f"{a['ece']:.3f} | {b['brier']:.3f} | {a['brier']:.3f} | "
                         f"{c['temperature']:.2f} |")  # fmt: skip
        lines += ["", "ECE: expected calibration error (lower is better). Scaling uses a "
                  "temperature fitted on the other held-out sessions (cross-fitted)."]  # fmt: skip
    return "\n".join(lines)
