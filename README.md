# Pramana

**AI that knows how it knows.**

Pramana understands a workspace through a webcam, a microphone and a phone's motion sensors, and keeps working when one of them fails. Every fact it reports is labelled as **observed**, **inferred**, **remembered** or **unknown**, with a probability, an interval and the evidence behind it:

> *Typing-like sound detected. Someone is probably typing nearby. Visual confirmation unavailable.*

Built for SNH'26 (SpectoV National Hackathon), AI track, problem statement **SNH-AI-04 SenseFusion: AI for Missing-Sensor Intelligence**.

> **Status:** build phase, 1–6 December 2026. Day 1 (`v0.25`): sensors, perception, health checks, recording and exact replay. Day 2 (`v0.5`): scene engine, guided recording, training and experiments, new dashboard, spoken output, voice questions, MCP server and a replay that runs without sensors. Day 3 (`v0.75`): held-out results, fact history, inferred camera view. Design: [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md). Progress and measurements: [docs/PROGRESS.md](docs/PROGRESS.md).

**No sensors? Watch the replay:** `uv run pramana demo` opens the dashboard playing the demo script (camera, microphone and phone fail in turn) in your browser. It needs no camera, microphone, phone or GPU.

![The camera is off and the user has walked away: Pramana infers "Away from the desk" from the phone, labels it inferred, and says visual confirmation is unavailable](docs/screenshots/replay-2-left-while-camera-off.png)

*The camera has failed and the user walked away while it was off. Pramana infers "Away from the desk" from the phone's walking rhythm and labels it **inferred** (dashed rule); "Someone else" can only be **remembered** (dotted rule). The camera panel shows a dashed sketch of what Pramana believes the camera would see, here an empty chair, labelled as an inferred view and never as an image. Ten seconds later the camera returns and confirms the inference ([screenshot](docs/screenshots/replay-3-camera-back.png)). From the demo replay, which uses synthetic inputs.*

**Select any fact to see how Pramana came to know it:** how sure it was over the last two minutes (the line drawn solid, dashed or dotted for observed, inferred or remembered), what each sensor's evidence said for or against it, when sensors failed, and each change with its cause.

![The history of "Not typing": the probability line changes style as the way of knowing changes, with each sensor's evidence for and against it below, and the moments the fact changed](docs/screenshots/replay-6-fact-history.png)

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
- **Revalidation:** when a failed sensor returns, Pramana checks what it inferred during the outage against what the sensor now reports. A scoreboard keeps count of these checks, for Pramana and for a system that keeps the failed sensor's last reading. **Random failures** (in the sidebar) fails one sensor at a time in a random way, for demos.
- **Ask Pramana:** type or say a question ("Can you see me?"). Whisper (`small.en`) turns speech into text and Gemma 4 (`e2b`, through Ollama) answers, both on the laptop, using only the current facts. A checker blocks answers that claim to see, hear or feel something no healthy sensor observed; without the language model, answers come from the facts' own statements.
- **Notifications:** sensor failures, recoveries, facts that became inferred or unknown, and recovery checks appear as short notifications in the corner, without sound.
- **Spoken answers:** Ask Pramana says its answer aloud (switch it off with **Voice** in the Ask panel). With an ElevenLabs API key it uses an ElevenLabs voice, otherwise the browser's own voice. Only the answer's text is sent to ElevenLabs.

## Setup (Windows, NVIDIA GPU)

Requirements: Python 3.12, [uv](https://docs.astral.sh/uv/), an NVIDIA GPU with a recent driver.

```powershell
uv sync                                  # creates .venv with PyTorch (CUDA 13.0) and all dependencies
uv run python scripts/check_env.py       # checks the GPU and downloads/tests YOLO26 and the AST audio model
```

The environment check never opens the camera or records audio.

Optional, for a natural voice on spoken answers: create a file named `.env` in the project folder (git ignores it) with `ELEVENLABS_API_KEY=your key`. You can also set `ELEVENLABS_VOICE_ID` to pick another voice. Pramana reads it within a few seconds, without a restart.

Optional, for Ask Pramana: install [Ollama](https://ollama.com) and run `ollama pull gemma4:e2b` (4.6 GB; `scripts/fetch_ollama_model.py` downloads it at a capped rate for slow or shared connections). Whisper `small.en` (about 1 GB) downloads from Hugging Face the first time a question is spoken. Without them, everything else works and answers come from the facts' statements.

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

- **Ask Pramana:** the panel under the camera. Type a question, or click the microphone button, ask, and click ■. The question is heard through Pramana's own microphone stream, so when the microphone has failed, Pramana says it could not hear you instead of guessing.

Options: `--no-camera`, `--no-mic`, `--no-phone`, `--phone-http`, `--camera N`, `--backend dshow|msmf`, `--no-assistant` (do not load Gemma 4 and Whisper).

Every live run writes a log to `data/logs/` (log lines only), with crash reports and a heartbeat every 5 minutes. To keep Pramana running independently of any terminal, use `powershell -File scripts\live.ps1` (`-Status` shows the last log lines, `-Stop` stops it).

## Replay without sensors

```powershell
uv run pramana demo                                        # opens http://127.0.0.1:8000/?replay=demo
uv run pramana export-replay --synthetic demo              # rebuilds dashboard/public/replay/demo.json
```

The replay plays a file through the same dashboard: play, pause, seek and change speed, with the script step on screen. Ask Pramana answers from the facts' statements, and can speak its answers. The included demo replay runs the real scene engine on perception records generated from the demo script (synthetic inputs, so it shows behaviour, not accuracy). A replay never contains camera images or audio; people are drawn from their pose keypoints. `pramana export-replay <session>` turns a recorded session into a replay the same way. The dashboard can also be published as a static site (`npm run build:pages` in `dashboard/`, or the *Deploy replay to GitHub Pages* workflow).

## Results

**Held-out test** ([experiments.md](docs/results/experiments.md)). Two guided workspace sessions (s2, s3, about 6 minutes each, recorded on 3 December), scored leave-one-session-out: each is scored by models trained on the other sessions, and no rule was changed after they were recorded. s1, the session the rules were tuned on, is used for training only and never scored. Each failure condition removes one sensor for the middle 70% of a session. Balanced accuracy, Pramana against the best of the three baselines (keep the failed sensor's last output, average the remaining sensors, one classifier trained on all sensors):

| | All sensors | Camera failed | Microphone failed | Phone failed |
|---|---|---|---|---|
| At the desk | 0.97 · 0.97 | 0.95 · 0.96 | 0.97 · 0.98 | **0.97** · 0.82 |
| Typing | **0.90** · 0.87 | **0.95** · 0.86 | 0.66 · 0.69 | **0.90** · 0.88 |
| Speech | 0.92 · 0.95 | 0.92 · 0.94 | 0.50 · 0.50 | 0.92 · 0.95 |
| Your movement | **0.95** · 0.84 | 0.88 · 0.89 | 0.97 · 0.96 | 0.73 · 0.75 |

- Pramana holds up where one sensor can stand in for another: typing with the camera failed (0.95 against 0.86) and at the desk with the phone failed (0.97 against 0.82). Where nothing else can stand in, it does not pretend: with the microphone failed, no method can tell speech (0.50), and Pramana says "cannot tell" for 98% of those steps.
- **No fact was labelled observed without a healthy sensor that observes it**, in any condition (0 status errors).
- Probabilities are well calibrated: expected calibration error 0.008 with all sensors, 0.015 to 0.040 with one failed.
- Where it falls short: wrong while claiming 80% or more on 1.3% of steps with all sensors and 2.7% with the camera failed, against 0.5% for the baselines, which keep no memory and so cannot be confidently wrong about the past. Two sessions from one person in one room is a small test.

Two fixes made after seeing these sessions (a camera false alarm, and a phone on the table counted as carried) are measured separately in [after-fixes/experiments.md](docs/results/after-fixes/experiments.md): small changes, mostly for the better ([PROGRESS.md](docs/PROGRESS.md), Day 4).

Earlier checks: the phone motion rules reach 0.996 balanced accuracy on public data (UCI HAR, 9 test subjects, nothing trained on it; [motion_uci_har.json](docs/results/motion_uci_har.json)). Ask Pramana (Gemma 4 E2B on the laptop GPU) answers in a median 0.3 s; its checker blocked 2 of 28 drafts and answered from the facts instead ([ask_pramana.md](docs/results/ask_pramana.md)). Development numbers on s1 are in [first_session.md](docs/results/first_session.md).

## Replay, training and experiments

```powershell
uv run pramana sessions                     # list recordings
uv run pramana replay <session>             # run a recording through the pipeline again
uv run pramana check-replay <session>       # replay twice and compare with the live run
uv run pramana train                        # learn evidence models from guided recordings
uv run pramana evaluate                     # leave-one-session-out experiments -> docs/results/
uv run pramana evaluate --train-only s1     # s1 helps train but is never scored (rules were tuned on it)
```

A replay sees exactly the frames, audio and motion samples the live run saw, and applies the same failures to the same items, so it reproduces the live outputs. The experiments remove one sensor at a time from held-out sessions and compare Pramana with three baselines: keeping the failed sensor's last output, averaging the remaining sensors, and one classifier trained on all sensors together.

## For AI assistants (MCP)

`uv run pramana mcp` starts a [Model Context Protocol](https://modelcontextprotocol.io) server (stdio, MCP Python SDK 2.x) with five read-only tools: `describe_scene`, `sensor_health`, `explain_fact`, `recent_recoveries` and `recent_changes`. It reads a running `pramana live` and cannot change anything. Client configuration:

```json
{"mcpServers": {"pramana": {"command": "uv", "args": ["run", "pramana", "mcp"], "cwd": "<path to this repository>"}}}
```

`uv run python scripts/mcp_check.py` acts as a client: it starts the server, lists the tools and calls each one.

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
uv run python scripts/voice_check.py                   # Whisper on questions spoken by Windows' voice
cd scripts; uv run python ask_check.py                 # with `pramana live` running: ask a few questions
uv run python scripts/replay_shots.py                  # screenshots of the demo replay
```

## Third-party components

See [docs/REQUIREMENTS.md §13](docs/REQUIREMENTS.md#13-third-party-components-and-disclosure) for models, libraries, datasets, licences and AI-assistance disclosure.

## Licence

Pramana is licensed under the [GNU Affero General Public License v3.0](LICENSE), the same licence as Ultralytics YOLO, which it uses.
