# Qwen4-35B-A3B · tuned launcher for KVMem PolyStrata

[中文](README.md) | **English**

A single-file launcher and a set of measured parameters for running
**Qwen4-35B-A3B (UD-Q4_K_M)** on the **KVMem PolyStrata** engine, tuned for
consumer hardware — specifically an **RTX 3060 12 GB with 32 GB of DDR4-2667**.

> This repository holds **scripts, a machine-readable manifest and documentation only**.
> It ships no model weights, no engine binaries and no API key.
> [`REPRODUCE.md`](REPRODUCE.md) walks through obtaining all of it from the
> original publishers.

---

## Why this exists

The KVMem launcher takes a lot of flags, and its defaults are not what a 12 GB
card wants. This wrapper does four things the raw command line does not:

- **One command, full configuration.** No re-assembling a 15-flag command line.
- **Refuses impossible combinations up front.** `max`, `pool` and `ctx` are
  cross-checked before the process starts, so a bad value fails in one second
  instead of after a one-minute model load.
- **Survives engine upgrades.** One upstream patch is required for clients to
  see the model before its first request. The launcher re-applies it on every
  start, because a reinstall wipes it. See [`PATCH.md`](PATCH.md).
- **Numbers, not guesses.** Every parameter below was measured on the hardware
  named above, including the settings that made things *worse*
  (see [Backfired optimizations](#backfired-optimizations-do-not-retry)).

---

## Quick start

### 1. Prerequisites

| Item | Requirement |
|---|---|
| Engine | KVMem v0.20.poly1 (PolyStrata backend) |
| Model | Qwen4-35B-A3B `UD-Q4_K_M` + `mmproj-BF16.gguf` + `mtp-…-Q8_0.gguf` |
| GPU | NVIDIA CUDA, 12 GB VRAM or more |
| RAM | 32 GB (less than that and the machine pages) |
| Python | the `runtime/python` bundled with the engine |
| Disk | 80 GB free (downloaded archives + extracted engine + weights) |

Exact download URLs, byte counts and SHA-256 digests live in
[`manifest/restore.json`](manifest/restore.json). To do all of it automatically:

```bash
python scripts/bootstrap.py --dry      # print the plan first
python scripts/bootstrap.py            # download, verify, extract, create api.key
python scripts/bootstrap.py --mirror   # same, via hf-mirror.com
```

### 2. Paths

Defaults match the reference machine. Each one can be overridden from the
environment, so a different drive layout needs no code edit:

```bat
set KVMEM_ROOT=C:\KVMem\kvmem-v0.20.poly1
set KVMEM_MODEL_DIR=D:\Models\Qwen4-35B-A3B
set KVMEM_MMPROJ=D:\Models\Qwen4-35B-A3B\mmproj-BF16.gguf
```

`mmproj` defaults to the model directory, so it follows `KVMEM_MODEL_DIR`.
The GPU is auto-detected with `nvidia-smi`; override with `KVMEM_GPU="GPU-…"`
only on a multi-GPU box.

### 3. Run

```bash
# everyday: LAN listening + API key
python kvmem_start.py lan 2 q8_0 elastic max=32768 tb=8192 pool=131072 sess=1

# dry run: resolve and print the configuration, start nothing (use this first)
python kvmem_start.py lan 2 q8_0 elastic max=32768 tb=8192 pool=131072 sess=1 dry

# re-apply the upstream patch only
python kvmem_start.py fix
```

Expect about 60 seconds of model loading, then a line starting with `ready:`.
The window must stay open; closing it stops the server. Port is fixed at 18200.

### 4. API key

Nothing secret is hard-coded. The key is resolved in this order:

1. environment variable `KVMEM_API_KEY`
2. `api.key` next to `kvmem_start.py`
3. neither → a 24-byte random key is generated, written to `api.key`, and printed

Clients send `Authorization: Bearer <key>` or `x-api-key: <key>`.

---

## Parameters

### Positional (order matters)

| # | Name | Values | Default | Meaning |
|---|---|---|---|---|
| 1 | mode | `speed` / `quality` / `long` / `lan` | `long` | speed = 16K window; quality = 32K + 10K sink; long = 256K local; lan = 256K + listen + key |
| 2 | mtp_drafts | `0`–`3` | `2` | speculative drafts. **2 measured best** |
| 3 | kv_type | `q8_0` / `f16` / `int8` / `fp8` | `q8_0` | KV quantization; `q8_0` is the cheapest |

### Switch words (not `key=value`, order free)

| Word | Effect | Advice |
|---|---|---|
| **`elastic`** | lend idle prompt VRAM to the MoE expert cache | ✅ **add it by default** — 15% on short requests, 89% at 42K context |
| `headroom` | on top of `elastic`, also borrow bounded steady-decode VRAM (extra ceiling only 128 MiB) | optional; measured gain is small |
| `lan` | listen on `0.0.0.0` and enforce the API key | when another device must reach it |
| `dry` | resolve and print the configuration, start nothing | run this after every parameter change |
| `fix` | re-apply the one upstream patch, start nothing | when a client cannot list models |

### Named

| Flag | Values | Effect |
|---|---|---|
| `ctx=NNNN` | integer | override the context window |
| `max=NNNN` | integer | max output tokens (thinking spends from the same budget) |
| `tb=NNNN` | integer | hard cap on thinking tokens, `0` = derive from `max` |
| `effort=X` | `none`…`max` (7 gears) | reasoning effort, **wins over** `think=` |
| `think=X` | `default`/`off`/`on` | thinking switch (reaches only two gears) |
| `name=X` | `[A-Za-z0-9._-]` | model id served by `/v1/models`, default `Qwen4-35B-A3B` |
| `vision=X` | `gpu`/`keep`/`cpu`/`none` | vision tower residency |
| `vidle=NN` | seconds | idle-unload for `vision=gpu` (default 120) |
| `pool=NNNN` | integer | **shared KV pool** for prompt + generation |
| `sess=NN` | 1–16 | retained conversation histories; worker default 4, `1` is lightest |

### `vision=` in four modes

| Value | Behaviour | VRAM | Verdict |
|---|---|---|---|
| `gpu` (default) | load on demand, unload when idle | temporary 1284 MiB | **recommended**; 1.2 s per follow-up image |
| `keep` | resident, never unloaded | constant 1284 MiB | ⚠️ measured **40% slower** on text; avoid |
| `cpu` | encoder on CPU | 0 | for a very tight card |
| `none` | no images | 0 | cheapest if you never send images |

### Constraints the launcher enforces

```
minimum generation budget = max + 8192
pool >= minimum generation budget
pool <= ctx
max + 8192 <= ctx
```

---

## Measured on RTX 3060 12 GB / 32 GB DDR4-2667

### Recommended: `lan 2 q8_0 elastic max=32768 tb=8192 pool=131072 sess=1`

| Metric | Result |
|---|---|
| Text decode, short request, steady state | **88.3 tok/s** (88.8 / 81.6 / 88.3) |
| Same, **without** `elastic` | 76.5 tok/s (79.2 / 76.5 / 63.4) |
| Decode at 42,000-token context | **45.9 → 52.1 → 59.9** (runs 1/2/3, still climbing) |
| Prefill at 42,000-token context | 651 → 707 → 737 tok/s |
| Prefill, short context | 640–740 tok/s |
| MTP accept rate | 88–93%, 1.42–1.44 tokens per step |
| Expert cache hit rate | **93.5%** (82.8% without `elastic`) |
| Vision — first image / follow-up | **8.9 s / 1.2 s** |
| VRAM | **10.9 GB of 12 GB** (10.4 GB at 8K context; the KV grows on demand) |
| Long prompt, 57,837 tokens | prefill 688 tok/s, 84 s, 52% RAM |

`elastic` is a free win: it lends idle prompt VRAM to the MoE expert cache. It
costs 514 MiB of VRAM, buys 15% on short requests and **89% at 42,000 tokens of
context**. Without it, long-context decode falls back to 24 tok/s.

### Long input behaviour (shared pool 131072)

| Input tokens | Prefill | Time | Peak RAM |
|---|---|---|---|
| 23,837 | 647 tok/s | 37 s | safe |
| **57,837** | **688 tok/s** | 84 s | **52% (safe)** |
| 170,037 | 452 tok/s | 377 s | **95% (dangerous)** |

**Safe limit: a single prompt of 100,000 tokens or less (about 180,000 Chinese characters).**

---

## Backfired optimizations (do not retry)

All measured on the same machine:

| Attempt | Expected | Measured | Verdict |
|---|---|---|---|
| `mtp` drafts 2→3 | faster | **47.8 tok/s** vs 58.2 | ❌ efficiency per step 0.50 → 0.43 |
| `vision=keep` | resident vision | **40.0 tok/s** vs 69.2 | ❌ text −40% |
| `max=65536` | longer output | 58.2–69.2 (**−8%**) | 🟡 real cost, only if you need 64K out |
| `pool=262144` | full-window memory | RAM exhausted | ❌ ~5.9 GB KV per conversation |
| `pool` 131072→98304 | free VRAM, go faster | **no change** | 🟡 KV grows on demand; the cap was never reached |
| shrinking `--vision-elastic-mib` | squeeze VRAM | +252 MiB | 🟡 under 3% gain |

---

## Known limits

1. **A single prompt above 100,000 tokens** drives RAM past 90% and the whole machine starts paging.
2. **Input longer than `pool` is silently compressed** — accepted and answered, but middle details are not preserved faithfully.
3. **`sess=1` costs a re-prefill** when you switch to a second conversation.
4. **Chinese is about 1.88 characters per token**, not one. 128K tokens ≈ 240,000 characters.
5. **The ceiling is about 88 tok/s with `elastic`.** The bottleneck is memory bandwidth moving a 32.8 GB model, not compute. At long context it drops to 46–60 tok/s; that is the KV crowding the expert cache out of VRAM, not a fault.

---

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Client says it cannot list models | `/v1/models` returns an empty array before the first request | run `python kvmem_start.py fix`, see [`PATCH.md`](PATCH.md) |
| `400 KVMem query needs text beside the image` | image sent with no text, or an empty-string text part | always include non-empty text beside an image |
| Empty answer, only reasoning | thinking ate the whole `max_tokens` | raise `max`, lower `tb`, or use `effort=low` |
| Speed stuck near 50 tok/s | MTP head not loaded | check `mtp-…-Q8_0.gguf` is present and `MTP=2` |
| Slow, VRAM pinned 1.3 GB higher | `vision=keep` | switch back to `vision=gpu` |
| First 4–6 replies are slow | cold expert cache | normal; benchmarks warm up first |
| GPU 0% but the client spins | inference done, client is rendering | check `/health` returns 200 |

Self-check:

```bash
curl -s -o NUL -w "%{http_code}" http://127.0.0.1:18200/health
curl -s -H "Authorization: Bearer <KEY>" http://127.0.0.1:18200/props
```

---

## Repository layout

```
kvmem_start.py            the launcher
start-example.bat         a one-line .bat for double-clicking
scripts/bootstrap.py      download + verify + extract + key generation
manifest/restore.json     machine-readable: URLs, sizes, hashes, params, checks
tests/                    quick_bench, bench_mtp, probe_vision, long_prompt, full_check
REPRODUCE.md              step-by-step restore guide (bilingual)
PATCH.md                  the single required upstream patch, with context
THIRD-PARTY.md            provenance and licenses of everything not shipped here
```

Five test probes, all read-only:

| Script | What it proves |
|---|---|
| `tests/quick_bench.py` | steady-state decode speed (warm-up rounds discarded) |
| `tests/bench_mtp.py` | speculative decoding is actually active (tokens per step) |
| `tests/probe_vision.py` | which multimodal payload shapes the server accepts |
| `tests/long_prompt_test.py` | a prompt far beyond the old 40960 budget is accepted intact |
| `tests/full_check.py` | 13-point regression: health, models, streaming, vision, tools, effort gears, 401, 400, stop sequences |

---

## License

The launcher, scripts and documentation here are **MIT** (see [`LICENSE`](LICENSE)).

Upstream, all called at runtime and none redistributed:
- **KVMem** — Apache-2.0
- **PolyStrata** — MIT (© 2026 Niko1221 and the Strata contributors; © 2026 VecSzn and the PolyStrata contributors)
- **Qwen4-35B-A3B** and its GGUF quants — Apache-2.0

Full provenance, including the upstream commit and patch chain the engine
release was built from, is in [`THIRD-PARTY.md`](THIRD-PARTY.md).
