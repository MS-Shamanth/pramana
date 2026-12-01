"""Spoken answers for Ask Pramana through ElevenLabs text to speech.

Only the text of an answer is sent to ElevenLabs, never camera images or microphone audio.
The API key stays on the laptop: it is read from the ELEVENLABS_API_KEY environment variable or
from a `.env` file in the project folder (which git ignores), and the browser never sees it.
Without a key, the dashboard falls back to the browser's own voice.

Settings (environment or `.env`):
    ELEVENLABS_API_KEY    required for ElevenLabs
    ELEVENLABS_VOICE_ID   optional, defaults to a calm, clear voice
    ELEVENLABS_MODEL_ID   optional, defaults to eleven_flash_v2_5 (lowest latency)
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

from .config import ROOT

API = "https://api.elevenlabs.io/v1/text-to-speech"
DEFAULT_VOICE = "JBFqnCBsd6RMkjVDRZzb"  # "George" from the ElevenLabs voice library
DEFAULT_MODEL = "eleven_flash_v2_5"
MAX_CHARS = 600  # answers are at most a few sentences
VOICE_SETTINGS = {"stability": 0.55, "similarity_boost": 0.8, "style": 0.0,
                  "use_speaker_boost": True, "speed": 1.0}  # fmt: skip


class TTSError(RuntimeError):
    pass


def _dotenv(path: Path) -> dict[str, str]:
    """KEY=value lines from a .env file (comments and blank lines ignored)."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def settings(env_file: Path | None = None) -> dict[str, str | None]:
    """The key, voice and model, from the environment first and then the .env file."""
    file = _dotenv(env_file or ROOT / ".env")

    def get(name: str) -> str | None:
        return os.environ.get(name) or file.get(name) or None

    return {
        "key": get("ELEVENLABS_API_KEY"),
        "voice": get("ELEVENLABS_VOICE_ID") or DEFAULT_VOICE,
        "model": get("ELEVENLABS_MODEL_ID") or DEFAULT_MODEL,
    }


def info(env_file: Path | None = None) -> dict:
    """What the dashboard shows: which voice speaks answers (never the key)."""
    s = settings(env_file)
    return {"provider": "elevenlabs" if s["key"] else "browser", "model": s["model"]}


def synthesize(text: str, env_file: Path | None = None, timeout_s: float = 20.0) -> bytes:
    """MP3 audio of `text` spoken by the configured ElevenLabs voice."""
    s = settings(env_file)
    if not s["key"]:
        raise TTSError("no ElevenLabs API key: set ELEVENLABS_API_KEY in .env")
    text = " ".join(text.split())[:MAX_CHARS]
    if not text:
        raise TTSError("nothing to say")
    request = urllib.request.Request(
        f"{API}/{s['voice']}?output_format=mp3_44100_128",
        data=json.dumps(
            {"text": text, "model_id": s["model"], "voice_settings": VOICE_SETTINGS}
        ).encode(),  # fmt: skip
        method="POST",
        headers={
            "xi-api-key": s["key"],
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        },  # fmt: skip
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        try:  # ElevenLabs explains the problem in detail.message (quota, bad key, voice)
            detail = json.loads(detail)["detail"]["message"]
        except (ValueError, KeyError, TypeError):
            pass
        raise TTSError(f"ElevenLabs said {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise TTSError(f"could not reach ElevenLabs ({type(exc).__name__})") from exc
