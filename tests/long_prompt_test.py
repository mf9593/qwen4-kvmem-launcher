# -*- coding: utf-8 -*-
"""验证共享池：发一个超过旧预算（40960）的长 prompt，看是否被完整接收。
旧行为下 KV 只保 40960，超出部分会被压缩；pool=196608 应能完整容纳。"""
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
# 中文约 1 字 1 token；45000 字左右可稳定超过 40960
UNIT = "这是用于测试长上下文共享池的一段填充文本，内容本身没有实际意义。"
REPEAT = 10000         # 24 字 x 10000 ≈ 240000 字 ≈ 170000 token，上次把内存打到 97% 的那一档
filler = UNIT * REPEAT
prompt = filler + "\n\n上面这段文字反复出现，请只回复三个字：已收到"

print("填充文本约 %d 字，完整 prompt 约 %d 字符" % (len(filler), len(prompt)))
print("旧配置 KV 只保 40960 token，超出会被压缩；现在共享池是 196608。\n")

body = json.dumps({
    "model": MODEL,
    "messages": [{"role": "user", "content": prompt}],
    "max_tokens": 16,
    "stream": False,
    "reasoning_effort": "none",
}).encode()

req = urllib.request.Request(URL, data=body, method="POST", headers={
    "Content-Type": "application/json", "Authorization": "Bearer " + KEY})

t0 = time.time()
try:
    with urllib.request.urlopen(req, timeout=900) as r:
        d = json.loads(r.read().decode("utf-8", "replace"))
    dt = time.time() - t0
    u = d.get("usage", {})
    t = d.get("timings", {})
    msg = d.get("choices", [{}])[0].get("message", {})
    print("HTTP 200   总耗时 %.1f s" % dt)
    print("prompt_tokens        = %s" % u.get("prompt_tokens"))
    print("timings.prompt_n     = %s" % t.get("prompt_n"))
    print("prefill 速度         = %.1f tok/s" % t.get("prompt_per_second", 0))
    print("completion_tokens    = %s" % u.get("completion_tokens"))
    print("回答                 = %r" % (msg.get("content") or msg.get("reasoning_content"))[:120])
    pn = t.get("prompt_n") or 0
    print()
    if pn > 40960:
        print("[OK] 实际送入 %d token，超过旧预算 40960 → 共享池已把长输入完整接住" % pn)
    else:
        print("[!] 只送入 %d token，未超过旧预算，本次结果说明不了池子是否生效" % pn)
except urllib.error.HTTPError as e:
    print("HTTP %s   耗时 %.1f s" % (e.code, time.time() - t0))
    print(e.read().decode("utf-8", "replace")[:800])
except Exception as e:
    print("失败: %r   耗时 %.1f s" % (e, time.time() - t0))
