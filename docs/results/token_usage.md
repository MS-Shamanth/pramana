# Ask Pramana: token usage and latency

Model gemma4:e2b through Ollama on the build laptop (RTX 5050 Laptop GPU, 8 GB), temperature 0.2, thinking off, context window 4,096 tokens. Facts from the demo replay (synthetic inputs). Median of three runs after a warm-up; counts are Ollama's own.

| Scenario | Question | Prompt tokens | Answer tokens | Total | Time | Answer speed |
|---|---|---|---|---|---|---|
| All sensors working | What is happening right now? | 898 | 29 | 927 | 0.38 s | 139 tokens/s |
| Camera failed | Can you see me? | 940 | 32 | 972 | 0.39 s | 147 tokens/s |
| Microphone failed | Is anyone talking? | 1083 | 17 | 1100 | 0.33 s | 140 tokens/s |

Answers (first run, after Ask Pramana's checker):

- *All sensors working*, What is happening right now? You are at the desk and typing. Nobody else is in view, and no one is speaking. The camera and microphone confirm these observations.
- *Camera failed*, Can you see me? No, I cannot see you because the camera has failed. The phone shows you sitting still, which suggests you are likely at the desk.
- *Microphone failed*, Is anyone talking? Gemma's draft "No one is speaking. The microphone has failed, so speech cannot be confirmed." was blocked by the checker; the answer given is the facts' own: "Cannot tell whether anyone is speaking. Audio confirmation unavailable. Nobody else is in view. Currently failed: microphone."

No tokens leave the laptop: Gemma runs locally. ElevenLabs receives only the answer's text (about 100-200 characters) when a key is set.
