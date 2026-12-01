"""Dry run of the whole data pipeline on real recordings, before the real guided sessions.

With `pramana live` running, this records the demo script twice through the API (as the /guide
page does, failures included) while a scripted fake phone streams still or walking motion to
match each step, then runs `pramana check-replay` on the first session, `pramana train` and
`pramana evaluate`. The camera and microphone record whatever is in the room, so the numbers
mean nothing: the point is that every step runs. Everything it creates is deleted at the end
(sessions, the trained model and the report).
    cd scripts; uv run python pipeline_dry_run.py [token]
"""

from __future__ import annotations

import asyncio
import json
import math
import random
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import websockets
from live_failure_check import call

ROOT = Path(__file__).resolve().parents[1]
PRAMANA = [sys.executable, "-m", "pramana"]
TOKEN_FILE = ROOT / "certs" / "phone-token.txt"
MODEL = ROOT / "models" / "scene" / "learned.json"

motion = {"walking": False}  # what the fake phone does right now


async def fake_phone(token: str, stop: asyncio.Event) -> None:
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE  # the laptop's self-signed certificate
    url = f"wss://127.0.0.1:8443/ws/phone?k={token}"
    origin = time.perf_counter()
    async with websockets.connect(url, ssl=context) as ws:
        await ws.send(json.dumps({"type": "hello", "ua": "dry-run phone", "secure": True}))

        async def answer_pings() -> None:
            async for raw in ws:
                m = json.loads(raw)
                if m.get("type") == "ping":
                    tp = (time.perf_counter() - origin) * 1000
                    await ws.send(json.dumps({"type": "pong", "id": m["id"], "t0": m["t0"],
                                              "tp": tp}))  # fmt: skip

        pinger = asyncio.create_task(answer_pings())
        seq = 0
        while not stop.is_set():
            batch = []
            for _ in range(6):  # 60 Hz in 100 ms batches
                t = time.perf_counter() - origin
                bounce = 3.0 * math.sin(2 * math.pi * 1.8 * t) if motion["walking"] else 0.0
                n = lambda s: random.gauss(0, s)  # noqa: E731
                lin = (0.05 + n(0.02), bounce + n(0.03), 0.05 + n(0.02))
                acc = (lin[0] + 0.5, lin[1] + 9.7, lin[2] + 1.0)  # gravity: phone upright
                rot = (n(1.0) + (20 if motion["walking"] else 0), n(1.0), n(1.0))
                batch.append([seq, t * 1000, *acc, *lin, *rot])
                seq += 1
            await ws.send(json.dumps({"type": "motion", "s": batch}))
            await asyncio.sleep(0.1)
        pinger.cancel()


async def record(name: str, steps: list[dict]) -> Path:
    started = await asyncio.to_thread(call, "/api/recording", {"action": "start", "name": name})
    for i, step in enumerate(steps):
        motion["walking"] = step["labels"]["movement"] == "walking"
        for sensor, kind in step["failures"].items():
            await asyncio.to_thread(call, "/api/failure", {"sensor": sensor, "kind": kind})
        await asyncio.to_thread(call, "/api/step", {"protocol": "demo", "step": step["id"],
                                                    "index": i})  # fmt: skip
        print(f"  {name}: step {i + 1}/{len(steps)} {step['id']}", flush=True)
        await asyncio.sleep(step["seconds"])
    await asyncio.to_thread(call, "/api/step", {"protocol": "demo", "step": "end"})
    for sensor in ("camera", "microphone", "phone"):
        await asyncio.to_thread(call, "/api/failure", {"sensor": sensor, "kind": None})
    await asyncio.to_thread(call, "/api/recording", {"action": "stop"})
    return Path(started["dir"])


def run(*args: str) -> int:
    print("$ pramana", *args, flush=True)
    return subprocess.run([*PRAMANA, *args], cwd=ROOT, check=False).returncode


async def main() -> int:
    if MODEL.exists():
        print("models/scene/learned.json exists already: not running (it would be replaced)")
        return 1
    token = sys.argv[1] if len(sys.argv) > 1 else TOKEN_FILE.read_text(encoding="utf-8").strip()
    steps = (await asyncio.to_thread(call, "/api/protocols"))["demo"]["steps"]
    stop = asyncio.Event()
    phone = asyncio.create_task(fake_phone(token, stop))
    await asyncio.sleep(3)
    sessions = []
    try:
        for name in ("zz-dry-run-1", "zz-dry-run-2"):
            sessions.append(await record(name, steps))
    finally:
        stop.set()
        await phone
    out = Path(tempfile.mkdtemp(prefix="pramana-dry-run-"))
    try:
        codes = {
            "check-replay": run("check-replay", sessions[0].name),
            "train": run("train"),
            "evaluate": run("evaluate", "--out", str(out)),
        }
        report = out / "experiments.md"
        if report.exists():
            print(report.read_text(encoding="utf-8")[:3000])
        print("exit codes:", codes)
    finally:
        for s in sessions:
            shutil.rmtree(s, ignore_errors=True)
        MODEL.unlink(missing_ok=True)
        shutil.rmtree(out, ignore_errors=True)
        print("cleaned up:", not any(s.exists() for s in sessions), not MODEL.exists())
    return 0 if all(c == 0 for c in codes.values()) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
