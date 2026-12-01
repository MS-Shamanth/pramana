# Build progress

Each day ends with a tag: `v0.25` (Dec 1), `v0.5` (Dec 2), `v0.75` (Dec 3), `v1.0` (Dec 4). All numbers below come from runs on the build laptop (Intel Core i7-13620H, RTX 5050 Laptop GPU, Windows).

## Day 1 · 1 December · target 25%

### Built

- Project environment: Python 3.12 with uv, PyTorch 2.14.1 (CUDA 13.0), YOLO26 and AST, AGPL-3.0 licence.
- Live capture: webcam (DirectShow, 640×480, 15 frames per second processed), unprocessed microphone array (WDM-KS, 48 kHz to 16 kHz), and the phone page (HTTPS, motion at about 60 Hz, NTP-style clock synchronisation, random access token).
- Perception: YOLO26 pose with ByteTrack and posture features; AST sound classes grouped into the signals Pramana needs; phone motion features with simple movement and carried rules.
- Sensor health: OK, DEGRADED or FAILED with reasons for each sensor, debounced so flicker is not reported as recovery.
- Failure injection for all three sensors, timed by item so replays apply it identically.
- Recording and exact replay, with `pramana check-replay` to prove it.
- Day 1 dashboard (camera view, health, outputs, failure buttons, recording, phone QR code).
- 19 unit tests.

### Measured

**Environment** (`scripts/check_env.py`): YOLO26 pose 17–28 ms per frame; AST 20–40 ms per 2 s window.

**Failure detection, live** (`scripts/live_failure_check.py`, time from the request to the status change):

| Sensor | Failure | Status and reason | Detected after |
|---|---|---|---|
| Camera | blackout | FAILED: blocked, dark | 0.21 s |
| Camera | freeze | FAILED: frozen | 1.14 s (needs 1 s of identical frames) |
| Camera | blur | DEGRADED: blurred | 0.20 s |
| Camera | dim | DEGRADED: dim | 0.19 s |
| Camera | noise | DEGRADED: noisy | 0.20 s |
| Camera | dropout | FAILED: no frames | 0.54 s |
| Microphone | silence | FAILED: silent | 0.51 s |
| Microphone | noise | DEGRADED: noisy | 1.86 s (2 s noise-floor window) |
| Microphone | clip | DEGRADED: clipping, noisy | 0.26 s |
| Microphone | dropout | FAILED: no audio | 0.54 s |

Every failure returned to OK when switched off.

**Exact replay** (`pramana check-replay` on a 20 s test session with a camera blackout, a microphone silence and a camera freeze): 299 frames, 37 sound windows and 6 health changes; replay vs replay and live vs replay were identical, with a maximum difference of 0. The test recording was deleted afterwards because it contained camera and microphone data.

**Phone path without a phone** (`scripts/fake_phone.py`): a wrong token is rejected (close code 4401); 60 Hz synthetic walking at 1.8 Hz was received with no sequence gaps and classified as walking at 1.76 Hz; disconnecting gives FAILED: disconnected.

### Findings that changed the design

1. **Windows noise suppression hides the sounds Pramana needs.** Through MME, DirectSound and WASAPI, a quiet room measured about −96 dBFS, which is near digital silence, and laptop noise suppression is designed to remove typing and other non-speech sounds. The unprocessed microphone array (WDM-KS) shows the real room floor of about −70 dBFS, so Pramana now uses it.
2. **The laptop camera cannot see the keyboard.** Typing (S2) is therefore observed only when the camera sees hands at desk height and the microphone hears typing; with either one missing it can only be inferred.
3. **Blur and noise checks needed a contrast-normalised edge measure.** The mean Laplacian could not separate a blurred frame from a healthy one on the real webcam (ratio 0.36), because 8-bit rounding creates small edges everywhere. The 95th percentile divided by image contrast gives 0.2 for blur and 2.1 for noise, and dimming no longer looks like blur.

### Real phone

The first attempt on the participant's Android phone connected but delivered no motion samples. The page now asks Chrome for motion-sensor permission inside the Start tap, reads the sensors through DeviceMotion events or the Generic Sensor API (whichever delivers data), shows the permission state with step-by-step help, and reports its diagnostics to the laptop. With this version the participant confirmed that all three sensors work live.

### Day 1 result

Tagged `v0.25`. The exact-replay check with all three sensors runs on the first guided recording (Day 2).

## Day 2 · started 1 December · target 50%

- **Guided recording** (`/guide` on the dashboard): a timed script tells the participant what to do (type, read, talk, walk away, put the phone on the table, fidget, and with a helper: a visitor at the door). Every step is saved in the recording with its ground-truth labels, so sessions can train and test Pramana without hand labelling. The first 3 seconds after each step change are left out, because people need a moment to switch activity.
- **Scene engine** (`pramana/scene/`): six states fused from whichever sensors are available, each fact labelled observed, inferred, remembered or unknown with a probability, an interval, evidence and a statement; memory that fades at each state's own pace; gradual trust and revalidation after a recovery. 8 tests on scripted inputs check the rules, for example that a fact is never observed without a healthy direct sensor, that typing becomes "Typing-like sound detected. Someone is probably typing nearby. Visual confirmation unavailable." when the camera fails, and that speech becomes unknown when the microphone fails.
- **Training and experiments** (`pramana/learn/`, `pramana train`, `pramana evaluate`): labelled examples from guided recordings, one evidence model per state and sensor, and leave-one-session-out experiments for all four conditions against the three baselines. Tested end to end on a synthetic session; it waits for real recordings.
- **New dashboard** (`dashboard/`, React and TypeScript): fact cards styled by how each fact is known, a two-minute timeline, recovery checks, sensor health with failure buttons, sound, motion and phone panels.
- **Ask Pramana** (P1 #3): typed or spoken questions, answered on the laptop by Gemma 4 `e2b` through Ollama from the current facts only. A checker blocks any answer that claims a sense with nothing observed, or that states an inferred, remembered or unknown fact without a hedge; the fallback is the facts' own statements, which are tested never to trip the checker.
- **Voice questions:** Whisper `small.en` on the GPU, fed by Pramana's own microphone stream after failure injection, so a failed microphone cannot hear questions either and Pramana says so.
- **Spoken updates** (P1 #1): with **Speak** on, the dashboard says which sensor failed or came back, which facts became inferred, remembered or unknown, and what the recovery checks found, with captions on screen.
- **MCP server** (P1 #4): `pramana mcp` on the MCP Python SDK 2.3, five read-only tools (scene, sensor health, one fact's evidence, recovery checks, recent changes).
- **Replay without sensors:** `pramana export-replay` saves what the dashboard shows every 0.5 s (no images, no audio; people as pose keypoints), the dashboard plays it with play, pause, seek and the script step on screen (`pramana demo`, or `?replay=demo`), and `npm run build:pages` builds a static version for GitHub Pages. The included replay is the demo script with synthetic inputs.
- **Calibration** (Day 3 work, started early): `pramana evaluate` now reports ECE, Brier score and a reliability table per condition for Pramana's held-out probabilities, before and after a temperature fitted on the other sessions only (cross-fitted). The dashboard's results view draws the reliability charts. Checked on synthetic sessions; real numbers wait for the recordings.

- **A stronger demo script:** the user now walks away *while the camera is off*. Pramana has to work out from the phone's walking rhythm that the desk is empty ("Your phone shows walking. You are probably away from the desk. Visual confirmation unavailable."), and when the camera returns ten seconds later it confirms the inference. The microphone's return then corrects a remembered "quiet" (the user was reading aloud while it was off). A test checks this story on synthetic inputs.
- **How Pramana knows, on screen:** each evidence chip shows its strength and whether it supports the fact or points the other way; each sensor card shows how much its evidence counts right now (health × trust, with "rebuilding trust" for 2 s after a recovery, R2); while a guided script runs, the dashboard shows the current step.
- **Laptop screen:** the camera view no longer grows past 40% of the screen height, so the fact cards, camera and sensor health fit on the build laptop's 1536×864 screen.
- **Fresh clone check** (`scripts/fresh_clone_check.ps1`, the Day 4 pass check run early): a clone of the last commit set up with `uv sync` in 19 s (packages cached), passed all tests, and served the replay with `pramana demo`.

### Fixes from live testing

- **Phantom person:** in an empty room YOLO26 returned a 0.11-confidence "person" covering the frame. People below 0.4 confidence are now ignored, and the camera preview draws only the people Pramana counts.
- **Facts turning unknown while sensors worked:** the engine kept only the newest sound and motion record, which was often newer than the 0.5 s step being computed, so the step saw no evidence. It now keeps a short history per sensor and uses the latest record at or before each step.
- **Phone reported stuck while lying still:** a phone on a table repeats identical readings for a few seconds. "Stuck" now needs 5 s (300 samples) of identical readings instead of 0.5 s.
- **Gemma 4 thinks before answering by default:** a one-sentence reply took 130 tokens. Ask Pramana now turns thinking off (8 tokens for the same reply) and keeps the model loaded for an hour.
- **Phone disconnects:** connecting and disconnecting a phone twice (the fake phone) left the server running; the earlier unexplained exit did not happen again.
- **Full pipeline dry run** (`scripts/pipeline_dry_run.py`): two demo-script recordings of the empty room with a scripted fake phone, then check-replay, train and evaluate, all deleted afterwards. It found two problems before the real recordings did:
  - `pramana train` crashed writing its cache, because real perception records hold numpy numbers, and a half-written cache was left behind for the next run. The cache is now converted first and written atomically (a test covers it).
  - Replay was exact for perception (2,313 frames, 305 sound windows and 265 motion windows identical) but the scene differed at 1 of 307 steps, the moment the microphone failure began. The scene engine used the sensor health *at the moment a step was computed*, which depends on how far each sensor thread had got. It now uses each sensor's health *at the step's own time*, and timeouts are dated when they happened (last item + timeout) rather than when a tick noticed them.

**First real guided session (s1, workspace script, 351 s).** The phone page stopped sending motion 128 s in (the phone's screen most likely turned off in the pocket), so there is no phone data for the walk, the phone-on-table and the fidget steps. Pramana marked the phone FAILED 0.8 s after its last sample. `scripts/session_report.py` compares what each sensor perceived with each step's labels:

- The camera saw the participant at the desk in 95–100% of frames when seated, and in 8% of the walk-away step.
- The microphone heard music in most of the session, and speech for 18 s of the silent "read" step. Typing was faint: the typing class averaged 3% while typing alone, 11–16% in later typing steps.
- With rule-based evidence models (nothing trained yet), Pramana was right 97% of the time about being at the desk and 87% about speech, with 0 status errors in all four conditions.

`pramana check-replay` on s1 showed identical perception (3,753 frames, 699 sound windows, 252 motion windows) but a different scene at the start, which revealed a race. A timeout tick computed on the old timeline ran just after the recording reset the timeline, so the live scene and timeouts jumped 144 s ahead. The replay was unaffected and is the correct one. Ticks and recording starts are now serialised (`scripts/restart_race_check.py`: 10 of 10 test starts were clean; the race was rare, so this checks the fix does no harm rather than proving it).

The guide page now warns, with a sound, when a sensor fails by itself during a recording, and the phone page reports whether its screen wake lock is held and whether the page is hidden.

**Exact replay with all three sensors** (`scripts/replay_exactness_check.py`, the Day 1 check that waited for a three-sensor recording): a 39 s recording with the camera, microphone and a scripted fake phone, during which the microphone went silent, the camera was blacked out, the phone dropped out, the microphone got noisy and the camera froze. Live run vs replay: 587 frames, 75 sound windows, 67 motion windows, 13 health changes and 77 scene steps, all identical, maximum difference 0. The recording was deleted afterwards.

### Measured

| What | Result |
|---|---|
| Motion features on public phone data (UCI HAR, 30 people, waist-worn phone; walking vs not walking; `scripts/validate_motion_har.py`) | balanced accuracy 0.996 on the 9 test subjects (2,947 windows), 0.990 on the 21 training subjects; rules only, nothing trained on this data |
| Gemma 4 `e2b` answers (Ollama, thinking off, model loaded) | 0.2–0.5 s, occasionally about 2 s |
| Gemma 4 `e2b` first load | 52 s the first time from disk, 3 s afterwards |
| Whisper `small.en` | loads in 15 s cold, 3 s afterwards; 0.11–0.14 s to transcribe 1.6–2.4 s questions; the four questions spoken by Windows' built-in voice came back word for word (`scripts/voice_check.py`) |
| GPU memory with YOLO26, AST, Whisper and Gemma 4 all loaded | 3.9 GB of 8 GB; YOLO26 29 ms per frame and AST 38 ms per window at the same time |
| Ask Pramana at four moments of the demo replay (7 questions each: all sensors working, camera failed, microphone failed, phone failed; `scripts/ask_eval.py`) | the checker blocked 2 of 28 Gemma drafts, both overclaims with the microphone failed ("No, there is no speech" while speech was unknown; "You are not typing" while typing was unknown), and the facts' statements answered instead; the 26 accepted answers were reviewed by hand and none states more than its facts; median answer time 0.3 s (`docs/results/ask_pramana.md`) |

**Not yet confirmed:** a spoken question through the laptop speaker did not reach the microphone loud enough (the speech peaked 6 dB above the room), so voice input still needs a test with a real voice.
