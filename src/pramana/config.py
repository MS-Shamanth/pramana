"""Settings for Pramana.

Thresholds are starting values. They are tuned from recorded sessions, and any change is
committed with the evidence that justified it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@dataclass
class Paths:
    root: Path = ROOT
    data: Path = ROOT / "data"
    sessions: Path = ROOT / "data" / "sessions"
    models: Path = ROOT / "models"
    certs: Path = ROOT / "certs"


@dataclass
class CameraConfig:
    index: int = 0
    backend: str = "dshow"  # "dshow", "msmf" or "any"
    width: int = 640
    height: int = 480
    capture_fps: int = 30
    process_fps: float = 15.0  # frames per second passed to perception and recorded
    jpeg_quality: int = 90


@dataclass
class AudioConfig:
    sample_rate: int = 16_000
    chunk_samples: int = 800  # 50 ms per chunk
    window_s: float = 2.0  # length of each sound-classification window
    hop_s: float = 0.5  # a new window every hop
    # Microphone: an index or part of a device name; None picks automatically. Windows noise
    # suppression removes typing, footsteps and door sounds, so the automatic choice prefers the
    # unprocessed microphone array (WDM-KS) and falls back to the Windows default input.
    device: int | str | None = None
    prefer_raw: bool = True

    @property
    def window_samples(self) -> int:
        return round(self.window_s * self.sample_rate)

    @property
    def hop_samples(self) -> int:
        return round(self.hop_s * self.sample_rate)


@dataclass
class MotionConfig:
    window_s: float = 2.0
    hop_s: float = 0.5
    expected_hz: float = 60.0
    min_fraction: float = 0.5  # a window needs this share of the expected samples
    # how long the phone must look untouched to count as "not carried" (20 s at first; 10 s
    # found a phone put on the table within about 13 s in s2 and s3, never a pocketed one)
    carried_history_s: float = 10.0


@dataclass
class VisionConfig:
    weights: str = "yolo26n-pose.pt"
    imgsz: int = 640
    half: bool = True
    track: bool = True
    track_conf: float = (
        0.1  # ByteTrack needs low-confidence detections for its second matching pass
    )
    # Region where the user sits, as (x1, y1, x2, y2) in normalised image coordinates.
    desk_zone: tuple[float, float, float, float] = (0.15, 0.0, 0.85, 1.0)
    # Optional region around a door visible in the background (set once the camera view is known).
    door_zone: tuple[float, float, float, float] | None = None


@dataclass
class CameraHealthConfig:
    dark_mean: float = 18.0  # mean brightness (0-255) below this: camera dark -> FAILED
    blocked_std: float = 4.0  # 16x12 thumbnail almost uniform: lens covered -> FAILED
    frozen_s: float = 1.0  # identical frames for this long -> FAILED
    dim_mean: float = 45.0  # low light -> DEGRADED
    low_contrast_std: float = 9.0  # -> DEGRADED
    blur_ratio: float = 0.35  # edge strength below this share of the healthy level -> DEGRADED
    noise_ratio: float = 1.3  # edge strength above this multiple of the healthy level -> DEGRADED
    # ...and only if frames also differ this much (mean absolute difference, 0-255): sensor
    # noise changes every frame, a sharp still scene does not. Without it, a sharpness baseline
    # learned while the view was soft at start-up kept a sharp, still view "noisy" (Day 6:
    # frame difference 1.1-1.4 for a still person, 11.8 with injected noise; with a sharp
    # baseline, injected noise raised edge strength only 1.6 times, so the ratio is now 1.3).
    noise_min_diff: float = 7.0
    low_fps_ratio: float = 0.5  # frame rate below this share of the target -> DEGRADED
    # no frames for this long -> FAILED. 0.5 s at first; with the laptop busy, frames arrived in
    # bursts with gaps of 0.5-1 s and the camera flickered between failed and OK (Day 4).
    timeout_s: float = 1.0
    raise_after: int = 3  # consecutive frames before the status gets worse
    lower_after: int = 8  # consecutive frames before the status improves


@dataclass
class MicHealthConfig:
    silent_dbfs: float = -90.0  # level below this counts as digital silence
    silent_s: float = 0.5  # silence for this long -> FAILED
    clip_fraction: float = 0.005  # share of clipped samples in the last second -> DEGRADED
    floor_window_s: float = 2.0  # noise floor = 10th percentile of 50 ms levels over this window
    noisy_margin_db: float = 25.0  # noise floor this far above the healthy level -> DEGRADED
    noisy_reference_min_dbfs: float = -60.0  # healthy level used is never below this
    noisy_floor_dbfs: float = -35.0  # noise floor above this, regardless of history -> DEGRADED
    timeout_s: float = 0.5  # no audio for this long -> FAILED
    raise_after: int = 2
    lower_after: int = 6


@dataclass
class PhoneHealthConfig:
    timeout_s: float = 0.6  # no samples for this long -> FAILED
    # Identical readings this many times in a row (5 s at 60 Hz) -> FAILED. A short run can be
    # normal: some phones repeat the last reading while lying perfectly still (seen on Day 1).
    stuck_samples: int = 300
    low_rate_ratio: float = 0.5  # sample rate below this share of the expected rate -> DEGRADED
    delayed_s: float = 0.5  # samples arriving this late -> DEGRADED
    max_accel: float = 80.0  # m/s^2, about 8 g; larger readings are treated as invalid
    raise_after: int = 6
    lower_after: int = 30


@dataclass
class HealthConfig:
    camera: CameraHealthConfig = field(default_factory=CameraHealthConfig)
    mic: MicHealthConfig = field(default_factory=MicHealthConfig)
    phone: PhoneHealthConfig = field(default_factory=PhoneHealthConfig)


@dataclass
class ServerConfig:
    dashboard_port: int = 8000  # http://127.0.0.1 only
    phone_port: int = 8443  # https on the local network, for the phone page
    phone_http_port: int = 8080  # plain http fallback (Chrome flag or USB port forwarding)
    state_interval_s: float = 0.2


@dataclass
class Settings:
    paths: Paths = field(default_factory=Paths)
    camera: CameraConfig = field(default_factory=CameraConfig)
    audio: AudioConfig = field(default_factory=AudioConfig)
    motion: MotionConfig = field(default_factory=MotionConfig)
    vision: VisionConfig = field(default_factory=VisionConfig)
    health: HealthConfig = field(default_factory=HealthConfig)
    server: ServerConfig = field(default_factory=ServerConfig)
    tick_s: float = 0.1  # how often timeouts are checked
