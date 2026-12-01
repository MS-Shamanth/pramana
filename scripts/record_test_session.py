"""Record a short session from a running ``pramana live`` with scripted failures.

Used to test record -> replay end to end:
    uv run python scripts/record_test_session.py [seconds] [name]
    uv run pramana check-replay <printed folder>
"""

from __future__ import annotations

import sys
import time

from live_failure_check import call

PLAN = [  # (seconds after start, sensor, failure or None to switch it off)
    (5.0, "camera", "blackout"),
    (8.0, "camera", None),
    (10.0, "microphone", "silence"),
    (12.0, "microphone", None),
    (14.0, "camera", "freeze"),
    (16.5, "camera", None),
]


def main() -> None:
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 20.0
    name = sys.argv[2] if len(sys.argv) > 2 else "replay-test"
    call("/api/recording", {"action": "start", "name": name})
    start = time.time()
    for at, sensor, kind in PLAN:
        if at >= seconds:
            break
        time.sleep(max(0.0, start + at - time.time()))
        call("/api/failure", {"sensor": sensor, "kind": kind})
        print(f"{at:5.1f} s  {sensor} {'-> ' + kind if kind else 'back to normal'}")
    time.sleep(max(0.0, start + seconds - time.time()))
    print(call("/api/recording", {"action": "stop"})["dir"])


if __name__ == "__main__":
    main()
