"""Calibration of Pramana's probabilities (REQUIREMENTS §5.6, §7.3).

For each sensor condition, Pramana's held-out predictions are pooled over states and checked with
the expected calibration error (ECE), the Brier score and a reliability table. A temperature T
then rescales each prediction, p_T(v) proportional to p(v)^(1/T): T > 1 softens over-confident
probabilities, T < 1 sharpens under-confident ones.

Temperatures are cross-fitted: the temperature applied to one held-out session is fitted on the
other sessions' held-out predictions only, so the "after" numbers are also out of sample.
"""

from __future__ import annotations

import numpy as np

TEMPERATURES = np.exp(np.linspace(np.log(0.25), np.log(6.0), 81))
EPS = 1e-6


def apply_temperature(p: np.ndarray, temperature: float) -> np.ndarray:
    """Rescale rows of probabilities with a temperature."""
    logp = np.log(np.clip(p, EPS, 1.0)) / temperature
    logp -= logp.max(axis=1, keepdims=True)
    q = np.exp(logp)
    return q / q.sum(axis=1, keepdims=True)


def nll(p: np.ndarray, y: np.ndarray) -> float:
    return float(-np.log(np.clip(p[np.arange(len(y)), y], EPS, 1.0)).mean())


def fit_temperature(groups: list[tuple[np.ndarray, np.ndarray]]) -> float:
    """The temperature with the lowest mean negative log-likelihood over (probabilities, labels)
    groups; groups may have different numbers of values (yes/no, or still/moving/walking)."""
    groups = [(p, y) for p, y in groups if len(y)]
    if not groups:
        return 1.0
    total = sum(len(y) for _, y in groups)
    losses = [
        sum(nll(apply_temperature(p, t), y) * len(y) for p, y in groups) / total
        for t in TEMPERATURES
    ]
    return float(TEMPERATURES[int(np.argmin(losses))])


def reliability(groups: list[tuple[np.ndarray, np.ndarray]], bins: int = 10) -> dict:
    """ECE, Brier score and a reliability table (confidence of the top value vs accuracy)."""
    groups = [(p, y) for p, y in groups if len(y)]
    if not groups:
        return {"n": 0, "ece": None, "brier": None, "bins": []}
    conf = np.concatenate([p.max(axis=1) for p, _ in groups])
    correct = np.concatenate([(p.argmax(axis=1) == y).astype(float) for p, y in groups])
    brier = np.concatenate([((p - np.eye(p.shape[1])[y]) ** 2).sum(axis=1) for p, y in groups])
    edges = np.linspace(0, 1, bins + 1)
    table, ece = [], 0.0
    for lo, hi in zip(edges[:-1], edges[1:], strict=True):
        inside = (conf > lo) & (conf <= hi)
        if not inside.any():
            continue
        gap = abs(conf[inside].mean() - correct[inside].mean())
        ece += inside.mean() * gap
        table.append({"lo": round(float(lo), 2), "hi": round(float(hi), 2),
                      "n": int(inside.sum()), "confidence": float(conf[inside].mean()),
                      "accuracy": float(correct[inside].mean())})  # fmt: skip
    return {"n": int(len(conf)), "ece": float(ece), "brier": float(brier.mean()), "bins": table}


def cross_fitted(per_session: dict[str, list[tuple[np.ndarray, np.ndarray]]]) -> dict:
    """Calibration before and after temperature scaling, each session scaled with a temperature
    fitted on the other sessions. Also returns the temperature fitted on all sessions."""
    before, after, temperatures = [], [], {}
    for name, groups in per_session.items():
        others = [g for other, gs in per_session.items() if other != name for g in gs]
        t = fit_temperature(others) if others else 1.0
        temperatures[name] = t
        before += groups
        after += [(apply_temperature(p, t), y) for p, y in groups]
    every = [g for gs in per_session.values() for g in gs]
    return {
        "temperature": fit_temperature(every),
        "fold_temperatures": temperatures,
        "before": reliability(before),
        "after": reliability(after),
    }
