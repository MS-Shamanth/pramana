"""Take a screenshot of a page served by `pramana live` with headless Chrome (for UI review).

uv run python scripts/screenshot.py [url] [output.png] [width] [height]
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

CHROME = (
    Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    / "Google/Chrome/Application/chrome.exe"
)


def main() -> None:
    url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/"
    out = Path(sys.argv[2] if len(sys.argv) > 2 else "screenshot.png").resolve()
    width = sys.argv[3] if len(sys.argv) > 3 else "1600"
    height = sys.argv[4] if len(sys.argv) > 4 else "1200"
    zoom = sys.argv[5] if len(sys.argv) > 5 else "1"  # like the browser's zoom, e.g. 0.8
    with tempfile.TemporaryDirectory() as profile:
        subprocess.run(
            [str(CHROME), "--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars",
             f"--user-data-dir={profile}", f"--window-size={width},{height}",
             f"--force-device-scale-factor={zoom}",
             "--virtual-time-budget=6000", f"--screenshot={out}", url],
            capture_output=True, timeout=90, check=False,
        )  # fmt: skip
    print(out if out.exists() else "screenshot failed")


if __name__ == "__main__":
    main()
