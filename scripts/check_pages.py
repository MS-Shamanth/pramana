"""Syntax-check the JavaScript inside the web pages with Node.js (``node --check``)."""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path

PAGES = Path(__file__).resolve().parents[1] / "src" / "pramana" / "web"


def main() -> int:
    failed = 0
    for page in sorted(PAGES.glob("*.html")):
        scripts = re.findall(r"<script>(.*?)</script>", page.read_text(encoding="utf-8"), re.S)
        for n, code in enumerate(scripts):
            with tempfile.NamedTemporaryFile(
                "w", suffix=".js", delete=False, encoding="utf-8"
            ) as f:
                f.write(code)
                path = f.name
            result = subprocess.run(["node", "--check", path], capture_output=True, text=True)
            Path(path).unlink()
            status = "ok" if result.returncode == 0 else "SYNTAX ERROR"
            print(f"{page.name} script {n}: {status}")
            if result.returncode:
                failed += 1
                print(result.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
