"""Launch KVMem PolyStrata Q4_K_M backend.
Usage: python kvmem_start.py [speed|quality|long|lan] [mtp_drafts] [kv_type]
Examples:
  python kvmem_start.py speed              # 16K ctx, localhost, fastest
  python kvmem_start.py quality            # 32K ctx + 10K sink, best recall
  python kvmem_start.py long               # 256K ctx, localhost (default)
  python kvmem_start.py lan                # 256K ctx, 0.0.0.0 + API key
  python kvmem_start.py long 2 f16         # explicit mtp + kv type
"""
import os
import secrets
import socket
import subprocess
import sys

# Paths default to the reference layout, but each one can be overridden from
# the environment, so the same file works on a different drive layout without
# editing code:
#   KVMEM_ROOT        engine directory (contains runtime/, workers/, tools/)
#   KVMEM_MODEL       full path to the first .gguf shard (wins over the two below)
#   KVMEM_MODEL_DIR   directory holding all .gguf files; the shard name is derived
#   KVMEM_MMPROJ      full path to mmproj; defaults to the model directory
#   KVMEM_GPU         GPU UUID from nvidia-smi; auto-detected when unset
#   KVMEM_API_KEY     API key; otherwise read from api.key next to this file
ROOT = os.environ.get("KVMEM_ROOT") or r"C:\KVMem\kvmem-v0.20.poly1"
PY = os.path.join(ROOT, "runtime", "python", "python.exe")
_MODEL_DEFAULT_DIR = r"C:\AI\Models\Qwen4-35B-A3B"
_MODEL_DEFAULT_NAME = "Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf"
MODEL = (os.environ.get("KVMEM_MODEL")
         or os.path.join(os.environ.get("KVMEM_MODEL_DIR") or _MODEL_DEFAULT_DIR,
                         _MODEL_DEFAULT_NAME))
MODEL_DIR = os.path.dirname(os.path.abspath(MODEL))
VISION_WORKER = os.path.join(ROOT, "workers", "polystrata", "strata-vision.exe")
# mmproj sits beside the model by convention, so it follows MODEL instead of
# being an independent hard-coded path that silently goes stale.
MMPROJ = os.environ.get("KVMEM_MMPROJ") or os.path.join(MODEL_DIR, "mmproj-BF16.gguf")
# GPU selector passed to the worker. Defaults to the first CUDA device so the
# script stays portable; override with KVMEM_GPU="GPU-xxxx" if you need a specific card.
def _detect_gpu():
    env = os.environ.get("KVMEM_GPU", "").strip()
    if env:
        return env
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"],
                             capture_output=True, text=True, timeout=10)
        first = (out.stdout or "").strip().splitlines()
        if first and first[0].strip().startswith("GPU-"):
            return first[0].strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return "0"


GPU = _detect_gpu()
# LAN mode needs an API key. Never hardcode it: read KVMEM_API_KEY, otherwise
# reuse (or create once) a local api.key file next to this script.
_KEY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "api.key")


def _load_api_key(write=True):
    env = os.environ.get("KVMEM_API_KEY", "").strip()
    if env:
        return env
    try:
        if os.path.isfile(_KEY_FILE):
            cached = open(_KEY_FILE, encoding="utf-8").read().strip()
            if cached:
                return cached
    except OSError:
        pass
    generated = secrets.token_urlsafe(24)
    if write:                       # a dry run must not touch the disk
        try:
            with open(_KEY_FILE, "w", encoding="utf-8") as handle:
                handle.write(generated + "\n")
        except OSError:
            pass
    return generated


API_KEY = _load_api_key(write=not ("dry" in sys.argv or "--dry" in sys.argv))


def _detect_lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


_LAN_IP = _detect_lan_ip()

# Force UTF-8 stdout so Chinese prints correctly under chcp 65001.
try:
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
except Exception:
    pass

_SWITCH_KEY = '"switch_on_request"'


def _ensure_switch_on_request(apply=True):
    """Keep KVMem listing the model in /v1/models while it is still unloaded.

    KVMem loads the model on the first request, and until then its /v1/models
    answers {"data": []}.  A client that enumerates models first sees an empty
    list, gives up, and never sends that first request - a deadlock.  The opt-in
    flag "switch_on_request": true makes it list the model anyway, but it lives
    in KVMem's own launcher, so a reinstall or upgrade drops it.  Re-add it here.
    """
    path = os.path.join(ROOT, "tools", "polystrata", "server.py")
    try:
        with open(path, "rb") as f:
            raw = f.read()
        eol = b"\r\n" if b"\r\n" in raw else b"\n"
        if raw.replace(eol, b"").count(b"\n"):
            raise ValueError("行尾风格不统一")
        lines = [l.decode("utf-8") for l in raw.split(eol)]
    except Exception as e:
        print("[warn] 读不到 KVMem 启动脚本，跳过模型列表自检: %s" % e, flush=True)
        return

    hit = next((k for k, x in enumerate(lines) if x.strip().startswith(_SWITCH_KEY)), None)
    if hit is not None and "True" in lines[hit]:
        return  # already correct: stay quiet, run again is a no-op

    if hit is not None:
        new = ['"%s": True,' % _SWITCH_KEY.strip('"') if k == hit else x
               for k, x in enumerate(lines)]
        how = "把已有的 %s 改成 True" % _SWITCH_KEY
    else:
        anchor = next((k for k, x in enumerate(lines) if x.strip().startswith('"warm_start"')), None)
        if anchor is None:
            print("[warn] KVMem 启动脚本结构已变，找不到插入点；/v1/models 可能仍为空", flush=True)
            return
        indent = lines[anchor][:len(lines[anchor]) - len(lines[anchor].lstrip())]
        new = list(lines)
        new.insert(anchor, indent + '"switch_on_request": True,')
        how = "补回 %s 一行" % _SWITCH_KEY

    if len(new) - len(lines) not in (0, 1):
        print("[warn] 自检中止：行数变化异常", flush=True)
        return
    if not any(x.strip().startswith(_SWITCH_KEY) and "True" in x for x in new):
        print("[warn] 自检中止：改动后仍找不到开关", flush=True)
        return
    if any("\n" in x or "\r" in x for x in new):
        print("[warn] 自检中止：行内出现裸换行", flush=True)
        return

    if not apply:
        print("[dry] 需要%s: %s" % (how, path), flush=True)
        return

    out = eol.join(x.encode("utf-8") for x in new)
    try:
        import time
        bak_dir = os.path.join(os.environ.get("TEMP", os.path.expanduser("~")), "pre_bits")
        os.makedirs(bak_dir, exist_ok=True)
        bak = os.path.join(bak_dir, "kvmem_server.py.autofix.%s.bak" % time.strftime("%Y%m%d_%H%M%S"))
        with open(bak, "wb") as f:
            f.write(raw)
        with open(path, "wb") as f:
            f.write(out)
        with open(path, "rb") as f:
            back = f.read()
        assert back == out, "写回校验失败"
    except Exception as e:
        print("[warn] 自动修复失败，/v1/models 可能仍为空: %s" % e, flush=True)
        return
    print("[ok] 已%s，模型列表可正常获取（原文件备份 %s）" % (how, bak), flush=True)


_raw_args = sys.argv[1:]
dry_only = ("dry" in _raw_args) or ("--dry" in _raw_args)
fix_only = ("fix" in _raw_args) or ("--fix" in _raw_args)
if fix_only:
    _ensure_switch_on_request(apply=True)
    sys.exit(0)
_ensure_switch_on_request(apply=not dry_only)
# elastic = lend idle prompt VRAM to the MoE expert cache
# headroom = also borrow bounded steady-decode VRAM (implies elastic)
_elastic_flag = None
if "headroom" in _raw_args:
    _elastic_flag = "--elastic-experts-headroom"
elif "elastic" in _raw_args:
    _elastic_flag = "--elastic-experts"
_argv = [a for a in _raw_args
         if a not in ("dry", "--dry", "fix", "--fix",
                      "elastic", "--elastic", "headroom", "--headroom")]

# "lan" is a listener flag, independent of the context preset:
#   lan 2 q8_0            -> 256K + LAN (legacy)
#   speed 2 q8_0 lan      -> 16K  + LAN

# hmib=NNN raises the ceiling on how much extra VRAM headroom may borrow. The
# worker default is 128 MiB and the valid range is 0..1024; without this the
# headroom switch can never take more than 128, which is not enough to matter
# when a long conversation has already eaten the expert cache.
_hmib_arg = ""
for _a in _argv:
    if _a.startswith("hmib="):
        _hmib_arg = _a.split("=", 1)[1].strip()

# defer=NNN turns on Expert Deferral: a CPU-missed expert whose min rank is >= N
# is computed asynchronously while the card runs the next layer, then merged. It
# is a scheduling overlap rather than skipped work, so the output should stay
# byte-identical; -1 is the upstream default (off).
_defer_arg = ""
for _a in _argv:
    if _a.startswith("defer="):
        _defer_arg = _a.split("=", 1)[1].strip()

_lan = "lan" in _argv
_argv = [a for a in _argv if a != "lan"]

_MODE_WORDS = ("speed", "quality", "long")
_ctx_override = None
_max_tokens = "1024"
# The id clients put in the "model" field. server.py maps --model-alias straight
# into the run config's "model_name", so this replaces the default
# "kvmem-polystrata-qwen4" instead of adding to it.
_model_name = "Qwen4-35B-A3B"
# Thinking cap in tokens. 0 = let the server derive it (it reserves a quarter of
# max_tokens for the answer). With a large max= the derived cap lets the model
# think for many thousand tokens, so set this to keep thinking bounded while the
# answer still has room.
_think_budget = "0"
_effort_arg = None
for _a in _argv:
    if _a.startswith("ctx="):
        _ctx_override = _a.split("=", 1)[1]
    elif _a.startswith("max="):
        _max_tokens = _a.split("=", 1)[1]
    elif _a.startswith("name="):
        _model_name = _a.split("=", 1)[1].strip()
    elif _a.startswith("tb="):
        _think_budget = _a.split("=", 1)[1].strip()
    elif _a.startswith("effort="):
        _effort_arg = _a.split("=", 1)[1].strip().lower()  # applied after think=
# server.py collapses the name to [A-Za-z0-9._-] for its log/metrics paths, so
# reject anything outside that instead of letting the name drift silently.
if not _model_name or any(not (c.isalnum() or c in "._-") for c in _model_name):
    print("参数错误: name=%s 只能含字母、数字、点、下划线、短横线。" % _model_name, flush=True)
    sys.exit(2)

# vision=gpu  (default) elastic GPU encoder: spawned per image, unloaded after
#                       vidle idle seconds, VRAM handed back to the expert cache.
# vision=keep           resident GPU encoder: loaded once at start and never
#                       unloaded. Costs ~1284 MiB flat at 1024 image tokens
#                       (mmproj-BF16.gguf is 861 MiB), so no per-image reload.
# vision=cpu            encoder on CPU, zero VRAM, several times slower per image.
# vision=none           no image support at all (image requests fail with 400).
# vidle=NN  : idle seconds before an elastic GPU encoder unloads (worker default
#             120). Ignored by vision=keep, which never unloads.
_vision_mode = "gpu"
_vision_idle = "120"
for _a in _argv:
    if _a.startswith("vision="):
        _vision_mode = _a.split("=", 1)[1].strip().lower()
    elif _a.startswith("vidle="):
        _vision_idle = _a.split("=", 1)[1].strip()

# think=default | think=off | think=on
# Qwen4 spends ~80% of the output budget inside reasoning_content; turn it off
# when the goal is a long piece of prose rather than a reasoned answer.
_think_mode = "default"
for _a in _argv:
    if _a.startswith("think="):
        _v = _a.split("=", 1)[1].strip().lower()
        if _v in ("default", "off", "on"):
            _think_mode = _v

# effort= wins over think=: the backend has seven gears, while think= only
# reaches two of them (off -> none, on -> high).
_reasoning_effort = None
if _effort_arg is not None:
    if _effort_arg not in ("none", "minimal", "low", "medium", "high", "xhigh", "max"):
        print("参数错误: effort=%s 只能是 none/minimal/low/medium/high/xhigh/max。"
              % _effort_arg, flush=True)
        sys.exit(2)
    _think_mode = "off" if _effort_arg == "none" else "on"
    _reasoning_effort = "xhigh" if _effort_arg == "max" else _effort_arg

# tb= keeps a large max= from turning into a runaway thinking budget.
if not _think_budget.isdigit():
    print("参数错误: tb=%s 需要非负整数（0 = 不额外限制）。" % _think_budget, flush=True)
    sys.exit(2)

# pool=NNNN turns the KV budget into one shared pool for input + output.
# Without it the worker only keeps max+8192 tokens of KV, so a long prompt is
# compressed down to that size and the rest of the context window is unused.
# The budget is validated against both the generation floor and the window.
_pool_arg = ""
for _a in _argv:
    if _a.startswith("pool="):
        _pool_arg = _a.split("=", 1)[1].strip()

# sess=NN keeps only NN conversation histories in memory (worker default is 4).
# Each retained history pins its KV cache, so 4 large histories can hold several
# GB of RAM; sess=1 trades multi-conversation reuse for a much lower footprint.
_sess_arg = ""
for _a in _argv:
    if _a.startswith("sess="):
        _sess_arg = _a.split("=", 1)[1].strip()

if _hmib_arg:
    if not _hmib_arg.isdigit() or not 0 <= int(_hmib_arg) <= 1024:
        print("参数错误: hmib=%s 需要 0..1024 的整数（MiB，worker 允许的上限）。"
              % _hmib_arg, flush=True)
        sys.exit(2)
    if _elastic_flag != "--elastic-experts-headroom":
        _elastic_flag = "--elastic-experts-headroom"
        print("提示: hmib= 只对 headroom 生效，已自动启用 headroom。", flush=True)

if _defer_arg:
    if not (_defer_arg.lstrip("-").isdigit()) or not -1 <= int(_defer_arg) <= 256:
        print("参数错误: defer=%s 需要 -1 或 0..256 的整数（-1 关闭，0 推迟所有 CPU 未命中）。"
              % _defer_arg, flush=True)
        sys.exit(2)

mode = next((a for a in _argv if a in _MODE_WORDS), "long")
_rest = [a for a in _argv
         if a not in _MODE_WORDS
         and not a.startswith("ctx=")
         and not a.startswith("max=")
         and not a.startswith("vision=")
         and not a.startswith("think=")
         and not a.startswith("vidle=")
         and not a.startswith("name=")
         and not a.startswith("tb=")
         and not a.startswith("pool=")
         and not a.startswith("sess=")
         and not a.startswith("hmib=")
         and not a.startswith("defer=")]

drafts = _rest[0] if len(_rest) > 0 else "2"
kv = _rest[1] if len(_rest) > 1 else "q8_0"

if mode == "speed":
    preset = ["--context", "16384", "--budget", "2048", "--prefill", "512"]
    host_mib = "16384"
elif mode == "quality":
    preset = ["--context", "32768", "--budget", "12288", "--prefill", "512",
              "--sink", "10240"]
    host_mib = "16384"
else:  # long / lan = 256K
    preset = ["--context", "262144", "--budget", "2048", "--prefill", "512"]
    host_mib = "20480"  # 20GB cap; grows on demand, fits in free RAM

# ctx=NNNN overrides the preset's context window (e.g. ctx=65536).
# 16K is too small for a 36K-token client prompt; 64K fits and is 4x faster than 256K.
if _ctx_override:
    preset[preset.index("--context") + 1] = _ctx_override
    if int(_ctx_override) > 65536:
        host_mib = "20480"

# The generation budget must cover max_tokens plus the tokens the sampler is
# forced to keep (sink + recent) and any image tokens. A budget below that
# makes the worker abort with
#   "mandatory pressure content exceeds the budget".
_budget_need = int(_max_tokens) + 8192
_cur_budget = int(preset[preset.index("--budget") + 1])
if _budget_need > _cur_budget:
    preset[preset.index("--budget") + 1] = str(_budget_need)

# The prompt also has to fit beside the generation budget. Qwen4 declares a
# 1,048,576-token context, so a large max= is legal in principle; it only fails
# when the chosen context window is too small to hold prompt + generation.
_ctx_now = int(preset[preset.index("--context") + 1])
if _budget_need > _ctx_now:
    print("参数冲突: max=%s 需要生成预算 %d，已超过上下文 %d。"
          % (_max_tokens, _budget_need, _ctx_now), flush=True)
    print("请把 max= 降到 %d 以下，或加 ctx=%d 放大上下文。"
          % (max(1024, _ctx_now - 16384), _budget_need + 65536), flush=True)
    sys.exit(2)
if _budget_need + 8192 > _ctx_now:
    print("提示: 生成预算 %d 已接近上下文 %d，留给 prompt 的只剩 %d tokens。"
          % (_budget_need, _ctx_now, _ctx_now - _budget_need), flush=True)

# pool= raises the KV budget so input and output share one pool instead of the
# prompt being compressed down to the generation reserve alone.
if _pool_arg:
    if not _pool_arg.isdigit() or int(_pool_arg) <= 0:
        print("参数错误: pool=%s 需要正整数（例如 pool=131072）。" % _pool_arg, flush=True)
        sys.exit(2)
    _pool_v = int(_pool_arg)
    if _pool_v < _budget_need:
        print("参数冲突: pool=%d 小于最小生成预算 %d（max=%s + 8192）。"
              % (_pool_v, _budget_need, _max_tokens), flush=True)
        print("请把 pool 提到 %d 以上，或把 max 降下来。" % _budget_need, flush=True)
        sys.exit(2)
    # server.py rejects "Context must be >= Budget + Reserve" and keeps 1024
    # tokens for itself, so pool == ctx is not enough: ctx must exceed pool by at
    # least the reserve. Checking only pool <= ctx let a bad pair reach the
    # worker, which failed after the launcher banner had already printed.
    if _pool_v + 1024 > _ctx_now:
        if _pool_v > _ctx_now:
            print("参数冲突: pool=%d 超过上下文窗口 %d。" % (_pool_v, _ctx_now), flush=True)
            print("请把 pool 降到 %d 以内，或加 ctx=%d 放大窗口。"
                  % (_ctx_now, _pool_v), flush=True)
        else:
            print("参数冲突: pool=%d 加上 reserve 1024 后超过上下文 %d（差 %d）。"
                  % (_pool_v, _ctx_now, _pool_v + 1024 - _ctx_now), flush=True)
            print("server.py 要求 Context >= Budget + 1024，请把 ctx 提到 %d 以上。"
                  % (_pool_v + 1024), flush=True)
        sys.exit(2)
    preset[preset.index("--budget") + 1] = str(_pool_v)
    print("共享池: KV 预算设为 %d tokens（输入 + 输出共用，占窗口 %.0f%%）"
          % (_pool_v, 100.0 * _pool_v / _ctx_now), flush=True)
    print("        预计 KV 占用约 %.1f GB（按 22.3 KB/token 粗算），显存不足会退回主机内存。"
          % (_pool_v * 22.3 / 1024.0 / 1024.0), flush=True)

listen = "0.0.0.0" if _lan else "127.0.0.1"
PORT = os.environ.get("KVMEM_PORT", "18200").strip() or "18200"  # 可用 KVMEM_PORT 统一端口

args = [
    PY, os.path.join(ROOT, "tools", "polystrata", "server.py"),
    "--source", os.path.join(ROOT, "backends", "polystrata"),
    "--worker", os.path.join(ROOT, "workers", "polystrata", "strata-poly.exe"),
    "--model", MODEL, "--model-alias", _model_name, "--backend", "cuda", "--gpu", GPU,
    "--host", listen, "--port", PORT,
] + preset + [
    "--kvmem-block-tokens", "32", "--reserve", "1024", "--host-mib", host_mib,
    "--max-tokens", _max_tokens, "--kv-type", kv, "--mtp-drafts", drafts,
    "--thinking-mode", _think_mode,
]
if _reasoning_effort:
    args += ["--reasoning-effort", _reasoning_effort]
if _think_budget != "0":
    args += ["--thinking-budget", _think_budget]
if _sess_arg:
    if not _sess_arg.isdigit() or not 1 <= int(_sess_arg) <= 16:
        print("参数错误: sess=%s 需要 1..16 的整数（1 = 只缓存一份历史）。"
              % _sess_arg, flush=True)
        sys.exit(2)
    args += ["--retained-sessions", _sess_arg]
    print("历史缓存: 只保留 %s 份会话 KV（worker 默认 4 份，份数越多越吃内存）"
          % _sess_arg, flush=True)
_vision_on = False
if _vision_mode in ("gpu", "keep", "cpu") and os.path.isfile(VISION_WORKER) and os.path.isfile(MMPROJ):
    args += ["--vision-worker", VISION_WORKER, "--mmproj", MMPROJ,
             "--vision-device", "cpu" if _vision_mode == "cpu" else "gpu"]
    if _vision_mode == "gpu":
        # load on demand, unload after idle, hand VRAM back to the expert cache
        args += ["--vision-elastic", "--vision-tokens", "1024",
                 "--vision-idle-s", _vision_idle]
    elif _vision_mode == "keep":
        # resident: omit --vision-elastic (and --vision-idle-s, which the worker
        # rejects for a resident GPU encoder) so the encoder stays in VRAM.
        args += ["--vision-tokens", "1024"]
    _vision_on = True
_worker_extra = []
if _elastic_flag:
    _worker_extra.append(_elastic_flag)
    if _hmib_arg:
        _worker_extra += ["--elastic-headroom-mib", _hmib_arg]
if _defer_arg:
    _worker_extra += ["--defer-rank", _defer_arg]
if _worker_extra:
    # argparse.REMAINDER: everything after "--" is forwarded to the worker as-is
    args += ["--"] + _worker_extra
env = os.environ.copy()
env["PYTHONPATH"] = os.path.join(ROOT, "tools", "polystrata")
if _lan:
    # server.py (outer launcher) reads key from env and forwards to the frontend
    env["STRATA_API_KEY"] = API_KEY
ctx = preset[preset.index("--context") + 1]

# Rough wall clock for a reply that actually spends the whole max_tokens budget.
_tok_s = 60.0
_full_sec = int(_max_tokens) / _tok_s
_full_time = ("%d 秒" % _full_sec) if _full_sec < 90 else ("%.0f 分钟" % (_full_sec / 60.0))

# All Chinese output lives here: Python writes to the console correctly
# regardless of the .bat code page, so we avoid cmd's GBK/UTF-8 pitfalls.
_BANNER = [
    "=" * 60,
    "  Qwen4 Q4_K_M  /  KVMem PolyStrata  /  %sK 上下文" % (int(ctx) // 1024),
    "  仅提供 API 服务（无网页前端、无聊天页面）",
    "=" * 60,
    "  模型名称  : %s   (app 里的 model 字段填这个)" % _model_name,
    "              改名字用 name=你的名字，如 name=Qwen4-30B-A3B",
    "              /v1/models 在首个请求前返回空列表，属正常；请手填上面的名字",
    "  模型文件  : Qwen4-35B-A3B-UD-Q4_K_M (Q4_K_M 完整量化)",
    "  最大上下文: %s tokens" % ctx,
    "  单次输出  : 最多 %s tokens（客户端可传更大，但思维链也占这个额度）" % _max_tokens,
    "  满额耗时  : 约 %s（按 %.0f tok/s 估算，思维链也算在内）" % (_full_time, _tok_s),
    "  思考模式  : %s" % (
        ("强制 %s" % _reasoning_effort) if _reasoning_effort
        else {"default": "自适应（复杂问题先思考，会占用输出额度）",
              "off": "关闭（正文更多，适合写长文）",
              "on": "强制开启（推理任务）"}[_think_mode]),
    "  思考上限  : %s" % (
        "%s tokens（超过就收尾，余量留给正文）" % _think_budget if _think_budget != "0"
        else "未设（按 max_tokens 的 3/4 自动算）"),
    "  视觉读图  : %s" % (
        ("已启用（GPU 常驻，一次加载不再卸载，约 1.3GB 显存）" if _vision_mode == "keep"
         else "已启用（GPU 按需加载，空闲 %ss 自动卸载）" % _vision_idle
         if _vision_mode == "gpu"
         else "已启用（CPU 模式，不占显存但较慢）") if _vision_on
        else "未启用（图片消息会报 400）"),
    "=" * 60,
    "  本机  API : http://127.0.0.1:%s/v1" % PORT,
    "  局域网 API: http://%s:%s/v1" % (_LAN_IP, PORT),
    "             （若 IP 变化，运行 ipconfig 查看）",
    "  API 密钥  : %s" % (API_KEY if _lan else "（本机模式无需密钥）"),
    "  请求头    : Authorization: Bearer 加上面的密钥",
    "-" * 60,
    "  注意      : 回答空白 = 思考占用被截断，把 max_tokens 调到 256 以上",
    "  加载模型约需 1 分钟，请等待出现 ready: 那一行。",
    "  请保持此窗口开启，关闭窗口即停止服务。",
    "=" * 60,
]
for line in _BANNER:
    print(line)
print("启动参数: 模式=%s  MTP=%s  KV=%s  上下文=%s  生成预算=%s  监听=%s  端口=%s" %
      (mode, drafts, kv, ctx,
       preset[preset.index("--budget") + 1], listen, PORT), flush=True)
if _hmib_arg:
    print("专家缓存弹性: headroom 借用上限 %s MiB（worker 默认 128），已转发给 worker"
          % _hmib_arg, flush=True)
if _defer_arg:
    print("专家延迟计算: --defer-rank %s（-1 为关闭），已转发给 worker" % _defer_arg, flush=True)
if _lan:
    print("已启用密钥校验：客户端需带 Authorization: Bearer 或 x-api-key 头。", flush=True)
if dry_only:
    print("（自检模式：只显示配置，未启动服务）", flush=True)
    sys.exit(0)
os.chdir(ROOT)
sys.exit(subprocess.call(args, env=env))
