"""Guided recording protocols.

A protocol is a list of timed steps. Each step tells the participant what to do and states the
ground truth for every scene state during that step. The guide page sends a "step" event when a
step starts, so recordings carry exact labels. Labels near step boundaries are less certain
(people need a moment to change activity), so training and evaluation skip a short guard band.
"""

from __future__ import annotations

GUARD_S = 3.0  # seconds after each step change that are left out of training and evaluation

READ_ALOUD = (
    "Pramana watches a workspace through a camera, a microphone and a phone. When one of them "
    "fails, it keeps working with the others, and it says honestly which facts it observed and "
    "which it only inferred. Today I am recording sessions so that it can learn what this room "
    "sounds like and how I move when the camera cannot see me."
)

BASE = {
    "at_desk": True,
    "typing": False,
    "speaking": False,
    "movement": "still",
    "carried": True,
    "other_person": False,
    "door": False,
}


def _step(
    step_id: str,
    seconds: int,
    text: str,
    call_back: bool = False,
    extra: str = "",
    failures: dict[str, str | None] | None = None,
    **labels,
) -> dict:
    unknown = set(labels) - set(BASE)
    if unknown:
        raise ValueError(f"unknown labels {unknown}")
    return {
        "id": step_id,
        "seconds": seconds,
        "text": text,
        "extra": extra,  # optional material shown under the instruction (text to read aloud)
        "call_back": call_back,  # two beeps: the participant may be away from the screen
        # failures to switch on (kind) or off (None) when the step starts, for demo scripts
        "failures": failures or {},
        "labels": {**BASE, **labels},
    }


WORKSPACE = [
    _step("settle", 15, "Sit at the laptop with the phone in your pocket. Get comfortable."),
    _step("type", 60, "Type normally: write anything you like.", typing=True),
    _step("read", 30, "Stop typing. Sit still and read the screen in silence."),
    _step(
        "talk",
        40,
        "Keep your hands off the keyboard and read this out loud.",
        extra=READ_ALOUD,
        speaking=True,
    ),  # fmt: skip
    _step("type_talk", 30, "Type and talk at the same time.", typing=True, speaking=True),
    _step(
        "walk_away",
        45,
        "Stand up, walk out of the camera's view and walk around. "
        "Come back when you hear two beeps.",
        at_desk=False,
        movement="walking",
    ),  # fmt: skip
    _step("return_type", 40, "Sit down again and type.", call_back=True, typing=True),
    _step(
        "phone_table",
        35,
        "Take the phone out of your pocket, put it on the table, keep typing.",
        typing=True,
        carried=False,
    ),  # fmt: skip
    _step("pocket_still", 30, "Put the phone back in your pocket. Sit still in silence."),
    _step(
        "fidget",
        25,
        "Stay seated but move around: stretch, turn, shift in the chair.",
        movement="moving",
    ),  # fmt: skip
]

HELPER = [
    _step(
        "visitor",
        40,
        "Helper: knock or open the door, walk into the camera's view, say "
        "hello and leave. You stay seated and still.",
        other_person=True,
        door=True,
    ),  # fmt: skip
    _step("after_visitor", 20, "Sit still in silence."),
]

DEMO = [
    _step("demo_type", 20, "Type normally. Every fact should be observed.", typing=True),
    _step(
        "demo_camera_off",
        20,
        "Keep typing. The camera is now switched off: watch the facts "
        "turn from observed to inferred.",
        typing=True,
        failures={"camera": "blackout"},
    ),  # fmt: skip
    _step(
        "demo_walk_blind",
        25,
        "The camera is still off. Stand up and walk out of the camera's view with the phone in "
        "your pocket: Pramana has to work out that you left without seeing it. Keep walking "
        "around until you hear two beeps.",
        at_desk=False,
        movement="walking",
    ),  # fmt: skip
    _step(
        "demo_camera_back",
        10,
        "Keep walking around out of view. The camera is back: Pramana checks what it inferred "
        "while it could not see.",
        at_desk=False,
        movement="walking",
        failures={"camera": None},
    ),  # fmt: skip
    _step("demo_return", 15, "Come back, sit down and type.", call_back=True, typing=True),
    _step(
        "demo_mic_off",
        20,
        "Stop typing and read this aloud. The microphone is now silent: speech becomes unknown.",
        extra=READ_ALOUD,
        speaking=True,
        failures={"microphone": "silence"},
    ),  # fmt: skip
    _step(
        "demo_mic_back",
        12,
        "Keep reading aloud. The microphone is back.",
        extra=READ_ALOUD,
        speaking=True,
        failures={"microphone": None},
    ),  # fmt: skip
    _step(
        "demo_phone_off",
        20,
        "Stop reading and sit still in silence. The phone is now disconnected: the camera still "
        "sees how you move.",
        failures={"phone": "dropout"},
    ),  # fmt: skip
    _step("demo_phone_back", 12, "Stay still. The phone is back.", failures={"phone": None}),
]

PROTOCOLS = {
    "workspace": {
        "title": "Workspace activities, alone (about 6 minutes)",
        "steps": WORKSPACE,
    },
    "workspace_helper": {
        "title": "Workspace activities with a helper (about 7 minutes)",
        "steps": WORKSPACE + HELPER,
    },
    "demo": {
        "title": "Demo: each sensor fails in turn (about 2.5 minutes)",
        "steps": DEMO,
    },
}


def protocol_summary() -> dict:
    return {
        name: {**p, "total_s": sum(s["seconds"] for s in p["steps"])}
        for name, p in PROTOCOLS.items()
    }
