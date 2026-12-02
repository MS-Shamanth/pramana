"""The scene states Pramana tracks, which sensors inform them, and how facts are worded."""

from __future__ import annotations

from dataclasses import dataclass

SENSORS = ("camera", "microphone", "phone")
CONFIRMATION = {"camera": "visual", "microphone": "audio", "phone": "motion"}
SENSOR_NAMES = {"camera": "camera", "microphone": "microphone", "phone": "phone"}


@dataclass(frozen=True)
class StateSpec:
    key: str
    title: str
    values: tuple[str, ...]
    sensors: tuple[str, ...]  # sensors with an evidence model for this state
    direct: tuple[frozenset[str], ...]  # sensor sets that together observe the state directly
    # Mean time the state stays at each value; sets how fast a belief without evidence fades.
    # Half of the everyday estimates first used: on the first real session that halved confident
    # mistakes at the same balanced accuracy (scripts/memory_sweep.py). Frozen before the
    # held-out sessions were recorded.
    dwell_s: tuple[float, ...]
    prior: tuple[float, ...]  # long-run share of time at each value
    certain: tuple[str, ...]  # wording per value when observed
    hedged: tuple[dict[str, str], ...]  # wording per value when inferred; key = main sensor or "*"
    unknown: str  # wording when there is not enough evidence

    @property
    def memory_s(self) -> float:
        """How long evidence stays relevant: half the shortest dwell time."""
        return 0.5 * min(self.dwell_s)


STATES: tuple[StateSpec, ...] = (
    StateSpec(
        key="at_desk",
        title="At the desk",
        values=("yes", "no"),
        sensors=("camera", "microphone", "phone"),
        direct=(frozenset({"camera"}),),
        dwell_s=(150.0, 30.0),
        prior=(0.7, 0.3),
        certain=("You are at the desk.", "You are away from the desk."),
        hedged=(
            {"*": "You are {hedge} at the desk."},
            {"*": "You are {hedge} away from the desk."},
        ),
        unknown="Cannot tell whether you are at the desk.",
    ),
    StateSpec(
        key="typing",
        title="Typing",
        values=("yes", "no"),
        sensors=("camera", "microphone"),
        # The laptop camera cannot see the keyboard: typing is observed only when the camera sees
        # hands at keyboard height and the microphone hears typing.
        direct=(frozenset({"camera", "microphone"}),),
        dwell_s=(10.0, 15.0),
        prior=(0.35, 0.65),
        certain=("You are typing.", "You are not typing."),
        hedged=(
            {"microphone": "Someone is {hedge} typing nearby.", "*": "You are {hedge} typing."},
            {"*": "You are {hedge} not typing."},
        ),
        unknown="Cannot tell whether you are typing.",
    ),
    StateSpec(
        key="speaking",
        title="Speech",
        values=("yes", "no"),
        sensors=("microphone",),
        direct=(frozenset({"microphone"}),),
        dwell_s=(4.0, 15.0),
        prior=(0.2, 0.8),
        certain=("Someone is speaking.", "Nobody is speaking."),
        hedged=(
            {"*": "Someone is {hedge} speaking."},
            {"*": "{Hedge} nobody is speaking."},
        ),
        unknown="Cannot tell whether anyone is speaking.",
    ),
    StateSpec(
        key="movement",
        title="Your movement",
        values=("still", "moving", "walking"),
        sensors=("phone", "camera", "microphone"),
        direct=(frozenset({"phone"}), frozenset({"camera"})),
        dwell_s=(15.0, 4.0, 7.5),
        prior=(0.75, 0.15, 0.10),
        certain=("You are sitting still.", "You are moving.", "You are walking."),
        hedged=(
            {"*": "You are {hedge} sitting still."},
            {"*": "You are {hedge} moving."},
            {"microphone": "Someone is {hedge} walking nearby.", "*": "You are {hedge} walking."},
        ),
        unknown="Cannot tell how you are moving.",
    ),
    StateSpec(
        key="other_person",
        title="Someone else",
        values=("yes", "no"),
        sensors=("camera", "microphone"),
        direct=(frozenset({"camera"}),),
        dwell_s=(15.0, 300.0),
        prior=(0.05, 0.95),
        certain=("Someone else is here.", "Nobody else is in view."),
        hedged=(
            {"*": "Someone else is {hedge} here."},
            {"*": "{Hedge} nobody else is here."},
        ),
        unknown="Cannot tell whether anyone else is here.",
    ),
    StateSpec(
        key="door",
        title="Door or knock",
        values=("yes", "no"),
        sensors=("microphone",),
        direct=(frozenset({"microphone"}),),
        dwell_s=(1.5, 300.0),
        prior=(0.01, 0.99),
        certain=("A door or knock was heard.", "No door or knock."),
        hedged=(
            {"*": "A door or knock was {hedge} heard."},
            {"*": "{Hedge} there was no door or knock."},
        ),
        unknown="Cannot tell whether there was a door or knock.",
    ),
)

STATE_BY_KEY = {s.key: s for s in STATES}


def hedge_word(p: float) -> str:
    """Wording that matches a probability (docs/REQUIREMENTS.md §4)."""
    if p >= 0.9:
        return "very likely"
    if p >= 0.7:
        return "probably"
    return "possibly"
