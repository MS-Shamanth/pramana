"""Experiments: how well each method knows the scene when a sensor fails (REQUIREMENTS §7).

A recording is replayed once with all sensors healthy; its perception records and step labels
are cached. Each condition then removes one sensor's records for the middle of the session and
marks that sensor FAILED (record-level dropout), so every method sees exactly the same data.

Methods:

- ``pramana``: the scene engine (health weights, memory that fades at each state's pace, trust
  rebuilt after recovery, honest status).
- ``last_observation`` (B1): a failed sensor's last output is kept as if it were current.
- ``equal_weight`` (B2): the remaining sensors' outputs are averaged, with no reliability and no
  memory.
- ``full_input`` (B3): one classifier over all sensors' features, trained on complete data;
  missing features are filled with training averages.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ..scene.engine import SceneEngine
from ..scene.evidence import EvidenceModel, Observations
from ..scene.states import STATES
from ..types import Status
from .dataset import FEATURES, Example, label_value, step_intervals

RECORD_KIND = {"camera": "v", "microphone": "a", "phone": "m"}
CONDITIONS = {
    "normal": (),
    "camera_failure": ("camera",),
    "audio_failure": ("microphone",),
    "motion_failure": ("phone",),
}
METHODS = ("pramana", "last_observation", "equal_weight", "full_input")
DETECTION_DELAY_S = 0.25  # measured live on Day 1 (0.2-0.55 s); used for record-level failures
CONFIDENT = 0.8  # a prediction this sure or surer counts as a confident claim


@dataclass
class Outage:
    sensors: tuple[str, ...]
    start: float
    end: float


def outage_for(events: list[dict], sensors: tuple[str, ...]) -> Outage | None:
    """The middle 70% of the labelled part of a session."""
    intervals = step_intervals(events)
    if not intervals or not sensors:
        return None
    a = min(s for s, _, _, _ in intervals)
    b = max(e for _, e, _, _ in intervals)
    return Outage(sensors, a + 0.15 * (b - a), a + 0.85 * (b - a))


def degrade(records: list[dict], outage: Outage | None, freeze: bool = False) -> list[dict]:
    """Remove (or, with ``freeze``, repeat the last value of) failed sensors' records."""
    if outage is None:
        return list(records)
    kinds = {RECORD_KIND[s] for s in outage.sensors}
    out, last = [], {}
    for r in sorted(records, key=lambda r: r["t"]):
        k = r.get("k")
        inside = outage.start <= r["t"] < outage.end
        if k in kinds and inside:
            if freeze and k in last:
                out.append({**last[k], "t": r["t"]})
            continue
        if k in kinds:
            last[k] = r
        out.append(r)
    return out


def health_at(t: float, outage: Outage | None, freeze: bool = False) -> dict[str, Status]:
    health = {s: Status.OK for s in ("camera", "microphone", "phone")}
    if outage and not freeze and outage.start + DETECTION_DELAY_S <= t < outage.end:
        for s in outage.sensors:
            health[s] = Status.FAILED
    return health


def _grid(records: list[dict], end: float, dt: float = 0.5):
    """Yield (t, Observations-so-far) on the scene grid."""
    stream = sorted((r for r in records if r.get("k") in ("v", "a", "m")), key=lambda r: r["t"])
    obs, i, t = Observations(), 0, dt
    while t <= end:
        while i < len(stream) and stream[i]["t"] <= t:
            obs.add(stream[i])
            i += 1
        yield t, obs
        t = round(t + dt, 6)


def run_pramana(records, end, outage, models=None) -> dict[float, dict]:
    engine = SceneEngine(models=models)
    stream = sorted((r for r in records if r.get("k") in ("v", "a", "m")), key=lambda r: r["t"])
    i, out = 0, {}
    t = engine.dt
    while t <= end:
        while i < len(stream) and stream[i]["t"] <= t:
            engine.add(stream[i])
            i += 1
        engine.update(t, health_at(t, outage))
        out[t] = {k: f for k, f in engine.facts.items()}
        t = round(t + engine.dt, 6)
    return out


def _softmax(x: np.ndarray) -> np.ndarray:
    x = x - x.max()
    return np.exp(x) / np.exp(x).sum()


def run_equal_weight(records, end, outage, models) -> dict[float, dict]:
    """B2: average the available sensors' posteriors at each moment; no memory, no weights."""
    out = {}
    for t, obs in _grid(records, end):
        now = obs.at(t)
        health = health_at(t, outage)
        facts = {}
        for spec in STATES:
            posts = []
            for sensor, model in models[spec.key].items():
                if health[sensor] == Status.FAILED:
                    continue
                result = model(now)
                if result is not None:
                    posts.append(_softmax(np.asarray(result[0]) + np.log(spec.prior)))
            p = np.mean(posts, axis=0) if posts else np.array(spec.prior, dtype=float)
            facts[spec.key] = p
        out[t] = facts
    return out


def run_last_observation(records, end, outage, models) -> dict[float, dict]:
    """B1: the failed sensor's last output is repeated as if it were still current."""
    frozen = degrade(records, outage, freeze=True)
    out = {}
    engine_like = run_equal_weight(frozen, end, None, models)
    for t, facts in engine_like.items():
        out[t] = facts
    return out


class FullInput:
    """B3: early fusion of all sensors' features, trained only on complete examples."""

    def __init__(self, examples: list[Example]) -> None:
        from sklearn.linear_model import LogisticRegression

        self.models, self.means = {}, {}
        sensors = ("camera", "microphone", "phone")
        for spec in STATES:
            rows, ys = [], []
            for e in examples:
                value = label_value(spec.key, e.labels)
                if value not in spec.values or any(e.features.get(s) is None for s in sensors):
                    continue
                rows.append(np.concatenate([e.features[s] for s in sensors]))
                ys.append(spec.values.index(value))
            if len(set(ys)) < 2:
                continue
            x, y = np.vstack(rows), np.array(ys)
            mean, scale = x.mean(axis=0), x.std(axis=0) + 1e-6
            model = LogisticRegression(C=0.5, max_iter=2000, class_weight="balanced")
            model.fit((x - mean) / scale, y)
            self.models[spec.key] = (model, mean, scale)
        self.feature_means = {}
        for s in sensors:
            xs = [e.features[s] for e in examples if e.features.get(s) is not None]
            if xs:
                self.feature_means[s] = np.mean(xs, axis=0)

    def run(self, records, end, outage) -> dict[float, dict]:
        out = {}
        for t, obs in _grid(records, end):
            now = obs.at(t)
            health = health_at(t, outage)
            parts = []
            for s in ("camera", "microphone", "phone"):
                x = FEATURES[s](now) if health[s] != Status.FAILED else None
                parts.append(x if x is not None else self.feature_means.get(s))
            facts = {}
            for spec in STATES:
                entry = self.models.get(spec.key)
                if entry is None or any(p is None for p in parts):
                    facts[spec.key] = np.array(spec.prior, dtype=float)
                    continue
                model, mean, scale = entry
                proba = model.predict_proba(((np.concatenate(parts) - mean) / scale)[None])[0]
                p = np.full(len(spec.values), 1e-6)
                p[model.classes_] = proba
                facts[spec.key] = p / p.sum()
            out[t] = facts
        return out


# ----- scoring ----------------------------------------------------------------------------
def labels_on_grid(events: list[dict], end: float, guard: float, dt: float = 0.5):
    intervals = step_intervals(events)
    out = {}
    t = dt
    while t <= end:
        for start, stop, _, labels in intervals:
            if start + guard <= t < stop:
                out[t] = labels
                break
        t = round(t + dt, 6)
    return out


def ece(confidence: np.ndarray, correct: np.ndarray, bins: int = 10) -> float:
    edges = np.linspace(0, 1, bins + 1)
    total = 0.0
    for lo, hi in zip(edges[:-1], edges[1:], strict=True):
        inside = (confidence > lo) & (confidence <= hi)
        if inside.any():
            total += inside.mean() * abs(confidence[inside].mean() - correct[inside].mean())
    return float(total)


def score(predictions: dict, grid_labels: dict, window: tuple[float, float] | None = None) -> dict:
    """Per-state metrics for one method on one session (optionally inside a time window)."""
    from sklearn.metrics import balanced_accuracy_score, f1_score

    results = {}
    for spec in STATES:
        y, probs, statuses = [], [], []
        for t, step_labels in grid_labels.items():
            if window and not (window[0] <= t < window[1]):
                continue
            value = label_value(spec.key, step_labels)
            if value not in spec.values or t not in predictions:
                continue
            pred = predictions[t][spec.key]
            if hasattr(pred, "probabilities"):  # a scene-engine fact
                p = np.array([pred.probabilities[v] for v in spec.values])
                statuses.append(pred.status)
            else:
                p = np.asarray(pred, dtype=float)
            y.append(spec.values.index(value))
            probs.append(p)
        if not y:
            continue
        y_arr, p_arr = np.array(y), np.vstack(probs)
        guess = p_arr.argmax(axis=1)
        onehot = np.eye(len(spec.values))[y_arr]
        both = len(set(y)) > 1  # balanced accuracy and F1 need both values present
        labels_present = sorted(set(y))
        entry = {
            "n": len(y),
            "accuracy": float((guess == y_arr).mean()),
            "balanced_accuracy": float(balanced_accuracy_score(y_arr, guess)) if both else None,
            "macro_f1": (
                float(f1_score(y_arr, guess, average="macro", labels=labels_present))
                if both
                else None
            ),
            "brier": float(((p_arr - onehot) ** 2).sum(axis=1).mean()),
            "ece": ece(p_arr.max(axis=1), (guess == y_arr).astype(float)),
            # Wrong while claiming at least 80%: the failure Pramana exists to avoid. Balanced
            # accuracy cannot see it, because it scores an honest "unknown" by its leaning value.
            "confident_wrong": float(((p_arr.max(axis=1) >= CONFIDENT) & (guess != y_arr)).mean()),
        }
        if statuses:
            decided = np.array([s != "unknown" for s in statuses])
            entry["coverage"] = float(decided.mean())
            entry["accuracy_when_decided"] = (
                float((guess[decided] == y_arr[decided]).mean()) if decided.any() else math.nan
            )
            entry["statuses"] = {s: statuses.count(s) for s in sorted(set(statuses))}
        results[spec.key] = entry
    return results


def prediction_groups(predictions: dict, grid_labels: dict, window=None) -> list[tuple]:
    """(probabilities, labels) arrays per state, for calibration (``pramana.learn.calibration``)."""
    groups = []
    for spec in STATES:
        rows, ys = [], []
        for t, step_labels in grid_labels.items():
            if window and not (window[0] <= t < window[1]):
                continue
            value = label_value(spec.key, step_labels)
            fact = predictions.get(t, {}).get(spec.key)
            if value not in spec.values or fact is None:
                continue
            rows.append([fact.probabilities[v] for v in spec.values])
            ys.append(spec.values.index(value))
        if ys:
            groups.append((np.array(rows, dtype=float), np.array(ys)))
    return groups


def status_errors(predictions: dict, outage: Outage | None) -> int:
    """Facts labelled observed while none of their direct sensor sets was healthy."""
    errors = 0
    for t, facts in predictions.items():
        healthy = {s for s, st in health_at(t, outage).items() if st == Status.OK}
        for spec in STATES:
            fact = facts.get(spec.key)
            if fact is not None and getattr(fact, "status", None) == "observed":
                if not any(d <= healthy for d in spec.direct):
                    errors += 1
    return errors


def evaluate_session(
    name: str,
    records: list[dict],
    events: list[dict],
    models: dict[str, dict[str, EvidenceModel]],
    full_input: FullInput | None,
    guard: float,
) -> dict:
    """All conditions and methods for one held-out session."""
    labels = None
    end = max((r["t"] for r in records), default=0.0)
    labels = labels_on_grid(events, end, guard)
    out = {}
    for condition, sensors in CONDITIONS.items():
        outage = outage_for(events, sensors)
        degraded = degrade(records, outage)
        window = (outage.start + DETECTION_DELAY_S, outage.end) if outage else None
        runs = {
            "pramana": run_pramana(degraded, end, outage, models),
            "last_observation": run_last_observation(records, end, outage, models),
            "equal_weight": run_equal_weight(degraded, end, outage, models),
        }
        if full_input is not None:
            runs["full_input"] = full_input.run(degraded, end, outage)
        out[condition] = {
            "window": window,
            "methods": {m: score(p, labels, window) for m, p in runs.items()},
            "status_errors": status_errors(runs["pramana"], outage),
            # probability arrays for calibration; removed before the report is saved
            "_groups": prediction_groups(runs["pramana"], labels, window),
        }
        if outage:
            after = (outage.end, outage.end + 15.0)
            out[condition]["recovery"] = score(runs["pramana"], labels, after)
    return {"session": name, "conditions": out}
