"""Training and experiments on a synthetic labelled session (development check only).

The synthetic session imitates what perception outputs look like for each scripted step. It is
used to test the mechanics; reported results come from real recordings.
"""

import numpy as np

from pramana.learn.dataset import examples_from_records, matrix
from pramana.learn.experiments import FullInput, evaluate_session
from pramana.learn.models import load_models, save_models, train_models
from pramana.protocols import PROTOCOLS


def synthetic_session(seed: int):
    rng = np.random.default_rng(seed)
    steps = PROTOCOLS["workspace_helper"]["steps"]
    events, records, t0 = [], [], 0.0
    for i, step in enumerate(steps):
        events.append({"t": t0, "type": "step", "step": step["id"], "index": i,
                       "seconds": step["seconds"], "labels": step["labels"]})  # fmt: skip
        lab = step["labels"]
        n_frames = int(step["seconds"] * 15)
        for k in range(n_frames):
            t = round(t0 + k / 15, 4)
            present = lab["at_desk"] and rng.random() > 0.05
            records.append({
                "k": "v", "t": t, "n": int(present) + int(lab["other_person"]),
                "primary": 1 if present else None, "facing_camera": present,
                "hands_low": present and (lab["typing"] or rng.random() < 0.4),
                "hand_near_face": False,
                "motion": (0.05 if lab["movement"] == "still" else 0.5) if present else None,
            })  # fmt: skip
        for k in range(int(step["seconds"] * 2)):
            t = round(t0 + (k + 1) * 0.5, 4)
            noise = lambda: float(rng.uniform(0, 0.08))  # noqa: E731
            groups = {g: noise() for g in ("speech", "typing", "clicking", "footsteps", "door",
                                           "knock", "phone_ring", "human_sounds", "music",
                                           "appliance", "noise", "silence")}  # fmt: skip
            if lab["typing"]:
                groups["typing"] = float(rng.uniform(0.3, 0.9))
            if lab["speaking"]:
                groups["speech"] = float(rng.uniform(0.5, 0.95))
            if lab["movement"] == "walking":
                groups["footsteps"] = float(rng.uniform(0.2, 0.6))
            if lab["door"] and rng.random() < 0.3:
                groups["door"] = float(rng.uniform(0.4, 0.8))
            records.append({"k": "a", "t": t, "groups": groups})
            walking = lab["movement"] == "walking"
            moving = lab["movement"] == "moving"
            records.append({
                "k": "m", "t": t, "movement": lab["movement"], "carried": lab["carried"],
                "lin_rms": 2.5 if walking else (0.6 if moving else 0.05) + rng.uniform(0, .05),
                "lin_std": 1.0 if walking else 0.05, "lin_max": 4.0 if walking else 0.2,
                "g_std": 1.0 if walking else 0.05, "rot_rms": 40.0 if walking or moving else 1.0,
                "tilt_deg": 85.0 if lab["carried"] else 2.0, "tilt_change_deg": 3.0,
                "step_hz": 1.8 if walking else 0.7, "rhythm": 0.8 if walking else 0.2,
                "steps": 3 if walking else 0,
            })  # fmt: skip
        t0 += step["seconds"]
    events.append({"t": t0, "type": "protocol_end"})
    return records, events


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
