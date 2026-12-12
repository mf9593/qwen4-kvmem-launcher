# -*- coding: utf-8 -*-
"""测 MTP 投机解码的实际加速效果：看 draft 接受率与每步产出 token 数。"""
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
WARMUP = 5
ROUNDS = 4

# 用不会提前收尾的 prompt，保证每次都跑满，样本长度才可比
PROMPT = ("请从 1 开始连续编号，每行格式为 '第N项：这是用于测试解码速度的占位文本'，"
          "一直编号下去，不要总结、不要停止、不要解释。")


def ask(n=192):
    body = json.dumps({
        "model": MODEL,
        "messages": [{"role": "user", "content": PROMPT}],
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


print("预热 %d 轮" % WARMUP)
for i in range(WARMUP):
    t, dt = ask()
    print("  warm %d: %5.1f tok/s  n=%s  %.1fs"
          % (i + 1, t.get("predicted_per_second", 0), t.get("predicted_n"), dt))

print("\n采样 %d 轮" % ROUNDS)
rows = []
for i in range(ROUNDS):
    t, dt = ask()
    dn = t.get("draft_n", 0)
    da = t.get("draft_n_accepted", 0)
    pn = t.get("predicted_n", 0)
    acc = (100.0 * da / dn) if dn else 0.0
    per_step = (pn / dn) if dn else 0.0
    rows.append(t.get("predicted_per_second", 0))
    print("  run %d: %5.1f tok/s  n=%s  draft %d/%d (接受 %.0f%%)  每步 %.2f token  %.1fs"
          % (i + 1, t.get("predicted_per_second", 0), pn, da, dn, acc, per_step, dt))

if rows:
    s = sorted(rows)
    print("\n稳态 decode 中位数: %.1f tok/s   区间 %.1f - %.1f"
          % (s[len(s) // 2], s[0], s[-1]))
    print("距 80 tok/s 还差: %.1f tok/s" % (80 - s[len(s) // 2]))
