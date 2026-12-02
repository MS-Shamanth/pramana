# Pramana: Requirements and Design

> **AI that knows how it knows.**
>
> SNH'26 (SpectoV National Hackathon) · Track: **AI** · Problem statement: **SNH-AI-04 SenseFusion: AI for Missing-Sensor Intelligence**
>
> Participant: MS Shamanth (individual entry) · Build phase: 1–6 December 2026 · Planned submission: 5 December 2026

Version 1.0, written at the start of the build phase (1 December 2026). This is a living document; changes are tracked in Git.

---

## 1. The problem

Real-world AI systems rarely have every sensor working. Cameras get blocked or go dark, microphones get noisy, and wireless sensors disconnect. Most systems then either stop, or keep reporting stale data as if it were current.

The official challenge asks for a multimodal system that keeps reasoning when inputs disappear, while keeping a clear line between what it observed and what it inferred.

### 1.1 Official required capabilities

| ID | Required capability (SNH-AI-04) | Where Pramana meets it |
|---|---|---|
| R1 | Detect missing or degraded modalities | Sensor health engine (§5.4) |
| R2 | Estimate the reliability of the remaining modalities | Data-driven reliability per sensor and health level (§5.4) |
| R3 | Generate a temporary representation of missing information | Scene state with inferred and remembered facts (§5.5, §5.7), drawn as a line sketch in the camera panel while the camera has failed |
| R4 | Quantify uncertainty | Calibrated probabilities with intervals (§5.6) |
| R5 | Continue operating without presenting inference as observation | Evidence status on every fact: observed, inferred, remembered, unknown (§4) |
| R6 | Recalibrate when the missing sensor becomes available again | Recovery check and gradual reliability restore (§5.8) |

**Expected output (official):** a working prototype demonstrating at least three modalities, intentional sensor failure, adaptive reconstruction and uncertainty visualization. Section 7 describes how we prove each of these with measurements.

---

## 2. What Pramana is

Pramana watches one workspace (a desk with a laptop) through three independent sensors:

- **Vision:** the laptop webcam.
- **Audio:** the laptop microphone.
- **Motion:** an Android phone carried in the user's pocket, sending accelerometer and gyroscope readings from a web page.

It keeps a live **scene state**: is the user at the desk, typing, speaking or walking away; is another person present; did a door or knock happen. Every fact carries a probability, the evidence behind it, and an **evidence status**.

When a sensor fails, Pramana says so, keeps working from the remaining evidence, and says clearly which facts are now inferred and which are unknown. When the sensor returns, it checks its earlier inferences against what it now observes.

The name comes from Indian philosophy, where *pramana* means a valid source of knowledge. Two of them map directly onto this problem: *pratyaksha* (direct perception) and *anumana* (inference).

---

## 3. Scope

### 3.1 In scope

A fixed workspace and the short list of states in §3.3. Every state has evidence from at least two sensors, so there is something to fall back on when one fails. The exceptions are speech, and door events when the door is outside the camera's view.

### 3.2 Out of scope

- Reconstructing everything in a room. Pramana recognises a fixed list of states, not arbitrary objects or events.
- Generating fake images or audio of the hidden scene. Pramana never fabricates sensor data; its reconstruction is a set of labelled, probabilistic facts.
- Identifying people. Pramana counts people and tracks the phone's carrier; it does not recognise faces or voices.
- Medical or safety certification.

### 3.3 Scene states and the sensors that support them

| State | Values | Vision (YOLO26) | Audio (AST) | Motion (phone in pocket) |
|---|---|---|---|---|
| S1 User at desk | present / absent | **Direct:** person in the desk zone | Indirect: typing or speech nearby | Indirect: carrier still vs walking |
| S2 User typing | yes / no | **Partial:** hands at desk height while facing the screen (the laptop camera sits above the screen and cannot see the keyboard) | **Partial:** typing-like sounds (they show that someone nearby is typing, not who) | none |
| S3 Speech | yes / no | none | **Direct:** speech classes | none |
| S4 User movement | still / moving / walking | **Direct** when visible: person motion | Indirect: footsteps | **Direct:** step pattern, motion energy |
| S5 Another person present | yes / no | **Direct:** second person detected | Indirect: door, footsteps | none |
| S6 Door or knock event | event in the last 10 s | **Direct** only if the door is in frame: movement in a marked door region (YOLO's COCO classes have no "door") | **Direct:** door, knock classes | none |

Notes:

- **Typing (S2) is observed only when both partial sensors agree**: the camera sees the user at the desk with hands at keyboard height, and the microphone hears typing. With one of them missing, typing can only be inferred. This was found on Day 1: the laptop webcam's view ends above the keyboard.
- **The phone measures its own movement**, which means the movement of whoever carries it. It cannot detect other people. Pramana also checks whether the phone is being carried (a phone lying on a table is flat and almost motionless) and ignores motion evidence about the user when it is not.
- **Speech (S3) is audio-only by nature.** When the microphone fails, Pramana reports speech as *unknown* instead of guessing. This is intentional and is part of the demo.
- **S5 and S6 need a helper** (someone to walk in, talk, knock) and a camera angle that includes the door. They are P0 if a helper is available for the Dec 2 recordings; otherwise they move to P1.

---

## 4. Evidence status: how Pramana talks

Every fact in the scene state has this shape:

```json
{
  "state": "user_typing",
  "value": "yes",
  "probability": 0.66,
  "interval": [0.55, 0.76],
  "status": "inferred",
  "evidence": [
    { "sensor": "audio", "signal": "typing-like sound", "strength": 0.92, "age_s": 0.4 }
  ],
  "unavailable": ["vision"],
  "statement": "Typing-like sound detected. Someone may be typing nearby. Visual confirmation unavailable."
}
```

| Status | Meaning | Rule |
|---|---|---|
| **Observed** | Healthy sensors that directly measure this state currently support it | At least one *direct* sensor for the state (for S2, both partial sensors) is healthy and its evidence is current |
| **Inferred** | Supported only by indirect sensors | No healthy direct sensor; current indirect evidence moves the probability away from the prior |
| **Remembered** | Based only on past observations | No current evidence; the probability comes from the temporal model (§5.5) |
| **Unknown** | Not enough evidence either way | The interval is too wide to call (for yes/no states, it contains 0.5), or no relevant sensor is healthy |

**Hard rule:** a fact may be labelled *observed* only if the state's direct evidence (one direct sensor, or both partial sensors for S2) is healthy at that moment. Every output is checked against this rule automatically, and violations are counted as *status errors* in the experiments (§7.3).

**Statements** follow a fixed three-part pattern:

1. what was detected ("Typing-like sound detected."),
2. what it may mean, with wording that matches the probability ("possibly" below 0.7, "probably" for 0.7–0.9, "very likely" above 0.9),
3. what is unavailable ("Visual confirmation unavailable.").

In P0, statements come from templates. In P1, a local language model may rephrase them, but only from the same structured fact, and a checker rejects any rephrasing that raises certainty or claims a direct observation that did not happen.

---

## 5. Architecture

```text
Webcam ─────────► Vision perception (YOLO26) ──┐
Microphone ─────► Audio perception (AST) ──────┼─► Sensor health ─► Fusion + ──────► Uncertainty ─► Scene state ─► Dashboard
Phone (pocket) ─► Motion features ─────────────┘   & reliability     temporal model     & evidence        │
                                                                                                         └─► P1: tool layer ─► voice agent, MCP server
Recorder ◄── all raw streams      Replay ──► same pipeline, same failure injection
```

### 5.1 Sensor layer

- **Webcam:** OpenCV (DirectShow) capture at 640×480; frames are passed on at 15 per second.
- **Microphone:** the unprocessed microphone array through Windows kernel streaming (WDM-KS), 2 channels at 48 kHz, mixed to mono and converted to 16 kHz with a continuous low-pass filter. Day 1 finding: through the normal Windows paths (MME, DirectSound, WASAPI) this laptop's noise suppression turns a quiet room into near-digital silence (−96 dBFS) and is designed to remove typing and other non-speech sounds, which are exactly what Pramana needs. The raw array shows the real room floor (about −70 dBFS). If no raw input exists, Pramana falls back to the Windows default input.
- **Phone:** a page served by Pramana and opened in Chrome on Android streams DeviceMotion readings (acceleration, gravity, rotation rate) at about 50–60 Hz over a WebSocket. Chrome only exposes motion sensors on secure (HTTPS) pages (§11).
- **Timing:** every reading is timestamped on the laptop's clock. The phone's clock offset is estimated with a ping exchange when it connects and refreshed during the session.

### 5.2 Recorder and replay

- Any session can be recorded: the exact JPEG bytes of every processed frame with its time, audio as 16-bit WAV with each chunk's start sample and time, motion samples as JSON lines, failure episodes and phone connections as events, and the live perception and health outputs.
- **Exact replay:** live perception runs on the decoded JPEG that is recorded, audio windows end on a fixed grid of sample indices, motion windows end on a fixed time grid, and failures are timed by the first affected item. Starting a recording resets all processing state. A replay therefore sees bit-identical inputs and repeats the live run (`pramana check-replay` verifies this).
- **Replay** feeds recorded streams through exactly the same pipeline as live input.
- **Failure injection** works identically live and in replay: blackout, freeze, blur or dim, added noise, dropout (the stream stops) and delayed packets. Physical failures (covering the camera, muting the microphone, disconnecting the phone) also work live.
- Replay is how the experiments (§7) are run under identical conditions, and how the demo avoids depending on one lucky live run.
- Raw recordings stay on the laptop in `data/` and are never committed, because they contain the participant's face and voice.

### 5.3 Perception

- **Vision:** the Ultralytics YOLO26 pose model with ByteTrack on the GPU (about 17–28 ms per frame live). One pass gives person boxes, track IDs and 17 body keypoints per person. Derived features for the person at the desk: face visible, facing the camera, shoulders visible, hands at desk height, hand near the face, and head-and-torso movement in shoulder widths per second. Planned for Day 2: people entering or leaving, and movement in a marked door region.
- **Audio:** the Audio Spectrogram Transformer (AST) fine-tuned on AudioSet (527 sound classes), in half precision on the GPU, over 2 s windows every 0.5 s (about 20–40 ms per window). Outputs: grouped probabilities (speech, typing, clicking, footsteps, door, knock, phone ring, other human sounds, music, appliance, noise, silence), the top five classes, and a 768-value embedding used for training on Day 2.
- **Motion:** features over 2 s windows every 0.5 s: linear-acceleration and rotation energy, gravity tilt and its change, step rhythm (dominant frequency and its share of power), and step count. Day 1 uses simple rules (still, moving, walking; carried or not) for display; trained classifiers replace them on Day 2.

### 5.4 Sensor health and reliability

Each sensor gets a health status (**OK**, **DEGRADED** or **FAILED**) on every update, from signal checks:

| Sensor | FAILED when | DEGRADED when |
|---|---|---|
| Camera | no frames for 0.5 s; lens blocked (a 16×12 thumbnail is almost uniform); dark (mean brightness below 18 of 255); frozen (identical frames for 1 s) | dim; low contrast; blurred (contrast-normalised edge strength below 35% of the recent healthy level); noisy (above 1.8 times that level); frame rate below half the target |
| Microphone | no audio for 0.5 s; silent (below −90 dBFS for 0.5 s, as when muted) | clipping (over 0.5% of samples in the last second); noisy (the 2 s noise floor above −35 dBFS, or 25 dB above the healthy floor) |
| Phone | disconnected; no samples for 0.6 s; stuck (identical readings for 5 s; shorter runs happen on a phone lying perfectly still) | invalid readings; sample rate below half of 60 Hz; samples arriving over 0.5 s late; phone apparently not carried |

A worse status needs a few consecutive updates (3 frames, 2 audio chunks or 6 motion samples) and a better one needs more (8, 6 and 30), so a flickering sensor is not reported healthy too early.

**Reliability weights.** A sensor's evidence counts fully when OK, half when DEGRADED and not at all when FAILED. After a recovery, trust starts at 50% and returns to full over 2 seconds (§5.8). Per-condition accuracy from the recordings is reported in the experiments, so the weights can be checked against data.

### 5.5 Fusion and temporal model (implemented in `pramana/scene/`)

- **Evidence models.** For each state and sensor, an evidence model turns that sensor's current features into log-likelihoods over the state's values, plus a short description used in statements. Starting models encode how the signals behave (for example, a speech probability above 0.5 counts as strong evidence of speech). Learned models (§6) replace them once labelled recordings exist.
- **Fusion.** The engine adds the log-likelihoods of every available sensor, weighted by health and trust. Because each sensor has its own model, any subset of sensors can be combined without retraining, and a missing sensor simply contributes nothing. Recent research found that models trained only on complete inputs can do worse than single-sensor models when one input disappears [1]. Baseline B3 (§7.2), a single classifier over all sensors' features trained on complete data, tests exactly that.
- **Overlapping windows.** Consecutive sound and motion windows share 75% of their data, so each 0.5 s step counts only the new share of a sensor's evidence (camera 50%, microphone and phone 25%). Without this, repeating the same weak evidence would quickly produce false certainty.
- **Temporal model.** A hidden Markov filter per state predicts each step from the last one. Transition probabilities come from each value's mean dwell time (for example, speech lasts seconds while being at the desk lasts minutes), so a remembered fact loses confidence at the pace that state really changes. No value is ever ruled out completely (floor 0.2%), so a change is picked up within a few steps.
- **Unknown.** An evidence-based interval around the top probability narrows with recent evidence and widens as it ages. When the interval no longer excludes the decision boundary, the fact becomes *unknown* (§4).
- A missing sensor widens uncertainty only for the states it was informative about. Losing the microphone does not weaken what the camera still sees.

### 5.6 Uncertainty and evidence

- Calibration is measured on held-out sessions for each sensor-availability condition (all sensors, camera missing, audio missing, motion missing) with Brier score and ECE (§7.3). If probabilities are over- or under-confident, a temperature per condition is fitted on held-out data (planned for Day 3).
- The interval in §5.5 is an evidence-based approximation. A conformal version [2] fitted on recordings is a Day 3 option.
- **Evidence attribution:** each fact lists the sensors that contributed, what each one detected, its weight and its strength.

### 5.7 Scene state output

The scene state (facts, statuses, statements and sensor health) is published over a WebSocket several times per second.

### 5.8 Recovery

When a failed sensor returns to OK:

1. **Revalidation:** for each state the sensor observes directly, Pramana compares the last value it inferred or remembered during the outage with what the returning sensor reports on its own (a majority over its first three steps, or whatever it reports within 5 s). The fused belief is not used for this check, because it still contains the inference being checked. The result is shown on the dashboard, for example "Confirmed: At the desk".
2. **Gradual trust:** the returning sensor's evidence starts at 50% weight and reaches full weight after 2 seconds, so a sensor that comes back unreliable cannot overturn the scene at once.
3. **Logging:** revalidation outcomes are saved in the recording's outputs for the experiment report.

### 5.9 Dashboard

React, Vite and TypeScript, connected over WebSocket:

- live camera preview with detections;
- sensor health panel with one-click failure switches per sensor and failure type;
- scene cards: solid for observed, dashed for inferred, faded for remembered, grey for unknown, with probability bars, intervals and evidence chips;
- timeline of facts and sensor health;
- recovery panel with revalidation results;
- results view with the experiment tables.

---

## 6. Learning (implemented in `pramana/learn/`)

The evidence models need labelled data. We get it from our own recordings:

1. **Guided recordings** (`/guide`) tell the participant what to do, step by step, and store each step with its ground-truth labels (§3.3 states). This replaces most hand labelling. The first 3 seconds after each step change are left out of training and evaluation.
2. Each recording is replayed once with all sensors healthy, and one example is taken every 0.5 s with each sensor's features: vision posture features, the AST sound-group probabilities and the phone motion features.
3. One logistic regression per state and sensor learns that sensor's evidence (`pramana train`). Its output is converted to log-likelihoods with Bayes' rule, so the engine can combine any subset of sensors.
4. Evaluation is **leave one session out**: each session is held out in turn and the models are trained on the others (`pramana evaluate`). Splitting by session, not by time window, avoids leakage between neighbouring windows.
5. For free-form sessions without a script, labels can come from the camera where it is the direct sensor (presence, people count), spot-checked by hand.

This training is offline in P0. Updating the models live after a sensor returns is a P2 extra (§8), kept only if a held-out check shows it improves accuracy.

---

## 7. How we prove it works

### 7.1 Conditions

| Condition | Available sensors |
|---|---|
| Normal | Camera + audio + motion |
| Camera failure | Audio + motion |
| Audio failure | Camera + motion |
| Motion failure | Camera + audio |
| Recovery | All three, after an outage |

For the accuracy and calibration comparison, each held-out session is replayed once with all sensors healthy, and the failed sensor's outputs are then removed for the middle 70% of the session (it is marked FAILED 0.25 s after the outage starts, the detection time measured on Day 1). Every method sees exactly the same data, and recovery is scored on the 15 seconds after the outage. Detection latency for the different failure types (blackout, freeze, blur, noise, dropout) is measured separately by injecting them into the raw recordings and replaying. Live physical failures are used for the demo.

### 7.2 Baselines

- **B1 Last observation:** when a sensor fails, keep its last value.
- **B2 Remaining sensors, equal weight:** average the remaining sensors' classifiers, with no reliability estimate and no temporal model.
- **B3 Full-input fusion:** the same fusion model trained without sensor dropout (tests the finding in [1]).

### 7.3 Metrics

For each state and condition:

- **Classification:** balanced accuracy and macro F1.
- **Calibration:** Brier score and expected calibration error (ECE).
- **Status errors:** facts labelled *observed* without a healthy direct sensor (target: zero), and facts labelled *inferred* or *unknown* although direct evidence was available.
- **Failure detection latency:** time from an injected failure to FAILED status.
- **Recovery latency:** time from a sensor's return to OK status with revalidation complete.
- **Revalidation rate:** share of inferences confirmed when the sensor returned.

### 7.4 Data

- Target: about 10 sessions of 5–8 minutes, recorded by the participant (plus a helper for S5 and S6 if available), mixing scripted and unscripted segments.
- Split by session into train, validation (for calibration) and test.
- All reported numbers come from real runs on these recordings. The dataset is self-recorded and disclosed as such; raw video and audio are not published.

---

## 8. Priorities

### P0: core (must ship)

- Three sensor streams (webcam, microphone, phone) with shared timestamps.
- Recorder, replay and failure injection.
- Perception: YOLO26, AST and motion features.
- Sensor health and reliability.
- Fusion with sensor dropout, and the temporal model.
- Calibrated uncertainty with evidence status and statements.
- Recovery and revalidation.
- Dashboard.
- The five-condition experiment with baselines and metrics.
- README with architecture, results, setup steps and disclosures.

### P1: standout features (in this order, once the day's core is committed)

1. **Spoken output:** the browser's built-in speech reads statements aloud.
2. **Shared tool layer:** read-only functions over the scene state (current scene, sensor health, evidence for a fact, recent history).
3. **Voice agent:** ask "Can you see me?" or "Did anyone come in?". A local model (Gemma 4 via Ollama), with Whisper for speech input, answers only from tool results; the §4 checker blocks unsupported claims.
4. **MCP server:** the same tools exposed through the Model Context Protocol, so other AI assistants can ask Pramana what is happening.

### P2: extras

5. **CLAP sound search:** describe a sound in words (for example "pressure cooker whistle") and search for it.
6. **Live learning after recovery:** kept only if a held-out check shows improvement.
7. **Hosted replay:** the replay version online, so judges can try it without the laptop. Built on Day 2: `pramana export-replay` writes a replay (health, facts, evidence, recovery checks, sound classes, motion features and pose keypoints; never images or audio), the dashboard plays it (`pramana demo`, or `?replay=<name>`), and `npm run build:pages` builds a static version for GitHub Pages.
8. **SAM 3 object search by name.** Lowest priority: a large model that competes for GPU memory and is not part of the missing-sensor requirement.

**Rule:** P1 and P2 features only *read* the scene state. They never feed back into fusion, so they cannot change the core's behaviour or the experiment numbers.

---

## 9. Build plan (25% per day)

| Day | Milestone | Core work | Pass check | Extras if ahead |
|---|---|---|---|---|
| Dec 1 | 25% | Docs and environment; three sensor streams with timestamps; recorder and replay; YOLO26, AST and motion features; sensor health checks | All three streams run live; a recorded 1-minute session replays with identical perception output; covering the camera is reported as FAILED within 1 s | P2 #5 |
| Dec 2 | 50% | Record and label sessions; per-sensor classifiers; fusion with dropout; temporal model; first comparison with baselines | Classifiers and fusion evaluated on held-out sessions; first comparison table | Continue P2 #5 |
| Dec 3 | 75% | Calibration and intervals; evidence status and statements; recovery and revalidation; dashboard | Zero status errors on test sessions; ECE reported per condition; dashboard shows observed / inferred / unknown and recovery live | P1 #1 → #2 → #3 → #4 |
| Dec 4 | 100% | Full experiment; results tables and charts; README; polish; **code freeze** | Results for all five conditions and three baselines; a fresh clone sets up from the README | Finish P1, then P2 #6 → #7 → #8 |
| Dec 5 | Submit | Demo video, slides, final disclosures, submission | Submission confirmed | none |

Commits happen throughout each day, and the end of each day is tagged `v0.25`, `v0.5`, `v0.75` and `v1.0`. Anything unfinished at the Dec 4 code freeze is documented as future work.

---

## 10. Technology

| Area | Choice | Why |
|---|---|---|
| Language and environment | Python 3.12, managed with uv | Reproducible, fast installs |
| Deep learning | PyTorch 2.14 with the CUDA 13.0 build | Supports the RTX 5050 (Blackwell, compute capability 12.0) GPU |
| Vision | Ultralytics YOLO26 (detection and pose) | Latest YOLO generation (January 2026), real-time on the laptop GPU |
| Audio | AST fine-tuned on AudioSet, via Hugging Face Transformers | Same AudioSet labels as YAMNet but more accurate; runs in PyTorch; shares its library with CLAP (P2); avoids adding TensorFlow on Windows |
| Classical ML and calibration | scikit-learn, NumPy, SciPy, pandas | Classifiers, calibration and metrics |
| Capture | OpenCV (camera), sounddevice with WDM-KS (microphone) | Standard and Windows-friendly; WDM-KS bypasses Windows noise suppression |
| Server | FastAPI with WebSockets | Streams the scene state and receives phone data |
| Phone | Web page in Chrome on Android, DeviceMotion API | No app needed |
| Dashboard | Day 1: a single HTML page served by FastAPI. Day 3: React, Vite, TypeScript | Responsive live interface |
| P1 | Ollama with Gemma 4, Whisper, MCP Python SDK | Local voice agent and AI-assistant access |
| P2 | CLAP, SAM 3 | Sound search and object search |

**Hardware:** Intel Core i7-13620H, 24 GB RAM, NVIDIA GeForce RTX 5050 Laptop GPU (8 GB). Everything runs locally, so camera and microphone data never leave the laptop.

### 10.1 Setup verification (1 December 2026)

`scripts/check_env.py` checks the environment without opening the camera or recording audio. Results on the build laptop:

| Check | Result |
|---|---|
| GPU | RTX 5050 Laptop GPU, compute capability 12.0, 7.9 GB, PyTorch 2.14.1+cu130 |
| YOLO26 detection (`yolo26n`) | 4 people found in the Ultralytics sample image, about 21 ms per frame |
| YOLO26 pose (`yolo26n-pose`) | 4 people with 17 keypoints each, about 22 ms per frame |
| AST audio model | top label "Sine wave" for a 440 Hz test tone, about 20 ms per 2 s window, 527 classes |
| Audio input | 15 input devices; default is the built-in microphone array |

These timings leave room for real-time use: about 45 camera frames per second for vision and about 50 audio windows per second.

Live measurements with real sensors (webcam at 15 processed frames per second, raw microphone array) are in [PROGRESS.md](PROGRESS.md): YOLO26 pose 17–28 ms per frame and AST 20–40 ms per window, including pre-processing.

---

## 11. Phone connection

Chrome on Android exposes motion sensors only on secure pages. Options, in order of preference:

1. HTTPS on the laptop's local network address with a self-signed certificate (accept the browser warning once on the phone).
2. Chrome's "insecure origins treated as secure" setting for the laptop's address.
3. USB port forwarding through Chrome remote debugging, so the phone opens the page as `localhost`.

Options 1 and 2 need the phone and laptop on the same Wi-Fi. Options 1 and 2 are implemented (`pramana live` and `pramana live --phone-http`): the laptop creates a certificate for its addresses in `certs/` (not committed) and serves the phone page on port 8443. The phone page needs a random token from the QR code, kept across restarts, and the dashboard (camera view and controls) is served on `127.0.0.1` only. Confirmed on Day 1 with the participant's Android phone over the phone's own hotspot. The page asks Chrome for motion-sensor permission inside the Start tap and falls back to the Generic Sensor API, because the first version received no motion events.

---

## 12. Risks

| Risk | Mitigation |
|---|---|
| Three live streams are hard to integrate | Recorder and replay from Day 1; experiments run on replay |
| Too little labelled data | Guided recordings that label every step; the starting evidence models work before any training |
| Phone clock drift | Ping-based offset estimate, refreshed during the session |
| GPU memory (8 GB) | YOLO26 and AST are small; P1 and P2 models load only when used |
| Slow internet (PyTorch took 26 minutes to download during setup) | Download large P1 models (Gemma 4, Whisper) overnight, when nothing else needs the connection |
| Classifier errors under real noise | Reported honestly per condition; *unknown* instead of a confident wrong answer |
| Scope creep | P1 and P2 only after the day's core is committed |
| Judges cannot reproduce the laptop setup | Demo video; setup steps in the README; hosted replay (P2) |

---

## 13. Third-party components and disclosure

The Official Rules require disclosure of significant third-party technologies, models, datasets and services. This list is kept current in the README.

| Component | Use | Licence |
|---|---|---|
| Ultralytics YOLO26 | Person detection and pose | AGPL-3.0 |
| AST checkpoint `MIT/ast-finetuned-audioset-10-10-0.4593` | Sound classification | BSD-3-Clause |
| AudioSet (labels used by the AST checkpoint) | Sound class names | CC BY 4.0 (dataset), CC BY-SA 4.0 (ontology) |
| PyTorch, torchvision | Deep learning runtime | BSD-3-Clause |
| Hugging Face Transformers | Model loading | Apache-2.0 |
| OpenCV | Camera capture and image checks | Apache-2.0 |
| sounddevice | Microphone capture | MIT |
| FastAPI | Server | MIT |
| scikit-learn | Classifiers and calibration | BSD-3-Clause |
| React, Vite | Dashboard | MIT |
| TypeScript | Dashboard type checking | Apache-2.0 |
| qrcode, cryptography, sounddevice, soundfile, SciPy | QR code, local HTTPS certificate, audio capture and files, signal processing | BSD / Apache-2.0 / MIT |
| UCI HAR dataset (Anguita et al., 2013) | Checking the motion features on public smartphone data (not used for training) | CC BY 4.0 |
| MCP Python SDK 2.x | Read-only access for AI assistants (`pramana mcp`) | MIT |
| Ollama | Runs the local language model | MIT |
| Gemma 4 `e2b` (Google), through Ollama | Ask Pramana: answers questions from the facts | Apache-2.0 (licence file shipped with the model) |
| Whisper `small.en` (OpenAI), through Transformers | Ask Pramana: spoken questions to text | Apache-2.0 (Hugging Face model card) |
| ElevenLabs text to speech (`eleven_flash_v2_5`), optional | Speaks Ask Pramana's answers. Only the answer's text is sent to ElevenLabs; camera images and microphone audio never leave the laptop. Used only when an API key is set in `.env` | ElevenLabs terms of service (cloud API) |
| Browser speech synthesis (Web Speech API) | Speaks answers when no ElevenLabs key is set, and in the replay | Part of the browser |
| P2, if used: CLAP, SAM 3 | Sound and object search | Confirmed and listed when added |

**Licensing note:** Ultralytics YOLO is licensed under AGPL-3.0, which requires the project's source code to be available under a compatible licence. The plan is to publish Pramana under AGPL-3.0 when the repository is made public.

**AI-assisted development:** the code is written with an AI coding assistant (Kiro), and the design was reviewed with ChatGPT. The participant reviews the work and is responsible for being able to explain all of it, as the Official Rules require.

---

## 14. Submission checklist (from the Official Rules)

- [ ] Participant name and Registration ID (or registered phone number)
- [ ] Track: AI
- [ ] Project title: Pramana
- [ ] Problem statement: SNH-AI-04 SenseFusion
- [ ] Solution overview
- [ ] Key features
- [ ] Technology stack
- [ ] Technical architecture and workflow
- [ ] GitHub repository (made public before submission)
- [ ] Live demo (hosted replay, if completed)
- [ ] Demo video
- [ ] Project documentation (README and this document)
- [ ] AI, model and dataset details (§13 and §7.4)

The submission window opens on 3 December. Planned submission: 5 December. Deadline: 6 December.

---

## References

1. *Do More Modalities Always Help? A Geometric Perspective on Missing-Modality Robustness.* arXiv:2610.04792, 2026. <https://arxiv.org/abs/2610.04792>
2. *Conformal Fusion Under Missing Modalities.* arXiv:2608.07183, 2026 (preprint). <https://arxiv.org/abs/2608.07183>
3. *Deep Multimodal Learning with Missing Modality: A Survey.* arXiv:2409.07825. <https://arxiv.org/abs/2409.07825>
4. Ultralytics YOLO26 documentation. <https://docs.ultralytics.com/models/yolo26/>
5. Gong, Chung and Glass. *AST: Audio Spectrogram Transformer.* Interspeech 2021. arXiv:2104.01778. <https://arxiv.org/abs/2104.01778>
6. Elizalde et al. *CLAP: Learning Audio Concepts From Natural Language Supervision.* arXiv:2206.04769. <https://arxiv.org/abs/2206.04769>
