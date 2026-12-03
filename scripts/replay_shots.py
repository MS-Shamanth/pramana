"""Screenshots of the demo replay at chosen moments (UI review; no sensors involved).

    uv run python scripts/replay_shots.py [base url]
Needs `pramana live` or `pramana demo` serving the dashboard. Writes docs/screenshots/replay-*.png.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
SHOT = Path(__file__).resolve().parent / "screenshot.py"
MOMENTS = {
    "replay-1-camera-failed": 32,
    "replay-2-left-while-camera-off": 62,
    "replay-3-camera-back": 70,
    "replay-4-microphone-failed": 105,
    "replay-5-phone-failed": 135,
    "replay-6-fact-history": (150, "typing"),  # one fact's history opened
    "replay-7-scoreboard": 150,  # the recovery scoreboard at the end of the script
}


def main() -> None:
    base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
    OUT.mkdir(parents=True, exist_ok=True)
    for name, moment in MOMENTS.items():
        t, fact = moment if isinstance(moment, tuple) else (moment, None)
        url = f"{base}/?replay=demo&t={t}&paused=1" + (f"&open={fact}" if fact else "")
        subprocess.run([sys.executable, str(SHOT), url, str(OUT / f"{name}.png"), "1600", "1500"],
                       check=False, timeout=120)  # fmt: skip


if __name__ == "__main__":
    main()
