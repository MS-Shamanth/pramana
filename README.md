# Pramana

**AI that knows how it knows.**

Pramana understands a workspace through a webcam, a microphone and a phone's motion sensors, and keeps working when one of them fails. Every fact it reports is labelled as **observed**, **inferred**, **remembered** or **unknown**, with a calibrated confidence and the evidence behind it.

Built for SNH'26 (SpectoV National Hackathon), AI track, problem statement **SNH-AI-04 SenseFusion: AI for Missing-Sensor Intelligence**.

> **Status:** in development (build phase 1–6 December 2026). The full requirements and design are in [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md).

## Setup (Windows, NVIDIA GPU)

Requirements: Python 3.12, [uv](https://docs.astral.sh/uv/), an NVIDIA GPU with a recent driver.

```powershell
uv sync                                  # creates .venv with PyTorch (CUDA 13.0) and all dependencies
uv run python scripts/check_env.py       # checks the GPU and downloads/tests YOLO26 and the AST audio model
```

The environment check never opens the camera or records audio; it only lists audio input devices.

## Third-party components

See [docs/REQUIREMENTS.md §13](docs/REQUIREMENTS.md#13-third-party-components-and-disclosure) for models, libraries, licences and AI-assistance disclosure.

## Licence

Pramana is licensed under the [GNU Affero General Public License v3.0](LICENSE), the same licence as Ultralytics YOLO, which it uses.
