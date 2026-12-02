"""Synthetic perception records for a scripted session (development and tests only).

They imitate what YOLO26, AST and the motion features output for each step of a protocol, with
noise. They are used to test training, the experiments and the scene engine's behaviour; every
reported result comes from real recordings instead.
"""

from __future__ import annotations

import numpy as np

from ..protocols import PROTOCOLS

GROUPS = ("speech", "typing", "clicking", "footsteps", "door", "knock", "phone_ring",
          "human_sounds", "music", "appliance", "noise", "silence")  # fmt: skip


def synthetic_session(
    seed: int, protocol: str = "workspace_helper"
) -> tuple[list[dict], list[dict]]:
    """(perception records, events with step labels) for one scripted session."""
    rng = np.random.default_rng(seed)
    steps = PROTOCOLS[protocol]["steps"]
    events, records, t0 = [], [], 0.0
    for i, step in enumerate(steps):
        events.append({"t": t0, "type": "step", "step": step["id"], "index": i,
                       "seconds": step["seconds"], "labels": step["labels"]})  # fmt: skip
        lab = step["labels"]
        for k in range(int(step["seconds"] * 15)):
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
            groups = {g: float(rng.uniform(0, 0.08)) for g in GROUPS}
            # typing as AST hears it through the raw microphone array in s1: about 0.00 when
            # nobody types, about 0.02-0.25 for laptop typing
            groups["typing"] = float(rng.uniform(0, 0.01))
            if lab["typing"]:
                groups["typing"] = float(rng.uniform(0.02, 0.25))
            if lab["speaking"]:
                groups["speech"] = float(rng.uniform(0.5, 0.95))
            if lab["movement"] == "walking":
                groups["footsteps"] = float(rng.uniform(0.2, 0.6))
            if lab["door"] and rng.random() < 0.3:
                groups["door"] = float(rng.uniform(0.4, 0.8))
            records.append({"k": "a", "t": t, "groups": groups, "top": [["Speech", 0.1]]})
            walking, moving = lab["movement"] == "walking", lab["movement"] == "moving"
            records.append({
                "k": "m", "t": t, "movement": lab["movement"], "carried": lab["carried"],
                "lin_rms": 2.5 if walking else (0.6 if moving else 0.05) + rng.uniform(0, 0.05),
                "lin_std": 1.0 if walking else 0.05, "lin_max": 4.0 if walking else 0.2,
                "g_std": 1.0 if walking else 0.05, "rot_rms": 40.0 if walking or moving else 1.0,
                "tilt_deg": 85.0 if lab["carried"] else 2.0, "tilt_change_deg": 3.0,
                "step_hz": 1.8 if walking else 0.7, "rhythm": 0.8 if walking else 0.2,
                "steps": 3 if walking else 0,
            })  # fmt: skip
        t0 += step["seconds"]
    events.append({"t": t0, "type": "protocol_end"})
    return records, events
