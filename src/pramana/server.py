"""Two web servers sharing one runtime.

- The dashboard (camera preview, sensor health, failure switches, recording) listens on
  http://127.0.0.1 only, so nobody else on the network can see the camera.
- The phone page listens on HTTPS on the local network and accepts motion data only from a
  client that knows the random token in the QR code link.
"""

from __future__ import annotations

import asyncio
import contextlib
import io
import json
import logging
import secrets
import threading
import time
from importlib import resources
from pathlib import Path
from typing import Literal

import qrcode
import qrcode.image.svg
import uvicorn
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .protocols import PROTOCOLS, protocol_summary
from .runtime import LiveRuntime
from .timebase import now

log = logging.getLogger(__name__)


def _page(name: str) -> str:
    return resources.files("pramana.web").joinpath(name).read_text(encoding="utf-8")


class FailureRequest(BaseModel):
    sensor: str
    kind: str | None = None  # None switches the sensor's failure off
    params: dict | None = None


class RecordingRequest(BaseModel):
    action: str  # "start" or "stop"
    name: str | None = None


class StepRequest(BaseModel):
    protocol: str
    step: str  # a step id, or "end" / "abort"
    index: int | None = None


class AskRequest(BaseModel):
    question: str


class SpeakRequest(BaseModel):
    text: str


class ListenRequest(BaseModel):
    action: Literal["start", "stop", "cancel"]


APP_DIR = Path(__file__).resolve().parent / "web" / "app"  # built React dashboard (dashboard/)


def create_dashboard_app(runtime: LiveRuntime) -> FastAPI:
    app = FastAPI(title="Pramana dashboard", docs_url=None, redoc_url=None)
    interval = runtime.settings.server.state_interval_s
    if (APP_DIR / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=APP_DIR / "assets"), name="assets")
    if (APP_DIR / "replay").is_dir():  # replays for /?replay=<name> (pramana export-replay)
        app.mount("/replay", StaticFiles(directory=APP_DIR / "replay"), name="replay")

    @app.get("/", response_class=HTMLResponse)
    def dashboard() -> str:
        index = APP_DIR / "index.html"
        if index.exists():
            return index.read_text(encoding="utf-8")
        return _page("dashboard.html")

    @app.get("/classic", response_class=HTMLResponse)
    def classic() -> str:
        """The Day 1 single-page console (kept for debugging)."""
        return _page("dashboard.html")

    @app.get("/api/state")
    def state() -> dict:
        return runtime.snapshot()

    @app.get("/api/history")
    def history() -> list:
        """The last two minutes of sensor health and fact status, for the timeline."""
        return runtime.pipeline.history_points()

    @app.post("/api/ask")
    async def ask(request: AskRequest) -> dict:
        """Answer a question about the scene from the current facts (see pramana.agent)."""
        from .agent import ask as ask_model

        snapshot = runtime.snapshot()
        return await asyncio.to_thread(ask_model, request.question, snapshot)

    @app.post("/api/speak")
    async def speak(request: SpeakRequest) -> Response:
        """An answer spoken by ElevenLabs as MP3 (see pramana.tts); 503 without an API key."""
        from . import tts

        try:
            audio = await asyncio.to_thread(tts.synthesize, request.text)
        except tts.TTSError as exc:
            no_key = "no ElevenLabs API key" in str(exc)
            if not no_key:
                log.warning("spoken answer failed: %s", exc)
            raise HTTPException(503 if no_key else 502, str(exc)) from exc
        return Response(audio, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})

    @app.post("/api/listen")
    async def listen(request: ListenRequest) -> dict:
        """Spoken questions: start listening, then stop and answer (see pramana.voice)."""
        from .agent import ask as ask_model
        from .voice import level_dbfs

        voice = runtime.voice
        if voice is None:
            raise HTTPException(409, "the microphone is switched off (pramana live --no-mic)")
        if request.action == "start":
            voice.start()
            if voice.state == "not loaded":
                threading.Thread(target=voice.load, name="whisper-load", daemon=True).start()
            return {"listening": True}
        audio, listened = voice.stop()
        if request.action == "cancel":
            return {"listening": False}
        started = time.monotonic()
        try:
            question = await asyncio.to_thread(voice.transcribe, audio)
        except RuntimeError as exc:
            raise HTTPException(503, str(exc)) from exc
        heard_s = round(time.monotonic() - started, 2)
        level = round(level_dbfs(audio), 1) if len(audio) else None
        log.info("voice question: %.1f s of audio at %s dBFS -> %r", len(audio) / 16000, level,
                 question)  # fmt: skip
        snapshot = runtime.snapshot()
        if not question:
            mic = snapshot["health"]["microphone"]
            if mic["status"] == "FAILED":
                why = ", ".join(r.replace("_", " ") for r in mic["reasons"]) or "failed"
                answer = (f"My microphone has failed ({why}), so I could not hear your question. "
                          "Please type it instead.")  # fmt: skip
            else:
                answer = "I did not hear a question. Please try again, or type it."
            return {"question": "", "answer": answer, "source": "voice", "heard_s": heard_s,
                    "listened_s": round(listened, 1), "level_dbfs": level}  # fmt: skip
        reply = await asyncio.to_thread(ask_model, question, snapshot)
        return reply | {"question": question, "heard_s": heard_s, "level_dbfs": level}

    @app.get("/api/results")
    def results() -> dict:
        """The latest experiment summary (`pramana evaluate`), if one exists."""
        path = runtime.settings.paths.root / "docs" / "results" / "experiments.json"
        if not path.exists():
            return {"available": False}
        data = json.loads(path.read_text(encoding="utf-8"))
        return {"available": True, "sessions": data.get("sessions"), "summary": data.get("summary"),
                "calibration": data.get("calibration")}  # fmt: skip

    @app.post("/api/failure")
    def failure(request: FailureRequest) -> dict:
        try:
            runtime.set_failure(request.sensor, request.kind, request.params)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"ok": True}

    @app.post("/api/recording")
    def recording(request: RecordingRequest) -> dict:
        try:
            if request.action == "start":
                return {"ok": True, "dir": runtime.start_recording(request.name)}
            if request.action == "stop":
                return {"ok": True, "dir": runtime.stop_recording()}
        except RuntimeError as exc:
            raise HTTPException(409, str(exc)) from exc
        raise HTTPException(400, "action must be 'start' or 'stop'")

    @app.get("/guide", response_class=HTMLResponse)
    def guide() -> str:
        return _page("guide.html")

    @app.get("/api/protocols")
    def protocols() -> dict:
        return protocol_summary()

    @app.post("/api/step")
    def step(request: StepRequest) -> dict:
        """Mark the start of a guided step (with its ground-truth labels) in the recording."""
        if request.protocol not in PROTOCOLS:
            raise HTTPException(400, "unknown protocol")
        all_steps = PROTOCOLS[request.protocol]["steps"]
        steps = {s["id"]: s for s in all_steps}
        if request.step in ("end", "abort"):
            t = runtime.annotate("protocol_" + request.step, protocol=request.protocol)
            runtime.current_step = None
        elif request.step in steps:
            s = steps[request.step]
            t = runtime.annotate(
                "step",
                protocol=request.protocol,
                step=s["id"],
                index=request.index,
                seconds=s["seconds"],
                labels=s["labels"],
            )
            if t is not None:  # shown on the dashboard while the script runs
                runtime.current_step = {
                    "protocol": request.protocol, "id": s["id"], "text": s["text"], "t": t,
                    "seconds": s["seconds"], "number": all_steps.index(s) + 1,
                    "of": len(all_steps),
                }  # fmt: skip
        else:
            raise HTTPException(400, "unknown step")
        if t is None:
            raise HTTPException(409, "not recording")
        return {"ok": True, "t": t}

    @app.get("/phone-qr.svg")
    def phone_qr() -> Response:
        if not runtime.phone_url:
            raise HTTPException(404, "phone page not available")
        image = qrcode.make(runtime.phone_url, image_factory=qrcode.image.svg.SvgPathImage)
        buffer = io.BytesIO()
        image.save(buffer)
        return Response(buffer.getvalue(), media_type="image/svg+xml")

    @app.get("/video.mjpg")
    async def video() -> StreamingResponse:
        async def frames():
            runtime.preview_clients += 1
            try:
                last = None
                while True:
                    data = runtime.preview_jpeg()
                    if data is not None and data is not last:
                        last = data
                        yield (
                            b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                            + str(len(data)).encode()
                            + b"\r\n\r\n"
                            + data
                            + b"\r\n"
                        )
                    await asyncio.sleep(1 / 20)
            finally:
                runtime.preview_clients -= 1

        return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=frame")

    @app.websocket("/ws/state")
    async def state_stream(ws: WebSocket) -> None:
        await ws.accept()
        try:
            while True:
                await ws.send_json(runtime.snapshot())
                await asyncio.sleep(interval)
        except (WebSocketDisconnect, RuntimeError):
            pass

    return app


def create_phone_app(runtime: LiveRuntime, token: str) -> FastAPI:
    app = FastAPI(title="Pramana phone", docs_url=None, redoc_url=None, openapi_url=None)
    hub = runtime.phone

    @app.get("/phone", response_class=HTMLResponse)
    def phone_page() -> str:
        return _page("phone.html")

    @app.websocket("/ws/phone")
    async def phone_stream(ws: WebSocket, k: str = "") -> None:
        await ws.accept()
        if hub is None or not secrets.compare_digest(k, token):
            # Accept, then close with an application code, so the page can tell the user why.
            await ws.close(code=4401, reason="wrong or missing token")
            return
        connection = hub.connect(now())

        async def ping() -> None:
            count = 0
            while True:
                await ws.send_json({"type": "ping", "id": count, "t0": now()})
                count += 1
                await asyncio.sleep(0.5 if count < 10 else 2.0)

        pinger = asyncio.create_task(ping())
        try:
            while True:
                message = await ws.receive_json()
                arrival = now()
                kind = message.get("type")
                if kind == "motion":
                    hub.on_motion(connection, message, arrival)
                elif kind == "pong":
                    hub.on_pong(connection, message["t0"], message["tp"], arrival)
                elif kind == "hello":
                    hub.on_hello(connection, message)
                elif kind == "diag":
                    changed = hub.on_diag(connection, message)
                    if changed is not None:
                        log.info("phone sensor diagnostics: %s", changed)
        except (WebSocketDisconnect, RuntimeError, ValueError, KeyError):
            pass
        finally:
            pinger.cancel()
            hub.disconnect(connection, now())

    return app


class _Server(uvicorn.Server):
    """A uvicorn server that leaves Ctrl+C handling to the caller (two servers share a loop)."""

    @contextlib.contextmanager
    def capture_signals(self):
        yield

    def install_signal_handlers(self) -> None:  # older uvicorn versions
        pass


async def serve(
    runtime: LiveRuntime,
    token: str,
    cert: tuple[str, str] | None,
    phone_port: int | None,
) -> None:
    """Run the dashboard and, if ``phone_port`` is set, the phone page (HTTPS when ``cert``)."""
    cfg = runtime.settings.server
    servers = [
        _Server(
            uvicorn.Config(
                create_dashboard_app(runtime),
                host="127.0.0.1",
                port=cfg.dashboard_port,
                log_level="warning",
            )
        )
    ]
    if runtime.phone is not None and phone_port is not None:
        tls = {"ssl_certfile": cert[0], "ssl_keyfile": cert[1]} if cert else {}
        servers.append(
            _Server(
                uvicorn.Config(
                    create_phone_app(runtime, token),
                    host="0.0.0.0",
                    port=phone_port,
                    log_level="warning",
                    **tls,
                )
            )
        )
    try:
        await asyncio.gather(*(server.serve() for server in servers))
    finally:
        for server in servers:
            server.should_exit = True
