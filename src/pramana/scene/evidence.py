"""Evidence: what each sensor's latest perception output says about each scene state.

Every evidence model turns one sensor's features into log-likelihoods over a state's values
(log p(features | value), up to a constant), plus a short description used in statements. A model
returns ``None`` when its sensor has nothing current to say.

The models in this file are starting values chosen from how the signals behave (documented in
each function). ``pramana.scene.training`` replaces them with models learned from labelled
recordings; both kinds have the same interface, so the engine does not change.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

Evidence = tuple[np.ndarray, str]  # (log-likelihood per value, description)
EvidenceModel = Callable[["Observations"], Evidence | None]

FRESH_S = 1.0  # sound and motion windows older than this are not current evidence


@dataclass
class VisionSummary:
    frames: int
    present: float  # share of frames with a person at the desk
    people: int  # most people seen in one frame
    facing: float  # share of frames with the person facing the camera
    hands_low: float  # share of frames with hands at desk height
    hand_near_face: float
    motion: float | None  # mean head-and-torso movement, shoulder widths per second


@dataclass
class Observations:
    """The latest perception from each sensor at one moment, collected from pipeline records."""

    t: float = 0.0
    vision: VisionSummary | None = None
    audio: dict | None = None  # latest sound window: {"groups": {...}, "t": ...}
    motion: dict | None = None  # latest motion window (features, movement, carried)
    _frames: deque = field(default_factory=lambda: deque(maxlen=60))
    # A few recent windows, because live updates run slightly behind the newest record.
    _audio: deque = field(default_factory=lambda: deque(maxlen=8))
    _motion: deque = field(default_factory=lambda: deque(maxlen=8))

    def add(self, record: dict) -> None:
        kind = record.get("k")
        if kind == "v":
            self._frames.append(record)
        elif kind == "a":
            self._audio.append(record)
        elif kind == "m":
            self._motion.append(record)

    @staticmethod
    def _latest(records: deque, t: float) -> dict | None:
        for r in reversed(records):
            if r["t"] <= t:
                return r if t - FRESH_S < r["t"] else None
        return None

    def at(self, t: float, window_s: float = 0.5) -> Observations:
        """A copy with only the evidence that is current at time ``t``."""
        frames = [f for f in self._frames if t - window_s < f["t"] <= t]
        vision = None
        if frames:
            n = len(frames)
            present = [f for f in frames if seen_at_desk(f)]
            motions = [f["motion"] for f in present if f.get("motion") is not None]
            vision = VisionSummary(
                frames=n,
                present=len(present) / n,
                people=max(f["n"] for f in frames),
                facing=sum(1 for f in present if f.get("facing_camera")) / n,
                hands_low=sum(1 for f in present if f.get("hands_low")) / n,
                hand_near_face=sum(1 for f in present if f.get("hand_near_face")) / n,
                motion=float(np.mean(motions)) if motions else None,
            )
        audio = self._latest(self._audio, t)
        motion = self._latest(self._motion, t)
        return Observations(t=t, vision=vision, audio=audio, motion=motion)


def seen_at_desk(frame: dict) -> bool:
    """A person at the desk, with a face or shoulders that the pose model can see.

    On 3 December (session s2) something close to the lens was detected as a person covering
    the whole image, with no face, shoulders or wrists visible, for most of the 45 s the user was
    away. A seated user facing a laptop shows a face or both shoulders in 87-100% of frames
    (sessions s1-s3). Frames without pose details (synthetic inputs) count as before.
    """
    if frame.get("primary") is None:
        return False
    return not (frame.get("face_visible") is False and frame.get("shoulders_visible") is False)


def _binary(llr: float) -> np.ndarray:
    """Log-likelihoods for (yes, no) from a log-likelihood ratio."""
    return np.array([llr / 2.0, -llr / 2.0])


def _sound(obs: Observations, *groups: str) -> float | None:
    if obs.audio is None:
        return None
    return max(obs.audio["groups"].get(g, 0.0) for g in groups)


def _carried_motion(obs: Observations) -> dict | None:
    """Motion evidence about the user exists only while the phone is carried."""
    m = obs.motion
    if m is None or m.get("carried") is False:
        return None
    return m


# ----- at the desk ------------------------------------------------------------------------
def desk_camera(obs: Observations) -> Evidence | None:
    v = obs.vision
    if v is None:
        return None
    llr = 7.0 * (v.present - 0.5)  # graded by the share of frames with a person at the desk
    return _binary(
        llr
    ), "Person seen at the desk." if v.present >= 0.5 else "Nobody seen at the desk."


def desk_microphone(obs: Observations) -> Evidence | None:
    activity = _sound(obs, "typing", "clicking", "speech")
    if activity is None or activity < 0.3:
        return None  # silence says nothing about presence: the user may be reading
    return _binary(1.2), "Activity heard near the laptop."


def desk_phone(obs: Observations) -> Evidence | None:
    m = _carried_motion(obs)
    if m is None:
        return None
    if m["movement"] == "walking":
        return _binary(-2.5), "Your phone shows walking."
    if m["movement"] == "still":
        return _binary(0.7), "Your phone shows you sitting still."
    return _binary(0.2), "Your phone shows small movements."


# ----- typing -----------------------------------------------------------------------------
def typing_camera(obs: Observations) -> Evidence | None:
    v = obs.vision
    if v is None:
        return None
    if v.present < 0.5:
        return _binary(-3.0), "Nobody at the keyboard."
    if v.hand_near_face >= 0.5:
        return _binary(-2.0), "Hand raised to the face."
    # The laptop camera cannot see the keyboard, so hands at desk height are necessary for
    # typing but say little for it: in s1 they were seen 95-100% of the time while reading and
    # talking too. Hands away from the desk are the stronger cue, against typing.
    if v.hands_low >= 0.5:
        return _binary(
            0.3 if v.facing >= 0.5 else 0.1
        ), "Hands at keyboard height, facing the screen."
    return _binary(-1.2 - 0.8 * (0.5 - v.hands_low)), "Hands not at keyboard height."


def typing_microphone(obs: Observations) -> Evidence | None:
    # Thresholds from the first real session (s1, development data): through the raw microphone
    # array AST gave real laptop typing about 0.01-0.09 and other steps about 0.00, so faint
    # sound counts, and the absence of sound is only moderate evidence (typing can be quiet).
    p = _sound(obs, "typing")
    if p is None:
        return None
    if p >= 0.15:
        return _binary(2.5), "Typing-like sound detected."
    if p >= 0.03:
        return _binary(1.2), "Faint typing-like sound."
    if p < 0.01:
        return _binary(-0.8), "No typing sound."
    return _binary(-0.2), "No clear typing sound."


# ----- speech -----------------------------------------------------------------------------
def speech_microphone(obs: Observations) -> Evidence | None:
    p = _sound(obs, "speech")
    if p is None:
        return None
    if p >= 0.5:
        return _binary(3.0), "Speech detected."
    if p >= 0.25:
        return _binary(1.5), "Possible speech."
    if p < 0.08:
        return _binary(-2.5), "No speech heard."
    return _binary(-0.8), "No clear speech."


# ----- movement (still, moving, walking) --------------------------------------------------
_MOVEMENT_FROM_PHONE = {
    "still": np.array([0.0, -2.0, -3.0]),
    "moving": np.array([-2.0, 0.0, -1.5]),
    "walking": np.array([-3.0, -1.0, 0.0]),
}


def movement_phone(obs: Observations) -> Evidence | None:
    m = _carried_motion(obs)
    if m is None:
        return None
    label = m["movement"]
    words = {"still": "Your phone is still.", "moving": "Your phone is moving.",
             "walking": "Your phone shows a walking rhythm."}  # fmt: skip
    return _MOVEMENT_FROM_PHONE[label], words[label]


def movement_camera(obs: Observations) -> Evidence | None:
    v = obs.vision
    if v is None or v.present < 0.5 or v.motion is None:
        return None  # the camera can only judge movement while it sees the person
    # In s1 (development data) typing moved the head and torso about 0.10-0.20 shoulder widths
    # per second and fidgeting about 0.4-1.5, so typing at a desk still counts as sitting still.
    if v.motion < 0.3:
        return np.array([0.0, -1.5, -2.5]), "Seen sitting still."
    if v.motion < 1.5:
        return np.array([-1.5, 0.0, -1.5]), "Seen moving in the chair."
    return np.array([-2.0, -0.3, -0.5]), "Seen moving quickly."


def movement_microphone(obs: Observations) -> Evidence | None:
    p = _sound(obs, "footsteps")
    if p is None or p < 0.3:
        return None  # silence does not say anything about movement
    return np.array([-0.8, -0.3, 0.8]), "Footsteps heard."


# ----- someone else -----------------------------------------------------------------------
def other_camera(obs: Observations) -> Evidence | None:
    v = obs.vision
    if v is None:
        return None
    if v.people >= 2:
        return _binary(3.5), f"{v.people} people in view."
    return _binary(-2.5), "Nobody else in view."


def other_microphone(obs: Observations) -> Evidence | None:
    door = _sound(obs, "door", "knock")
    if door is None:
        return None
    steps = _sound(obs, "footsteps") or 0.0
    m = _carried_motion(obs)
    if m is not None and m["movement"] == "walking":
        steps = 0.0  # explained away: the phone in your pocket shows you walking
    if max(door, steps) < 0.3:
        return None
    return _binary(0.8), "A door or knock heard." if door >= steps else "Footsteps heard."


# ----- door or knock ----------------------------------------------------------------------
def door_microphone(obs: Observations) -> Evidence | None:
    p = _sound(obs, "door", "knock")
    if p is None:
        return None
    if p >= 0.35:
        return _binary(4.0), "Door or knock sound detected."
    if p >= 0.15:
        return _binary(1.5), "Possible door or knock sound."
    return _binary(-1.0), "No door or knock sound."


DEFAULT_MODELS: dict[str, dict[str, EvidenceModel]] = {
    "at_desk": {"camera": desk_camera, "microphone": desk_microphone, "phone": desk_phone},
    "typing": {"camera": typing_camera, "microphone": typing_microphone},
    "speaking": {"microphone": speech_microphone},
    "movement": {
        "phone": movement_phone,
        "camera": movement_camera,
        "microphone": movement_microphone,
    },  # fmt: skip
    "other_person": {"camera": other_camera, "microphone": other_microphone},
    "door": {"microphone": door_microphone},
}
