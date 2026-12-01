"""Labelled examples from guided recordings.

A guided recording stores a ``step`` event with ground-truth labels whenever a step starts.
Perception records (from replaying the recording) are turned into one example every 0.5 s on the
same grid the scene engine uses. Examples in the first seconds after a step change are left out,
and so are examples after an aborted script.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ..protocols import GUARD_S
from ..scene.evidence import Observations
from ..scene.states import STATES

VISION_FEATURES = ("present", "people", "facing", "hands_low", "hand_near_face", "motion",
                   "has_motion")  # fmt: skip
SOUND_GROUPS = ("speech", "typing", "clicking", "footsteps", "door", "knock", "phone_ring",
                "human_sounds", "music", "appliance", "noise", "silence")  # fmt: skip
MOTION_FEATURES = ("lin_rms", "lin_std", "lin_max", "g_std", "rot_rms", "tilt_deg",
                   "tilt_change_deg", "step_hz", "rhythm", "steps")  # fmt: skip
FEATURE_NAMES = {"camera": VISION_FEATURES, "microphone": SOUND_GROUPS, "phone": MOTION_FEATURES}


def vision_vector(obs: Observations) -> np.ndarray | None:
    v = obs.vision
    if v is None:
        return None
    motion = v.motion if v.motion is not None else 0.0
    return np.array([v.present, min(v.people, 3), v.facing, v.hands_low, v.hand_near_face,
                     min(motion, 3.0), float(v.motion is not None)])  # fmt: skip


def sound_vector(obs: Observations) -> np.ndarray | None:
    if obs.audio is None:
        return None
    groups = obs.audio["groups"]
    return np.array([groups.get(g, 0.0) for g in SOUND_GROUPS])


def motion_vector(obs: Observations) -> np.ndarray | None:
    m = obs.motion
    if m is None or m.get("carried") is False:
        return None  # a phone that is not carried says nothing about the user
    values = {name: (0.0 if m.get(name) is None else float(m[name])) for name in MOTION_FEATURES}
    values["tilt_deg"] /= 90.0  # 0 = lying flat, 1 = upright
    values["tilt_change_deg"] = min(values["tilt_change_deg"], 90.0) / 90.0
    return np.array([values[name] for name in MOTION_FEATURES])


FEATURES = {"camera": vision_vector, "microphone": sound_vector, "phone": motion_vector}


@dataclass
class Example:
    session: str
    t: float
    step: str
    labels: dict[str, str]
    features: dict[str, np.ndarray | None] = field(default_factory=dict)


def label_value(state_key: str, labels: dict) -> str | None:
    """Convert a step's labels to the value names of a scene state."""
    if state_key == "movement":
        return labels.get("movement")
    key = {"at_desk": "at_desk", "typing": "typing", "speaking": "speaking",
           "other_person": "other_person", "door": "door"}[state_key]  # fmt: skip
    if key not in labels:
        return None
    return "yes" if labels[key] else "no"


def step_intervals(events: list[dict]) -> list[tuple[float, float, str, dict]]:
    """(start, end, step id, labels) for every labelled step; aborted scripts end at the abort."""
    steps = [e for e in events if e.get("type") == "step"]
    ends = [e["t"] for e in events if e.get("type") in ("protocol_end", "protocol_abort")]
    out = []
    for i, e in enumerate(steps):
        nominal = e["t"] + float(e.get("seconds") or 0)
        nxt = steps[i + 1]["t"] if i + 1 < len(steps) else min(ends, default=nominal)
        out.append((e["t"], min(nominal, nxt), e["step"], e["labels"]))
    return out


def examples_from_records(
    session: str, records: list[dict], events: list[dict], dt: float = 0.5
) -> list[Example]:
    """One example per grid time inside a labelled step (outside the guard band)."""
    intervals = step_intervals(events)
    if not intervals:
        return []
    obs = Observations()
    stream = sorted((r for r in records if r.get("k") in ("v", "a", "m")), key=lambda r: r["t"])
    examples: list[Example] = []
    i = 0
    t = dt
    end = max(b for _, b, _, _ in intervals)
    while t <= end:
        while i < len(stream) and stream[i]["t"] <= t:
            obs.add(stream[i])
            i += 1
        for start, stop, step, labels in intervals:
            if start + GUARD_S <= t < stop:
                now = obs.at(t)
                features = {sensor: fn(now) for sensor, fn in FEATURES.items()}
                examples.append(Example(session, t, step, labels, features))
                break
        t = round(t + dt, 6)
    return examples


def matrix(examples: list[Example], sensor: str, state_key: str):
    """(X, y, groups) for one sensor and state, skipping examples without that sensor's data."""
    spec = next(s for s in STATES if s.key == state_key)
    rows, ys, groups = [], [], []
    for e in examples:
        x = e.features.get(sensor)
        value = label_value(state_key, e.labels)
        if x is None or value is None or value not in spec.values:
            continue
        rows.append(x)
        ys.append(spec.values.index(value))
        groups.append(e.session)
    if not rows:
        return np.zeros((0, len(FEATURE_NAMES[sensor]))), np.zeros(0, int), []
    return np.vstack(rows), np.array(ys), groups
