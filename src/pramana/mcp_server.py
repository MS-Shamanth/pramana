"""MCP server: lets AI assistants ask Pramana what is happening (P1 feature).

It runs as a separate process (``pramana mcp``) speaking the Model Context Protocol over stdio
(MCP Python SDK 2.x), and reads the state of a running ``pramana live`` from its local HTTP API.
All tools are read-only: an assistant can ask about the scene, but cannot change sensors,
failures or recordings.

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


def summarise_changes(points: list[dict], seconds: float) -> list[str]:
    """Sensor-health and fact-status changes in a list of timeline points, oldest first."""
    if not points:
        return []
    points = [p for p in points if p["t"] >= points[-1]["t"] - seconds]
    changes, last = [], None
    for p in points:
        if last is not None:
            for sensor, status in p["health"].items():
                if status != last["health"].get(sensor):
                    changes.append(f"{p['t']:.1f} s: {sensor} {last['health'].get(sensor)} -> "
                                   f"{status}")  # fmt: skip
            for key, fact in p["facts"].items():
                before = last["facts"].get(key)
                if before and (fact["status"], fact["value"]) != (
                    before["status"],
                    before["value"],
                ):
                    changes.append(f"{p['t']:.1f} s: {key} {before['value']} ({before['status']})"
                                   f" -> {fact['value']} ({fact['status']})")  # fmt: skip
        last = p
    return changes


def recent_changes(seconds: float = 60.0) -> dict:
    """What changed in the last seconds (up to 120): sensor health and how each fact was known."""
    try:
        with urllib.request.urlopen(f"{DASHBOARD}/api/history", timeout=5) as response:
            points = json.loads(response.read())
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError("Pramana is not running (start it with `uv run pramana live`).") from exc
    seconds = max(1.0, min(float(seconds), 120.0))
    now_s = points[-1]["t"] if points else None
    return {"now_s": now_s, "seconds": seconds, "changes": summarise_changes(points, seconds)}


TOOLS = (describe_scene, sensor_health, explain_fact, recent_recoveries, recent_changes)


def main() -> None:
    from mcp.server.mcpserver import MCPServer
    from mcp.types import ToolAnnotations

    server = MCPServer(
        "pramana",
        instructions="Pramana watches a desk through a camera, a microphone and a phone. Every "
        "fact says how it is known (observed, inferred, remembered or unknown); report that "
        "status instead of presenting inferences as observations. All tools are read-only.",
    )
    for tool in TOOLS:
        server.add_tool(tool, annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
    server.run()


if __name__ == "__main__":
    main()
