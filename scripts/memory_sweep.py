"""How fast should an unsupported memory fade? Sensitivity of the scene engine to its dwell times.

    uv run python scripts/memory_sweep.py [session ...]

Every state's dwell times (how long it usually stays at each value) set how quickly a belief
without evidence drifts back to the prior. They are hand-set from everyday experience, not
learned. This scales all of them by 0.25, 0.5, 1 and 2 and reports, per failure condition,
balanced accuracy and confident mistakes (wrong while claiming 80% or more) over the states.
Run it on held-out sessions before changing the defaults; on the session the rules were tuned
on it is a development check only.
"""

from __future__ import annotations

import dataclasses
import sys

import numpy as np

from pramana.config import Settings
from pramana.learn.experiments import (
    CONDITIONS,
    degrade,
    health_at,
    labels_on_grid,
    outage_for,
    score,
)  # fmt: skip
from pramana.learn.pipeline import clean_records
from pramana.protocols import GUARD_S
from pramana.recording import SessionReader
from pramana.scene.engine import SceneEngine, _Tracker
from pramana.scene.states import STATES

SCALES = (0.25, 0.5, 1.0, 2.0)


def run_scaled(records, end, outage, scale: float) -> dict[float, dict]:
    engine = SceneEngine()
    engine.trackers = {
        spec.key: _Tracker(
            dataclasses.replace(spec, dwell_s=tuple(d * scale for d in spec.dwell_s)), engine.dt
        )
        for spec in STATES
    }
    stream = sorted((r for r in records if r.get("k") in ("v", "a", "m")), key=lambda r: r["t"])
    i, out, t = 0, {}, engine.dt
    while t <= end:
        while i < len(stream) and stream[i]["t"] <= t:
            engine.add(stream[i])
            i += 1
        engine.update(t, health_at(t, outage))
        out[t] = dict(engine.facts)
        t = round(t + engine.dt, 6)
    return out


def main() -> int:
    settings = Settings()
    names = sys.argv[1:] or [
        p.name for p in sorted(settings.paths.sessions.iterdir()) if p.is_dir()
    ]
    sessions = []
    for name in names:
        path = settings.paths.sessions / name
        events = SessionReader(path).events()
        records = clean_records(path, settings)
        end = max(r["t"] for r in records)
        sessions.append((events, records, end, labels_on_grid(events, end, GUARD_S)))
    print(f"sessions: {', '.join(names)}")
    print(f"{'condition':<18}{'dwell x':>8}{'bal. acc.':>11}{'confident wrong':>17}")
    for condition, failed in CONDITIONS.items():
        for scale in SCALES:
            bal, wrong = [], []
            for events, records, end, labels in sessions:
                outage = outage_for(events, failed)
                preds = run_scaled(degrade(records, outage), end, outage, scale)
                for entry in score(preds, labels).values():
                    if entry["balanced_accuracy"] is not None:
                        bal.append(entry["balanced_accuracy"])
                    wrong.append(entry["confident_wrong"])
            print(f"{condition:<18}{scale:>8.2f}{np.mean(bal):>11.3f}{np.mean(wrong):>16.1%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
