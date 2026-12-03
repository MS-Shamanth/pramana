"""Export a session as a replay file for the dashboard, so it can be watched without sensors.

A replay holds what the dashboard shows every 0.5 s: sensor health, the facts with their
evidence and statements, recovery checks, sound-class probabilities, motion features and the
pose keypoints YOLO26 found. It never contains camera images or audio.

    pramana export-replay --synthetic demo dashboard/public/replay/demo.json
    pramana export-replay <session> <out.json>      (a recorded session: ask before publishing)

The synthetic demo runs the real scene engine on perception records generated from the demo
script (`pramana.learn.synthetic`), with each sensor failing as the script says. It shows how
Pramana behaves; it is not a measurement.
"""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from .learn.synthetic import synthetic_session
from .protocols import PROTOCOLS
from .recording import SessionReader
from .scene import SceneEngine
from .types import Status

DT = 0.5
SENSOR_RECORDS = {"camera": "v", "microphone": "a", "phone": "m"}
# What each injected failure looks like to the health checks (as measured on Day 1).
FAILURE_REASONS = {
    ("camera", "blackout"): ["blocked", "dark"],
    ("camera", "freeze"): ["frozen"],
    ("camera", "dropout"): ["no_frames"],
    ("microphone", "silence"): ["silent"],
    ("microphone", "dropout"): ["no_audio"],
    ("phone", "dropout"): ["no_data"],
    ("phone", "freeze"): ["stuck"],
}
DETECT_S = 0.25  # failure to FAILED (Day 1: 0.2 to 0.5 s)
RECOVER_S = 0.6  # failure off to OK (the health checks need several good readings)

# A seated person seen from a laptop camera: COCO keypoints (x, y, confidence), image-relative.
SEATED = [
    (0.50, 0.36, 0.98), (0.53, 0.32, 0.97), (0.47, 0.32, 0.97), (0.57, 0.34, 0.9),
    (0.43, 0.34, 0.9), (0.66, 0.58, 0.95), (0.34, 0.58, 0.95), (0.71, 0.78, 0.8),
    (0.29, 0.78, 0.8), (0.58, 0.90, 0.7), (0.42, 0.90, 0.7), (0.60, 1.0, 0.2),
    (0.40, 1.0, 0.2), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0),
]  # fmt: skip


def _r(x, digits: int = 3):
    """Round floats (also inside lists and dicts) so the file stays small."""
    if isinstance(x, float):
        return None if math.isnan(x) else round(x, digits)
    if isinstance(x, dict):
        return {k: _r(v, digits) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_r(v, digits) for v in x]
    if isinstance(x, np.generic):
        return _r(x.item(), digits)
    return x


def _vision(record: dict | None) -> dict | None:
    if record is None:
        return None
    keys = ("n", "primary", "face_visible", "facing_camera", "hands_low", "hand_near_face",
            "motion")  # fmt: skip
    out = {k: record.get(k) for k in keys}
    out["persons"] = [{"id": p.get("id"), "box": p.get("box"), "kp": p.get("kp")}
                      for p in record.get("persons", [])]  # fmt: skip
    return out


def _motion(record: dict | None) -> dict | None:
    if record is None:
        return None
    keys = ("movement", "carried", "lin_rms", "rot_rms", "step_hz", "rhythm", "steps",
            "tilt_deg", "rate_hz")  # fmt: skip
    return {k: record.get(k) for k in keys}


def build_frames(records, events, health_at, failures_at, end, stats_at=None, models=None):
    """Run the scene engine over perception records on the 0.5 s grid, like the live runtime."""
    engine = SceneEngine(models)
    stream = sorted((r for r in records if r.get("k") in ("v", "a", "m")), key=lambda r: r["t"])
    latest: dict[str, dict | None] = {"v": None, "a": None, "m": None}
    frames, i, t = [], 0, DT
    while t <= end + 1e-9:
        while i < len(stream) and stream[i]["t"] <= t:
            record = stream[i]
            i += 1
            engine.add(record)
            latest[record["k"]] = record
        health = health_at(t)
        engine.update(t, {s: status for s, (status, _) in health.items()})
        snap = engine.snapshot()
        fresh = {k: r if r is not None and t - r["t"] <= 1.0 else None for k, r in latest.items()}
        frames.append(_r({
            "t": t,
            "health": {s: {"status": st.name, "reasons": reasons,
                           "stats": stats_at(s, t, st) if stats_at else {}}
                       for s, (st, reasons) in health.items()},
            "failures": failures_at(t),
            "facts": snap["facts"],
            "revalidations": snap["revalidations"],
            "reliability": snap["reliability"],
            "scoreboard": snap["scoreboard"],
            "vision": _vision(fresh["v"]) if health["camera"][0] != Status.FAILED else None,
            "audio": ({"groups": fresh["a"]["groups"], "top": fresh["a"].get("top", [])[:5]}
                      if fresh["a"] else None),
            "motion": _motion(fresh["m"]),
        }))  # fmt: skip
        t = round(t + DT, 6)
    return frames


def _steps(events: list[dict], protocol: str | None) -> list[dict]:
    texts = {}
    if protocol in PROTOCOLS:
        texts = {s["id"]: s for s in PROTOCOLS[protocol]["steps"]}
    out = []
    for e in events:
        if e.get("type") == "step":
            step = texts.get(e["step"], {})
            out.append({"t": e["t"], "id": e["step"], "text": step.get("text", e["step"]),
                        "labels": e.get("labels", {})})  # fmt: skip
    return out


def export_synthetic(protocol: str = "demo", seed: int = 7) -> dict:
    """A replay of the demo script with synthetic perception records."""
    records, events = synthetic_session(seed, protocol)
    steps = PROTOCOLS[protocol]["steps"]
    starts = [e["t"] for e in events if e["type"] == "step"]
    end = next(e["t"] for e in events if e["type"] == "protocol_end")

    # Failure episodes from the script: (sensor, kind, switched on, switched off)
    episodes, active = [], {}
    for start, step in zip(starts, steps, strict=True):
        for sensor, kind in step["failures"].items():
            if sensor in active:
                episodes.append((sensor, *active.pop(sensor), start))
            if kind:
                active[sensor] = (kind, start)
    episodes += [(s, kind, t0, end + 1) for s, (kind, t0) in active.items()]

    def failure(sensor: str, t: float, delay_on: float = 0.0, delay_off: float = 0.0):
        for s, kind, on, off in episodes:
            if s == sensor and on + delay_on <= t < off + delay_off:
                return kind
        return None

    def health_at(t: float):
        out = {}
        for sensor in SENSOR_RECORDS:
            kind = failure(sensor, t, DETECT_S, RECOVER_S)
            reasons = FAILURE_REASONS.get((sensor, kind), [kind]) if kind else []
            out[sensor] = (Status.FAILED if kind else Status.OK, reasons)
        return out

    def stats_at(sensor: str, t: float, status: Status) -> dict:
        failed = status == Status.FAILED
        if sensor == "camera":
            return {"brightness": 0.0 if failed else 101.0, "sharpness": 0.21, "fps": 15.0}
        if sensor == "microphone":
            return {"level_dbfs": -120.0 if failed else -52.0, "noise_floor_dbfs": -70.0,
                    "clipped_fraction": 0.0}  # fmt: skip
        return {"rate_hz": 0.0 if failed else 60.0, "lag_s": None if failed else 0.04,
                "accel_magnitude": None if failed else 9.8}  # fmt: skip

    # The camera and microphone see nothing while they are switched off (as live, where a
    # blacked-out frame shows nobody); the phone sends nothing during a dropout.
    rng = np.random.default_rng(seed)
    kept = []
    for r in records:
        sensor = next(s for s, k in SENSOR_RECORDS.items() if k == r["k"])
        if failure(sensor, r["t"]):
            continue
        if r["k"] == "v":
            r = dict(r)
            r["persons"] = []
            if r.get("primary") is not None:
                low = 0.03 if r.get("hands_low") else -0.08
                kp = [[x + rng.normal(0, 0.004), y + rng.normal(0, 0.004) + (low if j in (9, 10)
                       else 0.0), c] for j, (x, y, c) in enumerate(SEATED)]  # fmt: skip
                r["persons"].append({"id": 1, "box": [0.22, 0.2, 0.78, 1.0], "kp": kp})
        kept.append(r)

    frames = build_frames(
        kept, events, health_at, lambda t: {s: failure(s, t) for s in SENSOR_RECORDS}, end,
        stats_at,
    )  # fmt: skip
    return {
        "meta": {
            "name": f"{protocol} script (synthetic inputs)",
            "protocol": protocol,
            "synthetic": True,
            "dt": DT,
            "duration": end,
            "created": datetime.now(UTC).strftime("%Y-%m-%d"),
            "note": "Perception records generated from the demo script; the scene engine, "
            "statuses, statements and recovery checks are Pramana's real code. No camera "
            "images or audio.",
        },
        "steps": _steps(events, protocol),
        "frames": frames,
    }


def export_session(path: Path) -> dict:
    """A replay of a recorded session from its live outputs (pose keypoints, no images)."""
    reader = SessionReader(path)
    outputs, events = reader.outputs(), reader.events()
    health_records: dict[str, list[tuple[float, Status, list]]] = {s: [] for s in SENSOR_RECORDS}
    for r in outputs:
        if r.get("k") == "h" and r["sensor"] in health_records:
            health_records[r["sensor"]].append((r["t"], Status[r["status"]], r["reasons"]))

    def health_at(t: float):
        out = {}
        for sensor, items in health_records.items():
            current = (Status.OK, [])
            for t_rec, status, reasons in items:
                if t_rec > t:
                    break
                current = (status, reasons)
            out[sensor] = current
        return out

    episodes = [e for e in events if e.get("type") in ("failure_start", "failure_end")]

    def failures_at(t: float):
        active = {s: None for s in SENSOR_RECORDS}
        for e in episodes:
            if e["t"] <= t:
                active[e["sensor"]] = e.get("kind") if e["type"] == "failure_start" else None
        return active

    protocol = next((e.get("protocol") for e in events if e.get("type") == "step"), None)
    end = reader.duration
    return {
        "meta": {"name": path.name, "protocol": protocol, "synthetic": False, "dt": DT,
                 "duration": end, "created": datetime.now(UTC).strftime("%Y-%m-%d"),
                 "note": "Recorded live; camera images and audio are not included."},
        "steps": _steps(events, protocol),
        "frames": build_frames(outputs, events, health_at, failures_at, end),
    }  # fmt: skip


def write(replay: dict, out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(replay, separators=(",", ":")), encoding="utf-8")
    return out
