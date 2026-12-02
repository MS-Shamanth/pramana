"""Where a method is wrong while claiming 80% or more, per state and step (diagnosis).

uv run python scripts/confident_errors.py [session] [condition]
"""

from __future__ import annotations

import sys
from collections import Counter

import numpy as np

from pramana.config import Settings
from pramana.learn.dataset import label_value, step_intervals
from pramana.learn.experiments import (
    CONDITIONS,
    degrade,
    labels_on_grid,
    outage_for,
    run_equal_weight,
    run_pramana,
)  # fmt: skip
from pramana.learn.pipeline import clean_records
from pramana.protocols import GUARD_S
from pramana.recording import SessionReader
from pramana.scene.evidence import DEFAULT_MODELS
from pramana.scene.states import STATES


def main() -> int:
    settings = Settings()
    name = sys.argv[1] if len(sys.argv) > 1 else "20261201-210819-s1"
    condition = sys.argv[2] if len(sys.argv) > 2 else "normal"
    path = settings.paths.sessions / name
    events = SessionReader(path).events()
    records = clean_records(path, settings)
    end = max(r["t"] for r in records)
    labels = labels_on_grid(events, end, GUARD_S)
    outage = outage_for(events, CONDITIONS[condition])
    degraded = degrade(records, outage)
    runs = {"pramana": run_pramana(degraded, end, outage, DEFAULT_MODELS),
            "equal_weight": run_equal_weight(degraded, end, outage, DEFAULT_MODELS)}  # fmt: skip
    step_at = {}
    for start, stop, step, _ in step_intervals(events):
        for t in labels:
            if start <= t < stop:
                step_at[t] = step
    for method, preds in runs.items():
        print(f"\n== {method}, {condition}")
        for spec in STATES:
            where, by_status, n = Counter(), Counter(), 0
            for t, lab in labels.items():
                value = label_value(spec.key, lab)
                if value not in spec.values or t not in preds:
                    continue
                pred = preds[t][spec.key]
                p = (np.array([pred.probabilities[v] for v in spec.values])
                     if hasattr(pred, "probabilities") else np.asarray(pred))  # fmt: skip
                n += 1
                if p.max() >= 0.8 and spec.values[int(p.argmax())] != value:
                    where[
                        f"{step_at.get(t)}: said {spec.values[int(p.argmax())]}, was {value}"
                    ] += 1
                    by_status[getattr(pred, "status", "-")] += 1
            total = sum(where.values())
            if total:
                statuses = ", ".join(f"{k} {c}" for k, c in by_status.most_common())
                print(f"  {spec.key:<12} {total:4d} of {n} steps ({total / n:.0%})  [{statuses}]")
                for k, c in where.most_common(4):
                    print(f"      {c:4d}  {k}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
