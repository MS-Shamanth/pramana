"""Training and experiments on a synthetic labelled session (development check only).

The synthetic session imitates what perception outputs look like for each scripted step. It is
used to test the mechanics; reported results come from real recordings.
"""

from pramana.learn.dataset import examples_from_records, matrix
from pramana.learn.experiments import FullInput, evaluate_session
from pramana.learn.models import load_models, save_models, train_models
from pramana.learn.synthetic import synthetic_session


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
