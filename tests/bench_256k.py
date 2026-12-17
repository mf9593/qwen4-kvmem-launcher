import glob
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid

PORT = sys.argv[1] if len(sys.argv) > 1 else "18301"
LABEL = sys.argv[2] if len(sys.argv) > 2 else ("port " + PORT)
SEGS = int(sys.argv[3]) if len(sys.argv) > 3 else 7800      # ~248K tokens
MAXTOK = int(sys.argv[4]) if len(sys.argv) > 4 else 64
BASE = "http://127.0.0.1:%s/v1" % PORT

SEG = "第 %d 段：这一段是用于填充上下文长度的技术说明，讨论内存带宽、专家缓存命中率与 KV 压缩之间的权衡。"


def _keys():
    out = []
    if PORT == "18200":
        env = os.environ.get("KVMEM_API_KEY", "").strip()
        if env:
            out.append(env)
        try:
            out.append(open(os.path.join("C:/AI", "api.key"), encoding="utf-8").read().strip())
        except OSError:
            pass
    if PORT == "18301":
        env = os.environ.get("STRATA_API_KEY", "").strip()
        if env:
            out.append(env)
        base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Strata", "launch")
        for p in glob.glob(os.path.join(base, "*.json")):
            try:
                k = json.load(open(p, encoding="utf-8")).get("api_key")
                if isinstance(k, str) and k:
                    out.append(k)
            except Exception:
                pass
    return list(dict.fromkeys(k for k in out if k))


KEYS = _keys()
_used = {"k": None}


def _req(path, data=None, key=None):
    hdrs = {"Content-Type": "application/json"} if data is not None else {}
    if key:
        hdrs["Authorization"] = "Bearer " + key
    req = urllib.request.Request(BASE + path, data=data, headers=hdrs)
    with urllib.request.urlopen(req, timeout=3600) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def call(path, data=None):
    try:
        return _req(path, data, _used["k"])
    except urllib.error.HTTPError as e:
        if e.code != 401:
            raise
    for k in KEYS:
        try:
            r = _req(path, data, k)
            _used["k"] = k
            return r
        except urllib.error.HTTPError as e:
            if e.code != 401:
                raise
    raise SystemExit("401 and no key works for port %s" % PORT)


ms = call("/models")
MODEL = ms["data"][0]["id"]
text = "【编号 %s】\n" % uuid.uuid4().hex[:8] + "\n".join(SEG % i for i in range(SEGS)) + "\n\n请用一句话总结上文主题。"
payload = {"model": MODEL, "messages": [{"role": "user", "content": text}],
           "max_tokens": MAXTOK, "stream": False, "temperature": 0}
t0 = time.time()
d = call("/chat/completions", json.dumps(payload).encode())
wall = time.time() - t0
tm = d.get("timings") or {}
print("[%s] 256k-test prompt_n=%s prefill %s tok/s | decode %s tok/s | max_tokens=%s wall=%.1fs" % (
    LABEL, tm.get("prompt_n"), round(tm.get("prompt_per_second", 0)), round(tm.get("predicted_per_second", 0)),
    MAXTOK, wall), flush=True)
