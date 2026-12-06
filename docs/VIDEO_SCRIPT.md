# Demo video script (about 4 min 45 s, limit 5 min)

## Before recording

- Close Steam, Zoom, Wargaming Game Center and Wispr Flow. Plug in the charger; Windows power mode: Best performance.
- Start Pramana: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\live.ps1`, wait 30 s, open http://127.0.0.1:8000 in Chrome, full screen (F11).
- Phone: screen timeout at maximum, on the laptop's hotspot or Wi-Fi, scan the QR code in the sidebar, tap Start, put it in your trouser pocket.
- Check: Camera OK, Microphone OK, Phone motion OK, Ask Pramana shows Voice on.
- Record the screen with OBS or the Xbox Game Bar (Win + Alt + R), with your microphone. Do a 20-second test first.
- Optional: open slide 9 (results) of `docs/deck/Pramana-SNH26.pdf` in another tab for the ending.

## Script

| Time | On screen and what you do | What you say |
|---|---|---|
| 0:00–0:20 | The dashboard, all green. Sit at the desk. | "This is Pramana, an AI that knows how it knows. It watches my desk through the laptop camera, the microphone, and the phone in my pocket. Every fact it reports says how it knows it." |
| 0:20–0:45 | Point at the fact list, then at one evidence line. | "Right now everything is observed: I'm at the desk, sitting still, not typing. Each fact has a probability and the evidence behind it, so you can see which sensor said what." |
| 0:45–1:20 | **Cover the camera with your hand** (or a sticky note). Wait two seconds. Point at the red Camera Failed, the dashed facts, and the sketch in the camera panel. | "Now I cover the camera. Pramana marks it failed within a fraction of a second and tells me why: blocked and dark. Look at the facts: they turn from observed to inferred, because now they come from the microphone and the phone, not from sight. The camera panel draws what Pramana believes it would see, and it's labelled as an inferred view, not an image." |
| 1:20–1:50 | Keep the camera covered (lean a book on it). **Stand up and walk away** for about 15 seconds, still talking. | "Now I'm walking away, and the camera can't see that. A normal system would keep saying I'm at the desk, because that's the last thing the camera saw. Pramana picks up the walking rhythm from the phone in my pocket and says I'm away from the desk, labelled as inferred." |
| 1:50–2:20 | Come back, sit down, **uncover the camera**. Point at "Checked after recovery" and the scoreboard. | "I'm back, and the camera returns. Pramana checks its own guess against what the camera sees now: confirmed. The scoreboard compares it with simply keeping the camera's last reading, which would have been wrong." |
| 2:20–2:50 | In the sidebar, click **silence** under Microphone. Stay quiet a few seconds. Then click it again to turn it off and say a full sentence. | "Now the microphone fails. Speech is something only a microphone can sense, so Pramana doesn't guess. It says it cannot tell. When the microphone comes back, it checks again and corrects itself if something changed." |
| 2:50–3:10 | Click **dropout** under Phone motion. Point at Your movement, still observed. Click it again. | "If the phone drops out, the camera can still see that I'm sitting still, so that stays observed. Each sensor brings its own evidence, so any combination of sensors still works." |
| 3:10–3:45 | **Cover the camera again.** Click the microphone button in Ask Pramana and ask **"Can you see me?"** Let the spoken answer play. | "I can also just ask. With the camera covered: 'Can you see me?'" *(answer plays)* "It answers from the facts only. If the language model ever claims to see something no working sensor sees, a checker blocks that answer." |
| 3:45–4:05 | Uncover the camera. **Click the fact "At the desk"** to open its history. | "Click any fact to see how it came to know it: how sure it was over the last two minutes, what each sensor said for or against it, and the cause of every change." |
| 4:05–4:20 | Click **Random failures** in the sidebar. Let one failure happen and recover. Click Stop. | "And this breaks one sensor at a time, at random, so you can watch it adapt and recover on its own." |
| 4:20–4:45 | Switch to the results slide (or stay on the dashboard). | "We tested it on recorded sessions it was never tuned on. With the camera failed it still tracks typing at 0.95, against 0.86 for the best baseline, and it never once labelled a guess as an observation. Everything runs offline on this laptop. This is Pramana: AI that knows how it knows." |

## Tips

- Speak slowly; pause one second after each action so the screen catches up.
- If something goes wrong, keep recording and repeat the step; trim it afterwards.
- No live sensors? `uv run pramana demo` plays the same story in the browser. Say it is a replay with synthetic inputs.
- Upload to YouTube as Unlisted, check it plays, and paste the link into the form.
