# -*- coding: utf-8 -*-
"""当前配置的全功能回归：逐项验证接口是否正常，不修改任何配置。"""
import base64
import json
import os
import struct
import time
import urllib.error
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


MODEL = os.environ.get("KVMEM_MODEL", "Qwen4-35B-A3B")
results = []


def rec(name, ok, detail):
    results.append((name, ok, detail))
    print("  [%s] %-22s %s" % ("OK" if ok else "!!", name, detail))


def http(path, body=None, key=KEY, method=None, timeout=180):
    url = BASE + path
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(url, data=data, headers=headers,
                                 method=method or ("POST" if data else "GET"))
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace"), time.time() - t0
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), time.time() - t0
    except Exception as e:
        return -1, repr(e), time.time() - t0


def chat(payload, **kw):
    body = {"model": MODEL, "stream": False, "max_tokens": 32}
    body.update(payload)
    return http("/v1/chat/completions", body, **kw)


def tiny_png(w=8, h=8):
    raw = b"".join(b"\x00" + b"\x40\x80\xc0" * w for _ in range(h))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


print("=" * 66)
print("1. 服务存活")
c, t, dt = http("/health", key=None)
rec("health", c == 200, "HTTP %s  %.0f ms" % (c, dt * 1000))

print("2. 模型列表")
c, t, dt = http("/v1/models")
ok = c == 200 and MODEL in t
rec("/v1/models", ok, "HTTP %s  %s" % (c, "含 " + MODEL if ok else t[:80]))

print("3. 普通对话")
c, t, dt = chat({"messages": [{"role": "user", "content": "只回复两个字：正常"}]})
ok = c == 200 and '"choices"' in t
rec("chat 非流式", ok, "HTTP %s  %.1f s" % (c, dt))
if ok:
    d = json.loads(t)
    tm = d.get("timings", {})
    print("        decode %.1f tok/s  prefill %.1f tok/s"
          % (tm.get("predicted_per_second", 0), tm.get("prompt_per_second", 0)))

print("4. 流式输出")
c, t, dt = http("/v1/chat/completions",
                {"model": MODEL, "stream": True, "max_tokens": 24,
                 "messages": [{"role": "user", "content": "数到五"}]})
chunks = t.count("data: ")
ok = c == 200 and chunks > 1 and "[DONE]" in t
rec("chat 流式", ok, "HTTP %s  %d 个 chunk  %.1f s" % (c, chunks, dt))

print("5. 看图")
b64 = base64.b64encode(tiny_png()).decode()
img = {"type": "image_url", "image_url": {"url": "data:image/png;base64," + b64}}
c, t, dt = chat({"messages": [{"role": "user", "content": [
    img, {"type": "text", "text": "这张图什么颜色？"}]}]})
ok = c == 200 and '"choices"' in t
rec("看图", ok, "HTTP %s  %.1f s" % (c, dt))

print("6. 工具调用")
tools = [{"type": "function", "function": {
    "name": "get_weather", "description": "查天气",
    "parameters": {"type": "object", "properties": {"city": {"type": "string"}},
                   "required": ["city"]}}}]
c, t, dt = chat({"messages": [{"role": "user", "content": "北京天气怎么样？用工具查"}],
                 "tools": tools}, timeout=180)
ok = c == 200
has_call = "tool_calls" in t
rec("tools 定义", ok, "HTTP %s  %.1f s  产生 tool_calls=%s" % (c, dt, has_call))

print("7. 思考档位")
for eff in ("none", "low", "high"):
    c, t, dt = chat({"messages": [{"role": "user", "content": "1+1=?"}],
                     "reasoning_effort": eff})
    ok = c == 200
    rc = ""
    if ok:
        m = json.loads(t).get("choices", [{}])[0].get("message", {})
        rc = "思考 %d 字" % len(m.get("reasoning_content") or "")
    rec("effort=" + eff, ok, "HTTP %s  %s" % (c, rc))

print("8. 鉴权拦截")
c, t, dt = chat({"messages": [{"role": "user", "content": "hi"}]}, key=None)
rec("无密钥应拒绝", c in (401, 403), "HTTP %s" % c)
c, t, dt = chat({"messages": [{"role": "user", "content": "hi"}]}, key="wrong-key")
rec("错误密钥应拒绝", c in (401, 403), "HTTP %s" % c)

print("9. 空内容拦截")
c, t, dt = chat({"messages": [{"role": "user", "content": ""}]})
rec("空输入", c == 400, "HTTP %s" % c)

print("10. 停止序列")
c, t, dt = chat({"messages": [{"role": "user", "content": "列出1到20的数字，逗号分隔"}],
                 "stop": ["5"], "max_tokens": 40})
ok = c == 200
stopped = "5" not in (json.loads(t)["choices"][0]["message"].get("content") or "") if ok else False
rec("stop 序列", ok, "HTTP %s  是否在5前停止=%s" % (c, stopped))

print("=" * 66)
passed = sum(1 for _, ok, _ in results if ok)
print("汇总: %d/%d 通过" % (passed, len(results)))
for n, ok, d in results:
    if not ok:
        print("  失败: %s — %s" % (n, d))
