# Demo video plan (draft)

A screen recording of the dashboard while the **demo** guided script runs (`/guide`, script "Demo: each sensor fails in turn", 154 s), plus a short opening and closing. Target length: about 3.5 minutes. Everything shown is live on the laptop; the numbers on screen come from the running system.

## Before recording

1. Phone and laptop on the same Wi-Fi. Start `uv run pramana live`, wait until the Ask panel says *gemma4:e2b on this laptop, ready*.
2. Scan the QR code with the phone, accept the certificate warning, tap **Start**, put the phone in a trouser pocket. All three sensor cards must say **OK**.
3. Turn **Speak** on in the dashboard (top right), so the spoken updates and captions are in the video. Check the laptop volume.
4. Open `/guide` in a second browser tab, choose the demo script, enter a session name (for example `demo-video`). Start the screen recorder on the dashboard tab, then press **Start recording** in the guide tab and switch back to the dashboard. The dashboard shows each step at the top while the script runs.
5. Full-screen the browser (F11) and set its zoom to 80% (Ctrl and −), so the fact cards, the camera, sensor health and the recovery checks fit on one screen of this laptop (1536×864 at 125% scaling).

## Shots

| Time | On screen | What happens | Narration (short) |
|---|---|---|---|
| 0:00–0:20 | Title, then the dashboard | | "Pramana watches a desk through a camera, a microphone and a phone in my pocket. Every fact it reports says how it knows it: observed, inferred, remembered or unknown." |
| 0:20–0:40 | Fact cards, all solid green | Step 1: typing | "With every sensor working, everything is observed. Each card shows the evidence behind it." |
| 0:40–1:00 | Camera card turns red; cards turn dashed | Step 2: the camera is blacked out | Let the spoken update play: *"Camera failed: blocked. Now inferred: at the desk and typing."* Then: "It keeps working from sound and motion, and it says which facts are now inferred." |
| 1:00–1:25 | "Away from the desk", inferred | Step 3: walk away while the camera is off | "I've walked away and the camera still can't see. Pramana works it out from the phone's walking rhythm: probably away from the desk, visual confirmation unavailable." |
| 1:25–1:35 | "Checked after recovery" panel | Step 4: the camera returns | *"Camera is back. Confirmed: away from the desk."* "When the camera returns, Pramana checks what it inferred while it was blind." |
| 1:35–1:50 | | Step 5: come back and type | (no narration, or) "Trust in the returning camera is rebuilt over two seconds." Point at *counts as evidence*. |
| 1:50–2:10 | Speech card turns grey | Step 6: microphone silenced while reading aloud | "Speech can only be heard. With the microphone gone, Pramana says it cannot tell, instead of guessing." |
| 2:10–2:22 | Red ✗ in recovery checks | Step 7: microphone back | "It had only remembered 'quiet'. The microphone comes back and corrects it." |
| 2:22–2:55 | Phone card red; movement still observed | Steps 8–9: phone disconnected, then back | "Lose the phone and the camera still sees that I'm sitting still." |
| 2:55–3:20 | Ask panel | Ask by voice: "Can you see me?" with the camera covered by hand | Gemma answers from the facts; if it overclaims, the checker blocks it ("The model's answer was blocked by the checker"). |
| 3:20–3:45 | Sidebar **Random failures**, then "Checked after recovery" | Switch on random failures and keep working, walk away once while the camera is down | "Now the sensors fail at random. Every time one comes back, Pramana checks its own guesses, and the same check is applied to a system that just keeps the last reading." Point at the two bars. |
| 3:45–4:00 | One fact opened (click "At the desk") | | "And for any fact you can see how it knew: what each sensor said, and when it changed its mind." |
| 4:00–4:15 | Results view or slides | | Key numbers from `docs/results/` (accuracy and calibration per condition, against the three baselines). "Everything runs on this laptop. The code is on GitHub." |

## After recording

- Stop the guide (it ends by itself) and keep the recording: `pramana check-replay demo-video` shows the replay reproduces the live run exactly, a fact worth one line in the video description.
- Optional: `uv run pramana export-replay demo-video --out dashboard/public/replay/demo-video.json` makes a replay of the real run with pose keypoints instead of images, for the hosted replay. It contains no images or audio, but check it before publishing.
