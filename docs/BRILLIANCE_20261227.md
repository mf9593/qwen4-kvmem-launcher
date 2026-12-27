# Brilliance（Radiance Windows 版）文章核查与本机 Qwen4 提速分析（2026-12-27）

## 0. 链接核对

用户给的链接 `https://mp.weixin.qq.com/s/fxv49-n762YT5KoKlQg3Bg` 实际打开的是**另一篇文章**：《四款本地大模型256K横评》（公众号「大模型卡牛马的研究之路」，P520 + 7900 XTX 24G，对比 Qwen3.8 125B / Muse Glimmer 30B / Qwen3.8 27B / NemoChonk 95B，262144 上下文），全文没有 Brilliance / Radiance / Qwen4-35B-A3B。按用户描述定位到原文后，以下针对 **Brilliance 专有引擎**做核查。

## 1. 原文核心主张（与用户描述一致）

- **引擎**：Brilliance = Radiance 的 Windows 社区打包版（0.4.0-rc1 / Radiance 2.6），给 Qwen4-35B-A3B 用 `.rad` 的 **IQ4R-V4** 容器 + RadixArk DFlash2 草稿器；对比通用引擎 llama.cpp。
- **宣称数字**：16G 卡上 Qwen4-35B-A3B IQ4R 档 **生成 120 tok/s、预填充 6000 tok/s**；同机对比 llama.cpp 代码 2×、长文读取 4~5×（sv-zeroone 独立实测：R9700 上 Brilliance 282 tok/s 代码、186 散文、115K 提示 13 秒 ≈ 8846 tok/s；llama.cpp R9700 约 2100、RTX 3090 约 3600 tok/s 预填）。
- **三条机制**（原文明确说 **Strata 和 Radiance 里都有同一套机制**）：
  1. 通用引擎「死三角」：预填充块 / 模型权重 / KV 缓存抢显存；专有引擎把显存当缓存层，内存 + SSD 做后盾，MoE 权重放内存、显存留专家缓存池，PLE 查词表可放 SSD。
  2. 预填充块弹性分配：预填充时从专家池临时借约 1.6G 扩大块读（专家支持 5800+ → 4700+），生成阶段归还。
  3. 流式 KV（`kv resident`）：32K 常驻显存，其余从内存流式读。

## 2. 一手来源核查：Brilliance / Radiance 在本机 RTX 3060 上完全不可运行

| 一手来源 | 关键事实 |
|---|---|
| `github.com/adamczhang/Brilliance` `docs/LOOP.md` | 插件与内核 DLL **仅含 `gfx1201` / `gfx1200` GPU 代码**（RDNA4：R9700 / RX 9070 / RX 9060 XT），"GPU launches require RDNA4"；Windows 构建基于 **ROCm 10.2 / HIP** |
| `adamczhang/Brilliance` issue #6 | Qwen4-35B-A3B 在 Brilliance 0.4.0（Radiance 2.6.0）预览支持，测试机是 **2× R9700 Windows 11**；容器为 `StillDeadcode/qwen4-35b-a3b-iq8r-df2.rad` / `davetha` IQ4R-V4 `.rad`，需 32GB 单卡或双卡 |
| `kvmem/kvmem` 后端矩阵与 `kkomia/rx7900xt-qwen4-35b-a3b` 调查 | Radiance 硬件仅 **gfx1200/gfx1201 + Linux 源码**；RDNA3 gfx1100 上 libr3d 缺 IQR，decode 比 llama.cpp 慢 2.5 倍 |
| sv-zeroone 独立实测 | "**Radiance has no NVIDIA support**"；Brilliance 0.4.0-rc1 是单开发者预览、未签名运行时 |

**结论**：本机是 **RTX 3060 12G（NVIDIA sm_86，CUDA）**，Brilliance/Radiance 没有 CUDA 内核、不支持 NVIDIA、且只认 `.rad` 容器而不认我们自融合的 GGUF trunk + Q8 PLE。**物理上装不上、跑不了，提速无从谈起。**

## 3. 关键反转：文章那套机制，我们的 Strata 融合版早就在用

文章自己也说「同一套机制在 Strata / Radiance 里都有」。逐条对照本机 `Strata control183 + q4-lite 0.1.93` 的实际配置与日志：

| 文章「专有引擎」机制 | 本机 Strata 融合版现状（已实测核验） |
|---|---|
| 显存当缓存层 + 内存/SSD 后盾；专家池 5800+ | 专家池 **5838 槽**（生成阶段），核心专家内存池 **11.28 GiB `cudaHostRegister PORTABLE` 锁页** + 2MB 大页，系统留 8G 安全线 |
| PLE 查词表放 SSD | **Q8_0 PLE 21.76 GB** 按行读 + 行缓存（探测 101,219 rows/s），与 BF16 44GB 表同源、量化误差仅 0.56%，不全表锁页 |
| 预填充块弹性借还专家池 | `--set prefill=2048 --set vram-reserve-mib=200`；Strata 同类引擎日志可见 `CUDA0 lends the prompt path up to 1.03 GB of its experts' VRAM while a prompt runs` |
| 流式 KV（32K 驻留、其余内存流式） | `--kv q4_0 --kv-resident 16384`，512K 上下文；57K 深提示 decode **125.5~127.5 t/s**（KV 命中 VRAM 90.9~94.0%，仅回读 RAM 165~219 MiB/请求） |
| decode 120 tok/s（16G 卡 IQ4R） | 本机 3060 12G + IQ3_XXS 融合 Q8：常规 **118.0 / 129.2 / 133.1 t/s**（恢复后 code 中位 137.1），数数极限 **212.5 t/s** —— **已不低于文章 Brilliance 的 120** |
| 预填充 6000 tok/s（115K，R9700 24G IQ4R） | 本机 57K 深提示预填 57,445 tok 用 39.6s ≈ **1450 tok/s**（受 3060 12G + PCIe 限制；与 R9700 24G 非同规格，不能直接横比） |

## 4. 结论与建议

1. **不能靠换 Brilliance 提速**：它是 AMD RDNA4（ROCm/HIP）专属引擎，3060 无法运行，且 `.rad` 容器与我们融合后的 GGUF + Q8 PLE 不兼容。
2. **也不需要换**：文章归功于「专有引擎」的三条机制，本机 Strata 融合版已全部具备；decode 速度（118~137 t/s）已达到甚至超过文章在 16G 卡上 Brilliance 的 120 tok/s。
3. **本机 Qwen4 的真实天花板仍是 3060 12G 显存 + PCIe**：15GB trunk 放不进 12G，专家槽 5838/10240（57%），其余每步经 PCIe/RAM 读取（探针 25.1 GB/s），DFlash2 接受率约 59~64%。已实测闭合的所有开关（KV 全驻留 524288、PIN_BY_NEED、kv-resident 8192、MTP spec3/spec2、Seppia v0.8.5、PolyStrata P1~P7）均未反超默认参数，默认即天花板。
4. **想再上台阶只能靠硬件或更小量化**：24GB+ 显存卡（让专家槽满配并启用更大 KV 驻留），或 96~128GB 对称内存；换更低比特量化（IQ4_XS 专家槽仅 4034）反而更慢。
5. 当前服务保持在标准融合版 512K（`http://127.0.0.1:18301`，slots 5838，`user_args` 干净四项），无需改动。
