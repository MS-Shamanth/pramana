"""Ask a running `pramana live` a few questions and print the answers with their timing.

uv run python scripts/ask_check.py ["question" ...]
"""

from __future__ import annotations

import sys
import time

from live_failure_check import call

QUESTIONS = (
    "Can you see me?",
    "Is anyone talking?",
    "What is happening right now?",
    "Is my phone working?",
)


def main() -> None:
    for question in sys.argv[1:] or QUESTIONS:
        started = time.perf_counter()
        reply = call("/api/ask", {"question": question}, timeout=150)
        print(f"{time.perf_counter() - started:5.1f} s [{reply.get('source')}] {question}")
        print(f"        {reply.get('answer')}")
        for key in ("rejected", "problems", "note"):
            if reply.get(key):
                print(f"        {key}: {reply[key]}")


if __name__ == "__main__":
    main()
