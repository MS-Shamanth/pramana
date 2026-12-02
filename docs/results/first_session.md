# First comparison on real data: session s1

One guided workspace session (351 s) recorded on the build laptop with the webcam, the raw microphone array and an Android phone in a pocket. The phone stopped sending at 128 s (its screen turned off), so the phone saw only the first four steps. Evidence models are the starting rules; nothing was trained. Each failure condition removes one sensor for the middle 70% of the session and scores that span. Cells are balanced accuracy (an asterisk marks plain accuracy where the span holds only one value).

**These are development numbers, not a held-out test.** After a first run on this session, the typing-sound thresholds, the weight of hands at desk height and the camera movement thresholds were adjusted to what this session showed (see PROGRESS.md, Day 2). The held-out results come from `pramana evaluate` on new sessions.

### At desk

| Method | All sensors | Camera failed | Microphone failed | Phone failed |
|---|---|---|---|---|
| Pramana | 0.91 | 0.50 | 0.91 | 0.91 |
| B1 last observation | 0.94 | 0.50 | 0.94 | 0.94 |
| B2 equal weights | 0.94 | 0.50 | 0.94 | 0.94 |

Pramana all sensors: decided 100% of the time, right 97% of those; camera failed: decided 100% of the time, right 81% of those; microphone failed: decided 100% of the time, right 95% of those; phone failed: decided 100% of the time, right 95% of those.

### Typing

| Method | All sensors | Camera failed | Microphone failed | Phone failed |
|---|---|---|---|---|
| Pramana | 0.87 | 0.81 | 0.64 | 0.88 |
| B1 last observation | 0.75 | 0.78 | 0.50 | 0.78 |
| B2 equal weights | 0.75 | 0.78 | 0.50 | 0.78 |

Pramana all sensors: decided 50% of the time, right 92% of those; camera failed: decided 78% of the time, right 91% of those; microphone failed: decided 23% of the time, right 86% of those; phone failed: decided 55% of the time, right 90% of those.

### Speaking

| Method | All sensors | Camera failed | Microphone failed | Phone failed |
|---|---|---|---|---|
| Pramana | 0.83 | 0.79 | 0.50 | 0.79 |
| B1 last observation | 0.84 | 0.81 | 0.50 | 0.81 |
| B2 equal weights | 0.84 | 0.81 | 0.50 | 0.81 |

Pramana all sensors: decided 79% of the time, right 91% of those; camera failed: decided 74% of the time, right 87% of those; microphone failed: decided 2% of the time, right 100% of those; phone failed: decided 74% of the time, right 87% of those.

### Movement

| Method | All sensors | Camera failed | Microphone failed | Phone failed |
|---|---|---|---|---|
| Pramana | 0.57 | 0.49 | 0.49 | 0.49 |
| B1 last observation | 0.41 | 0.50 | 0.50 | 0.50 |
| B2 equal weights | 0.41 | 0.49 | 0.50 | 0.50 |

Pramana all sensors: decided 83% of the time, right 95% of those; camera failed: decided 30% of the time, right 100% of those; microphone failed: decided 80% of the time, right 97% of those; phone failed: decided 80% of the time, right 97% of those.

### Confident mistakes

Share of scored steps where a method was wrong while claiming 80% or more, summed over the four states above (lower is better). Balanced accuracy cannot show this, because it scores an honest "unknown" by the value it leans towards.

| Method | All sensors | Camera failed | Microphone failed | Phone failed |
|---|---|---|---|---|
| Pramana | 3.7% | 8.5% | 2.3% | 4.5% |
| B1 last observation | 2.9% | 11.5% | 8.5% | 3.7% |
| B2 equal weights | 2.9% | 5.5% | 8.7% | 3.7% |

### Honesty

Status errors (a fact labelled observed without a healthy sensor that observes it): all sensors 0, camera failed 0, microphone failed 0, phone failed 0.

| Condition | Predictions | ECE | Brier |
|---|---|---|---|
| All sensors | 3840 | 0.028 | 0.126 |
| Camera failed | 2694 | 0.028 | 0.198 |
| Microphone failed | 2694 | 0.060 | 0.208 |
| Phone failed | 2694 | 0.041 | 0.150 |

ECE: expected calibration error of Pramana's probabilities (lower is better). One session is too little to fit and test a temperature, so none is applied.
