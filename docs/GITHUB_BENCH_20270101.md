# GitHub 社区基准对比 · 官方套件实测（2027-01-01）

本机（RTX 3060 12GB，**单卡**）用 Strata 官方基准工具 `terminal/tools/strata_bench.py --long --runs 3`
跑完整套件，与官方仓库已收录的社区基准直接对比。

- 本机配置：Qwen4-35B-A3B **GSQ-RCO-IQ3_XXS-abliterated** 融合版（trunk/pack + DFlash2 草稿 + 学习型专家档），
  q4_0 KV、prefill 8192、512K 上下文、引擎 **0.1.100**（当前最新 release v0.2.48 所带）。
- 对照数据：官方仓库 [`docs/bench-results/2026-12-28-community-rtx-3060-rtx-3080-qwen4-35b-a3b-ud-iq4-xs`](https://github.com/Niko1221/Strata/tree/main/docs/bench-results/2026-12-28-community-rtx-3060-rtx-3080-qwen4-35b-a3b-ud-iq4-xs)
  （RTX 3060 12G + RTX 3080 10G **双卡分层**，abliterated **UD-IQ4_XS**，int8 KV、128K 上下文、prefill 4096、MTP，引擎 0.1.94）。
- 原始结果（工具自动生成、已脱敏）：[bench-20270101-rtx3060/README.md](bench-20270101-rtx3060/README.md)、
  [bench-20270101-rtx3060/results.json](bench-20270101-rtx3060/results.json)。

## 同口径对比（同一官方套件，3 轮中位数）

| 测试 | 官方收录（3060+3080 双卡，UD-IQ4_XS） | 本机（3060 单卡，IQ3_XXS 融合版） | 差值 |
|---|---:|---:|---|
| short chat 解码 | 124.8 tok/s（102.4~167.7） | 104.4 tok/s（76.0~166.0） | −16%（区间重叠） |
| 4K prompt 预填充 | 1,008.3 tok/s | **1,957.6 tok/s** | **+94%** |
| 16K prompt 预填充 | 1,734.4 tok/s | **2,089.6 tok/s** | **+20%** |
| 32K prompt 预填充 | 1,941.5 tok/s | **2,042.7 tok/s** | **+5%** |
| agent 会话解码 | 178.1 tok/s（111.7~228.2） | **191.8 tok/s**（101.5~234.1） | +8%（区间重叠） |
| agent 会话 TTFT | 2.66 s | **2.11 s** | −21% |
| short chat TTFT | 0.27 s | 0.58 s | +0.31 s |

## 要点

1. **预填充全面领先**：本机 4K 预填充几乎是对面双卡 rig 的 2 倍（1,957.6 vs 1,008.3 tok/s）。
   可比因素之外的差异：本机 `prefill 8192`（对面 4096）、单卡 PCIe gen4 x16（对面 3080 走 x1 链路）。
2. **解码同档**：short chat 104.4 vs 124.8、agent 191.8 vs 178.1，两组区间互相重叠——
   对面双卡分层 + UD-IQ4_XS（更大专家）+ MTP，本机单卡 + IQ3_XXS（专家更小、驻留 6300 槽）+ DFlash2，
   两条路线在 3060 级硬件上解码能力相当。
3. **上下文余量**：本机配置 512K（对面 128K）；512K 分支命中缓存的复现见本仓库
   [docs/PREFILL_8192_20261228.md](PREFILL_8192_20261228.md) 与工作区报告。
4. **会话缓存复用低于对面**（46.5% 峰值 vs 70.8%）：`--conversation-cache-mib` 默认自动预算下，
   agent 会话部分轮次没有吃到复用；给到 8192 MiB 后 48 万 token 快照可完整 park/restore（见工作区第 20 节实测）。

## 同日其他后端实测（同 3 prompt 口径，非官方套件）

| 后端 | short / code / long（wall tok/s） | 备注 |
|---|---|---|
| Strata 融合版（本机在用） | 84~89 / 108 / 101~103 | 6304 专家槽（61.6%）+ 学习型专家档 |
| seppia v0.8.7 + IQ3_XXS GGUF | 83.3 / 100.7 / 94.0 | 5653 槽（55.2%），`--vram-budget 12gb --quant kv=seal2` |
| seppia v0.8.7 + UD-Q4_K_XL GGUF | 21.9~26.3 / 23.1~28.9 / 26.4~28.6 | 仅 2625 槽（25.6%），专家命中 0.50，不推荐 |

结论：**当前 Strata 融合版配置仍是本机最快**，seppia 可作备用栈但不能提速；
视频流行的「改设置提速」参数（kv-resident 0 / kv-grow / ple-io direct / reserve 512 等）在本机 A/B 全部噪声。

## 环境说明（脱敏）

- GPU：RTX 3060 12GB（sm_86），PCIe gen4 x16，驱动 621.47。
- 引擎：strata-q4-lite **0.1.100**（Windows x86_64 CUDA13，官方 release v0.2.48）。
- 套件：`strata_bench.py --long --runs 3`，thinking off，temperature 0，共 143 s。
- 内存 48 GB；模型与 pack 在 HDD/SATA 盘。
- 未测：正确性（本套件只测速度）、并发 burst（默认不开）。
