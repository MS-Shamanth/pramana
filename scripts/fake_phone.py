"""Pretend to be the phone page: connect to the phone server and stream synthetic motion.

Tests the HTTPS/WebSocket path, the token check and clock synchronisation without a phone.
    uv run python scripts/fake_phone.py <phone URL printed by `pramana live`> [seconds]
"""

from __future__ import annotations

import asyncio
import json
import math
import ssl
import sys
import time
import urllib.parse

import websockets


async def run(url: str, seconds: float) -> None:
    parts = urllib.parse.urlparse(url)
    token = urllib.parse.parse_qs(parts.query).get("k", [""])[0]
    secure = parts.scheme == "https"
    ws_url = f"{'wss' if secure else 'ws'}://{parts.netloc}/ws/phone?k={token}"
    context = None
    if secure:
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE  # the laptop uses a self-signed certificate
    tls = {"ssl": context} if context else {}

    try:
        async with websockets.connect(ws_url.replace(token, "wrong"), **tls) as ws:
            await ws.recv()
        print("WARNING: a wrong token was accepted")
    except websockets.ConnectionClosed as closed:
        print(f"wrong token rejected with close code {closed.rcvd.code if closed.rcvd else '?'}")
    except websockets.exceptions.InvalidStatus as rejected:
        print(f"wrong token rejected with HTTP {rejected.response.status_code}")

    origin = time.perf_counter()

    def phone_ms() -> float:  # a phone clock that runs 1000 s ahead of the laptop's
        return (time.perf_counter() - origin + 1000.0) * 1000.0

    async with websockets.connect(ws_url, **tls) as ws:
        await ws.send(json.dumps({"type": "hello", "ua": "fake phone", "secure": True}))
        diag = {
            "type": "diag", "secure": True, "deviceMotionEvent": True, "requestPermission": False,
            "requestResult": None, "permissions": {"accelerometer": "granted"}, "generic": {},
            "source": "devicemotion", "emitted": 1, "motionEvents": 1, "emptyMotionEvents": 0,
            "genericReadings": 0,
        }  # fmt: skip
        await ws.send(json.dumps(diag))
        seq, sent, end = 0, 0, time.perf_counter() + seconds

        async def receive() -> None:
            async for raw in ws:
                message = json.loads(raw)
                if message.get("type") == "ping":
                    pong = {
                        "type": "pong",
                        "id": message["id"],
                        "t0": message["t0"],
                        "tp": phone_ms(),
                    }
                    await ws.send(json.dumps(pong))

        receiver = asyncio.create_task(receive())
        while time.perf_counter() < end:
            batch = []
            for _ in range(6):  # 60 Hz in 100 ms batches
                t = time.perf_counter() - origin
                bounce = 3.0 * math.sin(2 * math.pi * 1.8 * t)
                batch.append(
                    [seq, phone_ms(), 0.1, 9.81 + bounce, 0.2, 0.1, bounce, 0.2, 5.0, 3.0, 1.0]
                )
                seq += 1
            await ws.send(json.dumps({"type": "motion", "s": batch}))
            sent += len(batch)
            await asyncio.sleep(0.1)
        receiver.cancel()
    print(f"sent {sent} samples in {seconds:.0f} s")


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 8.0))
