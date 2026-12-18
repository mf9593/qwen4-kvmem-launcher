# -*- coding: utf-8 -*-
import json, time, urllib.request, urllib.error, uuid, sys
sys.stdout.reconfigure(encoding="gbk", errors="replace")

KEY = open("C:/AI/api.key").read().strip()
BASE = "http://127.0.0.1:18301/v1"
H = {"Authorization": "Bearer " + KEY, "Content-Type": "application/json"}
MODEL = json.load(urllib.request.urlopen(urllib.request.Request(BASE + "/models", headers=H), timeout=10))["data"][0]["id"]


def stream(question, extra=None, max_tokens=1200, timeout=400):
    body = {"model": MODEL, "messages": [{"role": "user", "content": question}],
            "max_tokens": max_tokens, "temperature": 0, "stream": True,
            "stream_options": {"include_usage": True}}
    if extra:
        body.update(extra)
    req = urllib.request.Request(BASE + "/chat/completions", data=json.dumps(body).encode(), headers=H)
    t0 = time.time()
    first_any = first_reason = first_content = None
    reason_txt = content_txt = ""
    usage = timings = None
    try:
        r = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        return {"error": e.code, "msg": e.read().decode("utf-8", "replace")[:200]}
    for raw in r:
        line = raw.decode("utf-8", "replace").strip()
        if not line.startswith("data:"):
            continue
        p = line[5:].strip()
        if p == "[DONE]":
            break
        d = json.loads(p)
        ch = (d.get("choices") or [{}])[0]
        delta = ch.get("delta") or {}
        rc = delta.get("reasoning_content") or ""
        c = delta.get("content") or ""
        now = time.time() - t0
        if rc or c:
            if first_any is None:
                first_any = now
            if rc:
                if first_reason is None:
                    first_reason = now
                reason_txt += rc
            if c:
                if first_content is None:
                    first_content = now
                content_txt += c
        if d.get("usage"):
            usage = d["usage"]
        if d.get("timings"):
            timings = d["timings"]
    wall = time.time() - t0
    u = usage or {}
    ct = u.get("completion_tokens", 0)
    rt = (u.get("completion_tokens_details") or {}).get("reasoning_tokens", 0)
    body = ct - rt
    tm = timings or {}
    return {"wall": wall, "first_any": first_any, "first_reason": first_reason,
            "first_content": first_content, "ct": ct, "rt": rt, "body": body,
            "pred": tm.get("predicted_per_second"), "prefill": tm.get("prompt_per_second"),
            "prompt_n": tm.get("prompt_n"), "pred_n": tm.get("predicted_n"),
            "content_head": content_txt[:70], "reason_head": reason_txt[:70]}


def show(tag, r):
    if "error" in r:
        print(tag, "ERROR", r["error"], r["msg"]); return
    fc = r["first_content"]
    print("=" * 76)
    print(tag)
    print("  wall %.2fs | first_any %.2fs | 首正文等待 %s" % (
        r["wall"], r["first_any"] if r["first_any"] is not None else -1,
        ("%.2fs" % fc) if fc is not None else "无正文"))
    print("  completion=%d (思考=%d, 正文=%d, 正文占比 %.0f%%) | 表显 decode %.1f tok/s | prefill %.0f tok/s (prompt_n=%s)" % (
        r["ct"], r["rt"], r["body"], (100.0 * r["body"] / r["ct"]) if r["ct"] else 0,
        r["pred"] or 0, r["prefill"] or 0, r["prompt_n"]))
    if fc and r["wall"] > 0:
        print("  有效正文出字率(按 wall)= %.1f tok/s  → 落差 %.1fx，占表显 %.1f%%" % (
            r["body"] / r["wall"],
            (r["pred"] / (r["body"] / r["wall"])) if r["body"] else 0,
            (100.0 * (r["body"] / r["wall"]) / r["pred"]) if r["pred"] else 0))
    print("  content_head=%r" % r["content_head"])


Q_LONG = ("请详细推理：求 1 到 100 中能被 3 或 5 整除但不能被 15 整除的数的个数。"
          "写出完整过程，最后给出答案。")
show("C1 默认思考 | 长思考数学题", stream(Q_LONG, None, 2000))
show("C2 关思考   | 长思考数学题", stream(Q_LONG, {"chat_template_kwargs": {"enable_thinking": False}}, 2000))

SEG = "第 %d 段：这一段是用于填充上下文长度的技术说明，讨论内存带宽、专家缓存命中率与 KV 压缩之间的权衡。"
CTX_BODY = "\n".join(SEG % i for i in range(520))
ct = "【编号 %s】\n" % uuid.uuid4().hex[:8] + CTX_BODY + "\n\n请用一句话总结上文主题。"
show("D1 16K冷prefill | 默认思考", stream(ct, None, 800))
ct2 = "【编号 %s】\n" % uuid.uuid4().hex[:8] + CTX_BODY + "\n\n请用一句话总结上文主题。"
show("D2 16K冷prefill | 关思考", stream(ct2, {"chat_template_kwargs": {"enable_thinking": False}}, 800))
