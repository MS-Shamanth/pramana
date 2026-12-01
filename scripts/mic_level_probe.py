"""Print the live microphone level while the laptop speaker says a sentence (voice-input check).

cd scripts; uv run python mic_level_probe.py
"""

from __future__ import annotations

import subprocess
import threading
import time

from live_failure_check import call


def main() -> None:
    script = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.Volume = 100; "
        "Write-Output ('voices: ' + (($s.GetInstalledVoices() | ForEach-Object "
        "{ $_.VoiceInfo.Name }) -join ', ')); "
        "$s.Speak('Can you see me? Is anyone talking right now? Which sensors are working?'); "
        "$s.Dispose()"
    )
    speaker = threading.Thread(
        target=subprocess.run,
        args=(["powershell", "-NoProfile", "-Command", script],),
        kwargs={"timeout": 60},
    )
    speaker.start()
    started = time.monotonic()
    while speaker.is_alive() or time.monotonic() - started < 2:
        s = call("/api/state")
        mic = s["health"]["microphone"]["stats"]
        speech = (s.get("audio") or {}).get("groups", {}).get("speech")
        print(f"{time.monotonic() - started:5.1f} s  level {mic.get('level_dbfs'):7.1f} dBFS  "
              f"speech {speech}")  # fmt: skip
        time.sleep(0.4)


if __name__ == "__main__":
    main()
