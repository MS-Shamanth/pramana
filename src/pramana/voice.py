"""Spoken questions for Ask Pramana (P1): Whisper turns a question into text on this laptop.

The question is heard through Pramana's own microphone stream, after failure injection, so a
microphone that has failed cannot hear questions either, and Pramana says so instead of guessing.
"""

from __future__ import annotations

import logging
import re
import threading
import time

import numpy as np

log = logging.getLogger(__name__)

WHISPER_MODEL = "openai/whisper-small.en"
SAMPLE_RATE = 16_000
MAX_S = 12.0  # longest question kept
MIN_S = 0.4  # shorter clips are not transcribed
# The raw microphone array has no automatic gain, so speech is judged against the clip's own
# background: its loudest half second must stand this far above its quietest one, and above
# an absolute floor that only digital silence (a muted microphone) falls below.
SPEECH_ABOVE_FLOOR_DB = 10.0
SILENT_DBFS = -85.0
TARGET_PEAK = 0.5  # Whisper hears the clip scaled to this peak (about -6 dBFS) ...
MAX_GAIN = 100.0  # ... with at most 40 dB of gain
# Whisper tends to write these when it hears only noise or silence.
HALLUCINATIONS = {"you", "thank you", "thanks", "thank you for watching", "bye", "okay"}


def block_levels(samples: np.ndarray) -> np.ndarray:
    """Levels of overlapping half-second blocks of a 16-bit clip, in dBFS."""
    x = samples.astype(np.float64) / 32768.0
    hop = SAMPLE_RATE // 2
    blocks = [x[i : i + hop] for i in range(0, max(len(x) - hop + 1, 1), hop // 2)]
    rms = np.array([np.sqrt(np.mean(b**2)) if len(b) else 0.0 for b in blocks])
    return 20 * np.log10(np.maximum(rms, 1e-9))


def level_dbfs(samples: np.ndarray) -> float:
    """Loudest half-second level of a 16-bit clip, in dB relative to full scale."""
    return float(block_levels(samples).max())


def holds_speech(samples: np.ndarray) -> bool:
    """Whether a clip is loud enough, against its own background, to be worth transcribing."""
    if len(samples) < MIN_S * SAMPLE_RATE:
        return False
    levels = block_levels(samples)
    loudest, background = float(levels.max()), float(np.percentile(levels, 10))
    return loudest > SILENT_DBFS and loudest - background >= SPEECH_ABOVE_FLOOR_DB


def normalised(samples: np.ndarray) -> np.ndarray:
    """The clip as float32 in [-1, 1], scaled up so quiet speech reaches Whisper's usual level."""
    x = samples.astype(np.float32) / 32768.0
    peak = float(np.percentile(np.abs(x), 99.9)) if len(x) else 0.0
    gain = min(TARGET_PEAK / peak, MAX_GAIN) if peak > 0 else 1.0
    return np.clip(x * max(gain, 1.0), -1.0, 1.0)


class VoiceInput:
    """Collects microphone audio while the user asks, then transcribes it with Whisper."""

    def __init__(self, device: str = "cuda") -> None:
        self.device = device
        self.state = "not loaded"  # not loaded, loading, ready, unavailable
        self.detail = ""
        self._model = None
        self._processor = None
        self._load_lock = threading.Lock()
        self._lock = threading.Lock()
        self._chunks: list[np.ndarray] | None = None
        self._kept = 0
        self._started = 0.0

    # ----- model ------------------------------------------------------------------------
    def load(self) -> bool:
        with self._load_lock:
            if self._model is not None:
                return True
            if self.state == "unavailable":
                return False
            self.state = "loading"
            started = time.monotonic()
            try:
                import torch
                from transformers import WhisperForConditionalGeneration, WhisperProcessor
                from transformers.utils import logging as hf_logging

                hf_logging.set_verbosity_error()  # generation-config deprecation notes
                dtype = torch.float16 if self.device != "cpu" else torch.float32
                self._processor = WhisperProcessor.from_pretrained(WHISPER_MODEL)
                model = WhisperForConditionalGeneration.from_pretrained(WHISPER_MODEL, dtype=dtype)
                self._model = model.to(self.device).eval()
                self._dtype = dtype
                self._generate(np.zeros(SAMPLE_RATE, dtype=np.float32))  # first GPU run is slow
            except Exception as exc:  # model not downloaded, no GPU memory, ...
                self.state, self.detail = "unavailable", f"{type(exc).__name__}: {exc}"[:200]
                log.warning("voice input unavailable: %s", self.detail)
                return False
            self.state, self.detail = "ready", f"loaded in {time.monotonic() - started:.0f} s"
            return True

    def info(self) -> dict:
        return {"state": self.state, "detail": self.detail, "listening": self.listening,
                "model": WHISPER_MODEL.split("/")[-1]}  # fmt: skip

    # ----- listening ----------------------------------------------------------------------
    @property
    def listening(self) -> bool:
        return self._chunks is not None

    def start(self) -> None:
        with self._lock:
            self._chunks, self._kept, self._started = [], 0, time.monotonic()

    def feed(self, samples: np.ndarray) -> None:
        """Called with every microphone chunk the pipeline perceives (after failure injection)."""
        with self._lock:
            if self._chunks is None or self._kept >= MAX_S * SAMPLE_RATE:
                return
            self._chunks.append(samples.copy())
            self._kept += len(samples)

    def stop(self) -> tuple[np.ndarray, float]:
        """Stop listening; returns the audio heard and how long the user was listened to."""
        with self._lock:
            chunks, self._chunks = self._chunks or [], None
            listened = time.monotonic() - self._started
        audio = np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.int16)
        return audio, listened

    # ----- transcription --------------------------------------------------------------------
    def transcribe(self, audio: np.ndarray) -> str:
        """The question as text, or "" when the clip holds no speech."""
        if not holds_speech(audio):
            return ""
        if not self.load():
            raise RuntimeError("voice input unavailable: " + self.detail)
        text = self._generate(normalised(audio))
        if re.sub(r"[^a-z ]", "", text.lower()).strip() in HALLUCINATIONS:
            return ""
        return text

    def _generate(self, x: np.ndarray) -> str:
        import torch

        features = self._processor(x, sampling_rate=SAMPLE_RATE, return_tensors="pt")
        with torch.inference_mode():
            ids = self._model.generate(
                features.input_features.to(self.device, self._dtype), max_new_tokens=80
            )
        return self._processor.batch_decode(ids, skip_special_tokens=True)[0].strip()
