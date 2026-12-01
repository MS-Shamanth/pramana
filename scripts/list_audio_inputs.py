"""List microphone inputs by Windows audio API, and measure each one's quiet-room level.

Windows can apply noise suppression to the microphone, which removes exactly the sounds Pramana
needs (typing, footsteps, doors). This script records 2 seconds from each input and prints the
level, so an input without that processing can be chosen. Nothing is saved.

Run with:  uv run python scripts/list_audio_inputs.py
"""

from __future__ import annotations

import math

import numpy as np
import sounddevice as sd

apis = sd.query_hostapis()
for index, device in enumerate(sd.query_devices()):
    if device["max_input_channels"] < 1:
        continue
    api = apis[device["hostapi"]]["name"]
    rate = int(device["default_samplerate"])
    try:
        audio = sd.rec(int(2 * rate), samplerate=rate, channels=1, dtype="int16", device=index)
        sd.wait()
        x = audio[:, 0].astype(np.float64)
        frames = x[: len(x) // 800 * 800].reshape(-1, 800)
        rms = np.sqrt((frames**2).mean(axis=1))
        levels = [20 * math.log10(r / 32768) if r > 0 else -120.0 for r in rms]
        zeros = int((~frames.any(axis=1)).sum())
        result = (
            f"median {np.median(levels):6.1f} dBFS, max {max(levels):6.1f} dBFS, "
            f"all-zero blocks {zeros}/{len(levels)}"
        )
    except Exception as exc:  # some inputs refuse to open
        result = f"could not record: {type(exc).__name__}: {str(exc)[:60]}"
    print(f"[{index:2}] {api:<22} {rate:>6} Hz  {device['name'][:45]:<45}  {result}")
