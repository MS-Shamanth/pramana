"""Download an Ollama model slowly, so a shared phone hotspot stays usable.

`ollama pull` downloads with many parallel connections and fills a slow link. This script fetches
the same files from the Ollama registry one at a time at a capped rate, resumes after
interruptions, checks every file's SHA-256, and stores them where Ollama looks for them.
    uv run python scripts/fetch_ollama_model.py gemma4 e2b 500     (name, tag, KB per second)
Afterwards `ollama list` shows the model.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

REGISTRY = "https://registry.ollama.ai"
MANIFEST_TYPE = "application/vnd.docker.distribution.manifest.v2+json"


def models_dir() -> Path:
    return Path(os.environ.get("OLLAMA_MODELS") or Path.home() / ".ollama" / "models")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(1 << 20):
            h.update(block)
    return h.hexdigest()


def fetch_blob(name: str, digest: str, size: int, target: Path, rate: float) -> None:
    partial = target.with_name(target.name + "-pramana-partial")
    while True:
        start = partial.stat().st_size if partial.exists() else 0
        if start >= size:
            break
        request = urllib.request.Request(
            f"{REGISTRY}/v2/library/{name}/blobs/{digest}", headers={"Range": f"bytes={start}-"}
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                mode = "ab" if response.status == 206 else "wb"  # no range support: start over
                got, began = 0, time.monotonic()
                with open(partial, mode) as f:
                    while chunk := response.read(64 * 1024):
                        f.write(chunk)
                        got += len(chunk)
                        ahead = got / rate - (time.monotonic() - began)
                        if ahead > 0:
                            time.sleep(ahead)  # keep to the rate limit
                        done = (start if mode == "ab" else 0) + got
                        if got % (16 << 20) < len(chunk):
                            print(f"  {digest[7:19]}  {done / 1e9:6.2f} / {size / 1e9:.2f} GB",
                                  flush=True)  # fmt: skip
        except OSError as exc:
            print(f"  interrupted ({exc}); resuming in 10 s", flush=True)
            time.sleep(10)
    if sha256(partial) != digest.split(":", 1)[1]:
        partial.unlink()
        raise SystemExit(f"checksum mismatch for {digest}; deleted, run again")
    partial.replace(target)


def main(name: str = "gemma4", tag: str = "e2b", kb_per_s: float = 500) -> None:
    root = models_dir()
    request = urllib.request.Request(
        f"{REGISTRY}/v2/library/{name}/manifests/{tag}", headers={"Accept": MANIFEST_TYPE}
    )
    raw = urllib.request.urlopen(request, timeout=60).read()
    manifest = json.loads(raw)
    layers = [manifest["config"], *manifest["layers"]]
    total = sum(layer["size"] for layer in layers)
    print(
        f"{name}:{tag}: {len(layers)} files, {total / 1e9:.2f} GB at {kb_per_s:.0f} KB/s",
        flush=True,
    )
    (root / "blobs").mkdir(parents=True, exist_ok=True)
    for layer in layers:
        target = root / "blobs" / layer["digest"].replace(":", "-")
        if target.exists() and target.stat().st_size == layer["size"]:
            if sha256(target) == layer["digest"].split(":", 1)[1]:
                print(f"  {layer['digest'][7:19]}  already complete", flush=True)
                continue
            print(f"  {layer['digest'][7:19]}  damaged copy, downloading again", flush=True)
            target.unlink()
        fetch_blob(name, layer["digest"], layer["size"], target, kb_per_s * 1024)
    manifest_path = root / "manifests" / "registry.ollama.ai" / "library" / name / tag
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_bytes(raw)
    print(f"done: {name}:{tag} is ready for Ollama", flush=True)


if __name__ == "__main__":
    args = sys.argv[1:]
    main(*(args[:2]), *(float(a) for a in args[2:3]))
