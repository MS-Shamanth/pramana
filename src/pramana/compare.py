"""Compare two sets of perception and health records (live run vs replay, or replay vs replay).

"Identical" means: the same frames, audio windows and motion windows were processed; every
discrete output (people count, track IDs, posture flags, top sound, movement label, health
status) is equal; and continuous outputs differ by no more than a small tolerance that allows
for floating-point differences on the GPU.
"""

from __future__ import annotations

from dataclasses import dataclass, field

BOX_TOL = 2e-3  # normalised image coordinates (0.2% of the frame)
PROB_TOL = 2e-3
MOTION_TOL = 1e-9
HEALTH_TIME_TOL = 0.25  # seconds; timeout checks run on a 0.1 s tick that differs live vs replay

VISION_FLAGS = ("primary", "face_visible", "facing_camera", "shoulders_visible", "wrists_visible",
                "hands_low", "hand_near_face")  # fmt: skip
MOTION_NUMBERS = ("n", "rate_hz", "lin_rms", "lin_std", "lin_max", "g_mean", "g_std", "rot_rms",
                  "tilt_deg", "tilt_change_deg", "step_hz", "rhythm", "steps")  # fmt: skip


@dataclass
class StreamReport:
    name: str
    compared: int = 0
    only_a: int = 0
    only_b: int = 0
    mismatches: list[str] = field(default_factory=list)
    max_diff: float = 0.0

    @property
    def ok(self) -> bool:
        return not self.mismatches and self.only_a == 0 and self.only_b == 0

    def note(self, key, message: str) -> None:
        if len(self.mismatches) < 20:
            self.mismatches.append(f"{key}: {message}")
        else:
            self.mismatches.append("…")


def _split(records: list[dict]) -> dict[str, list[dict]]:
    groups: dict[str, list[dict]] = {"v": [], "a": [], "m": [], "h": [], "s": [], "r": []}
    for r in records:
        groups.setdefault(r.get("k"), []).append(r)
    return groups


def _diff(a, b) -> float:
    if a is None or b is None:
        return 0.0 if a is b else float("inf")
    return abs(float(a) - float(b))


def _compare_keyed(name, a_list, b_list, key, check) -> StreamReport:
    report = StreamReport(name)
    a = {r[key]: r for r in a_list}
    b = {r[key]: r for r in b_list}
    report.only_a = len(a.keys() - b.keys())
    report.only_b = len(b.keys() - a.keys())
    for k in sorted(a.keys() & b.keys()):
        report.compared += 1
        check(report, k, a[k], b[k])
    return report


def _check_vision(report: StreamReport, k, a: dict, b: dict) -> None:
    if a["n"] != b["n"]:
        report.note(k, f"people {a['n']} vs {b['n']}")
        return
    for flag in VISION_FLAGS:
        if a.get(flag) != b.get(flag):
            report.note(k, f"{flag} {a.get(flag)} vs {b.get(flag)}")
    for pa, pb in zip(a["persons"], b["persons"], strict=True):
        if pa["id"] != pb["id"]:
            report.note(k, f"track id {pa['id']} vs {pb['id']}")
        d = max(_diff(x, y) for x, y in zip(pa["box"], pb["box"], strict=True))
        if pa["kp"] and pb["kp"]:
            for ka, kb in zip(pa["kp"], pb["kp"], strict=True):
                if ka[2] > 0.3 and kb[2] > 0.3:
                    d = max(d, _diff(ka[0], kb[0]), _diff(ka[1], kb[1]))
        report.max_diff = max(report.max_diff, d)
        if d > BOX_TOL:
            report.note(k, f"box/keypoint difference {d:.4f}")
    d = _diff(a.get("motion"), b.get("motion"))
    if d != float("inf"):
        report.max_diff = max(report.max_diff, min(d, 1.0))


def _check_audio(report: StreamReport, k, a: dict, b: dict) -> None:
    d = max(_diff(a["groups"][g], b["groups"][g]) for g in a["groups"])
    report.max_diff = max(report.max_diff, d)
    if d > PROB_TOL:
        report.note(k, f"sound probability difference {d:.4f}")
    if a["top"][0][0] != b["top"][0][0] and abs(a["top"][0][1] - a["top"][1][1]) > PROB_TOL:
        report.note(k, f"top sound {a['top'][0][0]} vs {b['top'][0][0]}")


def _check_motion(report: StreamReport, k, a: dict, b: dict) -> None:
    d = max(_diff(a.get(f), b.get(f)) for f in MOTION_NUMBERS)
    report.max_diff = max(report.max_diff, d)
    if d > MOTION_TOL:
        report.note(k, f"feature difference {d:.3g}")
    for flag in ("movement", "carried"):
        if a.get(flag) != b.get(flag):
            report.note(k, f"{flag} {a.get(flag)} vs {b.get(flag)}")


def _compare_health(a_list: list[dict], b_list: list[dict]) -> StreamReport:
    report = StreamReport("health")
    for sensor in ("camera", "microphone", "phone"):
        a = [r for r in a_list if r["sensor"] == sensor]
        b = [r for r in b_list if r["sensor"] == sensor]
        if [r["status"] for r in a] != [r["status"] for r in b]:
            report.note(sensor, f"{[r['status'] for r in a]} vs {[r['status'] for r in b]}")
            continue
        for ra, rb in zip(a, b, strict=True):
            report.compared += 1
            d = abs(ra["t"] - rb["t"])
            report.max_diff = max(report.max_diff, d)
            if d > HEALTH_TIME_TOL:
                report.note(sensor, f"{ra['status']} at {ra['t']:.2f} s vs {rb['t']:.2f} s")
    return report


def _check_scene(report: StreamReport, k, a: dict, b: dict) -> None:
    for key, fa in a["facts"].items():
        fb = b["facts"].get(key)
        if fb is None:
            report.note(k, f"{key} missing")
            continue
        if fa["v"] != fb["v"] or fa["st"] != fb["st"]:
            report.note(k, f"{key} {fa['v']}/{fa['st']} vs {fb['v']}/{fb['st']}")
        d = _diff(fa["p"], fb["p"])
        report.max_diff = max(report.max_diff, d)
        if d > PROB_TOL:
            report.note(k, f"{key} probability difference {d:.4f}")


def _common_span(a_list: list[dict], b_list: list[dict]) -> tuple[list[dict], list[dict]]:
    """Scene steps up to the last step both runs reached: a live recording can stop before a
    final step is computed that its replay, which runs to the end of the data, does compute."""
    if not a_list or not b_list:
        return a_list, b_list
    end = min(max(r["t"] for r in a_list), max(r["t"] for r in b_list))
    return [r for r in a_list if r["t"] <= end], [r for r in b_list if r["t"] <= end]


def compare_records(a: list[dict], b: list[dict]) -> list[StreamReport]:
    ga, gb = _split(a), _split(b)
    scene_a, scene_b = _common_span(ga.get("s", []), gb.get("s", []))
    return [
        _compare_keyed("vision", ga["v"], gb["v"], "i", _check_vision),
        _compare_keyed("audio", ga["a"], gb["a"], "end", _check_audio),
        _compare_keyed("motion", ga["m"], gb["m"], "t", _check_motion),
        _compare_health(ga["h"], gb["h"]),
        _compare_keyed("scene", scene_a, scene_b, "t", _check_scene),
    ]


def format_reports(title: str, reports: list[StreamReport]) -> str:
    lines = [title]
    for r in reports:
        status = "identical" if r.ok else "DIFFERENT"
        lines.append(
            f"  {r.name:<7} {status:<9} compared {r.compared:>5}  only-in-first {r.only_a:>3}"
            f"  only-in-second {r.only_b:>3}  max difference {r.max_diff:.2g}"
        )
        for m in r.mismatches[:5]:
            lines.append(f"      {m}")
    return "\n".join(lines)
