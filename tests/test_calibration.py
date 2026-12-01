"""Temperature scaling repairs over-confident probabilities, measured out of sample."""

import numpy as np

from pramana.learn.calibration import (
    apply_temperature,
    cross_fitted,
    fit_temperature,
    reliability,
)
from pramana.learn.dataset import examples_from_records
from pramana.learn.experiments import FullInput, evaluate_session
from pramana.learn.models import load_models, save_models, train_models
from pramana.learn.synthetic import synthetic_session


def overconfident(n: int, seed: int, accuracy: float = 0.75, confidence: float = 0.98):
    """Binary predictions that claim 98% but are right 75% of the time."""
    rng = np.random.default_rng(seed)
    y = rng.integers(0, 2, n)
    right = rng.random(n) < accuracy
    guess = np.where(right, y, 1 - y)
    p = np.where(guess[:, None] == np.arange(2)[None], confidence, 1 - confidence)
    return p, y


def test_temperature_softens_overconfident_predictions():
    p, y = overconfident(2000, seed=0)
    t = fit_temperature([(p, y)])
    assert t > 2  # needs strong softening
    before, after = reliability([(p, y)]), reliability([(apply_temperature(p, t), y)])
    assert before["ece"] > 0.2 and after["ece"] < 0.03
    assert after["brier"] < before["brier"]
    assert np.allclose(apply_temperature(p, 1.0), p)


def test_cross_fitting_uses_other_sessions_only():
    sessions = {f"s{i}": [overconfident(400, seed=i)] for i in range(3)}
    result = cross_fitted(sessions)
    assert set(result["fold_temperatures"]) == {"s0", "s1", "s2"}
    assert result["after"]["ece"] < result["before"]["ece"]
    assert result["before"]["n"] == 1200


def test_experiments_provide_probabilities_for_calibration(tmp_path):
    records, events = synthetic_session(1)
    examples = examples_from_records("train", records, events)
    params, _ = train_models(examples)
    save_models(params, tmp_path / "learned.json")
    models = load_models(tmp_path / "learned.json")
    full = FullInput(examples)
    per_session = {}
    for seed in (2, 3):
        test_records, test_events = synthetic_session(seed)
        result = evaluate_session(f"s{seed}", test_records, test_events, models, full, 3.0)
        groups = result["conditions"]["camera_failure"]["_groups"]
        assert groups and all(p.shape[0] == len(y) for p, y in groups)
        per_session[f"s{seed}"] = groups
    calibration = cross_fitted(per_session)
    assert calibration["before"]["n"] > 100
    assert 0.25 <= calibration["temperature"] <= 6.0
