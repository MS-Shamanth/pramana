"""Check the guided-recording API of a running ``pramana live`` (records a few seconds)."""

from __future__ import annotations

import json
import shutil
import time
import urllib.error
from pathlib import Path

from live_failure_check import call


def main() -> None:
    protocols = call("/api/protocols")
    print({k: f"{len(v['steps'])} steps, {v['total_s']} s" for k, v in protocols.items()})
    try:
        call("/api/step", {"protocol": "workspace", "step": "type", "index": 1})
        print("ERROR: a step was accepted while not recording")
    except urllib.error.HTTPError as err:
        print(f"step while not recording -> HTTP {err.code} (expected 409)")
    folder = Path(call("/api/recording", {"action": "start", "name": "guide-api-test"})["dir"])
    for index, step in enumerate(["settle", "type"]):
        print(call("/api/step", {"protocol": "workspace", "step": step, "index": index}))
        time.sleep(0.5)
    call("/api/step", {"protocol": "workspace", "step": "end"})
    call("/api/recording", {"action": "stop"})
    events = [json.loads(line) for line in (folder / "events.jsonl").read_text().splitlines()]
    for e in events:
        print(e["type"], round(e["t"], 3), e.get("step"), e.get("labels", {}).get("typing"))
    shutil.rmtree(folder)
    print("test recording removed")


if __name__ == "__main__":
    main()
