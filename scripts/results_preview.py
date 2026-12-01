"""Preview the dashboard's results view with SYNTHETIC numbers, then remove them (UI review only).

Writes docs/results/experiments.json from synthetic sessions, takes a screenshot of the running
dashboard, and deletes the file again, so synthetic numbers are never mistaken for results.
    uv run python scripts/results_preview.py
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from pramana.learn.calibration import cross_fitted
from pramana.learn.dataset import examples_from_records
from pramana.learn.experiments import CONDITIONS, FullInput, evaluate_session
from pramana.learn.models import load_models, save_models, train_models
from pramana.learn.pipeline import summarise
from pramana.learn.synthetic import synthetic_session

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "docs" / "results" / "experiments.json"
SHOT = Path(__file__).resolve().parent / "screenshot.py"


def main() -> None:
    if RESULTS.exists():
        raise SystemExit("real results exist; not overwriting them")
    records, events = synthetic_session(1)
    examples = examples_from_records("train", records, events)
    params, _ = train_models(examples)
    with tempfile.TemporaryDirectory() as folder:
        save_models(params, Path(folder) / "learned.json")
        models = load_models(Path(folder) / "learned.json")
    full = FullInput(examples)
    folds = [evaluate_session(f"synthetic-{s}", *synthetic_session(s), models, full, 3.0)
             for s in (2, 3, 4)]  # fmt: skip
    calibration = {c: cross_fitted({f["session"]: f["conditions"][c].pop("_groups") for f in folds})
                   for c in CONDITIONS}  # fmt: skip
    report = {"sessions": [f["session"] for f in folds], "summary": summarise(folds),
              "calibration": calibration}  # fmt: skip
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(json.dumps(report, default=str), encoding="utf-8")
    try:
        out = ROOT / "docs" / "screenshots" / "results-preview-synthetic.png"
        subprocess.run([sys.executable, str(SHOT), "http://127.0.0.1:8000/", str(out), "1600",
                        "2600"], check=False, timeout=120)  # fmt: skip
    finally:
        RESULTS.unlink()
    print("synthetic results removed:", not RESULTS.exists())


if __name__ == "__main__":
    main()
