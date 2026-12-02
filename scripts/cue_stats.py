"""Per step of a guided session: the distribution of the cues the starting evidence rules use.

Used on Day 2 to check the rules against the first real session (s1).
    uv run python scripts/cue_stats.py [session]
"""

from __future__ import annotations

import sys

import numpy as np

from pramana.config import Settings
from pramana.learn.dataset import step_intervals
from pramana.learn.pipeline import clean_records
from pramana.protocols import GUARD_S
from pramana.recording import SessionReader


def q(values) -> str:
    v = np.array([x for x in values if x is not None], dtype=float)
    if not len(v):
        return f"{'-':>17}"
    a, b, c = np.percentile(v, [25, 50, 75])
    return f"{a:5.2f} {b:5.2f} {c:5.2f}"


def main() -> int:
    settings = Settings()
    name = sys.argv[1] if len(sys.argv) > 1 else "20261201-210819-s1"
    path = settings.paths.sessions / name
    events = SessionReader(path).events()
    records = clean_records(path, settings)
    vis = [r for r in records if r.get("k") == "v"]
    aud = [r for r in records if r.get("k") == "a"]
    print("quartiles (25th, median, 75th) per step, after the guard\n")
    print(f"{'step':<13}{'camera motion':>18}{'typing sound':>18}{'clicking':>18}{'speech':>18}")
    for start, stop, step, _ in step_intervals(events):
        a, b = start + GUARD_S, stop
        v = [r for r in vis if a <= r["t"] < b and r.get("primary") is not None]
        s = [r for r in aud if a <= r["t"] < b]
        print(f"{step:<13}{q(r.get('motion') for r in v):>18}"
              f"{q(r['groups'].get('typing') for r in s):>18}"
              f"{q(r['groups'].get('clicking') for r in s):>18}"
              f"{q(r['groups'].get('speech') for r in s):>18}")  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
