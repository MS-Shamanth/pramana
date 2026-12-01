"""Check the guided-step banner on a running `pramana live` with a 6-second test recording.

The test recording is deleted afterwards (it holds camera and microphone data).
    cd scripts; uv run python step_banner_check.py
"""

from __future__ import annotations

import shutil
import time
from pathlib import Path

from live_failure_check import call


def main() -> None:
    started = call("/api/recording", {"action": "start", "name": "zz-step-banner-check"})
    folder = Path(started["dir"])
    try:
        call("/api/step", {"protocol": "demo", "step": "demo_type", "index": 0})
        time.sleep(2)
        step = call("/api/state")["step"]
        print("during the step:", step)
        assert step and step["id"] == "demo_type" and step["number"] == 1 and step["of"] == 9
        call("/api/step", {"protocol": "demo", "step": "abort"})
        time.sleep(1)
        print("after abort:", call("/api/state")["step"])
    finally:
        call("/api/recording", {"action": "stop"})
        time.sleep(1)
        print("after stop:", call("/api/state")["step"])
        shutil.rmtree(folder, ignore_errors=True)
        print("test recording deleted:", not folder.exists())


if __name__ == "__main__":
    main()
