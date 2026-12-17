import base64
import glob
import json
import os
import sys
import time
import urllib.error
import urllib.request

PORT = sys.argv[1] if len(sys.argv) > 1 else "18301"
LABEL = sys.argv[2] if len(sys.argv) > 2 else ("port " + PORT)
BASE = "http://127.0.0.1:%s/v1" % PORT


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


def _req(path, data=None, key=None, timeout=1800):
    hdrs = {"Content-Type": "application/json"} if data is not None else {}
    if key:
        hdrs["Authorization"] = "Bearer " + key
    req = urllib.request.Request(BASE + path, data=data, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def call(path, data=None, timeout=1800):
    try:
        return _req(path, data, _used["k"], timeout)
    except urllib.error.HTTPError as e:
        if e.code != 401:
            return e
    for k in KEYS:
        try:
            r = _req(path, data, k, timeout)
            _used["k"] = k
            return r
        except urllib.error.HTTPError as e:
            if e.code != 401:
                return e
    raise SystemExit("401 and no key works")


ms = call("/models")
MODEL = ms["data"][0]["id"]
img = base64.b64encode(open(r"C:\AI\_vis_test.png", "rb").read()).decode()
ask_text = ("请看这张图片：1) 左上角的方块是什么颜色？2) 右下角的方块是什么颜色？"
            "3) 中间的数字是多少？请按 左/右/数字 简短回答。")
msgs = [{"role": "user", "content": [
    {"type": "text", "text": ask_text},
    {"type": "image_url", "image_url": {"url": "data:image/png;base64," + img}}]}]
payload = {"model": MODEL, "messages": msgs, "max_tokens": 300, "temperature": 0, "stream": False}
for i in (1, 2):
    t0 = time.time()
    r = call("/chat/completions", json.dumps(payload).encode())
    dt = time.time() - t0
    if isinstance(r, urllib.error.HTTPError):
        print("[%s] vis#%d HTTP %s: %s" % (LABEL, i, r.code, r.read()[:200]), flush=True)
        break
    ans = ((r.get("choices") or [{}])[0].get("message", {}) or {}).get("content", "")
    tm = r.get("timings") or {}
    print("[%s] vis#%d %.1fs timings=%s\n  答: %s" % (
        LABEL, i, dt, {k: tm.get(k) for k in ("prompt_n", "predicted_per_second")}, ans.strip()[:200]), flush=True)
