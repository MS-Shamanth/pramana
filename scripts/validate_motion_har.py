"""Check Pramana's phone-motion features on real phone data from a public dataset.

Dataset: UCI Human Activity Recognition Using Smartphones (Anguita et al., 2013; CC BY 4.0).
30 people wore a smartphone on the waist; accelerometer and gyroscope were recorded at 50 Hz in
2.56 s windows. Activities are mapped to Pramana's movement labels: the three walking activities
-> walking; sitting, standing and lying -> still. (The dataset has no "moving in the chair"
class, so "moving" counts as not walking.)

Downloads about 60 MB into data/external/ the first time.
    uv run python scripts/validate_motion_har.py
"""

from __future__ import annotations

import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

import numpy as np

from pramana.config import ROOT
from pramana.perception.motion import motion_features
from pramana.types import MotionSample

URL = (
    "https://archive.ics.uci.edu/static/public/240/human+activity+recognition+using+smartphones.zip"
)
CACHE = ROOT / "data" / "external" / "uci_har"
G = 9.80665
WALKING = {1, 2, 3}  # walking, walking upstairs, walking downstairs
STILL = {4, 5, 6}  # sitting, standing, lying


def download() -> Path:
    folder = CACHE / "UCI HAR Dataset"
    if folder.exists():
        return folder
    CACHE.mkdir(parents=True, exist_ok=True)
    print("Downloading UCI HAR (about 60 MB)...", flush=True)
    data = urllib.request.urlopen(URL, timeout=600).read()
    with zipfile.ZipFile(io.BytesIO(data)) as outer:
        inner_name = next(n for n in outer.namelist() if n.endswith(".zip"))
        with zipfile.ZipFile(io.BytesIO(outer.read(inner_name))) as inner:
            inner.extractall(CACHE)
    return folder


def load(folder: Path, split: str):
    signals = folder / split / "Inertial Signals"

    def read(name: str) -> np.ndarray:
        return np.loadtxt(signals / f"{name}_{split}.txt")

    total = np.stack([read(f"total_acc_{a}") for a in "xyz"], axis=-1) * G  # g -> m/s^2
    body = np.stack([read(f"body_acc_{a}") for a in "xyz"], axis=-1) * G
    gyro = np.stack([read(f"body_gyro_{a}") for a in "xyz"], axis=-1) * 180 / np.pi  # rad/s
    labels = np.loadtxt(folder / split / f"y_{split}.txt", dtype=int)
    subjects = np.loadtxt(folder / split / f"subject_{split}.txt", dtype=int)
    return total, body, gyro, labels, subjects


def window_samples(total, body, gyro) -> list[MotionSample]:
    out = []
    for k in range(total.shape[0]):
        t = k / 50.0
        # Pramana's rotation order is alpha (z), beta (x), gamma (y)
        rot = (float(gyro[k, 2]), float(gyro[k, 0]), float(gyro[k, 1]))
        out.append(
            MotionSample(k, t, t, t, tuple(map(float, total[k])), tuple(map(float, body[k])), rot)
        )
    return out


def main() -> int:
    folder = download()
    results = {}
    for split in ("train", "test"):
        total, body, gyro, labels, subjects = load(folder, split)
        truth, predicted = [], []
        for i in range(len(labels)):
            if labels[i] not in WALKING | STILL:
                continue
            f = motion_features(window_samples(total[i], body[i], gyro[i]))
            truth.append(labels[i] in WALKING)
            predicted.append(f["movement"] == "walking")
        truth_a, pred_a = np.array(truth), np.array(predicted)
        tp = int((truth_a & pred_a).sum())
        tn = int((~truth_a & ~pred_a).sum())
        recall_walk = tp / max(int(truth_a.sum()), 1)
        recall_still = tn / max(int((~truth_a).sum()), 1)
        results[split] = {
            "windows": len(truth),
            "subjects": int(len(set(subjects))),
            "walking_recall": round(recall_walk, 4),
            "not_walking_recall": round(recall_still, 4),
            "balanced_accuracy": round((recall_walk + recall_still) / 2, 4),
        }
        print(f"{split}: {results[split]}")
    out = ROOT / "docs" / "results" / "motion_uci_har.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=1), encoding="utf-8")
    print(f"saved {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
