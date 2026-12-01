"""Person detection, body pose and tracking with Ultralytics YOLO26."""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np

from ..config import VisionConfig

KEYPOINTS = (
    "nose", "left_eye", "right_eye", "left_ear", "right_ear",
    "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
    "left_wrist", "right_wrist", "left_hip", "right_hip",
    "left_knee", "right_knee", "left_ankle", "right_ankle",
)  # fmt: skip
KP = {name: i for i, name in enumerate(KEYPOINTS)}
VISIBLE = 0.5  # keypoint confidence needed to count a body part as visible
# Detections below this confidence are not counted as people. ByteTrack needs low-confidence
# detections internally, but without tracks Ultralytics returns them as they are; in an empty
# room a 0.11-confidence "person" covering the whole frame was seen on Day 2.
MIN_PERSON_CONF = 0.4
TORSO = (KP["nose"], KP["left_shoulder"], KP["right_shoulder"], KP["left_hip"], KP["right_hip"])


def _round(values, ndigits: int = 4) -> list:
    return [round(float(v), ndigits) for v in values]


class VisionPerception:
    """Runs YOLO26 pose with ByteTrack on each frame and derives posture features."""

    def __init__(self, cfg: VisionConfig, models_dir: Path, device: int | str = 0) -> None:
        from ultralytics import YOLO

        self.cfg = cfg
        self.device = device
        self.half = cfg.half and device != "cpu"
        self.model = YOLO(str(models_dir / cfg.weights))
        self._previous: dict[int, tuple[float, np.ndarray, np.ndarray]] = {}
        self._motion_ema: float | None = None
        self.last_result = None
        self.last_latency_ms: float | None = None

    def warmup(self, height: int = 480, width: int = 640) -> None:
        self.model.predict(
            np.zeros((height, width, 3), dtype=np.uint8),
            imgsz=self.cfg.imgsz,
            half=self.half,
            device=self.device,
            verbose=False,
        )
        self.reset()

    def reset(self) -> None:
        """Forget tracks and motion history, so a replay starts exactly like a fresh session."""
        predictor = getattr(self.model, "predictor", None)
        for tracker in getattr(predictor, "trackers", None) or []:
            tracker.reset()
        self._previous.clear()
        self._motion_ema = None

    def _infer(self, image: np.ndarray):
        common = dict(imgsz=self.cfg.imgsz, half=self.half, device=self.device, verbose=False)
        if self.cfg.track:
            return self.model.track(
                image, persist=True, conf=self.cfg.track_conf, tracker="bytetrack.yaml", **common
            )[0]
        return self.model.predict(image, conf=0.25, **common)[0]

    def process(self, image: np.ndarray, t: float, index: int) -> dict:
        started = time.perf_counter()
        result = self._infer(image)
        self.last_latency_ms = (time.perf_counter() - started) * 1000
        self.last_result = result

        persons = []
        boxes = result.boxes
        if boxes is not None and len(boxes):
            xyxyn = boxes.xyxyn.cpu().numpy()
            conf = boxes.conf.cpu().numpy()
            keep = np.flatnonzero(conf >= MIN_PERSON_CONF).tolist()
            if len(keep) < len(conf):
                self.last_result = result[keep]  # the preview draws only the people counted
            ids = boxes.id.cpu().numpy().astype(int) if boxes.id is not None else None
            kp_xy = kp_conf = None
            if result.keypoints is not None and len(result.keypoints):
                kp_xy = result.keypoints.xyn.cpu().numpy()
                kp_conf = result.keypoints.conf
                kp_conf = kp_conf.cpu().numpy() if kp_conf is not None else None
            for j in range(len(xyxyn)):
                if conf[j] < MIN_PERSON_CONF:
                    continue
                persons.append(
                    {
                        "id": int(ids[j]) if ids is not None else -1,
                        "box": xyxyn[j],
                        "conf": float(conf[j]),
                        "kp": kp_xy[j] if kp_xy is not None else None,
                        "kp_conf": kp_conf[j] if kp_conf is not None else None,
                    }
                )

        record = {"k": "v", "i": index, "t": t, "n": len(persons)}
        record.update(self._describe_primary(persons, t))
        record["persons"] = [
            {
                "id": p["id"],
                "box": _round(p["box"]),
                "conf": round(p["conf"], 4),
                "kp": (
                    [
                        _round(xy) + [round(float(c), 3)]
                        for xy, c in zip(p["kp"], p["kp_conf"], strict=True)
                    ]
                    if p["kp"] is not None and p["kp_conf"] is not None
                    else None
                ),
            }
            for p in persons
        ]
        return record

    def _describe_primary(self, persons: list[dict], t: float) -> dict:
        """Posture features of the person at the desk (the largest person inside the desk zone)."""
        x1, y1, x2, y2 = self.cfg.desk_zone
        candidates = []
        for p in persons:
            bx1, by1, bx2, by2 = p["box"]
            cx, cy = (bx1 + bx2) / 2, (by1 + by2) / 2
            if x1 <= cx <= x2 and y1 <= cy <= y2:
                candidates.append(((bx2 - bx1) * (by2 - by1), p))
        if not candidates:
            self._motion_ema = None
            return {"primary": None}
        _, p = max(candidates, key=lambda c: c[0])
        out: dict = {"primary": p["id"], "primary_box": _round(p["box"])}
        kp, c = p["kp"], p["kp_conf"]
        if kp is None or c is None:
            return out

        def visible(name: str) -> bool:
            return bool(c[KP[name]] >= VISIBLE)

        def y(name: str) -> float:
            return float(kp[KP[name]][1])

        shoulders = visible("left_shoulder") and visible("right_shoulder")
        width = abs(kp[KP["left_shoulder"]][0] - kp[KP["right_shoulder"]][0]) if shoulders else None
        out["face_visible"] = visible("nose") and (visible("left_eye") or visible("right_eye"))
        frontal = None
        if visible("nose") and visible("left_eye") and visible("right_eye"):
            lo, hi = sorted((kp[KP["left_eye"]][0], kp[KP["right_eye"]][0]))
            frontal = bool(lo <= kp[KP["nose"]][0] <= hi)
        out["facing_camera"] = frontal
        out["shoulders_visible"] = shoulders
        wrists = [w for w in ("left_wrist", "right_wrist") if visible(w)]
        out["wrists_visible"] = len(wrists)
        hands_low = None
        near_face = None
        if shoulders and width:
            shoulder_y = (y("left_shoulder") + y("right_shoulder")) / 2
            # Hands at desk height: no visible wrist above the shoulders' level plus half a width.
            hands_low = all(y(w) > shoulder_y + 0.5 * width for w in wrists)
            if visible("nose"):
                nose = kp[KP["nose"]]
                near_face = any(float(np.hypot(*(kp[KP[w]] - nose))) < 1.0 * width for w in wrists)
        out["hands_low"] = hands_low
        out["hand_near_face"] = near_face

        # Movement of the head and torso, in shoulder widths per second (smoothed).
        mask = c[list(TORSO)] >= VISIBLE
        points = kp[list(TORSO)]
        motion = None
        previous = self._previous.get(p["id"])
        if previous is not None and width:
            t_prev, pts_prev, mask_prev = previous
            both = mask & mask_prev
            dt = t - t_prev
            if both.any() and 0 < dt < 1.0:
                step = float(np.linalg.norm(points[both] - pts_prev[both], axis=1).mean())
                speed = step / width / dt
                self._motion_ema = (
                    speed if self._motion_ema is None else 0.7 * self._motion_ema + 0.3 * speed
                )
                motion = self._motion_ema
        self._previous = {p["id"]: (t, points.copy(), mask.copy())}
        out["motion"] = round(motion, 4) if motion is not None else None
        return out
