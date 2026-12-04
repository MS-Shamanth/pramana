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

### 2 December: first real session, rules checked, quieter interface

**The rules met real data.** `scripts/confident_errors.py` lists where a method is wrong while claiming 80% or more. On s1, 209 of Pramana's 640 typing steps were confident mistakes ("typing" while reading, talking or sitting still), and `scripts/cue_stats.py` showed why:

- The laptop camera saw the hands at desk height in 95–100% of frames in every seated step, typing or not, but the rule counted it as moderate evidence for typing. The fusion then piled it up step after step.
- Through the raw microphone array, AST gave real laptop typing a "typing" probability of only about 0.01–0.09 (median), and 0.00 otherwise. The rule needed 0.15 to count it at all, so real typing looked like silence.
- Typing moved the head and torso about 0.10–0.20 shoulder widths per second, which the movement rule called "moving" (its threshold was 0.15).

The three rules now match what the sensors showed: hands at desk height are weak evidence, hands away from the desk count against typing, faint typing sound counts, and the "still" threshold is 0.3. The synthetic sessions used by the tests now produce typing sounds at the real level too.

**First comparison on real data** (`scripts/first_comparison.py`, `docs/results/first_session.md`): one session, starting rules, no training, B3 left out because it needs training data. These are development numbers, because the rules were just adjusted on the same session.

| Balanced accuracy | All sensors | Camera failed | Microphone failed | Phone failed |
|---|---|---|---|---|
| Typing: Pramana | 0.87 | 0.82 | 0.64 | 0.88 |
| Typing: B1 last observation | 0.75 | 0.78 | 0.50 | 0.78 |
| Typing: B2 equal weights | 0.75 | 0.78 | 0.50 | 0.78 |
| Movement: Pramana | 0.57 | 0.49 | 0.49 | 0.49 |
| Movement: B1 / B2 | 0.41 | 0.50 / 0.49 | 0.50 | 0.50 |

At the desk and speech came out about even with the baselines (0.91 against 0.94, and 0.82 against 0.84). Two things limit this session: the phone stopped at 128 s, so nothing could see the walk while the camera was off, and the room had music and some talking during silent steps. Pramana made no status errors in any condition. With the microphone failed, it decided speech only 4% of the time instead of guessing.

A new metric, **confident mistakes** (wrong while claiming at least 80%), is now part of every evaluation. Balanced accuracy cannot see it, because it scores an honest "unknown" by the value it leans towards. After the rule changes, Pramana still makes more of them than the baselines with all sensors working (6.0% against 2.9%). Most of the rest have two causes (`scripts/confident_errors.py`). First, speech was heard during the silent "read" step (AST speech about 0.5 for 18 s), so the label, not the sensor, was wrong there. Second, after the user walked out of view with the phone already dead, no sensor could see the walk, and Pramana remembered "sitting still" for too long. The baselines keep no memory, so they cannot be confidently wrong that way. How fast an unsupported memory should fade is a real tuning question for Day 3, checked on held-out sessions.

**Memory fade, checked:** a status breakdown of the confident mistakes (`scripts/confident_errors.py`) showed that with all sensors they were nearly all *observed* facts (wrong labels and sensor errors), not memory. Memory mattered with a sensor failed: with the camera off, "at the desk" stayed remembered as "yes" for 84 steps of the walk away, because the phone had already stopped. `scripts/memory_sweep.py` scales every state's dwell times (which set how fast a belief without evidence fades) and scores each scale on every condition:

| Dwell times | All sensors | Camera failed | Microphone failed |
|---|---|---|---|
| × 0.25 | 0.780 · 1.6% | 0.664 · 3.0% | 0.668 · 1.1% |
| × 0.5 | 0.795 · 2.4% | 0.677 · 4.3% | 0.677 · 1.4% |
| × 1 (first values) | 0.792 · 4.0% | 0.676 · 5.4% | 0.677 · 5.3% |
| × 2 | 0.775 · 5.0% | 0.672 · 5.7% | 0.669 · 6.0% |

Mean balanced accuracy over the states · confident mistakes. Halving the dwell times keeps balanced accuracy and halves confident mistakes; a quarter starts to cost accuracy. The defaults are now half the first everyday estimates (for example, a stay at the desk lasts 150 s on average instead of 300 s). With that, Pramana's confident mistakes on s1 are 3.7% with all sensors (baselines 2.9%), 8.5% with the camera failed (5.5–11.5%), 2.3% with the microphone failed (8.5–8.7%) and 4.5% with the phone failed (3.7%), and ECE fell from 0.047 to 0.028 with all sensors (`docs/results/first_session.md`). This is one more choice made on s1, so it is frozen now and will be judged only on the held-out sessions.

**Interface:**
- The dashboard was redesigned after an unslop audit (skill by Damir Sokolovsky, CC BY 4.0). It now has graphite surfaces and colour only for how a fact is known or how a sensor is doing.
- Facts form a ledger, one row per fact, and each way of knowing has its own mark.
- Motion is quiet: numbers tween, a changed fact is marked briefly, and recovery checks draw their tick.
- Changes now appear as silent notifications. Only Ask Pramana's answers are spoken, by an ElevenLabs voice (`eleven_flash_v2_5`, about 0.8 s for a sentence, only the answer's text is sent) or by the browser's voice without a key.

**Inferred view (R3):** while the camera has failed, the camera panel draws what Pramana believes it would show: a person at the desk, with hands on the keyboard when typing is believed, an empty chair when away, and a second person when one is believed present. Each part is drawn in the line style of its fact (dashed for inferred, dotted for remembered), fades with lower probability, and is left out when the fact is unknown. A caption says it is an inferred view, not a camera image, and lists the facts it was drawn from.
**Reliability:** `pramana live` stopped three times without a message on Days 1 and 2. Live runs now log to `data/logs/` with crash reports, uncaught thread errors, console close events and a memory heartbeat. `scripts/live.ps1` runs it in its own hidden window, so a closed terminal cannot stop it.

## Day 3 · 3 December · target 75%

**A fact's history.** Selecting a fact in the ledger opens how Pramana came to know it, over the last two minutes: the probability of its current value, drawn in the line style of how it was known at each moment; each sensor's weighted evidence for (up) or against (down) that value, step by step; when each sensor had failed; and the latest changes, each with the sensor change that came just before it ("Inferred → Observed · Camera back"). It uses the same per-step output as the ledger: the scene engine now keeps every value's probability and each sensor's weighted log-likelihood per value for its latest steps, which the live history and the replay carry. The recorded scene records are unchanged, so exact replay is unaffected. `?open=<fact>` opens one from the URL (for the video).

**Layout at the real screen size.** The build laptop shows 1229 × 691 CSS pixels (1536 × 864 at 125%), not the 1600-pixel screenshots used so far. There the ledger's statement column was squeezed to a few words per line. The ledger now measures its own width (a container query) and moves the statement under the value when it is narrow; the sidebar and side column are narrower below 1280 pixels, and the player wraps on phones. `scripts/viewport_shots.ps1` takes the four sizes that matter.

**Held-out results.** Two guided workspace sessions, s2 and s3 (353 s each, phone in the pocket for the whole session this time), were recorded at 19:46 and 19:52. Nothing was changed between recording them and running `pramana evaluate --train-only s1` (leave one session out; s1 trains but is never scored). Full tables: `docs/results/experiments.md`; summary in the README.

| Balanced accuracy, Pramana · best baseline | All sensors | Camera failed | Microphone failed | Phone failed |
|---|---|---|---|---|
| At the desk | 0.97 · 0.97 | 0.95 · 0.96 | 0.97 · 0.98 | 0.97 · 0.82 |
| Typing | 0.90 · 0.87 | 0.95 · 0.86 | 0.66 · 0.69 | 0.90 · 0.88 |
| Speech | 0.92 · 0.95 | 0.92 · 0.94 | 0.50 · 0.50 | 0.92 · 0.95 |
| Your movement | 0.95 · 0.84 | 0.88 · 0.89 | 0.97 · 0.96 | 0.73 · 0.75 |

0 status errors in every condition. ECE 0.008 (all sensors) to 0.040 (microphone failed). Confident mistakes 1.3% / 2.7% / 5.4% / 2.8% against 0.5% / 0.5% / 5.3% / 0.6% for the best baseline: memory still costs some confident errors. `pramana train` on all three sessions wrote `models/scene/learned.json` (1,920 examples), which `pramana live` now loads.

Seen in the session reports (`scripts/session_report.py`), not yet acted on:
- In s2's walk-away step the camera reported a person in 94% of frames, with a box covering almost the whole image but no face, shoulders or wrists visible. In s3 it was 1%. Something close to the lens was taken for a person; a rule that a seated person must show a face or shoulders would catch it.
- In the phone-on-the-table step the phone was still classed as carried in both sessions, although in s2 it lay flat (median tilt 1.6°). Typing on the same table shakes it slightly (median linear RMS 0.18 m/s²).
Any change made for these is fitted after seeing s2 and s3, so it will be reported separately from the numbers above.

**Recovery scoreboard and random failures.** Every recovery check is now scored twice: for what Pramana believed during the outage, and for the value the failed sensor last observed (what a system that keeps the last reading would say, baseline B1). The "Checked after recovery" card shows both as bars, and each check that the last reading got differently says so ("The last reading said 'Typing': wrong"). Checks where Pramana said "cannot tell" the whole time count as such. **Random failures** in the sidebar fails one sensor at a time in a random way for 10 to 22 s, with 8 to 16 s of calm between, and only clears failures it set itself. In the demo replay the scoreboard ends at 5 of 6 right for Pramana and 2 of 6 for the last reading (synthetic inputs, scripted to change things while sensors are off).

On recorded sessions the difference is small, which is worth knowing. `scripts/recovery_scoreboard.py` fails each sensor for 20 s out of every 45 s through s1, s2 and s3 (starting rules): Pramana 97 right, 12 wrong, 1 cannot tell; the last reading 95 right, 15 wrong. In most 20 s outages nothing changed, so the last reading was right too. Of the 15 checks where something did change while the sensor was off, Pramana caught 3, said "cannot tell" once and missed 11. The 3 it caught were typing changes while the camera was off, inferred from sound. 9 of the 11 misses happened while the microphone was off: 4 changes in speech, which only the microphone senses, and 5 in typing, where the camera alone is weak evidence (hands at keyboard height look the same while reading). Pramana had labelled those beliefs remembered, not observed, so the misses were honest, but they were still wrong.

## Day 4 · 4 December · code freeze

**Two fixes from the session reports, measured separately.** Both were made after seeing s2 and s3, so their numbers are in `docs/results/after-fixes/` and the held-out results above stay as recorded.
- *A box with no face or shoulders is not someone at the desk.* In s2's walk-away step something close to the lens was detected as a person filling the image, with no face, shoulders or wrists visible. The camera now counts a person at the desk only when a face or both shoulders are visible. Seated at the desk, the user showed one or the other in 87–100% of frames in all three sessions.
- *A phone lying flat on the table is not carried.* The first rule (linear std below 0.05 m/s² for 20 s) never fired, because typing on the same table shakes the phone to about 0.08 m/s². The rule now relies on the phone lying flat (tilt below 15°, which a pocketed phone never reached, staying above 35°), allows the shaking of typing (std below 0.3 m/s²), and needs 10 s instead of 20 s. It found the phone on the table in 34 and 35 of 64 windows in s2 and s3 (the first 10 s cannot count), and never called a pocketed phone "on the table". `scripts/recompute_carried.py` applies the new rule to the cached features.

| Pramana, before → after | All sensors | Camera failed | Microphone failed | Phone failed |
|---|---|---|---|---|
| At the desk | 0.97 → 0.98 | 0.95 → 0.95 | 0.97 → 0.97 | 0.97 → 0.97 |
| Typing | 0.90 → 0.90 | 0.95 → 0.95 | 0.66 → 0.66 | 0.90 → 0.91 |
| Your movement | 0.95 → 0.95 | 0.88 → 0.86 | 0.97 → 0.97 | 0.73 → 0.73 |
| Confident mistakes | 1.3% → 1.3% | 2.7% → 3.0% | 5.4% → 5.4% | 2.8% → 1.6% |

Small changes, mostly for the better. Movement with the camera failed got slightly worse for an honest reason: with the phone on the table it no longer reports "sitting still" for the user, so for those seconds nothing measures movement and Pramana falls back on memory. The models are retrained on all three sessions with both fixes.

**Fixes from trying it live (evening of 4 December).** The live dashboard showed "Away from the desk" while the camera saw the user, "moving" while sitting, speech not picked up for a short "hello", the camera flickering between failed and OK, and numbers spilling out of the ledger.
- *Trained evidence is capped.* `scripts/speech_onset.py` showed the trained logistic models giving up to 61 per step where the starting rules give at most 3.5 (sound for movement 61, sound for typing 29, sound for being at the desk 25), so one sensor overruled all others when the room sounded different from the recordings. Each trained model now gives at most 4 per step (`MAX_LLR`).
- *Speech is picked up faster.* Each 2 s sound window counted a quarter per 0.5 s step; speech now counts half. On s2, talking reached 77% after 1.3 s instead of 44%.
- *Camera timeout 0.5 s → 1.0 s, and Pramana runs at above-normal priority.* With the laptop busy, a single pose inference took up to 1.3 s, frames arrived in bursts and the camera was marked failed every two seconds. The main load was a game launcher running in the background (Wargaming Game Center, whose screen-capture helper had used almost four hours of CPU time), plus about 20 stuck terminal windows. With those closed, inference takes 21-33 ms at 15 fps. `scripts/live.ps1` now starts Pramana at above-normal priority, so other programs slow it down less.
- *Ledger:* the "last observed" line wraps instead of spilling into the camera panel.

Measured again on s2 and s3 (`docs/results/after-fixes/`, made after seeing them): balanced accuracy unchanged or up by 0.01 (speech 0.92 → 0.93), confident mistakes 1.3% / 3.1% / 5.3% / 1.7%, 0 status errors.
