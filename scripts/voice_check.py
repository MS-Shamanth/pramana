"""Check spoken questions without a person: Windows' built-in voice speaks, Whisper transcribes.

    uv run python scripts/voice_check.py          (Whisper alone, from a file)
    cd scripts; uv run python voice_check.py --live   (through a running `pramana live`)
Prints each question, what Whisper heard, and the time it took (model load reported apart).
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from pramana.voice import SAMPLE_RATE, VoiceInput

QUESTIONS = ("Can you see me?", "Is anyone talking right now?", "Did anyone come in?",
             "Which sensors are working?")  # fmt: skip


def speak_to_wav(text: str, path: Path) -> None:
    script = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.SetOutputToWaveFile('{path}'); $s.Speak('{text}'); $s.Dispose()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True, timeout=60)


def load_16k(path: Path) -> np.ndarray:
    data, rate = sf.read(path, dtype="float64")
    if data.ndim > 1:
        data = data.mean(axis=1)
    if rate != SAMPLE_RATE:
        data = resample_poly(data, SAMPLE_RATE, rate)
    return np.clip(np.round(data * 32767), -32768, 32767).astype(np.int16)


def speak_aloud(text: str) -> None:
    script = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.Speak('{text}'); $s.Dispose()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True, timeout=60)


def live() -> None:
    """End to end on a running `pramana live`: the laptop speaker asks, Pramana's mic listens."""
    from live_failure_check import call

    for question in QUESTIONS[:2]:
        call("/api/listen", {"action": "start"})
        time.sleep(0.3)
        speak_aloud(question)
        time.sleep(0.5)
        started = time.perf_counter()
        reply = call("/api/listen", {"action": "stop"}, timeout=150)
        print(f"said {question!r}: heard {reply.get('question')!r} in {reply.get('heard_s')} s; "
              f"total {time.perf_counter() - started:.1f} s [{reply.get('source')}]")  # fmt: skip
        print(f"    {reply.get('answer')}")


def main() -> None:
    if "--live" in sys.argv:
        live()
        return
    voice = VoiceInput()
    started = time.perf_counter()
    assert voice.load(), voice.detail
    print(f"Whisper loaded in {time.perf_counter() - started:.1f} s")
    silence = np.zeros(SAMPLE_RATE * 2, dtype=np.int16)
    print(f"silence -> {voice.transcribe(silence)!r}")
    with tempfile.TemporaryDirectory() as folder:
        for i, question in enumerate(QUESTIONS):
            wav = Path(folder) / f"q{i}.wav"
            speak_to_wav(question, wav)
            audio = load_16k(wav)
            started = time.perf_counter()
            heard = voice.transcribe(audio)
            took = time.perf_counter() - started
            print(f"{took:5.2f} s  {len(audio) / SAMPLE_RATE:4.1f} s of audio  said {question!r}"
                  f"  heard {heard!r}")  # fmt: skip


if __name__ == "__main__":
    main()
