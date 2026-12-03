"""Recovery checks on recorded sessions: Pramana against keeping the failed sensor's last reading.

    uv run python scripts/recovery_scoreboard.py [session ...]

Each sensor in turn fails for 20 s, then works for 25 s, again and again through the labelled
part of a session. Every time it comes back, the scene engine compares what it believed during
the outage with what the returning sensor sees (the same check the dashboard shows), and does the
same for the value the sensor last observed before failing. Uses the starting rules (no trained
models), which were fixed before the held-out sessions s2 and s3 were recorded.
"""

from __future__ import annotations

import sys

from pramana.config import Settings
from pramana.learn.dataset import step_intervals
from pramana.learn.pipeline import clean_records, guided_sessions
from pramana.recording import SessionReader
from pramana.scene import SceneEngine
from pramana.types import Status

KIND = {"camera": "v", "microphone": "a", "phone": "m"}
DOWN_S, UP_S, DETECT_S = 20.0, 25.0, 0.25


def outages(events: list[dict], sensor_offset: float) -> list[tuple[float, float]]:
    intervals = step_intervals(events)
    start = min(s for s, _, _, _ in intervals) + 10.0 + sensor_offset
    end = max(e for _, e, _, _ in intervals)
    out, t = [], start
    while t + DOWN_S < end:
        out.append((t, t + DOWN_S))
        t += DOWN_S + UP_S
    return out


def run(records: list[dict], end: float, sensor: str, windows) -> dict:
    def down(t: float) -> bool:
        return any(a <= t < b for a, b in windows)

    stream = sorted((r for r in records if r.get("k") in KIND.values()), key=lambda r: r["t"])
    stream = [r for r in stream if not (r["k"] == KIND[sensor] and down(r["t"]))]
    engine, i, t = SceneEngine(), 0, 0.5
    while t <= end:
        while i < len(stream) and stream[i]["t"] <= t:
            engine.add(stream[i])
            i += 1
        failed = any(a + DETECT_S <= t < b for a, b in windows)
        health = {s: Status.OK for s in KIND}
        if failed:
            health[sensor] = Status.FAILED
        engine.update(t, health)
        t = round(t + 0.5, 6)
    return engine.scoreboard


def main() -> int:
    settings = Settings()
    names = sys.argv[1:]
    paths = [settings.paths.sessions / n for n in names] if names else guided_sessions(settings)
    total = {"pramana": {"right": 0, "wrong": 0, "cannot_tell": 0},
             "last_reading": {"right": 0, "wrong": 0},
             "changed": {"caught": 0, "missed": 0, "cannot_tell": 0}}  # fmt: skip
    print(
        f"{'session':<22}{'sensor':<12}{'outages':>8}  Pramana right/wrong/cannot tell"
        "   last reading right/wrong"
    )
    for path in paths:
        events = SessionReader(path).events()
        records = clean_records(path, settings)
        end = max(r["t"] for r in records)
        for k, sensor in enumerate(KIND):
            windows = outages(events, sensor_offset=k * 7.0)
            board = run(records, end, sensor, windows)
            p, b = board["pramana"], board["last_reading"]
            for side in total:
                for key in total[side]:
                    total[side][key] += board[side][key]
            print(
                f"{path.name[-18:]:<22}{sensor:<12}{len(windows):>8}  "
                f"{p['right']:>5} {p['wrong']:>5} {p['cannot_tell']:>5}"
                f"                 {b['right']:>5} {b['wrong']:>5}"
            )
    p, b = total["pramana"], total["last_reading"]
    print(
        f"\nPramana: {p['right']} right, {p['wrong']} wrong, {p['cannot_tell']} cannot tell. "
        f"Keeping the last reading: {b['right']} right, {b['wrong']} wrong."
    )
    c = total["changed"]
    print(
        f"Where the world changed while the sensor was off: Pramana caught {c['caught']}, "
        f"missed {c['missed']}, said cannot tell {c['cannot_tell']}; the last reading was "
        "wrong every time."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
