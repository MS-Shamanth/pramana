"""Diagnostics for long live runs: a log file, crash reports and a heartbeat.

`pramana live` stopped by itself a few times on Day 1 and Day 2 without any message, because its
output went to a terminal that was gone. This writes everything to `data/logs/live-<time>.log`
(no camera images or audio, only log lines), dumps the Python stacks if the process crashes in
native code, records uncaught exceptions in any thread and console close events, and writes a
heartbeat every few minutes with the process's memory, so the next stop leaves a trace.
"""

from __future__ import annotations

import atexit
import ctypes
import faulthandler
import logging
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

log = logging.getLogger("pramana.diagnostics")
_keep: list = []  # objects that must live as long as the process (file, console handler)


def memory_mb() -> float | None:
    """Resident memory of this process in MB (Windows), or None where unavailable."""
    if sys.platform != "win32":
        return None

    class Counters(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong)] + [
            (name, ctypes.c_size_t)
            for name in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                         "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                         "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")
        ]  # fmt: skip

    counters = Counters()
    counters.cb = ctypes.sizeof(Counters)
    try:
        handle = ctypes.windll.kernel32.GetCurrentProcess()
        if not ctypes.windll.psapi.GetProcessMemoryInfo(
            handle, ctypes.byref(counters), counters.cb
        ):
            return None
    except (AttributeError, OSError):
        return None
    return counters.WorkingSetSize / 1e6


def _console_events() -> None:
    """Log Windows console control events (Ctrl+C, the console window closing, log off)."""
    if sys.platform != "win32":
        return
    names = {0: "Ctrl+C", 1: "Ctrl+Break", 2: "console closed", 5: "log off", 6: "shut down"}
    handler_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_ulong)

    def handler(event: int) -> bool:
        log.warning("console event: %s", names.get(event, event))
        for h in logging.getLogger().handlers:
            h.flush()
        return False  # let the default handling continue

    callback = handler_type(handler)
    _keep.append(callback)
    ctypes.windll.kernel32.SetConsoleCtrlHandler(callback, True)


def start(logs_dir: Path, heartbeat_s: float = 300.0) -> Path:
    """Start writing the log file and crash reports; returns the log file's path."""
    logs_dir.mkdir(parents=True, exist_ok=True)
    path = logs_dir / f"live-{datetime.now():%Y%m%d-%H%M%S}.log"
    handler = logging.FileHandler(path, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s"))
    logging.getLogger().addHandler(handler)

    crash = open(path.with_suffix(".crash.txt"), "w", encoding="utf-8")  # noqa: SIM115
    _keep.append(crash)
    faulthandler.enable(file=crash, all_threads=True)

    def thread_error(args: threading.ExceptHookArgs) -> None:
        log.critical("uncaught exception in thread %s", args.thread.name if args.thread else "?",
                     exc_info=(args.exc_type, args.exc_value, args.exc_traceback))  # fmt: skip

    def main_error(exc_type, exc, tb) -> None:
        log.critical("uncaught exception", exc_info=(exc_type, exc, tb))

    threading.excepthook = thread_error
    sys.excepthook = main_error
    _console_events()
    started = time.monotonic()
    atexit.register(lambda: log.info("process exiting after %.0f s", time.monotonic() - started))

    def heartbeat() -> None:
        while True:
            time.sleep(heartbeat_s)
            mb = memory_mb()
            log.info("alive for %.0f min, %d threads%s", (time.monotonic() - started) / 60,
                     threading.active_count(), f", {mb:.0f} MB" if mb else "")  # fmt: skip

    threading.Thread(target=heartbeat, name="heartbeat", daemon=True).start()
    log.info("logging to %s (memory %s MB)", path, f"{memory_mb():.0f}" if memory_mb() else "?")
    return path
