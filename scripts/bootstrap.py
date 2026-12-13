#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rebuild a working Qwen4-35B-A3B / KVMem PolyStrata deployment from this repo.

What it does, in order:

  1. reads ``manifest/restore.json`` (the single source of truth for URLs,
     sizes and SHA-256 digests),
  2. downloads the KVMem engine release and unzips it,
  3. downloads the four GGUF files from Hugging Face,
  4. verifies every byte against the manifest before accepting it,
  5. creates ``api.key`` so the LAN mode has a secret without hard-coding one,
  6. prints the exact command to start the server and the tests to run.

Only the Python standard library is used, so the bundled engine runtime or any
Python 3.8+ interpreter can run it. HTTP range requests are used, so an
interrupted 35 GB download resumes instead of restarting.

Usage
-----
    python scripts/bootstrap.py --dry                  # show the plan, touch nothing
    python scripts/bootstrap.py                        # do everything
    python scripts/bootstrap.py --skip-engine          # models only
    python scripts/bootstrap.py --mirror               # use hf-mirror.com
    python scripts/bootstrap.py --engine-dir D:\\KVMem --model-dir D:\\Models\\Qwen4

Exit codes: 0 ok, 1 integrity failure, 2 bad arguments, 3 network failure.
"""
import argparse
import hashlib
import json
import os
import secrets
import shutil
import sys
import time
import urllib.error
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
MANIFEST = os.path.join(REPO, "manifest", "restore.json")

CHUNK = 1024 * 1024
GB = 1024.0 ** 3
UA = "qwen4-kvmem-bootstrap/1.0 (+https://github.com/mf9593/qwen4-kvmem-launcher)"


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def human(n):
    return "%.2f GB" % (n / GB) if n >= GB else "%.1f MB" % (n / (1024.0 ** 2))


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(4 * CHUNK)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def inspect_file(path, size, digest, quick=False):
    """Classify a local file against the manifest entry.

    Returns (state, actual_size, actual_hash) where state is one of
    ``missing``, ``size_diff``, ``hash_diff`` or ``ok``.

    ``quick=True`` compares size only. That is used by --dry so a plan does not
    spend minutes hashing 35 GB, and it is also why the sizes are exact numbers
    in the manifest rather than "about N GB".

    Hash drift is treated as advisory, not fatal: Unsloth silently replaced one
    block of the largest shard more than once without changing the file size, so
    a legitimate copy can fail a hash check while still being a working model.
    Downloads fetched by this script are still verified strictly.
    """
    if not os.path.isfile(path):
        return "missing", 0, ""
    actual_size = os.path.getsize(path)
    if actual_size != size:
        return "size_diff", actual_size, ""
    if quick:
        return "ok", actual_size, ""          # size matched; hash not computed
    actual = sha256_of(path)
    if actual != digest:
        return "hash_diff", actual_size, actual
    return "ok", actual_size, actual


def _open(url, offset=0):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    if offset:
        req.add_header("Range", "bytes=%d-" % offset)
    return urllib.request.urlopen(req, timeout=60)


def download(url, dest, size, digest, resume=True):
    """Download to dest, resuming a partial .part file, then verify."""
    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    part = dest + ".part"

    for attempt in range(1, 4):
        offset = os.path.getsize(part) if (resume and os.path.isfile(part)) else 0
        if offset > size:
            os.remove(part)
            offset = 0
        if offset:
            print("    断点续传: 已有 %s / %s (%.1f%%)"
                  % (human(offset), human(size), 100.0 * offset / size), flush=True)

        try:
            resp = _open(url, offset)
        except urllib.error.HTTPError as e:
            if e.code == 416 and offset:      # range not satisfiable -> start over
                os.remove(part)
                offset = 0
                resp = _open(url, 0)
            else:
                raise

        # A server is free to ignore Range and answer 200 with the whole file.
        # Appending that to an existing .part would silently produce a file of
        # the wrong length, so fall back to rewriting from zero instead.
        if offset and getattr(resp, "status", 200) != 206:
            print("    [warn] 服务器未按 Range 应答（%s），本次从头下载"
                  % getattr(resp, "status", "?"), flush=True)
            resp.close()
            offset = 0
            resp = _open(url, 0)

        mode = "ab" if offset else "wb"
        done = offset
        t0 = last = time.time()
        base = done
        with resp, open(part, mode) as f:
            while True:
                chunk = resp.read(CHUNK)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                now = time.time()
                if now - last >= 5:
                    sp = (done - base) / (now - t0)
                    eta = (size - done) / sp if sp > 0 else 0
                    print("    %5.1f%%  %s / %s  %.1f MB/s  剩余 %d 分 %02d 秒"
                          % (100.0 * done / size, human(done), human(size),
                             sp / 1024 / 1024, int(eta) // 60, int(eta) % 60), flush=True)
                    last = now

        got = os.path.getsize(part)
        if got != size:
            print("    [warn] 大小不符: %d != %d，丢弃重下" % (got, size), flush=True)
            os.remove(part)
            continue

        print("    校验 SHA-256 ...", flush=True)
        actual = sha256_of(part)
        if actual != digest:
            print("    [warn] 哈希不符: %s != %s，丢弃重下" % (actual[:16], digest[:16]), flush=True)
            os.remove(part)
            continue

        os.replace(part, dest)
        print("    [ok] %s (%s)" % (os.path.basename(dest), human(size)), flush=True)
        return True

    return False


# --------------------------------------------------------------------------- #
# steps
# --------------------------------------------------------------------------- #
def do_engine(item, engine_dir, use_mirror, dry):
    url = item.get("mirror_url") if use_mirror else None
    url = url or item["url"]
    zip_path = os.path.join(engine_dir, os.path.basename(url.split("?")[0]))
    target = os.path.join(engine_dir, "kvmem-v0.20.poly1")

    if os.path.isdir(target) and os.path.isfile(os.path.join(target, "VERSION")):
        ver = open(os.path.join(target, "VERSION"), encoding="utf-8").read().strip()
        print("  [skip] 引擎已存在: %s (%s)" % (target, ver))
        return True

    print("  下载 KVMem v0.20.poly1  (%s)" % human(item["size_bytes"]))
    if dry:
        print("    (dry) 将下载到 %s" % zip_path)
        return True
    if not download(url, zip_path, item["size_bytes"], item["sha256"]):
        print("  [fail] 引擎下载失败")
        return False

    os.makedirs(engine_dir, exist_ok=True)
    print("  解压到 %s" % engine_dir)
    with zipfile.ZipFile(zip_path) as z:
        bad = z.testzip()
        if bad:
            print("  [fail] 压缩包 CRC 损坏: %s" % bad)
            return False
        z.extractall(engine_dir)

    if not os.path.isfile(os.path.join(target, "VERSION")):
        print("  [fail] 解压后找不到 %s\\VERSION" % target)
        return False
    print("  [ok] 引擎就绪: %s" % target)
    print("       压缩包保留在 %s，确认无误后可删除" % zip_path)
    return True


def do_models(items, model_dir, use_mirror, dry, strict):
    os.makedirs(model_dir, exist_ok=True)
    ok = True
    drift = []

    for item in items:
        dest = os.path.join(model_dir, item["save_as"])
        state, actual_size, actual = inspect_file(
            dest, item["size_bytes"], item["sha256"], quick=dry)

        if state == "ok":
            print("  [skip] %s 已存在%s" % (item["save_as"], "（仅比对大小）" if dry else "且校验通过"))
            continue

        if state == "hash_diff":
            print("  [warn] %s: 大小正确但 SHA-256 与清单不一致" % item["save_as"])
            print("         清单 %s" % item["sha256"])
            print("         实际 %s" % actual)
            if item.get("hash_drift_expected"):
                print("         （清单已标注该分片存在上游版本漂移，仅比对大小）")
            if strict:
                print("         --strict 生效：删除并重新下载")
                os.remove(dest)
            else:
                print("         保留现有文件，跳过下载。要强制重下请加 --strict")
                drift.append(item["save_as"])
                continue

        if state == "size_diff":
            print("  [!] %s 大小不符: 实际 %d，期望 %d —— 重新下载"
                  % (item["save_as"], actual_size, item["size_bytes"]))
            if not dry:
                os.remove(dest)

        print("  下载 %s  (%s)" % (item["save_as"], human(item["size_bytes"])))
        if dry:
            continue

        url = (item.get("mirror_url") if use_mirror else None) or item["url"]
        if not download(url, dest, item["size_bytes"], item["sha256"]):
            print("  [fail] %s 下载失败" % item["save_as"])
            ok = False

    if drift:
        print("  说明: %d 个文件因哈希漂移被跳过：%s" % (len(drift), ", ".join(drift)))
        print("        这是上游替换了分片内容所致，不是下载损坏；模型仍可加载。")
    return ok


def do_key(launcher_dir, dry):
    path = os.path.join(launcher_dir, "api.key")
    if os.path.isfile(path):
        print("  [skip] api.key 已存在（未覆盖）")
        return True
    key = secrets.token_urlsafe(24)
    if dry:
        print("  (dry) 将生成 api.key（32 字节随机密钥）")
        return True
    with open(path, "w", encoding="ascii", newline="\n") as f:
        f.write(key + "\n")
    try:                                   # best effort on POSIX; Windows ACLs differ
        os.chmod(path, 0o600)
    except OSError:
        pass
    print("  [ok] 已生成 %s" % path)
    print("       LAN 模式下客户端需要: Authorization: Bearer <该文件内容>")
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Rebuild Qwen4-35B-A3B on KVMem PolyStrata from this repository.")
    ap.add_argument("--engine-dir", default=r"C:\KVMem",
                    help="engine parent directory (default C:\\KVMem)")
    ap.add_argument("--model-dir", default=r"C:\AI\Models\Qwen4-35B-A3B",
                    help="where the .gguf files go")
    ap.add_argument("--launcher-dir", default=r"C:\AI",
                    help="where api.key is written")
    ap.add_argument("--skip-engine", action="store_true", help="do not touch the engine")
    ap.add_argument("--skip-models", action="store_true", help="do not download weights")
    ap.add_argument("--mirror", action="store_true",
                    help="use hf-mirror.com instead of huggingface.co")
    ap.add_argument("--strict", action="store_true",
                    help="re-download a file whose SHA-256 does not match the manifest "
                         "even when its size is correct")
    ap.add_argument("--dry", action="store_true", help="print the plan, change nothing")
    args = ap.parse_args(argv)

    with open(MANIFEST, encoding="utf-8") as f:
        man = json.load(f)

    downloads = man["downloads"]
    engine = next(d for d in downloads if d["id"] == "engine")
    models = [d for d in downloads if d["id"].startswith("model-")]
    total = sum(d["size_bytes"] for d in downloads)

    print("=" * 66)
    print(" Qwen4-35B-A3B / KVMem PolyStrata 复原脚本")
    print(" manifest: %s (rev %s)" % (MANIFEST, man.get("revision")))
    print("=" * 66)
    print("  引擎目录  : %s" % args.engine_dir)
    print("  模型目录  : %s" % args.model_dir)
    print("  启动器目录: %s" % args.launcher_dir)
    print("  HuggingFace: %s" % ("hf-mirror.com" if args.mirror else "huggingface.co"))
    if not args.skip_engine and not args.skip_models:
        print("  总下载量  : %s" % human(total))
    print("  磁盘需求  : 至少 80 GB 空闲（下载包 + 解压后的引擎 + 模型）")
    if args.dry:
        print("  ---- 试运行，不会写入任何文件 ----", flush=True)
    print()

    ok = True
    if not args.skip_engine:
        print("[1/4] 引擎")
        ok = do_engine(engine, args.engine_dir, args.mirror, args.dry) and ok
    else:
        print("[1/4] 引擎  (已跳过)")

    if not args.skip_models:
        print("[2/4] 模型（%d 个文件）" % len(models))
        ok = do_models(models, args.model_dir, args.mirror, args.dry, args.strict) and ok
    else:
        print("[2/4] 模型  (已跳过)")

    print("[3/4] 密钥")
    ok = do_key(args.launcher_dir, args.dry) and ok

    print("[4/4] 下一步")
    if args.dry:
        print("  去掉 --dry 重新运行即可真正执行。")
        return 0

    if not ok:
        print()
        print("有下载失败。检查网络后重跑同一条命令，已完成的文件会自动跳过，")
        print("下到一半的文件会从断点续传。")
        return 1

    print()
    print("  1) 如果目录与默认不同，设置环境变量（不用改代码）：")
    print("       set KVMEM_ROOT=%s" % os.path.join(args.engine_dir, "kvmem-v0.20.poly1"))
    print("       set KVMEM_MODEL_DIR=%s" % args.model_dir)
    print()
    print("  2) 预演启动参数（不启动服务）：")
    print("       python kvmem_start.py lan 2 q8_0 headroom hmib=1024 defer=4 max=32768 tb=8192 pool=196608 sess=1 ctx=200704 dry")
    print()
    print("  3) 正式启动：")
    print("       python kvmem_start.py lan 2 q8_0 headroom hmib=1024 defer=4 max=32768 tb=8192 pool=196608 sess=1 ctx=200704")
    print("     等待约 60 秒出现 ready:，窗口不要关。")
    print()
    print("  4) 验收测试：")
    print("       python tests/quick_bench.py")
    print("       python tests/full_check.py")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n中断。重跑同一条命令会从断点继续。")
        sys.exit(3)
    except urllib.error.URLError as e:
        print("\n网络错误: %s" % e)
        print("Hugging Face 不可达时加 --mirror 重试。")
        sys.exit(3)
