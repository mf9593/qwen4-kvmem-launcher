# Third-Party Components / 第三方组件与许可

This repository contains **configuration, scripts and documentation only**. It
redistributes no model weights and no engine binaries. Everything below is
downloaded by the user, at the user's discretion, from its original publisher.

本仓库**只包含配置、脚本和文档**，不分发任何模型权重或引擎二进制。下表所有组件均由使用者自行从原始发布方下载。

---

## What this repository ships / 本仓库实际包含

| File / 目录 | Origin | License |
|---|---|---|
| `kvmem_start.py` | written for this repo | MIT |
| `scripts/bootstrap.py` | written for this repo | MIT |
| `tests/*.py` | written for this repo | MIT |
| `manifest/restore.json` | written for this repo | MIT |
| `README.md`, `README.en.md`, `REPRODUCE.md`, `PATCH.md`, `THIRD-PARTY.md` | written for this repo | MIT |

`PATCH.md` quotes a few lines of `tools/polystrata/server.py` for the purpose of
documenting a patch. That file belongs to KVMem and is Apache-2.0; the quoted
fragment is a configuration key, not creative code.

`PATCH.md` 为说明补丁而引用了 `tools/polystrata/server.py` 的少量行。该文件属于 KVMem，Apache-2.0；引用部分是一个配置键，不构成受版权保护的创作内容。

---

## What this repository does NOT ship / 本仓库不分发

| Component | Why not | Where to get it |
|---|---|---|
| Qwen4-35B-A3B GGUF weights (35 GB) | size + license hygiene; weights stay with their publisher | [unsloth/Qwen4-35B-A3B-GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF) |
| KVMem v0.20.poly1 runtime (746 MB) | size; it is a versioned upstream release | [kvmem/kvmem releases](https://github.com/kvmem/kvmem/releases/tag/v0.20.poly1) |
| API key | machine-specific secret | generated locally by `scripts/bootstrap.py` |

Only URLs, byte sizes and SHA-256 digests are published, so a restore can be
verified without trusting this repository for the bytes themselves.

本仓库只发布 URL、字节数与 SHA-256，复原时可直接对上游原件校验，无需信任本仓库提供的字节。

---

## Upstream projects / 上游项目

### Qwen4-35B-A3B

- Publisher: Qwen Team, Alibaba Cloud
- Model repository: <https://huggingface.co/Qwen/Qwen4-35B-A3B>
- License: **Apache License 2.0**
- Architecture: 40-layer hybrid MoE, 35B total / 3B active parameters, native
  1,048,576-token context, image and video input
- This repository only references it; no weights are copied, converted or
  redistributed.

### Qwen4-35B-A3B GGUF quantizations

- Publisher: Unsloth AI (`unsloth/Qwen4-35B-A3B-GGUF`)
- License: **Apache License 2.0** (inherited from the base model)
- Quant used here: **UD-Q4_K_M** — Unsloth Dynamic, 35.2 GB across two shards
- Also used: `mmproj-BF16.gguf` (vision tower) and
  `MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf` (speculative decoding head)
- Serving a quantized copy of an Apache-2.0 model is permitted; this repository
  does not do so, it only tells you where to fetch the files.

### KVMem

- Repository: <https://github.com/kvmem/kvmem>
- Release used: **v0.20.poly1** (Windows x64 builds)
- License: **Apache License 2.0**
- The release bundles an offline Python 3.12 runtime, worker executables and a
  patched PolyStrata backend; all of it is downloaded from the upstream release
  page and none of it is mirrored here.

### PolyStrata

- Repository: <https://github.com/simplexai-labs/PolyStrata>
- License: **MIT** — Copyright © 2026 Niko1221 and the Strata contributors;
  © 2026 VecSzn and the PolyStrata contributors
- The KVMem v0.20.poly1 build is based on PolyStrata commit `df2c3ff3`
  (v0.2.20-poly.10) with five patches applied on top. This provenance is
  recorded in the release's own `BUILD-INFO.json`; see `REPRODUCE.md`.

---

## Trademarks / 商标

"Qwen" and "Qwen4" are trademarks of Alibaba Cloud. "KVMem", "PolyStrata" and
"Unsloth" are the marks of their respective owners. This repository is an
independent, unofficial configuration set and is not endorsed by any of them.

"Qwen"/"Qwen4" 为阿里云商标，"KVMem"/"PolyStrata"/"Unsloth" 为各自所有者商标。本仓库是独立的非官方配置集合，与上述项目方无从属或背书关系。

---

## Disclaimer / 免责

The configurations here were measured on one machine (RTX 3060 12 GB, 32 GB
DDR4-2667, Windows). Numbers will differ elsewhere. No warranty is given; you
run this at your own risk, and you are responsible for complying with the
licenses above when you download and use the upstream artifacts.

本配置在单台机器（RTX 3060 12GB / 32GB DDR4-2667 / Windows）上实测，其他硬件上数值会不同。不提供任何担保；使用风险自负，下载与使用上游组件时请自行遵守上述许可条款。
