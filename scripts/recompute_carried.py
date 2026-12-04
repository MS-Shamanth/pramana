"""Rebuild a session's cached perception records after a change to the carried detector only.

    uv run python scripts/recompute_carried.py <cache-in.jsonl> <cache-out.jsonl>

The carried flag depends only on the motion features of each window, which the cache already
holds, so running the detector over them gives what a full replay would (without re-running
YOLO and AST on the video and audio).
"""

from __future__ import annotations

import json
import sys

from pramana.config import MotionConfig
from pramana.perception.motion import CarriedDetector


def main() -> int:
    source, target = sys.argv[1], sys.argv[2]
    detector = CarriedDetector(MotionConfig().carried_history_s)
    changed = 0
    with open(source, encoding="utf-8") as f, open(target, "w", encoding="utf-8") as out:
        for line in f:
            r = json.loads(line)
            if r.get("k") == "m":
                carried = detector.update(r["t"], r)
                changed += carried != r.get("carried")
                r["carried"] = carried
            out.write(json.dumps(r, separators=(",", ":")) + "\n")
    print(f"{target}: carried changed in {changed} motion windows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
