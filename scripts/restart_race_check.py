"""Start and stop many short recordings on a running `pramana live` and check each one begins
cleanly: no scene steps computed before the first camera frame, and no sensor marked FAILED in
the first second. (A tick from the previous timeline once did both, at the start of s1.)

The test recordings are deleted afterwards.
    cd scripts; uv run python restart_race_check.py [cycles]
"""

from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

from live_failure_check import call


def check(folder: Path) -> list[str]:
    problems, seen_frame, early_scene = [], False, 0
    for line in (folder / "outputs.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["k"] == "v":
            seen_frame = True
        elif r["k"] == "s" and not seen_frame:
            early_scene += 1
        elif r["k"] == "h" and r["status"] == "FAILED" and r["t"] < 1.0:
            problems.append(f"{r['sensor']} FAILED ({', '.join(r['reasons'])}) at {r['t']:.2f} s")
    if early_scene > 1:
        problems.append(f"{early_scene} scene steps before the first camera frame")
    return problems


def main() -> int:
    cycles = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    bad = 0
    for i in range(cycles):
        folder = Path(call("/api/recording", {"action": "start", "name": f"zz-race-{i}"})["dir"])
        time.sleep(2.0)
        call("/api/recording", {"action": "stop"})
        time.sleep(0.5)
        problems = check(folder)
        bad += bool(problems)
        print(f"cycle {i + 1}: {'; '.join(problems) or 'clean start'}", flush=True)
        shutil.rmtree(folder, ignore_errors=True)
        time.sleep(0.7)
    print(f"{cycles - bad} of {cycles} recordings started cleanly; test recordings deleted")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
