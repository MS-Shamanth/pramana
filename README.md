# Pramana

**AI that knows how it knows.**

Pramana understands a workspace through a webcam, a microphone and a phone's motion sensors, and keeps working when one of them fails. Every fact it reports is labelled as **observed**, **inferred**, **remembered** or **unknown**, with a probability, an interval and the evidence behind it:

> *Typing-like sound detected. Someone is probably typing nearby. Visual confirmation unavailable.*

Built for SNH'26 (SpectoV National Hackathon), AI track, problem statement **SNH-AI-04 SenseFusion: AI for Missing-Sensor Intelligence**.

> **Status:** build phase, 1–6 December 2026. Day 1 (`v0.25`): sensors, perception, health checks, recording and exact replay. Day 2 in progress: scene engine, guided recording, training and experiments, new dashboard. Design: [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md). Progress and measurements: [docs/PROGRESS.md](docs/PROGRESS.md).

## How it works

```text
Webcam ──► YOLO26 pose ─────┐                       ┌─► facts: observed / inferred /
Microphone ► AST sounds ────┼─► sensor health ──►   │   remembered / unknown, with
Phone ───► motion features ─┘   (OK/DEGRADED/FAILED) scene engine ─┤   probability, interval,
                                                    │   evidence and a statement
                                                    └─► revalidation after recovery
```

- **Sensor health** checks every stream for blockage, darkness, freezing, blur, noise, silence, clipping, disconnection and delay, and says why.
- **The scene engine** gives each sensor its own evidence model, weights it by health, and carries beliefs forward with a hidden-Markov filter whose memory fades at the pace each state really changes. A fact is *observed* only while a healthy sensor that measures it directly supports it.
- **Revalidation:** when a failed sensor returns, Pramana checks what it inferred during the outage against what the sensor now reports.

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

- **Dashboard:** <http://127.0.0.1:8000>. Each fact is a card styled by how it is known (observed solid, inferred dashed, remembered faded, unknown grey), with a two-minute timeline, recovery checks, the camera view, sensor health with buttons that break each sensor on purpose, sound, motion and the phone. The Day 1 console is at `/classic`.
- **Phone:** put the phone on the same Wi-Fi as the laptop, scan the QR code on the dashboard with Chrome, accept the certificate warning once (the laptop uses a self-signed certificate), tap **Start**, and put the phone in your pocket. Motion sensors only work on HTTPS pages, which is why the phone page uses HTTPS. The link stays the same between restarts.
- **Guided recording:** <http://127.0.0.1:8000/guide>. A timed script tells you what to do and saves each step with its labels. The **demo** script breaks each sensor in turn for the video.
- **Recording:** the **Record** button, or `uv run pramana live --record NAME`. Recordings are saved under `data/sessions/` and never leave the laptop.

The dashboard only listens on `127.0.0.1`, so nobody else on the network can see the camera. The phone page accepts motion data only with the random token in the QR code.

If the phone page shows "Secure page: no" or "No motion data", follow the steps it shows. As a last resort, use the plain-HTTP fallback: run `uv run pramana live --phone-http`, then on the phone open `chrome://flags/#unsafely-treat-insecure-origin-as-secure`, enable it, add the address shown (for example `http://10.83.180.95:8080`), relaunch Chrome and scan the new QR code.

Options: `--no-camera`, `--no-mic`, `--no-phone`, `--phone-http`, `--camera N`, `--backend dshow|msmf`.

## Replay, training and experiments

```powershell
uv run pramana sessions                     # list recordings
uv run pramana replay <session>             # run a recording through the pipeline again
uv run pramana check-replay <session>       # replay twice and compare with the live run
uv run pramana train                        # learn evidence models from guided recordings
uv run pramana evaluate                     # leave-one-session-out experiments -> docs/results/
```

A replay sees exactly the frames, audio and motion samples the live run saw, and applies the same failures to the same items, so it reproduces the live outputs. The experiments remove one sensor at a time from held-out sessions and compare Pramana with three baselines: keeping the failed sensor's last output, averaging the remaining sensors, and one classifier trained on all sensors together.

## For AI assistants (MCP)

`uv run pramana mcp` starts a read-only [Model Context Protocol](https://modelcontextprotocol.io) server (stdio) with four tools: `describe_scene`, `sensor_health`, `explain_fact` and `recent_recoveries`. It reads a running `pramana live` and cannot change anything. Requires the MCP SDK (`uv add mcp`).

## Dashboard development

The dashboard is a React and TypeScript app in `dashboard/`, built into `src/pramana/web/app/` so that `pramana live` serves it without Node.js:

```powershell
cd dashboard
npm install
npm run dev        # http://localhost:5173, talks to a running `pramana live`
npm run build      # writes src/pramana/web/app/
```

## Tests and tools

```powershell
uv run pytest                                          # unit tests
uv run python scripts/scene_walkthrough.py             # what the engine says through the demo script
uv run python scripts/probe_sensors.py                 # quick webcam and microphone check (nothing saved)
uv run python scripts/list_audio_inputs.py             # level of every microphone input (nothing saved)
uv run python scripts/live_failure_check.py            # with `pramana live` running: test every failure
uv run python scripts/fake_phone.py <phone URL>        # test the phone connection without a phone
uv run python scripts/validate_motion_har.py           # motion features on the public UCI HAR dataset
```

## Third-party components

See [docs/REQUIREMENTS.md §13](docs/REQUIREMENTS.md#13-third-party-components-and-disclosure) for models, libraries, datasets, licences and AI-assistance disclosure.

## Licence

Pramana is licensed under the [GNU Affero General Public License v3.0](LICENSE), the same licence as Ultralytics YOLO, which it uses.
