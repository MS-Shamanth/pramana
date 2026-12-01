"""Environment check for Pramana.

Verifies the GPU, downloads the core models into ``models/`` (YOLO26) and the
Hugging Face cache (AST), and measures inference latency. It never opens the
camera or records from the microphone; it only lists audio input devices.

Run with:  uv run python scripts/check_env.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
MODELS_DIR = ROOT / "models"

YOLO_WEIGHTS = ["yolo26n.pt", "yolo26n-pose.pt"]
AST_MODEL_ID = "MIT/ast-finetuned-audioset-10-10-0.4593"
AUDIO_SAMPLE_RATE = 16_000

results: list[tuple[str, bool, str]] = []


def record(name: str, ok: bool, detail: str) -> None:
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}", flush=True)


def timed_ms(fn, repeats: int) -> float:
    """Median wall time of ``fn`` in milliseconds, after one warm-up call."""
    import torch

    fn()
    times = []
    for _ in range(repeats):
        torch.cuda.synchronize()
        start = time.perf_counter()
        fn()
        torch.cuda.synchronize()
        times.append((time.perf_counter() - start) * 1000)
    return float(np.median(times))


def check_gpu() -> None:
    import torch

    if not torch.cuda.is_available():
        record("GPU", False, f"CUDA not available (torch {torch.__version__})")
        return
    props = torch.cuda.get_device_properties(0)
    record(
        "GPU",
        True,
        f"{props.name}, compute capability {props.major}.{props.minor}, "
        f"{props.total_memory / 2**30:.1f} GB, torch {torch.__version__}",
    )


def check_yolo() -> None:
    from ultralytics import YOLO, settings
    from ultralytics.utils import ASSETS

    # Keep Ultralytics from sending usage analytics.
    settings.update({"sync": False})
    MODELS_DIR.mkdir(exist_ok=True)
    image = str(ASSETS / "bus.jpg")

    for weights in YOLO_WEIGHTS:
        try:
            model = YOLO(str(MODELS_DIR / weights))
            prediction = model.predict(image, device=0, verbose=False)[0]
            names = prediction.names
            classes = [names[int(c)] for c in prediction.boxes.cls.tolist()]
            people = classes.count("person")
            latency = timed_ms(
                lambda m=model: m.predict(image, device=0, verbose=False), repeats=20
            )
            extra = ""
            if prediction.keypoints is not None and len(prediction.keypoints):
                extra = f", keypoints per person: {prediction.keypoints.shape[1]}"
            record(
                f"YOLO26 {weights}",
                people > 0,
                f"{people} people in sample image{extra}, {latency:.1f} ms per frame",
            )
        except Exception as exc:  # report and continue with the other checks
            record(f"YOLO26 {weights}", False, f"{type(exc).__name__}: {exc}")


def check_ast() -> None:
    import torch
    from transformers import ASTForAudioClassification, AutoFeatureExtractor

    try:
        extractor = AutoFeatureExtractor.from_pretrained(AST_MODEL_ID)
        model = ASTForAudioClassification.from_pretrained(AST_MODEL_ID).to("cuda").eval().half()

        # 2 s of a 440 Hz tone: AudioSet has a "Sine wave" class, so the top label is predictable.
        t = np.arange(2 * AUDIO_SAMPLE_RATE) / AUDIO_SAMPLE_RATE
        tone = (0.5 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)

        def classify() -> torch.Tensor:
            inputs = extractor(tone, sampling_rate=AUDIO_SAMPLE_RATE, return_tensors="pt")
            values = inputs["input_values"].to("cuda").half()
            with torch.inference_mode():
                return model(input_values=values).logits[0].float()

        probabilities = torch.sigmoid(classify())
        top = torch.topk(probabilities, 3)
        labels = [model.config.id2label[int(i)] for i in top.indices]
        latency = timed_ms(classify, repeats=10)
        record(
            "AST audio model",
            "Sine wave" in labels,
            f"top labels for a 440 Hz tone: {labels}, {latency:.1f} ms per 2 s window "
            f"({len(model.config.id2label)} classes)",
        )
    except Exception as exc:
        record("AST audio model", False, f"{type(exc).__name__}: {exc}")


def check_audio_devices() -> None:
    import sounddevice as sd

    try:
        inputs = [d for d in sd.query_devices() if d["max_input_channels"] > 0]
        default_input = sd.query_devices(kind="input")
        record(
            "Audio input devices",
            len(inputs) > 0,
            f"{len(inputs)} found, default: {default_input['name']}",
        )
    except Exception as exc:
        record("Audio input devices", False, f"{type(exc).__name__}: {exc}")


def check_libraries() -> None:
    import cv2
    import fastapi
    import sklearn

    versions = (
        f"OpenCV {cv2.__version__}, FastAPI {fastapi.__version__}, "
        f"scikit-learn {sklearn.__version__}"
    )
    record("Libraries", True, versions)


def main() -> int:
    check_gpu()
    check_libraries()
    check_audio_devices()
    check_yolo()
    check_ast()
    failed = [name for name, ok, _ in results if not ok]
    print()
    print("All checks passed." if not failed else f"Failed: {', '.join(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
