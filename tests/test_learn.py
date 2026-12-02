"""Training and experiments on a synthetic labelled session (development check only).

The synthetic session imitates what perception outputs look like for each scripted step. It is
used to test the mechanics; reported results come from real recordings.
"""

import numpy as np

from pramana.learn import pipeline
from pramana.learn.dataset import examples_from_records, matrix
from pramana.learn.experiments import FullInput, evaluate_session
from pramana.learn.models import load_models, save_models, train_models
from pramana.learn.synthetic import synthetic_session


def test_clean_records_cache_handles_numpy_values(tmp_path, monkeypatch):
    """Real perception records hold numpy floats; the cache must still be written (Day 2 bug)."""
    import pramana.replay as replay

    records = [{"k": "v", "t": np.float64(0.5), "motion": np.float32(0.25), "n": np.int64(1)}]
    monkeypatch.setattr(replay, "replay_session", lambda *a, **k: records)
    first = pipeline.clean_records(tmp_path, settings=None)
    assert first == [{"k": "v", "t": 0.5, "motion": 0.25, "n": 1}]
    assert (tmp_path / pipeline.CACHE).exists() and not list(tmp_path.glob("*.partial"))
    assert pipeline.clean_records(tmp_path, settings=None) == first  # read back from the cache


def test_training_and_experiments_run_end_to_end(tmp_path):
    train_records, train_events = synthetic_session(1)
    examples = examples_from_records("train", train_records, train_events)
    assert len(examples) > 600
    x, y, _ = matrix(examples, "microphone", "typing")
    assert x.shape[1] == 12 and set(y) == {0, 1}

    params, report = train_models(examples)
    assert report["typing/microphone"]["trained"] and report["at_desk/camera"]["trained"]
    path = tmp_path / "learned.json"
    save_models(params, path)
    models = load_models(path)
    full = FullInput(examples)

    test_records, test_events = synthetic_session(2)
    result = evaluate_session("test", test_records, test_events, models, full, guard=3.0)
    conditions = result["conditions"]
    assert set(conditions) == {"normal", "camera_failure", "audio_failure", "motion_failure"}
    for condition in conditions.values():
        assert condition["status_errors"] == 0  # never "observed" without a healthy direct sensor
    normal = conditions["normal"]["methods"]["pramana"]
    assert normal["at_desk"]["balanced_accuracy"] > 0.9
    camera = conditions["camera_failure"]["methods"]["pramana"]
    assert camera["typing"]["balanced_accuracy"] > 0.8  # inferred from typing sounds
    assert camera["typing"]["statuses"].get("observed", 0) == 0
    audio = conditions["audio_failure"]["methods"]["pramana"]
    assert audio["speaking"]["coverage"] < 0.2  # speech is honestly unknown without audio


def test_evaluate_never_scores_a_training_only_session(tmp_path, monkeypatch):
    """The session the rules were tuned on can help train, but must never be held out."""
    from pathlib import Path

    from pramana.config import Paths, Settings

    fake = {}
    for seed, name in ((1, "s1"), (2, "s2"), (3, "s3")):
        records, events = synthetic_session(seed)
        fake[name] = (records, events, examples_from_records(name, records, events))
    monkeypatch.setattr(pipeline, "guided_sessions", lambda s, ex=(): [Path(n) for n in fake])
    monkeypatch.setattr(pipeline, "load_examples", lambda sessions, s: dict(fake))
    (tmp_path / "scene").mkdir()
    settings = Settings(paths=Paths(models=tmp_path))
    result = pipeline.evaluate(settings, train_only=("s1",))
    assert result["sessions"] == ["s2", "s3"] and result["train_only"] == ["s1"]
    assert [f["session"] for f in result["folds"]] == ["s2", "s3"]
    report = pipeline.markdown_report(result)
    assert "Training only, never scored: s1" in report and "### Confident mistakes" in report
