"""How quickly speech is picked up, and how strong each trained evidence model is (diagnosis).

    uv run python scripts/speech_onset.py [session]

Prints the AST speech probability and Pramana's "speaking" probability for the first seconds of
the talk step, with the starting rules and with the trained models, and the largest evidence
each trained (state, sensor) model gave per step over the session.
"""

from __future__ import annotations

import sys
from collections import defaultdict

from pramana.config import Settings
from pramana.learn.dataset import step_intervals
from pramana.learn.models import load_models
from pramana.learn.pipeline import clean_records
from pramana.recording import SessionReader
from pramana.scene import SceneEngine
from pramana.types import Status

OK = {"camera": Status.OK, "microphone": Status.OK, "phone": Status.OK}


def run(records, end, models):
    engine = SceneEngine(models=models)
    stream = sorted((r for r in records if r.get("k") in ("v", "a", "m")), key=lambda r: r["t"])
    i, t, out = 0, 0.5, {}
    strength = defaultdict(float)
    while t <= end:
        while i < len(stream) and stream[i]["t"] <= t:
            engine.add(stream[i])
            i += 1
        engine.update(t, OK)
        out[t] = engine.facts["speaking"].probabilities["yes"]
        for f in engine.facts.values():
            for e in f.evidence:
                strength[(f.key, e["sensor"])] = max(
                    strength[(f.key, e["sensor"])], e["strength"] / max(e["weight"], 1e-6)
                )
        t = round(t + 0.5, 6)
    return out, strength


def main() -> int:
    settings = Settings()
    name = sys.argv[1] if len(sys.argv) > 1 else "20261203-194608-s2"
    path = settings.paths.sessions / name
    records = clean_records(path, settings)
    end = max(r["t"] for r in records)
    talk = next(
        a for a, _, step, _ in step_intervals(SessionReader(path).events()) if step == "talk"
    )
    sound = {round(r["t"] * 2) / 2: r["groups"]["speech"] for r in records if r.get("k") == "a"}
    rules, rule_strength = run(records, end, None)
    learned = settings.paths.models / "scene" / "learned.json"
    trained, trained_strength = run(records, end, load_models(learned))
    print(f"talk step starts at {talk:.1f} s")
    print("   t   AST speech   rules p(speaking)   trained p(speaking)")
    t = round(talk * 2) / 2 - 2.0
    while t <= talk + 8.0:
        print(
            f"{t - talk:+5.1f}   {sound.get(t, float('nan')):9.2f}   {rules.get(t, 0):17.2f}"
            f"   {trained.get(t, 0):19.2f}"
        )
        t += 0.5
    print("\nlargest evidence per step (log-likelihood ratio before weighting): rules / trained")
    for key in sorted(trained_strength):
        print(
            f"  {key[0]:<13}{key[1]:<12}{rule_strength.get(key, 0):6.1f} / "
            f"{trained_strength[key]:6.1f}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
