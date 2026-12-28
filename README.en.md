# Qwen4-35B-A3B · tuned launcher for KVMem PolyStrata

[中文](README.md) | **English**

A single-file launcher and a set of measured parameters for running
**Qwen4-35B-A3B (UD-Q4_K_M)** on the **KVMem PolyStrata** engine, tuned for
consumer hardware — specifically an **RTX 3060 12 GB with 32 GB of DDR4-2667**.

> This repository holds **scripts, a machine-readable manifest and documentation only**.
> It ships no model weights, no engine binaries and no API key.
> [`REPRODUCE.md`](REPRODUCE.md) walks through obtaining all of it from the
> original publishers.

> **2026-12-26 update:** full deployment record of the fused **uncensored (SC117 abliterated) × OpenCode LoRA** build (Q8_0 trunk + Q8_0 PLE, Strata q4-lite 0.1.93 + DFlash2): 512K code 129~135 / 256K code 137 tok/s, ~100 tok/s in a ~260K-token session, quality code_eval 8/8, code_eval2 6/6, mini-IQ 18/18. Process, flags, GitHub benchmark comparison and pitfalls: **[docs/FUSED_DEPLOY_2026-12-26.md](docs/FUSED_DEPLOY_2026-12-26.md)** (board recorded as model B560M only; now includes host-RAM pin checks, PolyStrata Windows A/B, ~212.5 tok/s burst test and DeepSeek backend tests).
>
> **🔧 Local fusion, small files only:** this repo ships **only the 13.1 MiB LoRA adapter** (`adapters/`, Apache-2.0) plus `scripts/build_adapted_trunk_cli.py` (defaults to `--dtype q8_0`, post-merge validation). Merge locally into your own GGUF shard 1 or Strata prepared trunk — no 15 GB model download or upload needed. Guide: **[docs/LORA_FUSION_GUIDE.md](docs/LORA_FUSION_GUIDE.md)**.
>
> **2026-12-27 update:** added a hardware-bound handoff & acceptance scope ("find a faster scheme on this exact machine, or state the ceiling"), sanitized host/driver/disk specs, key-free 512K start/restore commands, and full local benchmarks plus a **rejected/closed list** for Qwen4, Brilliance, full-BF16 H3, INT8 1080p and zero-cost DeepSeek tuning: **[docs/HANDOFF_20261227.md](docs/HANDOFF_20261227.md)** and **[docs/REJECTED_20261227.md](docs/REJECTED_20261227.md)**; raw records in `docs/QWEN4_LOCAL_20261227.md`, `docs/BRILLIANCE_20261227.md`, `docs/H3_BENCH_20261227.md` (board recorded as B560M only; no keys or private paths).
>
> **2026-12-28 update:** `--set prefill=2048` raised to **8192**: long-context prefill is a stable **+30~35%** (57K 39.4s→30.0s, 15.7K 10.7s→7.7s) while short/code decode is unchanged; the Strata launch bats and the standard restore script now use `prefill=8192`. Details: **[docs/PREFILL_8192_20261228.md](docs/PREFILL_8192_20261228.md)**. See also **[docs/STATUS_20261228.md](docs/STATUS_20261228.md)** (three backends × two fused models, context/output limits, thinking mode A/B, Tundra 0.1.95 deployment & benchmarks, novel-writing test).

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
python kvmem_start.py lan 2 q8_0 headroom hmib=1024 defer=4 max=32768 tb=8192 pool=196608 sess=1 ctx=200704

# dry run: resolve and print the configuration, start nothing (use this first)
python kvmem_start.py lan 2 q8_0 headroom hmib=1024 defer=4 max=32768 tb=8192 pool=196608 sess=1 ctx=200704 dry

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
| **`headroom`** | on top of `elastic`, also lend steady-decode idle VRAM to the expert cache | ✅ **add it by default**, with `hmib=1024` |
| `elastic` | lend idle prompt VRAM to the expert cache (`headroom` already implies it) | fine alone, but no long-context gain |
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
| `hmib=NNN` | 0–1024 | `headroom` borrowing ceiling in MiB (worker default 128). **Set 1024 for speed** |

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
pool + 1024 <= ctx      # server.py keeps 1024 tokens of reserve
max + 8192 <= ctx
```

---

## Two engines × two models: 4 combinations (re-tested 2026-12-24)

The same Qwen4-35B-A3B also runs on **Strata**. Two models (`GSQ-RCO-IQ3_XXS` 3.25 bpw and `UD-IQ4_XS` 4.5 bpw)
× two engines = 4 combos, launchers in [`bat/`](bat/). Measured at `temperature=0` with
[`tests/bench_4combos.py`](tests/bench_4combos.py), **two consecutive rounds per combo**.


> **Test environment: PCIe 4.0 x16 + DDR4-3200 dual-channel**
> - CPU / board / GPU: i5-11400 / B560M / RTX 3060 12 GB (GPU link runs at **PCIe 4.0 x16 under load**, drops to Gen1 when idle)
> - RAM: **DDR4-3200** (2026-12-23 runs used symmetric 2×16 GB dual-channel 3200; on 12-24 expanded to **3×16 GB = 48 GB**, where 32 GB runs dual-channel and the remaining 16 GB runs single-channel in Flex mode, still at 3200)
> - OS / storage: Windows 11, NVMe SSD
> - Software: Strata **0.2.41 / q4-lite engine 0.1.93**; KVMem **v0.20.poly1** (`defer=4`)
> - Old GitHub baseline (2026-12-17/18) platform: **H510 board (PCIe 3.0 x16) + 32 GB DDR4-2666 (2667)**, Strata **0.2.33 / engine 0.1.81**
> - Note: some resident desktop background activity (emulator / download service) was present on 12-24; decode metrics vary ±5–10% between rounds. `numbers`/`code` below are merged median/peak across all 10 runs of the 2 rounds; prefill and cold→warm decode are 2-round means.

### Latest results (2026-12-24, PCIe 4.0 + DDR4-3200)

| Combo | short `numbers` (median / max) | **16K cold prefill** (mean) | 16K decode cold→warm (mean) | `code` (median / max) |
|---|---|---|---|---|
| **Strata + GSQ-RCO-IQ3_XXS** (512K, reserve 200) | 204.9 / 210.0 | **1472 tok/s** | 108.2→120.0 | 124.4 / 130.3 |
| Strata + UD-IQ4_XS (512K, reserve 64) | 167.2 / 170.1 | 1298 tok/s | 70.7→80.2 | 97.8 / 99.7 |
| KVMem + GSQ-RCO-IQ3_XXS (196K, defer 4) | 100.6 / 103.4 | 841 tok/s | 67.3→79.0 | 81.2 / 85.0 |
| KVMem + UD-IQ4_XS (196K, defer 4) | 99.8 / 103.6 | 820 tok/s | 58.0→73.7 | 78.0 / 84.1 |

### Versus the old GitHub numbers (PCIe 3.0 + DDR4-2667 → PCIe 4.0 + DDR4-3200)

| Combo | `numbers` median: old → new | 16K cold prefill: old → new | 16K warm decode: old → new | `code` median: old → new |
|---|---|---|---|---|
| Strata + IQ3_XXS (512K) | 196.2 → **204.9** (+4.4%) | 1279 → **1472** (+15.1%) | 118.2 → 120.0 (+1.5%) | 116.5 → **124.4** (+6.8%) |
| Strata + IQ4_XS (512K) | 179.3 → 167.2 (−6.7%) | 1163 → **1298** (+11.6%) | 95.1 → 80.2 (−15.7%) | 95.5 → **97.8** (+2.4%) |
| KVMem + IQ3_XXS (196K) | 106.9 → 100.6 (−5.9%) | 815 → **841** (+3.2%) | 77.8 → 79.0 (+1.5%) | 84.0 → 81.2 (−3.3%) |
| KVMem + IQ4_XS (196K) | 90.1 → **99.8** (+10.7%) | 648 → **820** (+26.5%) | 58.1 → 73.7 (+26.8%) | 63.3 → **78.0** (+23.1%) |

- **Prefill gains the most from PCIe 4.0** (+3.2% to +26.5% across the 4 combos). Controlled tests on 2026-12-23 with the engine unchanged (0.2.33 / 0.1.81) showed **+20.6%** on 16K prefill and **+59.7%** on BF16 PLE prefill — i.e. the gain comes from **PCIe 3.0 → 4.0**, not DDR4-3200.
- **Decode barely touches PCIe 4.0**: with ~100% expert-cache hit on Strata, decode depends on VRAM bandwidth and draft acceptance. Short `numbers` peaked at **210.0 tok/s** (median 204.9) but varies between rounds; sustained decode is ~110–130 tok/s.
- **IQ4_XS drops on Strata 0.1.93** (`numbers` 179.3→167.2, warm 95.1→80.2): mixes the engine change (0.1.81→0.1.93) and background/memory-topology effects. The 2026-12-23 IQ4 prefill dip (959) recovered to 1298 here.
- **KVMem (engine unchanged) is more sensitive to memory layout and background load**: right after moving to symmetric 2×16 GB 3200 on 12-23, KVMem IQ3 hit `numbers` **113.7 / 118.5** and prefill **864**; on 12-24 with 3 sticks (Flex) and more background load it measured 100.6 / 841.
- **Extra 256K & BF16 PLE checks on this machine (2026-12-24)**: Strata 256K IQ3 `numbers` median **194.4**, 16K prefill **1468**; KVMem 256K IQ3 (`bat/256K-KVMem-IQ3_XXS.bat`) `numbers` **98.3**, prefill **847** (only 1–3% slower than 196K); BF16 PLE vs default PLE passed the **same 6/6 capability checks** (math, logic, unit-tested code, strict JSON, 82.6K-token needle retrieval) with no accuracy gain, while default PLE (loads the 11.52 GB UD-Q6_K_XL table) was faster.

### q4-lite engine A/B: `0.1.89` vs `0.1.93` (2026-12-24, strict interleaved 2 rounds)

Same environment (PCIe 4.0 x16 + DDR4-3200), same desktop launcher `bat/512K-Strata-IQ3_XXS.bat` and Control 0.1.93,
switching only the `q4-lite` engine build. PLE table (`UD-Q6_K_XL`) and all engine flags were byte-identical across all four runs.
Order: `0.1.89 r1 -> 0.1.93 r1 -> 0.1.89 r2 -> 0.1.93 r2`, 2 bench passes per boot (**20 samples** per metric per version, **4 cold prefills** per version).

| Metric | q4-lite `0.1.89` | q4-lite `0.1.93` | Takeaway |
|---|---|---|---|
| `numbers` merged median / peak | 191.55 / 207.8 (mean 196.5) | **206.3 / 207.8** (mean 204.9) | **0.1.93 median +7.7%** |
| per-bench medians (4 passes) | 206.3 / 207.1 / **190.4 / 190.3** (bimodal) | **206.4 / 206.0 / 207.0 / 206.1** | **0.1.93 stays >200 every pass; 0.1.89 dropped to ~190** |
| 16K cold prefill (mean) | **1650 tok/s** | 1479.5 tok/s | **0.1.89 11.5% faster** (non-overlapping ranges) |
| 16K decode cold / warm (mean) | 106.1 / 118.0 | 109.6 / 119.5 | Roughly equal (0.1.93 +1–3%) |
| `code` median / peak | 119.8 / 122.5 | 121.8 / 122.5 | Roughly equal |

- Recommendation: keep **`0.1.93`** for daily short chat/coding (stable ~206 short-text decode plus upstream 6–16 GB prefill-crash fixes and RTX 30-series 128K recall fix at matching speed). Use `0.1.89` only if pure long-prompt prefill speed (~1.1 s faster at 16K) matters more.
- Why `0.2.40` showed zero Qwen4 speed change earlier: upstream confirmed a feed bug (#11057) pinned Qwen4 users on `0.1.89`; the engine only moved to `0.1.93` in `0.2.41`.

**Launch flags and versions**: Strata bats in `bat/` keep `--drafting dflash2 --set pool-workers=4 --kv q4_0 --set prefill=8192 --set vram-reserve-mib=200` (`reserve 64` for IQ4_XS), `--context 524288`, plus the 256K backup `bat/256K-Strata-IQ3_XXS.bat`. On 0.2.33 we pinned q4-lite 0.1.81 historically; on 0.2.41 the bats run the default active **0.1.93** engine (`strata tune auto` confirmed current settings fastest in quick mode).

All bats use `lan` (0.0.0.0) on port `18301` (run one engine at a time) → clients need an API key: the bats read `C:\AI\api.key` into `STRATA_API_KEY` / `KVMEM_API_KEY` (same key).

**Vision**: Strata bats use `--vision on` (CPU vision tower on 12 GB cards, zero VRAM cost); KVMem has `images on`. See [`docs/STRATA.md`](docs/STRATA.md).

**Live monitor (measured 2026-12-18)**: a 303K/512K long-context conversation on RTX 3060 12 GB — 80–85 tok/s decode at 303K (114 tok/s short-increment instant), 96–98% VRAM hit, only 1.4–2.8% over PCIe:

![Strata monitor: 303K/512K long-context run on RTX 3060 12 GB, measured 2026-12-18](docs/images/strata-monitor-3060-303k-2026-12-18.png)

*Strata's built-in monitor (measured on this machine, 2026-12-18): GSQ-RCO-IQ3_XXS · 512K · 303K/512K context · 61°C · PCIe Gen3 x16 · 99% prompt reuse (a 303K-history follow-up reads only tens to a few hundred new tokens; 4.7–23.6 s per turn).*


Full flag-by-flag notes, pitfalls (`--kv nvfp4`, Basalt/STQ needs Blackwell, `no-pool`, `tune`,
`kv-resident`, pool-workers sweep 1–11 …), model mapping, quality and capability vs
DeepSeek-V4.1-Flash (~78–82%) are in [`docs/STRATA.md`](docs/STRATA.md) (Chinese).

---
## Measured on RTX 3060 12 GB / 32 GB DDR4-2667 (historical platform: PCIe 3.0, 2026-12-18)

### Recommended: `lan 2 q8_0 headroom hmib=1024 defer=4 max=32768 tb=8192 pool=196608 sess=1 ctx=200704`

| Metric | Result |
|---|---|
| Text decode, short request, steady state | **99.6 tok/s median, 100.7 peak** (defer=4; 91.1 without) |
| Same, `elastic` build | 88.3 tok/s (88.8 / 81.6 / 88.3) |
| Same, neither switch | 76.5 tok/s (79.2 / 76.5 / 63.4) |
| **85,000-token context** | **50.9 → 58.6 → 60.9 tok/s** (consecutive runs 1/2/3) |
| 85,000-token, `elastic` build | 32.7 tok/s |
| **160,000-token context** | **41.9 → 48.8 tok/s** (kept complete; VRAM only 10.2–10.4 GB) |
| **107,000-token context** | **33–36 tok/s** (real agent session) |
| 42,000-token context | 45.9 → 52.1 → 59.9 tok/s |
| Prefill, cold | 535–740 tok/s; a fresh 160K prompt takes **280–400 s** |
| Prefill, incremental turn | **1–2 s** (cache hit, only the new few dozen tokens) |
| MTP accept rate | **99–100%**, 1.50 tokens per step (old shard: 85–87% / 1.40) |
| Expert cache hit rate | 93.5% at 85K, 53–73% at 107K |
| Vision — first image / follow-up | **3.6 s / 0.73 s** |
| VRAM | 10.4–10.9 GB of 12 GB static (KV grows on demand: 10.4 at 8K, 10.9 at 42K) |
| Long prompt, 57,837 tokens | prefill 688 tok/s, 84 s, 52% RAM |

**`headroom hmib=1024` is the fix for long context.** It lends decode-time idle
VRAM to the MoE expert cache, up to 1 GB (the worker default ceiling is only
128 MiB). Measured:

- 85,000-token context: 32.7 → **50.9–60.9 tok/s** (+56% to +86%)
- 107,000-token context: 33–36 tok/s, while `elastic` managed only 32.7 at 85K
- Short requests: unchanged (the spread is ±20, no measurable difference)
- Vision: unaffected, 3.6 s first image / 0.73 s follow-up

The borrowed VRAM is returned when decode finishes, so **a VRAM snapshot will not
show it working** — only the speed changes.

### Long input behaviour (shared pool 196608)

| Input tokens | Prefill | Time | Peak RAM |
|---|---|---|---|
| 23,837 | 647 tok/s | 37 s | safe |
| **57,837** | **688 tok/s** | 84 s | **52% (safe)** |
| 170,037 | 452 tok/s | 377 s | **95% (dangerous)** |

**Safe limit: a single prompt of 100,000 tokens or less (about 180,000 Chinese characters).**

### `defer=` is the only free and lossless speed-up

The worker's own wording:

> a CPU-missed expert whose min rank in a decode / verify call is >= N is computed
> asynchronously while the card runs the next layer and merged there

Nothing is skipped - the GPU starts the next layer instead of waiting, and the missing
expert finishes in the background and gets merged. Measured A/B with `temperature=0`
so the output is deterministic:

| Metric | `defer=-1` (off) | **`defer=4`** |
|---|---|---|
| 200-token decode | 91.1 tok/s | **99.6 (100.7 peak)** |
| 41K context | 65.9 | **72.1** |
| Output SHA-256 | `2d41d0b5...` | **`2d41d0b5...` identical** |

Byte-identical, not "close enough". Contrast with switches that do cost quality:

| Switch | Mechanism | Output |
|---|---|---|
| `--defer-rank` | overlap scheduling | ✅ identical |
| `--tail-skip` / `--route-top` | drop low-ranked experts | ❌ answers change |
| `--cold-q2-lut` | cold experts to 2-bit | ❌ precision loss |

To verify: `temperature=0` plus `top_k=1`, same prompt, compare the SHA-256 of both
output strings. Comparing at the default temperature hides the difference in noise.

### Shard 1 must be the build from after 2026-12-07

Shard 1 contains **block 40, which is the MTP head**. Unsloth replaced it on 2026-12-07. Both builds
are **exactly 23,664,328,800 bytes**, yet they differ by a full performance tier:

| Metric | old build (e726deb2...) | **current build (d37d1909...)** |
|---|---|---|
| MTP accept rate | 85–87% | **99–100%** |
| 512-token decode | 70.8 tok/s | **86.7 (89.3 peak)** |
| 41K context | 45.9–59.9 | **65.9** |
| Tokens per step | 1.40 | **1.50** |

**Re-downloading shard 1 buys +22%**, and long context gains the same.

Because the size is identical, a size check cannot tell them apart. Verify the digest:

```bash
certutil -hashfile Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf SHA256
# must equal d37d19099ff3c2eebc58c0bea9e0919fb4a1a4697d61e6081660762489b5f433
```

### Pull large files through the ModelScope API endpoint

`hf-mirror.com` gives about **600 KB/s** (11 hours for 22 GB). The ModelScope **API endpoint**
reaches **17.8 MB/s** (22 minutes):

```
https://modelscope.cn/api/v1/models/unsloth/Qwen4-35B-A3B-GGUF/repo?Revision=master&FilePath=UD-Q4_K_M%2F...
```

Its `resolve` endpoint - and aria2c pointed at it - stalls at 17 MiB. Use the `/api/v1/.../repo?FilePath=`
form. Measured: 8 parallel segments with independent Range requests sustain 17.8 MB/s; more connections
do not help because that is the link ceiling.

### Choosing `ctx` and `pool`

```
ctx      200,704   <- window: how much you may send
pool     196,608   <- pool: prompt + output share this
max       32,768   <- reserved for output
reserve    1,024   <- server.py keeps this -> ctx >= pool + 1024
──────────────────────────────────────────────────────────
usable input = pool - max = 163,840 (160K)
```

**`ctx` is what you are allowed to send; `pool` is what is actually remembered.**
Past `pool` it compresses silently; past `ctx` server.py rejects the request.

A counter-intuitive measurement: **raising `pool` makes long context faster, not slower.**

| 160K-token conversation | `pool=131072` (compressed to 98K) | `pool=196608` (complete) |
|---|---|---|
| decode | 37–39 tok/s | **41.9–48.8 tok/s** |
| VRAM | 10,788 MiB | **10,202–10,380 MiB** |

A compressed KV occupies VRAM that the expert cache needs. A complete KV spills part of
itself to host RAM (`--host-mib 20480`), freeing VRAM for experts. **On a 32 GB machine,
memory is the cheaper resource.**

Cost: building a 160K conversation the first time takes **280–400 s** of full recompute.
Once built, incremental turns cost **1–2 s**. Switching sessions or letting another
request interrupt (`sess=1` has one slot) means paying that rebuild again.

### Reasoning effort `effort=` measured

Same chicken-and-rabbit puzzle, `max_tokens=256`. All seven gears answer **identically**
(23 chickens, 12 rabbits); the cost differs by 20x:

| effort | output tokens | wall time | reasoning chars | use for |
|---|---|---|---|---|
| `none` | 13 | 2.5 s | 0 | tool calls, simple Q&A |
| **`minimal`** | 15 | **1.1 s** | 0 | ✅ **best value, recommended default** |
| `low` | 62 | 2.9 s | 85 | code, multi-step reasoning |
| `medium` | 125 | 4.1 s | 201 | medium difficulty |
| `high` | 81 | 2.4 s | 126 | complex analysis |
| `xhigh` | 87 | 2.4 s | 146 | rarely needed |
| `max` | 158 | 4.2 s | 277 | reasons even on trivial prompts, not recommended |

**On easy prompts, reasoning is pure waste** — the answer is byte-identical across all gears.

**On hard prompts, reasoning eats the answer budget.** Same LRU-cache task, `max_tokens=4096`:

| effort | output | reasoning chars | answer chars | finish |
|---|---|---|---|---|
| `none` | 3056 | 0 | **9129** | stop (complete) |
| `low` | 4096 | 6747 | 5587 | **length (truncated)** |
| `high` | 4096 | 11394 | **2018** | **length (truncated)** |

Reasoning spends `max_tokens` first, so the answer gets cut — that is exactly the
"empty reply, only reasoning" symptom clients report.

This repository's `max=32768` plus `tb=8192` is safe: reasoning can use at most 8192,
leaving 24576 for the answer.

Reasoning **does not slow down token generation** (it is all decode); it only doubles the
token count. Long output measures 25–35 tok/s against 72 for short requests, but that is
the KV growing so each step reads more history, not the reasoning itself.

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
5. **Speed decays with context depth, and that is a 12 GB limit.** 99.6 tok/s on short
   requests, 72.1 at 41K, 45.9 at 160K. The KV crowds the expert cache out of VRAM, so
   MoE experts stream over PCIe. `defer=4` and `headroom hmib=1024` soften this but cannot
   remove it. Only clearing the context restores full speed.
6. **BasinKV cannot be used to go faster at long context.** Upstream BasinKV has matured
   (multi-sequence #585/#569, QSA and Q8_0 hot slab #653), but this wrapper reserves the
   switch, and upstream issues **#507 / #573** report NVIDIA Xid 13 illegal memory access
   during long prefill (15K–47K tokens) that poisons the CUDA context; both are still open.
   **160K topping out at 45.9 tok/s is this limit, not a mistuned parameter.**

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
bat/                      final optimal scripts for the 4 combos (Strata×2 + KVMem×2, 2026-12-17)
docs/STRATA.md            second engine Strata: 4-combo table, flags, pitfalls, model mapping
scripts/bootstrap.py      download + verify + extract + key generation
manifest/restore.json     machine-readable: URLs, sizes, hashes, params, checks
tests/                    quick_bench, bench_mtp, bench_4combos, probe_vision, long_prompt, full_check
REPRODUCE.md              step-by-step restore guide (bilingual)
PATCH.md                  the single required upstream patch, with context
THIRD-PARTY.md            provenance and licenses of everything not shipped here
```

Six test probes, all read-only:

| Script | What it proves |
|---|---|
| `tests/quick_bench.py` | steady-state decode speed (warm-up rounds discarded) |
| `tests/bench_mtp.py` | speculative decoding is actually active (tokens per step) |
| `tests/bench_4combos.py` | cross-combo bench: numbers / 16K context / code, decode + prefill; `python tests/bench_4combos.py <port> "<label>"` |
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
