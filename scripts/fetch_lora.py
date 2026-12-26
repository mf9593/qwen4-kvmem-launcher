#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Download only the small OpenCode LoRA adapter (13.14 MiB) and verify its SHA-256.

No base model is downloaded by this script.

Usage:
  python scripts/fetch_lora.py [OUT_DIR]
  python scripts/fetch_lora.py OUT_DIR --url https://mirror.example/.../lora.gguf
"""
import argparse
import hashlib
import os
import sys
import urllib.request

DEFAULT_NAME = "Qwen4-35B-A3B-opencode-adapted-lora-F16.gguf"
DEFAULT_URL = (
    "https://huggingface.co/harness-hub/Qwen4-35B-A3B-opencode-adapted/"
    "resolve/main/" + DEFAULT_NAME
)
EXPECTED_SIZE = 13_768_288
EXPECTED_SHA256 = "6010d95f5b70d9715f9abea5edad642f5148fa489263f83919629a8c21574a7e"


def main():
    ap = argparse.ArgumentParser(description="Fetch the 13.1 MiB OpenCode LoRA GGUF (never a base model).")
    ap.add_argument("out_dir", nargs="?", default="adapters_downloaded", help="Directory to save the LoRA GGUF")
    ap.add_argument("--url", default=DEFAULT_URL, help="Override download URL (e.g. a mirror URL)")
    a = ap.parse_args()

    os.makedirs(a.out_dir, exist_ok=True)
    dst = os.path.join(a.out_dir, DEFAULT_NAME)

    def verify(path):
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for blk in iter(lambda: f.read(4 * 1024 * 1024), b""):
                h.update(blk)
        return os.path.getsize(path) == EXPECTED_SIZE and h.hexdigest() == EXPECTED_SHA256

    if os.path.exists(dst) and verify(dst):
        print("Already present and SHA-256 verified:", os.path.abspath(dst))
        return 0

    print("Downloading LoRA only (13.1 MiB):", a.url)
    req = urllib.request.Request(a.url, headers={"User-Agent": "qwen4-lora-fetch/1.0"})
    tmp = dst + ".part"
    try:
        with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
            while True:
                chunk = r.read(4 * 1024 * 1024)
                if not chunk:
                    break
                f.write(chunk)
    except Exception as e:
        print("Download failed:", repr(e), file=sys.stderr)
        print("You can download the file manually via browser/mirror and place it at:\n  " + os.path.abspath(dst), file=sys.stderr)
        print("Expected SHA256:", EXPECTED_SHA256, file=sys.stderr)
        return 1

    if not verify(tmp):
        print("SHA-256 or size mismatch after download; file kept at " + tmp + " for inspection", file=sys.stderr)
        return 2
    os.replace(tmp, dst)
    print("OK, SHA-256 verified:", os.path.abspath(dst))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
