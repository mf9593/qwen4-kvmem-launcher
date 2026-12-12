# -*- coding: utf-8 -*-
"""探测 KVMem 多模态请求对 content 结构的要求（只读探测，不改任何文件）"""
import base64
import json
import os
import struct
import sys
import time
import urllib.request
import zlib

# ---------------------------------------------------------------------------
# Connection settings.  Nothing secret is hard-coded: the key is read from the
# environment first, then from an api.key file next to the launcher.
# ---------------------------------------------------------------------------
BASE = os.environ.get("KVMEM_BASE", "http://127.0.0.1:18200").rstrip("/")
URL = BASE + "/v1/chat/completions"
MODEL = os.environ.get("KVMEM_MODEL", "Qwen4-35B-A3B")


def _load_key():
    key = os.environ.get("KVMEM_API_KEY", "").strip()
    if key:
        return key
    path = os.environ.get("KVMEM_KEY_FILE") or os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "api.key")
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


KEY = _load_key()

URL = BASE + "/v1/chat/completions"

MODEL = os.environ.get("KVMEM_MODEL", "Qwen4-35B-A3B")
def tiny_png(w=8, h=8):
    """生成一张合法的 8x8 纯色 RGB PNG（不依赖 PIL）。"""
    raw = b""
    for _ in range(h):
        raw += b"\x00" + b"\x40\x80\xc0" * w

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b""))


B64 = base64.b64encode(tiny_png()).decode()
IMG = {"type": "image_url", "image_url": {"url": "data:image/png;base64," + B64}}

CASES = [
    ("A 纯图无文字", [{"type": "text", "text": ""}, IMG], "空 text part + 图"),
    ("B 只有图片对象", [IMG], "完全没有任何 text part"),
    ("C 图 + 正常文字", [IMG, {"type": "text", "text": "这张图是什么颜色？用一个词回答。"}], "有非空文字"),
]


def post(content, max_tokens=16):
    body = json.dumps({
        "model": MODEL,
        "messages": [{"role": "user", "content": content}],
        "max_tokens": max_tokens,
        "stream": False,
    }).encode()
    req = urllib.request.Request(URL, data=body, method="POST", headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer " + KEY,
    })
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            return r.status, r.read().decode("utf-8", "replace"), time.time() - t0
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), time.time() - t0
    except Exception as e:
        return -1, repr(e), time.time() - t0


only = sys.argv[1] if len(sys.argv) > 1 else ""
for name, content, note in CASES:
    if only and only.upper() not in name.upper():
        continue
    code, text, dt = post(content)
    print("=" * 70)
    print("%s  (%s)" % (name, note))
    print("HTTP %s  耗时 %.2fs" % (code, dt))
    shown = text if len(text) <= 700 else text[:700] + " ...<截断>"
    print(shown)
    print()
