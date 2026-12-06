# SNH'26 submission form: answers

Copy each block into the form field of the same name.

**Registration ID:** your own (for example SNH-7K2MQ)
**Project ID:** your own
**Full Name:** MS Shamanth
**Email ID / Mobile Number:** your own

## Problem Statement

SNH-AI-04 SenseFusion: AI for Missing-Sensor Intelligence. Systems that understand a space from several sensors (camera, microphone, phone motion) usually assume every sensor works. In practice a lens gets covered, a room goes dark, a microphone is muted or a phone disconnects, and most systems then either stop or keep reporting the failed sensor's last reading as if it were current. Decisions then rest on stale or guessed data, and nobody can tell which facts were actually seen. The challenge: detect missing or degraded sensors, estimate how reliable the rest are, fill the gap with an honest temporary picture, quantify uncertainty, never present an inference as an observation, and recalibrate when the sensor returns.

## Proposed Solution

Pramana ("AI that knows how it knows") watches a desk through a webcam, a microphone and a phone in the user's pocket, and reports six facts (at the desk, typing, speech, movement, someone else, door or knock). Every fact says how it is known: observed (a healthy sensor that measures it directly supports it now), inferred (only indirect evidence), remembered (no sensor supports it now) or unknown, with a probability, an interval and the evidence behind it.

How it addresses each requirement:
- Detects failures: every stream is checked for blockage, darkness, freezing, blur, noise, silence, clipping, disconnection and delay, with a reason (a blacked-out camera is caught in 0.2 s).
- Estimates reliability: each sensor's evidence is weighted by its health and by trust that is rebuilt over 2 s after a recovery.
- Fills the gap honestly: each sensor has its own evidence model, so any subset combines without retraining; a hidden-Markov memory fades at the pace each state really changes. While the camera is off, the camera panel draws a labelled sketch of what Pramana believes it would see.
- Quantifies uncertainty: calibrated probabilities (expected calibration error 0.008 with all sensors).
- Never presents inference as observation: on held-out tests, no fact was ever labelled observed without a healthy sensor that observes it.
- Recalibrates: when a sensor returns, Pramana checks what it believed during the outage against it, and keeps a scoreboard against simply keeping the last reading.

Ask Pramana answers spoken questions ("Can you see me?") with Whisper and Gemma 4 on the laptop, only from the facts; a checker blocks any answer that claims to see or hear what no healthy sensor observed, and ElevenLabs speaks the answer. Other AI agents can read the facts over MCP.

Measured on two held-out recorded sessions against three baselines: typing tracked at 0.95 balanced accuracy with the camera failed (best baseline 0.86), being at the desk at 0.97 with the phone failed (0.82). Everything runs offline on one laptop; no camera images or audio leave it. A replay of the demo runs in any browser without sensors.

## Technologies Used

Python 3.12, PyTorch (CUDA), Ultralytics YOLO26 pose + ByteTrack, Hugging Face Transformers (AST audio classifier, Whisper small.en), Ollama + Gemma 4 E2B, ElevenLabs text to speech, scikit-learn, NumPy, SciPy, OpenCV, sounddevice, FastAPI, WebSockets, React, TypeScript, Vite, MCP Python SDK, GitHub Actions and Pages.

## Links

- **PPT (Drive link):** upload `docs/deck/Pramana-SNH26.pdf` (15 slides; rebuild with `python scripts/build_deck.py --project-id <ID>` to show your Project ID) to Google Drive, set "Anyone with the link can view", paste the link.
- **GitHub:** https://github.com/MS-Shamanth/pramana (make it public first).
- **Demo video:** your YouTube link (at most 5 minutes; set it to Unlisted or Public).
