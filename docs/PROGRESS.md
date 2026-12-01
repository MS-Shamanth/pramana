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
