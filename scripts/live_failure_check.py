"""Switch failures on and off in a running ``pramana live`` and report what health says.

Start ``uv run pramana live`` first, then run:
    uv run python scripts/live_failure_check.py [sensor ...]
    uv run python scripts/live_failure_check.py --trace camera blackout
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request

BASE = "http://127.0.0.1:8000"


def call(path: str, body: dict | None = None, timeout: float = 10) -> dict:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(BASE + path, data=data, method="POST" if body else "GET")
    request.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read())


def check(sensor: str, wait_s: float = 3.0) -> None:
    kinds = call("/api/state")["failure_kinds"][sensor]
    for kind in kinds:
        before = call("/api/state")["t"]
        call("/api/failure", {"sensor": sensor, "kind": kind})
        time.sleep(wait_s)
        h = call("/api/state")["health"][sensor]
        delay = h["since"] - before if h["status"] != "OK" else float("nan")
        print(
            f"{sensor:<10} {kind:<9} -> {h['status']:<8} {','.join(h['reasons']):<24} "
            f"detected {delay:5.2f} s after the request"
        )
        call("/api/failure", {"sensor": sensor, "kind": None})
        time.sleep(wait_s)
        h = call("/api/state")["health"][sensor]
        print(f"{sensor:<10} {kind:<9} off -> {h['status']}")


def trace(sensor: str, kind: str, seconds: float = 3.0) -> None:
    """Print health and its statistics every 0.25 s while one failure is on."""
    call("/api/failure", {"sensor": sensor, "kind": kind})
    end = time.time() + seconds
    while time.time() < end:
        s = call("/api/state")
        h = s["health"][sensor]
        stats = ", ".join(f"{k}={v:.2f}" for k, v in h["stats"].items() if isinstance(v, float))
        print(f"t={s['t']:7.2f} {h['status']:<8} {','.join(h['reasons']):<16} {stats}")
        time.sleep(0.25)
    call("/api/failure", {"sensor": sensor, "kind": None})


if __name__ == "__main__":
    if sys.argv[1:2] == ["--trace"]:
        trace(sys.argv[2], sys.argv[3])
    else:
        for name in sys.argv[1:] or ["camera", "microphone"]:
            check(name)
