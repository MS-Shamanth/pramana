"""JPEG helpers. Live perception runs on the decoded JPEG that is recorded, so replays are exact."""

from __future__ import annotations

import cv2
import numpy as np


def encode_jpeg(image: np.ndarray, quality: int = 90) -> bytes:
    ok, data = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, int(quality)])
    if not ok:
        raise RuntimeError("JPEG encoding failed")
    return data.tobytes()


def decode_jpeg(data: bytes) -> np.ndarray:
    image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError("JPEG decoding failed")
    return image


def jpeg_roundtrip(image: np.ndarray, quality: int = 90) -> tuple[np.ndarray, bytes]:
    """Encode to JPEG and decode again: returns (the pixels a replay will see, the JPEG bytes)."""
    data = encode_jpeg(image, quality)
    return decode_jpeg(data), data
