"""Drive a running `pramana live` through a failure and take dashboard screenshots (UI review).

    uv run python scripts/ui_scenario.py
Writes docs/screenshots/ui-1-normal.png, ui-2-camera-failed.png and ui-3-camera-back.png.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

from live_failure_check import call

OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
SHOT = Path(__file__).resolve().parent / "screenshot.py"


def shot(name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / name
    subprocess.run([sys.executable, str(SHOT), "http://127.0.0.1:8000/", str(path), "1600", "1900"],
                   check=False, timeout=120)  # fmt: skip
    print("saved", path)


def main() -> None:
    time.sleep(3)
    shot("ui-1-normal.png")
    call("/api/failure", {"sensor": "camera", "kind": "blackout"})
    time.sleep(6)
    shot("ui-2-camera-failed.png")
    call("/api/failure", {"sensor": "camera", "kind": None})
    time.sleep(5)
    shot("ui-3-camera-back.png")


if __name__ == "__main__":
    main()
