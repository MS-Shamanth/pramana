# Pramana

**AI that knows how it knows.**

Pramana understands a workspace through a webcam, a microphone and a phone's motion sensors, and keeps working when one of them fails. Every fact it reports is labelled as **observed**, **inferred**, **remembered** or **unknown**, with a calibrated confidence and the evidence behind it.

Built for SNH'26 (SpectoV National Hackathon), AI track, problem statement **SNH-AI-04 SenseFusion: AI for Missing-Sensor Intelligence**.

> **Status:** build phase, 1–6 December 2026. Day 1 (sensors, perception, health checks, recording and exact replay) is in place. Requirements and design: [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md). Daily progress and measurements: [docs/PROGRESS.md](docs/PROGRESS.md).

## Setup (Windows, NVIDIA GPU)

Requirements: Python 3.12, [uv](https://docs.astral.sh/uv/), an NVIDIA GPU with a recent driver.

```powershell
uv sync                                  # creates .venv with PyTorch (CUDA 13.0) and all dependencies
uv run python scripts/check_env.py       # checks the GPU and downloads/tests YOLO26 and the AST audio model
```

The environment check never opens the camera or records audio.

## Run it

```powershell
uv run pramana live
```

- **Dashboard:** open <http://127.0.0.1:8000> on the laptop. It shows what the camera sees, the health of each sensor with its reasons, the vision, sound and motion outputs, and buttons that break each sensor on purpose (blackout, freeze, blur, noise, dropout and more).
- **Phone:** put the phone on the same Wi-Fi as the laptop, scan the QR code on the dashboard with Chrome, accept the certificate warning once (the laptop uses a self-signed certificate), tap **Start**, and put the phone in your pocket. Motion sensors only work on HTTPS pages, which is why the phone page uses HTTPS.
- **Recording:** use **Start recording** on the dashboard, or `uv run pramana live --record NAME`. Recordings are saved under `data/sessions/` and never leave the laptop.

The dashboard only listens on `127.0.0.1`, so nobody else on the network can see the camera. The phone page accepts motion data only with the random token in the QR code.

If the phone page shows "Secure page: no" or "No motion data", use the plain-HTTP fallback: run `uv run pramana live --phone-http`, then on the phone open `chrome://flags/#unsafely-treat-insecure-origin-as-secure`, enable it, add the address shown (for example `http://10.83.180.95:8080`), relaunch Chrome and scan the new QR code.

Options: `--no-camera`, `--no-mic`, `--no-phone`, `--phone-http`, `--camera N`, `--backend dshow|msmf`.

## Replay

```powershell
uv run pramana sessions                     # list recordings
uv run pramana replay <session>             # run a recording through the pipeline again
uv run pramana check-replay <session>       # replay twice and compare with the live run
```

A replay sees exactly the frames, audio and motion samples the live run saw, and applies the same failures to the same items, so it reproduces the live outputs. This is how experiments run every method on identical data.

## Tests and tools

```powershell
uv run pytest                                          # unit tests
uv run python scripts/probe_sensors.py                 # quick webcam and microphone check (nothing saved)
uv run python scripts/list_audio_inputs.py             # level of every microphone input (nothing saved)
uv run python scripts/live_failure_check.py            # with `pramana live` running: test every failure
uv run python scripts/fake_phone.py <phone URL>        # test the phone connection without a phone
```

## Third-party components

See [docs/REQUIREMENTS.md §13](docs/REQUIREMENTS.md#13-third-party-components-and-disclosure) for models, libraries, licences and AI-assistance disclosure.

## Licence

Pramana is licensed under the [GNU Affero General Public License v3.0](LICENSE), the same licence as Ultralytics YOLO, which it uses.
