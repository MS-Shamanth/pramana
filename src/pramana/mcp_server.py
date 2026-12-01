"""MCP server: lets AI assistants ask Pramana what is happening (P1 feature).

It runs as a separate process (``pramana mcp``) speaking the Model Context Protocol over stdio, and
reads the state of a running ``pramana live`` from its local HTTP API. All tools are read-only:
an assistant can ask about the scene, but cannot change sensors, failures or recordings.

Example client configuration (for any MCP client that launches stdio servers)::

    {"mcpServers": {"pramana": {"command": "uv", "args": ["run", "pramana", "mcp"],
                                "cwd": "<path to this repository>"}}}
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

DASHBOARD = "http://127.0.0.1:8000"


def _state() -> dict:
    try:
        with urllib.request.urlopen(f"{DASHBOARD}/api/state", timeout=5) as response:
            return json.loads(response.read())
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError("Pramana is not running (start it with `uv run pramana live`).") from exc


def describe_scene() -> dict:
    """Every fact Pramana currently holds, with how it is known."""
    s = _state()
    return {
        "time_s": round(s["t"], 1),
        "facts": [
            {
                "fact": f["title"],
                "value": f["value"],
                "status": f["status"],
                "probability": f["probability"],
                "interval": f["interval"],
                "statement": f["statement"],
                "evidence": [f"{e['sensor']}: {e['text']}" for e in f["evidence"]],
                "unavailable": f["unavailable"],
            }
            for f in s["scene"]["facts"]
        ],
        "note": "observed = seen now by a healthy direct sensor; inferred = only indirect "
        "evidence; remembered = last known, fading; unknown = not enough evidence.",
    }


def sensor_health() -> dict:
    """Health of the camera, microphone and phone, with reasons."""
    s = _state()
    return {
        name: {"status": h["status"], "reasons": h["reasons"], "since_s": round(h["since"], 1)}
        for name, h in s["health"].items()
    }


def explain_fact(name: str) -> dict:
    """Why Pramana believes one fact: evidence, missing sensors and its statement."""
    s = _state()
    wanted = name.strip().lower().replace(" ", "_")
    for f in s["scene"]["facts"]:
        if wanted in (f["key"], f["title"].lower().replace(" ", "_")):
            return f
    return {"error": f"unknown fact {name!r}", "facts": [f["key"] for f in s["scene"]["facts"]]}


def recent_recoveries() -> list[dict]:
    """What was checked when a failed sensor came back: confirmed or contradicted."""
    return _state()["scene"].get("revalidations", [])


def main() -> None:
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:  # optional dependency
        raise SystemExit("Install the MCP SDK first: uv add mcp") from exc

    server = FastMCP("pramana")
    for tool in (describe_scene, sensor_health, explain_fact, recent_recoveries):
        server.tool()(tool)
    server.run()


if __name__ == "__main__":
    main()
