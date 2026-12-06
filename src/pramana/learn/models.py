"""Evidence models learned from labelled recordings.

For each state and sensor, a logistic regression predicts the state's value from that sensor's
features alone. Bayes' rule turns its output into evidence the scene engine can add:
log p(features | value) = log p(value | features) - log p(value) + constant. Because every sensor
has its own model, the engine can combine any subset of sensors without retraining.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from ..scene.evidence import DEFAULT_MODELS, EvidenceModel, Observations
from ..scene.states import STATES
from .dataset import FEATURE_NAMES, FEATURES, Example, matrix

MIN_EXAMPLES = 40  # fewer labelled windows than this: keep the starting model
MIN_PER_CLASS = 8
# Largest log-likelihood ratio one trained model may give per step, like the strongest starting
# rules (3.5-4). Unclipped, logistic regressions trained on three sessions in one room gave up to
# 61 (sound for movement), so a single sensor could overrule everything else (seen live, Day 4).
MAX_LLR = 4.0


class LearnedEvidence:
    """A trained per-sensor model with the same interface as the starting models."""

    def __init__(self, state: str, sensor: str, params: dict) -> None:
        self.state, self.sensor = state, sensor
        self.mean = np.array(params["mean"])
        self.scale = np.array(params["scale"])
        self.coef = np.array(params["coef"])  # (classes, features)
        self.intercept = np.array(params["intercept"])
        self.log_prior = np.log(np.array(params["prior"]))
        self.classes = params["classes"]  # indices into the state's values
        self.n_values = params["n_values"]
        self.describe = DEFAULT_MODELS.get(state, {}).get(sensor)
        self.extract = FEATURES[sensor]

    def __call__(self, obs: Observations):
        x = self.extract(obs)
        if x is None:
            return None
        z = (x - self.mean) / self.scale
        if self.coef.shape[0] == 1:  # binary: one score for the second class
            score = float(self.coef[0] @ z + self.intercept[0])
            log_post = np.array([-np.logaddexp(0, score), -np.logaddexp(0, -score)])
        else:
            scores = self.coef @ z + self.intercept
            log_post = scores - np.logaddexp.reduce(scores)
        loglik = np.full(self.n_values, -8.0)  # values never seen in training: strongly unlikely
        for j, value_index in enumerate(self.classes):
            loglik[value_index] = log_post[j] - self.log_prior[j]
        loglik -= loglik.max()
        loglik = np.maximum(loglik, -MAX_LLR)
        text = None
        if self.describe is not None:
            default = self.describe(obs)
            text = default[1] if default else None
        return loglik, text or f"{self.sensor.capitalize()} evidence."


def train_models(examples: list[Example], c: float = 0.5) -> tuple[dict, dict]:
    """Train every (state, sensor) model that has enough data. Returns (params, report)."""
    from sklearn.linear_model import LogisticRegression

    params: dict = {}
    report: dict = {}
    for spec in STATES:
        for sensor in spec.sensors:
            x, y, _ = matrix(examples, sensor, spec.key)
            counts = np.bincount(y, minlength=len(spec.values)) if len(y) else np.zeros(1)
            present = [i for i, n in enumerate(counts) if n >= MIN_PER_CLASS]
            name = f"{spec.key}/{sensor}"
            if len(y) < MIN_EXAMPLES or len(present) < 2:
                report[name] = {"trained": False, "examples": int(len(y)),
                                "per_value": counts.tolist()}  # fmt: skip
                continue
            keep = np.isin(y, present)
            x, y = x[keep], y[keep]
            mean, scale = x.mean(axis=0), x.std(axis=0) + 1e-6
            model = LogisticRegression(C=c, max_iter=2000, class_weight="balanced")
            model.fit((x - mean) / scale, y)
            prior = np.bincount(y, minlength=len(spec.values))[model.classes_] / len(y)
            params[name] = {
                "mean": mean.tolist(),
                "scale": scale.tolist(),
                "coef": model.coef_.tolist(),
                "intercept": model.intercept_.tolist(),
                # class_weight="balanced" trains as if values were equally common
                "prior": [1.0 / len(model.classes_)] * len(model.classes_),
                "classes": [int(k) for k in model.classes_],
                "n_values": len(spec.values),
                "features": list(FEATURE_NAMES[sensor]),
                "data_prior": prior.tolist(),
            }
            per_value = np.bincount(y, minlength=len(spec.values)).tolist()
            report[name] = {"trained": True, "examples": int(len(y)), "per_value": per_value}
    return params, report


def save_models(params: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(params, indent=1), encoding="utf-8")


def load_models(path: Path, skip: tuple[str, ...] = ()) -> dict[str, dict[str, EvidenceModel]]:
    """Starting models, with every trained (state, sensor) model swapped in, except for the
    sensors in ``skip``, which keep their starting rules."""
    models = {state: dict(by_sensor) for state, by_sensor in DEFAULT_MODELS.items()}
    if not path.exists():
        return models
    for name, p in json.loads(path.read_text(encoding="utf-8")).items():
        state, sensor = name.split("/")
        if sensor in skip:
            continue
        models.setdefault(state, {})[sensor] = LearnedEvidence(state, sensor, p)
    return models
