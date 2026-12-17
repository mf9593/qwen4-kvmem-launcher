import json
import os
import sys
import urllib.request
import uuid

PORT = sys.argv[1] if len(sys.argv) > 1 else "18301"
LABEL = sys.argv[2] if len(sys.argv) > 2 else ("port " + PORT)
ONLY = set(sys.argv[3].split(",")) if len(sys.argv) > 3 else None  # e.g. numbers or numbers,code
BASE = "http://127.0.0.1:%s/v1" % PORT

NUM = "从 1 开始，每个数后面加一个逗号，连续输出到 120，不要任何解释、不要换行。"
SYS = "You are a careful systems programmer."
USR = ("Write a lock-free single-producer single-consumer ring buffer in C++20 with cache-line "
       "padding and acquire/release memory ordering, then trace why relaxed loads suffice for "
       "the producer's own tail index.")
SEG = "第 %d 段：这一段是用于填充上下文长度的技术说明，讨论内存带宽、专家缓存命中率与 KV 压缩之间的权衡。"
CTX_BODY = "\n".join(SEG % i for i in range(520))

KEY = ""
if PORT == "18200":
    try:
        KEY = open(os.path.join("C:/AI", "api.key"), encoding="utf-8").read().strip()
    except OSError:
        pass
_h = {"Authorization": "Bearer " + KEY} if KEY else {}
ms = json.loads(urllib.request.urlopen(urllib.request.Request(BASE + "/models", headers=_h), timeout=10).read())
MODEL = ms["data"][0]["id"]


def ask(messages, n):
    payload = {"model": MODEL, "messages": messages, "max_tokens": n,
               "stream": False, "temperature": 0}
    body = json.dumps(payload).encode()
    hdrs = {"Content-Type": "application/json"}
    if PORT == "18200":
        hdrs["Authorization"] = "Bearer " + KEY
    req = urllib.request.Request(BASE + "/chat/completions", data=body, headers=hdrs)
    with urllib.request.urlopen(req, timeout=1800) as r:
        d = json.loads(r.read().decode("utf-8", "replace"))
    return d.get("timings") or {}


def bench(name, msgs, n, warm=3, reps=5):
    for _ in range(warm):
        ask(msgs, 64)
    vals = []
    t = {}
    for _ in range(reps):
        t = ask(msgs, n)
        vals.append(float(t.get("predicted_per_second") or 0))
    vals.sort()
    print("[%s] %-10s decode 中位 %.1f / 最高 %.1f  raw=%s" % (
        LABEL, name, vals[len(vals) // 2], vals[-1], [round(v, 1) for v in vals]), flush=True)
    return vals, t


def want(name):
    return ONLY is None or name in ONLY


print("model:", MODEL, flush=True)
if want("numbers"):
    bench("numbers", [{"role": "user", "content": NUM}], 200)
if want("context16k"):
    # unique prefix every run -> cold prompt (no conversation-cache hit)
    ct = "【编号 %s】\n" % uuid.uuid4().hex[:8] + CTX_BODY + "\n\n请用一句话总结上文主题。"
    tc = ask([{"role": "user", "content": ct}], 200)
    print("[%s] context16k COLD prompt_n=%s prefill %.0f tok/s | decode %.1f tok/s" % (
        LABEL, tc.get("prompt_n"), tc.get("prompt_per_second", 0),
        tc.get("predicted_per_second", 0)), flush=True)
    tw = ask([{"role": "user", "content": ct}], 200)
    print("[%s] context16k WARM prompt_n=%s decode %.1f tok/s" % (
        LABEL, tw.get("prompt_n"), tw.get("predicted_per_second", 0)), flush=True)
if want("code"):
    bench("code", [{"role": "system", "content": SYS}, {"role": "user", "content": USR}], 400)
