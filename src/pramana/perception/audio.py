"""Sound recognition with the Audio Spectrogram Transformer (AST) fine-tuned on AudioSet."""

from __future__ import annotations

import math
import time
import warnings

import numpy as np

from ..config import AudioConfig
from ..types import AudioChunk
from .windows import AudioWindower

AST_MODEL_ID = "MIT/ast-finetuned-audioset-10-10-0.4593"

# AudioSet classes grouped into the signals Pramana uses. A group's probability is the highest
# probability of its member classes (AudioSet classes are independent, multi-label outputs).
SOUND_GROUPS: dict[str, tuple[str, ...]] = {
    "speech": (
        "Speech",
        "Male speech, man speaking",
        "Female speech, woman speaking",
        "Child speech, kid speaking",
        "Conversation",
        "Narration, monologue",
        "Whispering",
    ),
    "typing": ("Typing", "Computer keyboard", "Typewriter"),
    "clicking": ("Clicking", "Clickety-clack"),
    "footsteps": ("Walk, footsteps", "Run", "Shuffle"),
    "door": (
        "Door",
        "Sliding door",
        "Slam",
        "Doorbell",
        "Cupboard open or close",
        "Drawer open or close",
        "Squeak",
    ),
    "knock": ("Knock", "Tap", "Thump, thud"),
    "phone_ring": ("Telephone", "Telephone bell ringing", "Ringtone"),
    "human_sounds": ("Laughter", "Cough", "Sneeze", "Breathing", "Humming"),
    "music": ("Music",),
    "appliance": ("Mechanical fan", "Air conditioning"),
    "noise": (
        "Noise",
        "Environmental noise",
        "Static",
        "White noise",
        "Pink noise",
        "Hum",
        "Mains hum",
        "Buzz",
        "Wind noise (microphone)",
    ),
    "silence": ("Silence",),
}


class AudioPerception:
    """Classifies 2-second windows of microphone audio every 0.5 seconds."""

    def __init__(self, cfg: AudioConfig, device: str = "cuda") -> None:
        import torch
        from transformers import ASTForAudioClassification, AutoFeatureExtractor

        self._torch = torch
        self.cfg = cfg
        self.device = device
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # harmless "mel filter has all zero values" notice
            self.extractor = AutoFeatureExtractor.from_pretrained(AST_MODEL_ID)
        self.model = ASTForAudioClassification.from_pretrained(AST_MODEL_ID).to(device).eval()
        self.dtype = torch.float16 if device != "cpu" else torch.float32
        self.model.to(self.dtype)

        id2label = self.model.config.id2label
        self.labels = [id2label[i] for i in range(len(id2label))]
        index = {name: i for i, name in enumerate(self.labels)}
        missing = [n for names in SOUND_GROUPS.values() for n in names if n not in index]
        if missing:
            raise ValueError(f"AudioSet classes not found in the model: {missing}")
        self.group_index = {g: [index[n] for n in names] for g, names in SOUND_GROUPS.items()}
        self.windower = AudioWindower(cfg.window_samples, cfg.hop_samples)
        self.last_embedding: np.ndarray | None = None
        self.last_latency_ms: float | None = None

    def reset(self) -> None:
        self.windower = AudioWindower(self.cfg.window_samples, self.cfg.hop_samples)
        self.last_embedding = None

    def warmup(self) -> None:
        self.classify(np.zeros(self.cfg.window_samples, dtype=np.int16))

    def classify(self, samples: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Return (probabilities for 527 classes, 768-dimensional embedding) for int16 audio."""
        torch = self._torch
        waveform = samples.astype(np.float32) / 32768.0
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            features = self.extractor(
                waveform, sampling_rate=self.cfg.sample_rate, return_tensors="pt"
            )["input_values"]
        with torch.inference_mode():
            hidden = self.model.audio_spectrogram_transformer(
                input_values=features.to(self.device, self.dtype)
            )
            pooled = hidden.pooler_output
            logits = self.model.classifier(pooled)
        probs = torch.sigmoid(logits.float())[0].cpu().numpy()
        return probs, pooled.float()[0].cpu().numpy()

    def process(self, chunk: AudioChunk) -> list[dict]:
        records = []
        for end, window in self.windower.push(chunk.start, chunk.samples):
            started = time.perf_counter()
            probs, embedding = self.classify(window)
            self.last_latency_ms = (time.perf_counter() - started) * 1000
            self.last_embedding = embedding
            x = window.astype(np.float32)
            rms = float(np.sqrt(np.mean(x * x)))
            top = np.argsort(probs)[::-1][:5]
            records.append(
                {
                    "k": "a",
                    "end": end,
                    "t": chunk.t + (end - chunk.start) / self.cfg.sample_rate,
                    "groups": {
                        g: round(float(probs[idx].max()), 5) for g, idx in self.group_index.items()
                    },
                    "top": [[self.labels[i], round(float(probs[i]), 5)] for i in top],
                    "level_dbfs": round(20 * math.log10(rms / 32768.0), 2) if rms > 0 else None,
                }
            )
        return records
