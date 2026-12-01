"""Act as an MCP client: start `pramana mcp` over stdio, list its tools and call each one.

Needs a running `pramana live`.
    uv run python scripts/mcp_check.py
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
CALLS = {
    "sensor_health": {},
    "describe_scene": {},
    "explain_fact": {"name": "at the desk"},
    "recent_recoveries": {},
    "recent_changes": {"seconds": 60},
}


def text_of(result) -> str:
    parts = [getattr(c, "text", str(c)) for c in result.content]
    return " ".join(parts)


async def main() -> int:
    params = StdioServerParameters(command=sys.executable, args=["-m", "pramana", "mcp"], cwd=ROOT)
    async with stdio_client(params) as streams:
        read, write = streams[0], streams[1]
        async with ClientSession(read, write) as session:
            info = await session.initialize()
            print(f"server: {info.server_info.name}  protocol {info.protocol_version}")
            tools = (await session.list_tools()).tools
            for tool in tools:
                read_only = tool.annotations.read_only_hint if tool.annotations else None
                print(f"  tool {tool.name}  read-only={read_only}: {tool.description}")
            for name, args in CALLS.items():
                result = await session.call_tool(name, args)
                body = text_of(result)
                try:
                    body = json.dumps(json.loads(body))
                except (json.JSONDecodeError, TypeError):
                    pass
                print(f"\n{name}({args}) error={result.is_error}:\n  {body[:600]}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
