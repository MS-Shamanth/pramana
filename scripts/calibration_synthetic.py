"""Calibration mechanics on synthetic sessions (a development check, not a result).

uv run python scripts/calibration_synthetic.py
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from pramana.learn.calibration import cross_fitted
from pramana.learn.dataset import examples_from_records
from pramana.learn.experiments import CONDITIONS, FullInput, evaluate_session
from pramana.learn.models import load_models, save_models, train_models
from pramana.learn.synthetic import synthetic_session


def main() -> None:
    records, events = synthetic_session(1)
    examples = examples_from_records("train", records, events)
    params, _ = train_models(examples)
    with tempfile.TemporaryDirectory() as folder:
        save_models(params, Path(folder) / "learned.json")
        models = load_models(Path(folder) / "learned.json")
    full = FullInput(examples)
    folds = []
    for seed in (2, 3, 4):
        r, e = synthetic_session(seed)
        folds.append(evaluate_session(f"s{seed}", r, e, models, full, 3.0))
    for condition in CONDITIONS:
        c = cross_fitted({f["session"]: f["conditions"][condition]["_groups"] for f in folds})
        b, a = c["before"], c["after"]
        print(f"{condition:<15} n={b['n']:5d}  ECE {b['ece']:.3f} -> {a['ece']:.3f}  "
              f"Brier {b['brier']:.3f} -> {a['brier']:.3f}  T={c['temperature']:.2f}")  # fmt: skip
        for row in b["bins"]:
            print(
                f"    {row['lo']:.1f}-{row['hi']:.1f}  n={row['n']:5d}  "
                f"confidence {row['confidence']:.2f}  accuracy {row['accuracy']:.2f}"
            )


if __name__ == "__main__":
    main()
