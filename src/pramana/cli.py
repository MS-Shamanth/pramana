"""Command line: ``pramana live | replay | check-replay | sessions``."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
import time
import warnings
from pathlib import Path

from .config import Settings


def _quiet_libraries() -> None:
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    os.environ.setdefault("YOLO_VERBOSE", "False")
    warnings.filterwarnings("ignore", message=".*mel filter has all zero values.*")


def _settings(args: argparse.Namespace) -> Settings:
    settings = Settings()
    if getattr(args, "camera", None) is not None:
        settings.camera.index = args.camera
    if getattr(args, "backend", None):
        settings.camera.backend = args.backend
    return settings


def _resolve_session(settings: Settings, name: str) -> Path:
    path = Path(name)
    if path.exists():
        return path
    candidate = settings.paths.sessions / name
    if candidate.exists():
        return candidate
    raise SystemExit(f"session not found: {name}")


def cmd_live(args: argparse.Namespace) -> int:
    from .certs import ensure_certificate, lan_addresses, phone_token
    from .runtime import LiveRuntime
    from .server import serve

    settings = _settings(args)
    if args.shared_mic:
        # The raw microphone array (WDM-KS) is opened exclusively, so a screen recorder gets no
        # sound. The Windows default input is shared (with Windows' noise processing).
        settings.audio.prefer_raw = False
        # Windows' noise suppression turns a quiet room into near digital silence (about
        # -97 dBFS, measured 6 December), which the -90 dBFS check would call a muted microphone.
        # A muted or failed input gives exact zeros (-120 dBFS), so -115 still catches it.
        settings.health.mic.silent_dbfs = -115.0
    from .diagnostics import start as start_diagnostics

    log_file = start_diagnostics(settings.paths.data / "logs")
    print(f"Log: {log_file}", flush=True)
    print("Loading models…", flush=True)
    runtime = LiveRuntime(
        settings, camera=not args.no_camera, microphone=not args.no_mic, phone=not args.no_phone
    )
    token = phone_token(settings.paths.certs)
    cert = None
    phone_port = None
    if not args.no_phone:
        ips = lan_addresses()
        host = ips[0] if ips else "localhost"
        if args.phone_http:
            # Fallback when Chrome refuses motion sensors on a self-signed page: open
            # chrome://flags/#unsafely-treat-insecure-origin-as-secure on the phone and add this
            # address, or forward the port over USB and open it as localhost.
            phone_port = settings.server.phone_http_port
            runtime.phone_url = f"http://{host}:{phone_port}/phone?k={token}"
        elif ips:
            cert_path, key_path = ensure_certificate(settings.paths.certs, ips)
            cert = (str(cert_path), str(key_path))
            phone_port = settings.server.phone_port
            runtime.phone_url = f"https://{host}:{phone_port}/phone?k={token}"
        else:
            print("No local network address found: the phone page is off.")
    runtime.start()
    if args.record:
        runtime.start_recording(args.record)
    if not args.no_assistant:
        import threading

        from .agent import warm_up

        def load_assistant() -> None:
            if runtime.voice is not None:
                runtime.voice.load()  # Whisper first: about 15 s, then Gemma's minute from disk
            warm_up()

        threading.Thread(target=load_assistant, name="assistant-warm-up", daemon=True).start()

    print()
    print(f"  Dashboard:  http://127.0.0.1:{settings.server.dashboard_port}")
    if runtime.phone_url:
        print(f"  Phone page: {runtime.phone_url}")
        print("              (scan the QR code on the dashboard with Chrome on the phone)")
    print("  Press Ctrl+C to stop.\n", flush=True)
    try:
        asyncio.run(serve(runtime, token, cert, phone_port))
    except KeyboardInterrupt:
        pass
    finally:
        saved = runtime.writer.dir if runtime.writer else None
        runtime.stop()
        if saved:
            print(f"Recording saved: {saved}")
    return 0


def cmd_replay(args: argparse.Namespace) -> int:
    from .replay import replay_session
    from .types import jsonable

    settings = _settings(args)
    session = _resolve_session(settings, args.session)
    started = time.perf_counter()
    records = replay_session(session, settings)
    elapsed = time.perf_counter() - started
    out = Path(args.out) if args.out else session / "replay_outputs.jsonl"
    with open(out, "w", encoding="utf-8") as f:
        for r in jsonable(records):
            f.write(json.dumps(r, separators=(",", ":")) + "\n")
    counts = {k: sum(1 for r in records if r.get("k") == k) for k in ("v", "a", "m", "h", "s", "r")}
    print(
        f"Replayed {session.name} in {elapsed:.1f} s: {counts['v']} frames, "
        f"{counts['a']} sound windows, {counts['m']} motion windows, "
        f"{counts['h']} health changes, {counts['s']} scene updates, "
        f"{counts['r']} revalidations -> {out}"
    )
    return 0


def cmd_check_replay(args: argparse.Namespace) -> int:
    """Replay a session twice and compare both runs with each other and with the live run."""
    from .compare import compare_records, format_reports
    from .perception.audio import AudioPerception
    from .perception.vision import VisionPerception
    from .recording import SessionReader
    from .replay import replay_session

    settings = _settings(args)
    session = _resolve_session(settings, args.session)
    reader = SessionReader(session)
    live = reader.outputs()
    vision = VisionPerception(settings.vision, settings.paths.models)
    vision.warmup(settings.camera.height, settings.camera.width)
    audio = AudioPerception(settings.audio)
    audio.warmup()
    first = replay_session(session, settings, vision=vision, audio=audio)
    second = replay_session(session, settings, vision=vision, audio=audio)

    print(f"Session {session.name}: {reader.duration:.1f} s, {reader.meta['counts']}")
    replays = compare_records(first, second)
    print(format_reports("Replay vs replay:", replays))
    versus_live = compare_records(live, first)
    print(format_reports("Live run vs replay:", versus_live))
    ok = all(r.ok for r in replays + versus_live)
    print(
        "PASS: replay reproduces the live perception output."
        if ok
        else "FAIL: see differences above."
    )
    return 0 if ok else 1


def cmd_sessions(args: argparse.Namespace) -> int:
    from .recording import SessionReader, list_sessions

    settings = _settings(args)
    sessions = list_sessions(settings.paths.sessions)
    if not sessions:
        print("No recorded sessions yet.")
    for path in sessions:
        meta = SessionReader(path).meta
        print(f"{path.name:<40} {float(meta.get('duration_s') or 0):7.1f} s  {meta.get('counts')}")
    return 0


def cmd_train(args: argparse.Namespace) -> int:
    from .learn.pipeline import train

    settings = _settings(args)
    out = settings.paths.models / "scene" / "learned.json"
    result = train(settings, out, tuple(args.exclude))
    print(f"Trained on {len(result['sessions'])} sessions, {result['examples']} examples -> {out}")
    for name, info in result["models"].items():
        mark = "trained " if info["trained"] else "starting"
        print(f"  {name:<24} {mark}  {info['examples']:>5} examples  per value {info['per_value']}")
    return 0


def cmd_export_replay(args: argparse.Namespace) -> int:
    from .replay_export import export_session, export_synthetic, write

    if args.synthetic:
        replay = export_synthetic(args.synthetic, args.seed)
    elif args.session:
        replay = export_session(_resolve_session(_settings(args), args.session))
    else:
        raise SystemExit("give a session, or --synthetic demo")
    out = write(replay, Path(args.out))
    size = out.stat().st_size / 1e6
    print(f"{len(replay['frames'])} steps of {replay['meta']['name']} ({size:.1f} MB) -> {out}")
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    """Serve the dashboard's replay view only: no sensors, models or GPU needed."""
    import threading
    import webbrowser

    import uvicorn
    from fastapi import FastAPI
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles

    from .server import APP_DIR

    if not (APP_DIR / "replay" / f"{args.name}.json").exists():
        raise SystemExit(f"no replay named {args.name!r} in {APP_DIR / 'replay'}")
    app = FastAPI(docs_url=None, redoc_url=None)
    app.mount("/assets", StaticFiles(directory=APP_DIR / "assets"), name="assets")
    app.mount("/replay", StaticFiles(directory=APP_DIR / "replay"), name="replay")
    app.get("/")(lambda: FileResponse(APP_DIR / "index.html"))
    url = f"http://127.0.0.1:{args.port}/?replay={args.name}"
    print(f"Replay: {url}  (Ctrl+C to stop)", flush=True)
    if not args.no_browser:
        threading.Timer(1.5, webbrowser.open, (url,)).start()
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
    return 0


def cmd_mcp(args: argparse.Namespace) -> int:
    from .mcp_server import main as mcp_main

    mcp_main()
    return 0


def cmd_evaluate(args: argparse.Namespace) -> int:
    from .learn.pipeline import evaluate, markdown_report

    settings = _settings(args)
    result = evaluate(settings, tuple(args.exclude), tuple(args.train_only))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "experiments.json").write_text(json.dumps(result, indent=1, default=str), "utf-8")
    report = markdown_report(result)
    (out / "experiments.md").write_text(report + "\n", encoding="utf-8")
    print(report)
    return 0


def main(argv: list[str] | None = None) -> int:
    _quiet_libraries()
    parser = argparse.ArgumentParser(
        prog="pramana", description="Pramana: AI that knows how it knows."
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="show debug logging")
    sub = parser.add_subparsers(dest="command", required=True)

    live = sub.add_parser("live", help="run with live sensors, the dashboard and the phone page")
    live.add_argument("--camera", type=int, help="camera index (default 0)")
    live.add_argument("--backend", choices=["dshow", "msmf", "any"], help="camera backend")
    live.add_argument("--no-camera", action="store_true")
    live.add_argument("--no-mic", action="store_true")
    live.add_argument("--no-phone", action="store_true")
    live.add_argument(
        "--phone-http",
        action="store_true",
        help="serve the phone page over plain HTTP on port 8080 (fallback, see README)",
    )
    live.add_argument("--record", metavar="NAME", help="start recording immediately")
    live.add_argument(
        "--shared-mic",
        action="store_true",
        help="use the shared Windows microphone, so a screen recorder can record it too",
    )
    live.add_argument(
        "--no-assistant",
        action="store_true",
        help="do not load the local language model for Ask Pramana (answers come from the facts)",
    )
    live.set_defaults(func=cmd_live)

    replay = sub.add_parser("replay", help="replay a recorded session through the pipeline")
    replay.add_argument("session")
    replay.add_argument("--out", help="output file (default: replay_outputs.jsonl in the session)")
    replay.set_defaults(func=cmd_replay)

    check = sub.add_parser("check-replay", help="check that replay reproduces the live run")
    check.add_argument("session")
    check.set_defaults(func=cmd_check_replay)

    sessions = sub.add_parser("sessions", help="list recorded sessions")
    sessions.set_defaults(func=cmd_sessions)

    train = sub.add_parser("train", help="learn evidence models from guided recordings")
    train.add_argument(
        "--exclude", action="append", default=[], metavar="NAME", help="leave a session out"
    )
    train.set_defaults(func=cmd_train)

    mcp = sub.add_parser("mcp", help="MCP server so AI assistants can ask Pramana (read-only)")
    mcp.set_defaults(func=cmd_mcp)

    export = sub.add_parser(
        "export-replay", help="save a session for the dashboard's replay view (no images or audio)"
    )
    export.add_argument("session", nargs="?", help="a recorded session (name or folder)")
    export.add_argument("--synthetic", metavar="PROTOCOL", help="synthetic inputs, e.g. demo")
    export.add_argument("--seed", type=int, default=7)
    export.add_argument("--out", default="dashboard/public/replay/demo.json")
    export.set_defaults(func=cmd_export_replay)

    demo = sub.add_parser("demo", help="watch the demo replay in the browser (no sensors needed)")
    demo.add_argument("name", nargs="?", default="demo", help="replay name (default: demo)")
    demo.add_argument("--port", type=int, default=8000)
    demo.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    demo.set_defaults(func=cmd_demo)

    evaluate = sub.add_parser("evaluate", help="run the experiments (leave one session out)")
    evaluate.add_argument("--out", default="docs/results", help="folder for the report")
    evaluate.add_argument(
        "--exclude", action="append", default=[], metavar="NAME", help="leave a session out"
    )
    evaluate.add_argument(
        "--train-only",
        action="append",
        default=[],
        metavar="NAME",
        help="train on a session but never score it (e.g. the one the rules were tuned on)",
    )
    evaluate.set_defaults(func=cmd_evaluate)

    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    for noisy in ("httpx", "urllib3", "ultralytics", "PIL", "asyncio"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
