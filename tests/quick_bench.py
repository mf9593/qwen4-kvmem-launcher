# -*- coding: utf-8 -*-
"""短平快基准：先预热丢弃爬坡轮，再采样，避免把冷启动当成稳态。"""
import json
import os
import time
import urllib.request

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
WARMUP = 6
ROUNDS = 3


def ask(n=128):
    body = json.dumps({
        "model": MODEL,
        "messages": [{"role": "user", "content": "连续输出数字，从1开始，用逗号分隔，不要任何解释。"}],
        "max_tokens": n,
        "stream": False,
        "reasoning_effort": "none",
    }).encode()
    req = urllib.request.Request(URL, data=body, method="POST", headers={
        "Content-Type": "application/json", "Authorization": "Bearer " + KEY})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=300) as r:
        d = json.loads(r.read().decode("utf-8", "replace"))
    return d.get("timings", {}), time.time() - t0


print("预热 %d 轮（结果丢弃，只为让 decode 进入稳态）" % WARMUP)
for i in range(WARMUP):
    t, dt = ask()
    print("  warm %d: %5.1f tok/s  n=%s  %.1fs"
          % (i + 1, t.get("predicted_per_second", 0), t.get("predicted_n"), dt))

print("\n采样 %d 轮" % ROUNDS)
vals = []
for i in range(ROUNDS):
    t, dt = ask()
    v = t.get("predicted_per_second", 0)
    vals.append(v)
    print("  run  %d: %5.1f tok/s  prefill %5.1f tok/s  n=%s  %.1fs"
          % (i + 1, v, t.get("prompt_per_second", 0), t.get("predicted_n"), dt))

if vals:
    print("\n稳态 decode: 中位数 %.1f tok/s   (%.1f / %.1f / %.1f)"
          % (sorted(vals)[len(vals) // 2], vals[0], vals[len(vals) // 2], vals[-1]))
