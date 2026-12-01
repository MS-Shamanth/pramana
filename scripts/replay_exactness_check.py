"""Record 40 s with every sensor failing in turn, then check that the replay is exact.

Needs `pramana live`. A scripted fake phone supplies motion. The recording holds camera and
microphone data, so it is deleted afterwards.
    cd scripts; uv run python replay_exactness_check.py
"""

from __future__ import annotations

import asyncio
import shutil
import subprocess
import sys
from pathlib import Path

from live_failure_check import call
from pipeline_dry_run import ROOT, TOKEN_FILE, fake_phone

PLAN = [  # (seconds to wait, sensor, failure or None to switch it off)
    (5, "microphone", "silence"), (4, "microphone", None), (3, "camera", "blackout"),
    (4, "camera", None), (3, "phone", "dropout"), (4, "phone", None), (3, "microphone", "noise"),
    (3, "microphone", None), (3, "camera", "freeze"), (3, "camera", None),
]  # fmt: skip


async def main() -> int:
    stop = asyncio.Event()
    phone = asyncio.create_task(fake_phone(TOKEN_FILE.read_text(encoding="utf-8").strip(), stop))
    await asyncio.sleep(4)
    started = await asyncio.to_thread(call, "/api/recording",
                                      {"action": "start", "name": "zz-exactness"})  # fmt: skip
    folder = Path(started["dir"])
    try:
        for wait, sensor, kind in PLAN:
            await asyncio.sleep(wait)
            await asyncio.to_thread(call, "/api/failure", {"sensor": sensor, "kind": kind})
            print(f"  {sensor} -> {kind or 'back'}", flush=True)
        await asyncio.sleep(4)
        await asyncio.to_thread(call, "/api/recording", {"action": "stop"})
        stop.set()
        await phone
        result = subprocess.run([sys.executable, "-m", "pramana", "check-replay", folder.name],
                                cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                                errors="replace")  # fmt: skip
        print("\n".join(line for line in result.stdout.splitlines() if "Loading" not in line))
        return result.returncode
    finally:
        stop.set()
        shutil.rmtree(folder, ignore_errors=True)
        print("test recording deleted:", not folder.exists())


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
