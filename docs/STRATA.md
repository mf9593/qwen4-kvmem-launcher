# 双引擎 × 两模型：4 种搭配、最优解脚本与踩坑记录（2026-12-17）

本仓库原本只给 **KVMem (PolyStrata)** 写启动器。2026-12-16~17 我们又调了第二个引擎
**Strata 0.2.33**（同一作者体系的上游，Niko1221/Strata），并把两个模型（`GSQ-RCO-IQ3_XXS`
与 `UD-IQ4_XS`）在两种引擎上全部实测了一遍。现在覆盖 **2 引擎 × 2 模型 = 4 种搭配**。

硬件口径：**RTX 3060 12GB（独显不接显示器：`display_active=Disabled`，12GB 全给计算，测试时无显示占用）/ i5-11400（6C12T）/ 32GB DDR4-2667 / Windows 11**（显示器接核显 Intel UHD 730，另有向日葵 OrayIddDriver、GameViewer 虚拟显示适配器；`nvidia-smi` 显示 RTX 3060 display_active=Disabled）。
> 2026-12-24 硬件与版本更新：本机主板为 B560M（**PCIe 4.0 x16**），内存为 **DDR4-3200 双通道**（12-24 起为 3×16GB=48GB Flex），Strata 已升级至 **0.2.41 / q4-lite 0.1.93**。新旧对比表与测试环境说明见 [README.md](../README.md)（及 [README.en.md](../README.en.md)）；2026-12-26 无审查×OpenCode 融合版完整部署记录见 [FUSED_DEPLOY_2026-12-26.md](FUSED_DEPLOY_2026-12-26.md)。本页下方 2026-12-17~12-18 的表格/截图均为历史 **PCIe 3.0 / DDR4-2667** 平台实测记录，保留供追溯。

### 实测监控截图（2026-12-18 测试）

![Strata 监控：303K/512K 长上下文实测（RTX 3060 12GB，2026-12-18）](images/strata-monitor-3060-303k-2026-12-18.png)

*2026-12-18 本机测试，Strata 自带监控页（`http://127.0.0.1:18301/` 的「监控」标签）：Qwen4-35B-A3B GSQ-RCO-IQ3_XXS · 512K · RTX 3060 12GB / i5-11400 / 32GB DDR4-2667（显示器接核显，独显 `display_active=Disabled`）· 上下文 303K/512K（58%）· 长上下文 decode 80.5–85.1 tok/s（当时短增量瞬时 114 tok/s）· VRAM 命中 95.7–97.5% + 1.4–2.8% PCIe · 61°C / 161 W · PCIe Gen3 x16。Prompt 复用 99%：300K 历史续聊每轮只读新增几十~几百 token，整轮 4.7–23.6 s。*


---

## 1. 4 种搭配实测总表（2026-12-17 复测，含 16K 冷 prefill）

脚本：`tests/bench_4combos.py`（第 3 参数可选 `numbers` / `context16k` / `code`）。温度 0；
短文本和写代码 3 轮 64 tok 预热 + 5 轮取中位/最高。

16K 上下文：520 段中文填充，**每次加唯一随机前缀**（`【编号 xxxxxxxx】`）→ 保证首次调用是**冷 prefill**；
**COLD** 为首调（`prompt_n≈16,570`），**WARM** 为紧接的二次调用（`prompt_n=4`，命会话缓存）。

| 搭配（最终配置）| 短文本 numbers | **16K 冷 prefill** | 16K decode 冷→暖 | 写代码 code |
|---|---|---|---|---|
| **Strata + GSQ-RCO-IQ3_XXS**（reserve 200）| **196.2 / 198.2** | **1279 tok/s** | **106.2 → 118.2** | **116.5 / 125.4** |
| Strata + UD-IQ4_XS（reserve 64）| 179.3 / 183.5 | 1163 tok/s | 67.6 → 95.1 | 95.5 / 104.3 |
| KVMem + GSQ-RCO-IQ3_XXS（defer 4）| 106.9 / 112.1 | 815 tok/s | 65.3 → 77.8 | 84.0 / 85.9 |
| KVMem + UD-IQ4_XS（defer 4）| 90.1 / 99.4 | 648 tok/s | 25.3 → 58.1 | 63.3 / 79.8 |

**结论：Strata + GSQ-RCO-IQ3_XXS 三项全胜；四种搭配现在都补过了各自的调优/复测（见 §3.1）。**

### 默认思考与「有效正文出字率」实测（2026-12-18，对应「表显第一不等于有效产出」图）

用 `tests/bench_think_effective.py` 在本地 18301（Strata 0.2.33 + IQ3_XXS 512K，RTX 3060 12G）流式实测：
Qwen4-35B-A3B **默认开启思考**（返回 `reasoning_content` 与 `usage.completion_tokens_details.reasoning_tokens`）；
`chat_template_kwargs: {"enable_thinking": false}` 可完全关闭（reasoning_tokens=0）。
有效正文出字率 = 正文 tokens / 总耗时（含 prefill 与思考等待）；表显 = `timings.predicted_per_second`（decode）。

| 场景 | 默认思考：表显 / 首正文等待 / 正文:思考 tokens / 有效正文率 / 落差 |
|---|---|
| 短问 HTTP（prompt 29）| 121.5 tok/s / 1.73 s / 44:172 / 21.2 tok/s / 5.7×（占表显 17%）|
| 短问 9.11 vs 9.9（prompt 45）| 101.7 / 1.38 s / 55:88 / 31.8 / 3.2× |
| 长思考数学题（prompt 67）| 148.1 / 5.85 s / 827:790 / 71.8 / 2.1× |
| **16K 冷 prefill**（prompt 16,571）| 72.1 / **14.95 s** / 48:96 / **3.1** / **23.3×（占 4.3%）** |

| 关思考（enable_thinking=false）| 表显 / 首正文等待 / 正文:思考 / 有效正文率 / 落差 |
|---|---|
| 短问 HTTP | 69.2 / 0.20 s / 39:0 / 51.6 / 1.3× |
| 短问 9.11 vs 9.9 | 133.7 / 0.29 s / 53:0 / 78.7 / 1.7× |
| 长思考数学题 | 158.3 / 0.44 s / 533:0 / 140.5 / 1.1× |
| 16K 冷 prefill | 88.5 / 12.26 s / 53:0 / 4.1 / 21.4×（占 4.7%）|

- 图里「26× 落差」（154.93 → 5.96）在本机 16K 冷 prefill 上同量级复现（72.1 → 3.1，23.3×）。
- **但归因不是「默认思考」**：16K 冷 prefill 下关思考仍有 21.4×（4.7%），落差主要来自 **prefill 占掉 wall 时间**（16K 冷 12.3–13.6 s，占 15.5 s 总耗时的 ~87%）；思考只占少数。
  短问题场景才是思考主导（HTTP：默认 5.7× → 关思考 1.3×；9.11：3.2× → 1.7×）。
- 图里轨 A（Splash + Flash-Next）与轨 B（llama-server + Qwen4）同时换了模型+引擎，不是同模型对照；且 M5 Max 128G 的数字本机无法原样复现。
- 本地内存账：Strata 4 进程 WorkingSet ≈ 8.3 GiB（strata 7.0 + vision 1.0 + serve 0.18 + control 0.07）+ 显存 11.1/12 GiB ≈ 19.4 GiB（对比图里 92.1 / 50.1 GiB，平台/量化/上下文不同不可横比）。
- 用法建议：不需要思考时请求加 `chat_template_kwargs: {"enable_thinking": false}`；长上下文场景评估体验要看「首正文等待 + 有效正文出字率」，不能只看 decode tok/s。

### Betelgeuse 0.10.0（Windows）实测：未过 100 tok/s 线，弃用（2026-12-18）

Betelgeuse（Betelgeuse-AI）是基于 llama.cpp 的 C++ 推理引擎，主打消费卡的长上下文（host-backed NVFP4 KV，BasinKV）。
本机 `C:\AI\_betelgeuse\betel` 是 0.10.0（build-info: commit c4a4d2f, cuda13, Windows；标注 compile-tested, 无 GPU 实跑验证）。
`_models.md` 推荐目标 UD-IQ4_XS + Sagittarius-A DFlash2 MXFP4 draft，legacy 4K 配置（`-c 4096 -ngl 99 -cmoe
--moe-cache-mib 4096 --spec-type draft-dflash2 --spec-verify batched --prefill-ubatch 4096 --prefill-min-tokens 4096`）。

实测（RTX 3060 12G / 32GB / Windows，按上述脚本原参数，18301 端口，6 s 就绪）：

| 目标 | numbers decode（关思考）| code decode（关思考）| prefill（~1.4K prompt）| 上下文 | 显存 |
|---|---|---|---|---|
| IQ3_XXS | 68.2（83.2）| 43.5（42.5）| ~355 tok/s | 4096（>4096 报 400）| 7.5 GiB |
| UD-IQ4_XS（官方推荐）| 55.3（61.5）| 35.5（27.0）| ~241 tok/s | 4096 | 7.8 GiB |
| 对比 Strata + IQ3_XXS | 195.8 | 114.8 | 1279（16K）| 524288 | 11.1 GiB |

另：默认开启 reasoning preserve（`--no-reasoning-preserve` 才能关），不关思考时 numbers/code 200–400 tokens 全部进
`reasoning_content`、`content` 为空。**结论：两种目标都不超过 100 tok/s 线（且窗口仅 4K），按约定弃用，已删除
`C:\AI\_betelgeuse`（2.6 GB，含安装包/解压目录/draft）。** README 另提到 v0.10.1 route-pipeline/elastic 配置（Linux 研究构建），未在本机实测。
- 版本核对（2026-12-18）：Betelgeuse GitHub 最新 release 即 **v0.10.0**（2026-12-10 发布；列表中仅 v0.10.0 / v0.8.0 / v0.7.0-alpha / v0.6.0-alpha，v0.9.0 的 release 已删）；README 里的 v0.10.1 尚未发 release。所以本机实测用的就是最新正式版。
- 同日 Strata 也发了 **v0.2.34**（2026-12-18 07:00 UTC；control/engine/q4-lite 均 0.1.84），本机现为 0.2.33（control 0.1.83）+ q4-lite pin 0.1.81，未升级。0.2.34 对 NVIDIA 的新东西：opt-in `STRATA_KQP_CUDA_FAST=1`（RTX 30/40/50，Q2_K/Q3_K 专家融合 prefill 核）、若干 Windows/Control 修复；主力改动偏 AMD/Mac。



| 搭配 | 是否最优 | 调过什么 |
|---|---|---|
| Strata + GSQ-RCO-IQ3_XXS | ✅ 是 | DFlash2 / 引擎 pin 0.1.81 / pool-workers=4 / kv q4_0 / prefill 2048 / vram-reserve 200 逐项扫出 |
| Strata + UD-IQ4_XS | ✅ 补调后 | 只改 `vram-reserve-mib=64` 更优（借用 176.3 → 179.3；单测 182.8）；`kv q4_0` 无影响；pw 3≈4 |
| KVMem + GSQ-RCO-IQ3_XXS | ✅ 复测 | defer 轴复测 2/4/6 → **4 最优**（106.9 / 96.3 / 95.0）；hmib 已是上限 1024 |
| KVMem + UD-IQ4_XS | ✅ 复测 | defer 4 vs 6 → **4 最优**（90.1 vs 85.8）；同一组 KVMem 参数成立 |

> 与上一版相比：旧表的 16K 列是**暖**值（命了会话缓存 `prompt_n=4`）；本表用随机前缀重测出**冷 prefill**，
> 其余三项也一并重测（同日内 ±5–10% 属噪声）。KVMem 16K prefill 旧记 833/690 → 今日 815/648，同量级。

**KVMem 在这个口径下两项都不如 Strata**；它的价值是 200K 上下文的天然窗口（Strata 0.2.33 的
`--context` 最高 256k，默认我们用 128k）和看图画图等原有特性，不再是“高吞吐”路线。

补充：Strata 0.2.32 + DFlash2 的 128K 上下文实测（128K 派单）——

| 场景 | prompt_n | prefill | decode |
|---|---|---|---|
| 16K | 16,558 | 1500 tok/s | 104.2 tok/s |
| 128K | 127,618 | 1524 tok/s | **102.7 tok/s** |

即 16K→128K decode 只掉 1.4%（KV 压缩 + KV streaming 99.9% 命中显存）。

### 256K 上下文实测（2026-12-17 晚）

用 `_bench_256k.py`（7,800 段填充 → `prompt_n`≈**256,330**，max_tokens 64 取 decode）四组各一次：

| 搭配 | 256K prompt_n | prefill | decode |
|---|---|---|---|
| Strata + IQ3_XXS | 256,330 | **1138 tok/s** | **62 tok/s** |
| Strata + IQ4_XS | 256,331 | 1021 tok/s | 42 tok/s |
| KVMem + IQ3_XXS | 256,331 | 457 tok/s | 17 tok/s |
| KVMem + IQ4_XS | 256,329 | 442 tok/s | 18 tok/s |

- Strata 端 `--context 256k` 直接起（`max_model_len 262144`）；KVMem 端要临时 `ctx=262144 pool=261120`
  （bat 默认 200704/196608，256K 只在本表测试用过；KV 预算 5.6 GB，32G 内存能扛）。
- 256K 下 decode 相比 16K 暖值（§1 表右列）：Strata 118→62（−47%）、95→42；KVMem 78→17、58→18。
- 长上下文里 Strata 的 prefill 仍是 KVMem 的 2.1–2.3 倍（1138 vs 457）。

### 看图（vision）四搭配实测（2026-12-17 晚）

之前 4 个搭配里有 3 个看不了图：Strata 两个 bat 是 `--vision off`（调优时为省显存），
KVMem+IQ4_XS 是因为 `IQ4_XS` 目录没有 `mmproj-BF16.gguf`。补齐后 4 种都能看图：

1. `IQ3_XXS\mmproj-BF16.gguf`（0.9 GB）拷一份到 `IQ4_XS\`（两模型同源，投影通用）。
2. Strata bat `--vision off` → **`--vision on`**：12 GB 卡自动走 **CPU 视觉塔**
   （日志 `strata-vision: own tower (qwen3vl_merger, 27 layers, width 1152) loaded in 1.5 s, on the CPU, 6 threads`），
   **不占显存、不减速**：槽 6450 vs 6452；numbers 196.9/198.9 vs 196.2/198.2（想用 GPU 视觉塔用 `--vision gpu`）。
3. KVMem 两 bat 参数未动（目录里有 mmproj 就 `images on`）。

测试图 `_vis_test.png`（480×360：左上红块、右下绿块、中间点阵大字 “42”），问题「左/右颜色 + 中间数字」，temperature 0：

| 搭配 | 首次（冷）| 第二次 | 回答 |
|---|---|---|---|
| **Strata + IQ3_XXS** `--vision on` | **4.6 s**（prompt 229 tok，生成 90.8 tok/s）| 0.7 s（缓存，121.9 tok/s）| 红/绿/42 ✅ |
| Strata + IQ4_XS `--vision on` | 5.5 s（42.4 tok/s）| 0.8 s（83.0 tok/s）| 红/绿/**+2** ⚠️（把 4 看成 +）|
| KVMem + IQ3_XXS | 9.6 s（47.3 tok/s）| 1.8 s（74.9 tok/s）| 红/绿/42 ✅ |
| KVMem + IQ4_XS | 24.1 s（35.2 tok/s）| 3.0 s（73.1 tok/s）| 首次 红/绿/**2** ⚠️；续问 红/绿/42 ✅ |

**结论**：4 种现在都能看图；**Strata 明显更快**（首图 4.6–5.5 s vs KVMem 9.6–24.1 s；续问 0.7–0.8 s vs 1.8–3.0 s）。
颜色题全对；点阵数字 “42” 上 **IQ4_XS 两次都读错成 +2 / 2**，IQ3_XXS 两次全对 → **看图识字建议用 IQ3_XXS + Strata**。
Strata 的 CPU 视觉塔零显存代价（槽 6452→6450、numbers 196.2→196.9 均噪声内），bat 已改 `--vision on`。

> 补充：试 `--vision gpu`（强制 GPU 视觉塔）：0.1.81 Windows 包日志仍是 `strata-vision: own tower … on the CPU, 6 threads`，
> 首图 4.6 s / 续问 0.8 s、槽 6450 全不变 → **这个包只有 CPU 视觉塔**（`--vision on` 的规则是 <24 GB 用 CPU reader，这里即使强指 gpu 也落 CPU）。
> 另外 12G 卡的显存已用 11.1/12 GiB（6450 专家槽 + KV），也没有余量常驻 GPU 视觉塔（此前 KVMem 口径约 1.2 GiB）。

### 网友方案对照：`Sisyphbaous-DT-Project/qwen4-35b-a3b-8gb-vram-512k-146toks`（2026-12-17 晚）

该仓（49★）在 **RTX 4070 Laptop 8GB + 32GB（WSL2 26GB）** 上自编译 Strata 0.1.73 + 4 个源码补丁
（dflash2 PR / IQ2 down / dflash2 config / 512K optimization）+ 一组 `STRATA_*` env。核心：
**K8V4 KV + 全专家内存池**（16.25 GiB 全进 RAM、10 GiB 锁页）+ 1100 显存热槽（8G；建议 12G 用 3000–3600）
+ `--kv-resident 20480` + 四核备料（`STRATA_STAGER_CPUS` 补丁）+ DFlash2 Q4 + 稳定性补丁；
口径：512K 生成 51.0 / prefill 1208，16K 63 / 1519，峰值 146.4。

我们（3060 12G + 32G Windows + 官方二进制 0.1.81）把能搬的都试了：

| 网友的招式 | 我们的实测 | 结论 |
|---|---|---|
| `STRATA_PREFILL_LM_TOKENS=6144`（`--prefill 2048`）| 16K 冷 prefill 1293 vs 1279；256K prefill 1128 vs 1138；numbers 193.1 | 无变化（噪声内）|
| `--kv k8v4` | numbers 185.5 / code 112.8（vs q4_0 的 196.2 / 116.5）；槽 6416 vs 6450 | 128K 内略慢，不换 |
| `--draft-conf 0.55` | 0.5 已测：195.0 / 112.7；0.2：187.0 / 116.4 | 无收益 |
| `STRATA_STAGER_CPUS` / 512K 等源码补丁 | 0.1.81 二进制 `STRATA_STAGER_CPUS` 0 命中，需源码重编译（Linux/WSL2）| 用不上 |
| 全专家内存池（`--ram-keep-gib 2` + 16.25 GiB 池）| 我们的 IQ3_XXS 目录 47 GB（含 PLE 21.8 GB），32G Windows 装不下；此前 `--kv-resident 20480` 中性（193.8）| 不适用 |

**顺带发现**：我们引擎 `--context` 接受任意 token 数 → **`--context 524288` 能直接起**（`max_model_len 524288`），
不需要他们的 512K 补丁。实测（`_bench_256k.py` 15,600 段 → prompt_n **519,330**）：

| | prompt_n | prefill | decode | wall（64 tok）|
|---|---|---|---|---|
| **Strata + IQ3_XXS @512K** | 519,330 | **965 tok/s** | **49 tok/s** | 539.8 s |

对比其 4070 Laptop 8G 口径（512K：51.0 / 1208）：**decode 相当（49 vs 51），prefill 低 ~20%（965 vs 1208）**。
→ 「512K 日用档」我们这边也能做到且不用换引擎；日常 128K 主档的 16K/256K decode（106–118 / 62）
仍高于他们同档数字（16K 63 / 256K 57.6；口径不同——他们 1,024-token 生成、我们 200）。

**2026-12-17 晚：主 bat 已升 512K** —— `bat/512K-Strata-IQ3_XXS.bat` / `512K-Strata-IQ4_XS.bat`
的 `--context` 改为 `524288`；另留 **256K 备份脚本** `bat/256K-Strata-IQ3_XXS.bat`。
512K 下槽 5929（128K 是 6450），短文本几乎不变：numbers 195.8（128K 196.2）、code 114.8（116.5）。

**关于源码补丁能不能搬到 Windows**：他们的补丁在 **Linux（GCC + CUDA 13 + Ninja）** 编；
Windows 端的 `qwen4-start.cmd` 其实是 `wsl.exe` 调 WSL2 里的 Linux 引擎 + TCP 转发。
**Linux ELF 不能直接在 Windows 原生跑**；要在 Windows 原生用只能拿 MSVC 19.44+ / CUDA 13 重编（且补丁针对 0.1.73，
我们已是 0.1.81，未验证）。当前这台机的 5 个 bat 仍是原生 Windows Strata（0.2.33 control + 引擎 0.1.81）。

---

## 2. 四种搭配的最优解脚本（`bat/`）

| 搭配 | 脚本 | 端口 |
|---|---|---|
| Strata + IQ3_XXS | `bat/512K-Strata-IQ3_XXS.bat` | 18301 |
| Strata + IQ4_XS | `bat/512K-Strata-IQ4_XS.bat` | 18301 |
| Strata + IQ3_XXS（256K 备份）| `bat/256K-Strata-IQ3_XXS.bat` | 18301 |
| KVMem + IQ3_XXS | `bat/196K-KVMem-IQ3_XXS.bat` | 18301 |
| KVMem + IQ4_XS | `bat/196K-KVMem-IQ4_XS.bat` | 18301 |

**统一地址与密钥（2026-12-18 起，5 个脚本一致）**：所有脚本都是 `http://127.0.0.1:18301/v1`
（局域网 `http://192.168.1.129:18301/v1`），密钥统一读 `C:\AI\api.key`（`Authorization: Bearer <key>`）。
Strata 侧 bat 用 `set /p STRATA_API_KEY=<C:\AI\api.key` + `--api-key-env STRATA_API_KEY`；
KVMem 侧 bat 用 `set /p KVMEM_API_KEY=<C:\AI\api.key` + `set KVMEM_PORT=18301`（`kvmem_start.py` 支持 `KVMEM_PORT`，默认 18200 不变）。
一次只跑一个引擎，换脚本前先 `strata launch --stop` / 关掉 KVMem 窗口。

**中文信息面板（每个 bat 启动前打印）**：API 地址（本机+局域网）、网页界面、模型名称、模型文件、
说明（引擎/参数/上下文/看图）、参考速度（短文本/写代码/16K 冷 prefill）、不同上下文实测速度（16K/256K/512K 或 196K）、
实测看图耗时、API 密钥、请求头、curl 示例；启动成功后再打印 `[完成]` 并打开 `strata monitor`。

**网页客户端**：不用另装桌面客户端，Strata 自带单页网页 UI `http://127.0.0.1:18301/`（Chat / Monitor / Settings，
页面本身免 key，API `/v1/*` 仍要 Bearer key）。

**启动后的监控方式（2026-12-18 更新）**：3 个 Strata bat 在 `launch` 成功后先**重新打印「启动信息」**
（API 地址/局域网/网页/模型/密钥/请求头/curl 示例），再用 `choice` 选监控方式（8 秒不选默认 1）：
- **1 = 网页监控**（推荐）：bat 用 `clip < C:\AI\api.key` 把密钥复制到剪贴板，再 `start "" "http://127.0.0.1:18301/"` 打开网页。
  网页首次需填密钥：「关于」页 Settings → `API key` 粘贴（或点右上角「需要 API 密钥」），存在浏览器 localStorage（`strata.apikey`），只填一次；
  「监控」标签读的是 `/metrics?requests=all`（`/metrics` 无 key 返回 401，所以没填时全是 `-` / No requests yet）。
- **2 = 终端监控 TUI**（`strata monitor`）：TUI 里按 **`7` Connect** 看地址/密钥/客户端接入（`k` 显示 key、`c` 复制、`Esc` 返回），
  按 **`b`** 直接打开网页监控，按 `q` 退出。
- **3 = 不打开监控**：服务在后台跑，直接关窗口即可。
两种方式退出/看完后，bat 都会再打印一段「服务仍在运行」摘要（API 地址 + 网页 + 模型 + 密钥 + 停止命令），不会再被监控界面盖住。

**启动后的 token 计数监控**：3 个 Strata bat 在 `launch` 成功返回后，直接用统一 key（`set /p STRATA_API_KEY=<C:\AI\api.key`）
运行 `strata monitor --url http://127.0.0.1:18301 --credential-env STRATA_API_KEY`
（Overview / Requests：请求数、每条 in/out token 计数、tok/s、显存；按 `q` 退出监控，服务继续在后台跑）。
KVMem 两个 bat 前台跑，窗口里直接逐条打印 `[strata] answering: N of max M tokens, X tok/s` / `done: N tokens in T s`。
KVMem bat 的 python 解析与旧版 `启动Qwen4_KVMem.bat` 一致（优先 `%KVMEM_ROOT%\runtime\python\python.exe`，
退回 `C:\KVMem\kvmem-v0.20.poly1\runtime\python\python.exe`，再退回 PATH 的 `python`）。

### 2.1 Strata 最优命令（IQ3_XXS）

```bat
cd /d C:\AI\_strata\control183
set /p STRATA_API_KEY=<C:\AI\api.key
call bin\strata.cmd launch --model-path "C:\AI\Model\IQ3_XXS" --model gsq-rco-iq3_xxs ^
  --family qwen4-35b-a3b --context 524288 --vision on --tune skip --access lan ^
  --api-key-env STRATA_API_KEY --port 18301 --no-tui --yes --feed "C:\AI\_strata" ^
  --drafting dflash2 --set pool-workers=4 --kv q4_0 --set prefill=2048 --set vram-reserve-mib=200
```

IQ4_XS 只换 `--model-path "C:\AI\Model\IQ4_XS" --model UD-IQ4_XS`，并把 `--set vram-reserve-mib=200`
改成 **`--set vram-reserve-mib=64`**（IQ4_XS 单独扫出来的更优点；其余不变）。

**前置（关键 4 件，缺一不可）**：

1. **control 0.2.33**：`strata-control-0.1.83-windows-x86_64.zip`（60.9 MB）解压到 `C:\AI\_strata\control183`；
2. **本地 feed**：0.2.33 的 `strata-feed.json` + `strata-feed.json.sig` 放到 `C:\AI\_strata\`，`--feed` 指它
   （这机器直连 GitHub 不通）；
3. **q4-lite 引擎 pin 0.1.81**（0.2.33 自带的 0.1.83 有回归，见 §4.1）：写文件
   `C:\Users\poxiao\AppData\Local\Strata\components\shapes\q4_lite\.updates\state.json`：
   ```json
   {"engine": {"pinned": "0.1.81-windows-x86_64-cuda-cuda13"}}
   ```
   删掉该文件即回到 newest（0.1.83）。
4. **DFlash2 drafter 包**：`D:\Strata-data\dflash2\qwen4-35b-a3b-dflash2.q4_0-selq4.pack`。
   下载命令：`strata drafting fetch --family qwen4-35b-a3b --model gsq-rco-iq3_xxs --mode dflash2`（0.79 GB）。

启动约 60–64 秒就绪；日志里应有：
`DFlash2 drafter on (... qwen4-35b-a3b-dflash2.q4_0-selq4.pack ...; windows up to 8 tokens; no MTP layer is loaded`。

**API key（`--access lan`，统一密钥）**：`--access lan` = 绑定 0.0.0.0（局域网也能连）；5 个脚本统一从 `C:\AI\api.key`
读 key（Strata bat 通过 `--api-key-env STRATA_API_KEY` 把它作为本次启动的 key，KVMem bat 用 `set KVMEM_API_KEY=`），
客户端一律带 `Authorization: Bearer <C:\AI\api.key 内容>`。查看当前 key：`type C:\AI\api.key`。
不想带 key 就把 bat 里 `--access lan` 改回 `--access local`（只本机可连、免 key）。
`tests/bench_4combos.py` 会自动从 launch json 里找 Strata key（KVMem 端口 18301 时同样读 `C:\AI\api.key`）。

### 2.2 KVMem（原 README 路线，统一端口 18301）

```bat
cd /d C:\AI
set /p KVMEM_API_KEY=<C:\AI\api.key
set KVMEM_PORT=18301
set KVMEM_MODEL=C:\AI\Model\IQ3_XXS\Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf
python kvmem_start.py lan 2 q8_0 headroom hmib=1024 defer=4 max=32768 tb=8192 pool=196608 sess=1 ctx=200704
```

IQ4_XS：`set KVMEM_MODEL=C:\AI\Model\IQ4_XS\Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf`，其余不变。
KVMem 是 LAN 模式，调 `/v1/*` 要带 `Authorization: Bearer <C:\AI\api.key>`（`tests/bench_4combos.py`
对 18301 端口会自动带上）；模型 id 是 `Qwen4-35B-A3B`。

---

## 3. 参数为什么是这些值（Strata + IQ3_XXS 优化路径）

| 阶段 | numbers 中位/最高 | code 中位/最高 | 备注 |
|---|---|---|---|
| 0.2.32 + MTP | 154.6 | 112.1 | 基线 |
| **+ DFlash2**（0.2.32）| 186.1 / 196.4 | 120.0 / 121.6 | **+20%**，最大单项 |
| 0.2.33 + 引擎 0.1.83 | 160.5 / 173.1 | 102.5 / 107.2 | ❌ 回归 −14% |
| 0.2.33 + pin 0.1.81 | 177.7 / 193.6 | 110.6 / 113.6 | 回到正轨 |
| + pool-workers=4（扫 1/2/3/4/5/11）| 189.3 / 196.1 | 114.3 / 117.7 | 11 个核 → 149.6 崩 |
| + `--kv q4_0` 单独 | 176.4 / 197.4 | 106.4 / 114.5 | 单独无收益（只多 65 槽）|
| + `--set prefill=2048` | 182.0 / 197.8 | 109.9 / 113.6 | 单独无收益 |
| **+ `--set vram-reserve-mib=200`** | **196.6 / 197.2** | **115.3 / 122.8** | **真正杠杆**：960→200，槽 5695→6452（63%）|
| 同上 reserve=64 | 194.6 / 199.1 | 109.0 / 127.3 | 6574 槽；峰值最高但中位回落、更险 → 不选 |

**逐项解释**：

- `--drafting dflash2`：比模型自带 MTP 快 **+20%**（numbers 154.6→186.1）。DFlash2 与 MTP **互斥**，
  日志确认 `no MTP layer is loaded`。注意 0.2.33 notes 里那个“DFlash2 被悄悄换 MTP”的坑只影响
  `.strata` 官方包档（Compact/Balanced/Ultra）；我们这种 GGUF（GSQ-RCO-IQ3_XXS）在 0.2.32 就已经是真的 DFlash2。
- `--set pool-workers=4`：用 worker 数与 CPU 参与的扫描（1/2/3/4/5 默认/11）：
  1→168.9、2→192.7、3→190.4、**4→189.3（code 最高）**、5→177.7、**11→149.6（code 79.3 崩）**。
  4 是甜点，11 个线程反抢 CPU/带宽跌 30%。
- `--kv q4_0`：KV 从 int8 减半（约 5.9 KB/token）。**单独没收益**（只多 65 槽，5695→5760）；
  与 reserve 拉满一起用属于“顺手给缓存再加一点槽”。想保 KV 精度可以去掉，掉的量在噪声内（~1%）。
- `--set prefill=2048`：降低 prefill workspace；单独测 2048 vs 4096 无差；保留只为“不占显存”。
- `--set vram-reserve-mib=200`：默认 960 MiB 的保留压到 200 MiB → 空闲 7.73→7.80 GiB →
  expert cache 槽 5695→**6452（63%）** → 吞吐中位 +4%（189.3→196.6），code 峰值 122.8。
  这是整套里**唯一一个单独就能拿收益**的开关。压到 64 MiB 能到 6574 槽、单次 199.1，
  但中位 194.6、code 中位 109 回落，且余量只剩 ~600–700 MiB → 选 200 更稳。
- `--tune skip`：`strata tune auto`（quick + allow-small-differences + allow-not-repeatable）
  跑完的结论是 “Your current settings are already the fastest we found. Nothing was changed”，
  存了 preset `IQ3_XXS 128K – Full speed`；`Learn which experts to keep` 这台**不适用**
  （`this PC does not match: resident ram`）。不值得再跑。
- `--context 524288`（512K，主 bat 默认）：直接起（`max_model_len 524288`），槽 5929；`--context 256k` 也能起（`262144`，槽 6450）
  —— 256K 已作为备份脚本 `bat/256K-Strata-IQ3_XXS.bat` 保留；128K 时代槽 6450 也一样（KV 变小后槽位不再涨）。

### 3.1 其余三种搭配的补调/复测（2026-12-17 晚）

**Strata + UD-IQ4_XS**（原“借用”→ 补扫；其余同 IQ3 参数）：

| 变体 | numbers 中位/最高 | 结论 |
|---|---|---|
| 借用：reserve 200、kv q4_0、pw4 | 176.3 / 181.5 | 基线 |
| **V1：reserve 64、kv q4_0、pw4** | **182.8 / 184.1** | ✅ 更优，**定稿用它** |
| V2：reserve 200、kv int8（去 q4_0）、pw4 | 176.5 / 181.2 | kv 无影响 |
| V3：reserve 64、kv q4_0、pw3 | 182.3 / 185.7 | pw3≈pw4（噪声内）|

定稿 reserve 64 后全量复测：numbers 179.3/183.5、16K 冷 prefill 1163 tok/s、16K decode 67.6（暖 95.1）、
code 95.5/104.3；与“借用”的全量（176.3 / 72.5 / 99.7）同档，numbers 略高（+1.7%）。→ 标 ✅ 已单独调过。

**KVMem + GSQ-RCO-IQ3_XXS / UD-IQ4_XS**（沿用配置复测 defer 轴；`hmib` 已是上限 1024 无可再扫）：

| 模型（numbers 中位/最高）| defer=2 | **defer=4** | defer=6 | 结论 |
|---|---|---|---|---|
| IQ3_XXS | 95.0 / 110.4 | **106.9 / 112.1** | 96.3 / 104.8 | **4 最优** |
| IQ4_XS | — | **90.1 / 99.4** | 85.8 / 100.2 | **4 最优** |

→ 两组 KVMem 沿用参数（`hmib=1024 defer=4 pool=196608 sess=1 ctx=200704`）在这两个模型上均成立，不换。

### 3.2 写代码为什么只有 ~116（到不了 190）—— 和 draft-conf 试验

DFlash2 的每轮 verify 窗口 ≈37–39 ms（两种 prompt 一样），吞吐 = 每窗接受的 token / 窗时：

| prompt | drafts 接受 | 实测 decode |
|---|---|---|
| numbers（1..120，重复度高）| 159/169 = **94%** | 196–202 tok/s |
| code（C++ ring buffer，400 tok）| ~215–250 / 330–400 = **~65%** | 113–125 tok/s |

→ **瓶颈是草稿接受率（内容属性）**，不是窗口或显存。窗口本身上限见 `--draft-cap`（Ampere 8.6 走的默认由
`--spec` 决定，日志显示 up to 8 tokens），`--draft-conf` 默认 0.35（Ampere 8.6 专属默认）。
试过 `--set draft-conf=0.2` / `0.5`（其余不变，numbers+code 各 5 轮）：

| draft-conf | numbers 中位/最高 | code 中位/最高 |
|---|---|---|
| 默认 0.35 | 196.2 / 198.2 | 116.5 / 125.4 |
| 0.2 | 187.0 / 193.1 | 116.4 / 120.0 |
| 0.5 | 195.0 / 197.0 | 112.7 / 139.1 |

→ 两个方向都无收益（code 峰值 139 是单次噪声）。**3060 12G 上 code 的现实上限 ~116–125 tok/s**，
要到 190 得换卡；DPrompt 里如果有大量重复（suffix/lookup）才可能例外。

---

## 4. 踩坑记录（2026-12-17，热乎）

### 4.1 🔴 0.2.33 的 q4-lite 引擎 0.1.83 是回归，pin 回 0.1.81

| 引擎 | numbers | code | code-high |
|---|---|---|---|
| 0.1.81（0.2.32 时代 / pin 后）| 186.1 / 196.4 | 120.0 / 121.6 | 112.8 / 114.2 |
| **0.1.83（0.2.33 新引擎）** | **160.5 / 173.1** | **102.5 / 107.2** | **95.3 / 97.2** |

−14%~−15%，且**不是配置问题**：两边启动参数、DFlash2 窗口（8 tokens）、draft 接受率
（158/169 vs 157/174）都一致，日志同样 `DFlash2 drafter on ... no MTP layer is loaded`。
0.2.33 还重写了 `expert-profile-40x256.bin`（18:53，校准专家序生效）——也没有收益。

**怎么 pin**：`strata components use 0.1.81` 会报 `'0.1.81' matches more than one installed engine`
（两个 shape 的文件夹同名），所以手写
`...\components\shapes\q4_lite\.updates\state.json` → `{"engine": {"pinned": "0.1.81-windows-x86_64-cuda-cuda13"}}`。
写完后 `components engines` 显示 q4_lite 的 0.1.81 为 in use。
**确认过 0.2.32 的 control（0.1.82）也认这个 pin 文件**。删掉该文件 = 回 newest。

### 4.2 其他坑（都实测过，别再走）

| 试了什么 | 结果 |
|---|---|
| `--kv nvfp4` | ❌ `argument --kv: 'nvfp4' is not a memory format. Choose one of: int8, q4_0, k8v4, fp16, fp8, k8v8`（NVFP4 KV 是 Blackwell sm_120 专属）|
| **Basalt / STQ 包**（.basalt 容器，含 STQ-Trellis、nvfp4 KV、1M 上下文）| ❌ **主卡必须 Blackwell（sm_120）**；Ampere sm_86（3060）只能当 multi-GPU 的 peer 且只限 Flash-Next/GLM/DeepSeek/Hy4。视频里“12G 卡闭眼冲”是把 5080 锁显存到 10.5G 模拟出来的，不是 3060 实测 |
| `--set no-pool=1` | ❌ 引擎直接起不来：`verify: needs the profile-filled VRAM expert tier (--expert-profile and --expert-cache)` |
| `--cpu-coexec N` | ❌ launch help 写明 **Ling-3.2-Air only**；q4-lite 引擎二进制里 0 个 `cpu-coexec` 串。CPU 参与走的是另一条 `--pool-workers` |
| `--set kv-resident=20480` | 🟡 能跑（KV streaming 到 pinned RAM，日志 `resident RAM mode: 5.11 GiB ... 0 blob reads from the file`），槽 6432、numbers 193.8 / code 114.5 —— 中性，无收益 |
| `--context 256k` + kv-resident | 🟡 能起（`max_model_len 262144`），槽 6432；Strata 最高 256k，不是 1M |
| `--kv q4_0` / `prefill=2048` 单独 | 🟡 无收益（见 §3），必须配 reserve 200 才见真章 |
| `--set vram-reserve-mib=64` | 🟡 6574 槽、numbers 峰值 199.1，但中位 194.6 / code 109 回落，余量只剩 ~600 MiB，不选 |
| `strata tune auto`（全开）| 🟡 0 收益；`Learn which experts to keep` 不适用（`resident ram` 不匹配）|
| `--kv-resident` 之外的 1M 上下文 / nvfp4 路线 | ❌ 只能换 Blackwell 卡（Basalt）|
| “CPU 满载”的误会 | prefill 开头 1–2 秒 CPU 91% 是瞬时峰；decode 全程仅 5–15%（4 个 pool worker）|
| Strata 服务偶尔掉 | 后台 launch 任务结束后 18301 偶尔 000（多次见到），重跑脚本即可；换配置前先 `launch --stop` |

### 4.3 质量：两种量化没差（我们自己的 14 题）

网络上有文章说 “GSQ RCO IQ3_XXS 20 题只有 13/20，掉到 Q3 水平”——我们拿手上的两个模型
（同一台机、同一提醒词、thinking high、隐藏单测）复测了：

| 题组 | GSQ-RCO-IQ3_XXS | UD-IQ4_XS |
|---|---|---|
| 简单 8 题（回文/two sum/合并区间/Kadane/LRU/中位数/编辑距离/拓扑排序）| 8/8 | 8/8 |
| 难题 6 题（正则匹配/N 皇后计数/接雨水/通配符匹配/最长有效括号/最小覆盖子串）| **6/6** | 5/6（regex 挂 1 个）|
| 合计 14 | **14/14** | 13/14 |

**至少在 14 题上没看到 IQ3_XXS 退化，甚至略好于 IQ4_XS**；文章那个 20 题的结论没能复现
（样本小、无口径，不奉为定论）。

### 4.4 能力相当于 DeepSeek-V4.1-Flash 的多少？

| 指标 | Qwen4-35B-A3B | DeepSeek V4.1 Flash | 占比 |
|---|---|---|---|
| **AA Intelligence Index v5.0.2**（xhigh vs max）| 25 | 32 | **78%** |
| **LiveBench 2.0 Overall** | 57.4 | 70.2 | **82%** |
| ├ Coding | 53.1 | 67.3 | 79% |
| ├ Reasoning | 75.8 | 91.1 | 83% |
| ├ Data / Research / Design | 74.2 / 77.5 / 73.2 | 79.4 / 82.4 / 77.3 | 93% / 94% / 95% |
| ├ Browser Use | 49.9 | 70.8 | 70% |
| └ Long Agentic | 24.7 | 45.8 | **54%** |
| 厂商侧 DeepSWE / NL2Repo / Terminal-Bench 4.1 | 61.8 / 51.7 / 21.2 | 77.0 / 68.2 / 42.3 | 80% / 76% / 50% |

**综合 ~78–82%**；日常中文/写作/单轮代码 ~80–95%，长链 Agent / 终端操作 ~50%。
（此为原版 BF16 分数；本地 IQ3_XXS 按 GSQ 官方 99.6% 保留、我们 14 题 14/14 → 再扣 ~1% 以内。）

---

### 4.5 Strata 原生 Compact .strata 实测：比 GSQ-RCO-IQ3_XXS 慢约 2.7×，弃用（2026-12-18）

从模型选择页下载 `Qwen Qwen4-35B-A3B Compact`（`.strata`，落盘 `D://Strata-data//models//qwen4-35b-a3b//`，启动时加 `--data-dir D://Strata-data`；下载+校验+准备+加载共 30 分钟），
其余启动参数与主 bat 相同（512K、`--kv q4_0`、`pool-workers=4`、`prefill=2048`、`vram-reserve-mib=200`、`--drafting dflash2`、q4-lite 0.1.81）。同一套 `tests/bench_4combos.py` 实测：

| 指标 | GSQ-RCO-IQ3_XXS（基线，同日晚复测）| Compact .strata |
|---|---|---|
| numbers decode 中位/最高 | 171.0 / 185.0（历史最好 196.2 / 198.2）| **63.7 / 65.6** |
| 16K 冷 prefill | 1061 tok/s | 992 tok/s |
| 16K decode 冷 → 暖 | 78.7 → 116.9 | **33.9 → 36.2** |
| code decode 中位/最高 | 110.5 / 112.5 | 未测完（被局域网客户端大请求插队，已终止）|

引擎日志（`%LOCALAPPDATA%\Strata\launch\compact-512k.engine.log`）：`Q4S experts mapped from Compact.strata (11.34 GiB, OS page cache; CPU pool for VRAM misses)`，`expert cache auto ... -> 5756 slots` 后又被压到 **4595 slots（44.9%）**，只留 481 MiB 显存；请求时 `decode expert cache hit rate` 80–85%，19.9% 的路由走 PCIe/CPU 池；同期 GSQ GGUF 为 5913 槽、94.1% 命中。512K 下还报了 `--max-context 524288 is past the model's trained context of 262144 and no rope scaling is active` 警告。**结论：12GB 卡上 Compact 的原生 Q4S 专家放不下，溢出到内存/PCIe，decode 慢约 2.7×，不保留（文件留在 D 盘，可随时删）；更大档 Balanced 37.7 / Ultra 40.5 / Q4_K_XL 38.9 只会更慢，不必再测。**
（测试期间 192.168.1.197 持续发 150K+ tokens / max_tokens 65536 的局域网请求，code 基准被排队；数字与 16K 的基线/Compact 均在干净窗口测得。测完已切回 GSQ-RCO-IQ3_XXS 512K，`/health` 与 `/v1/models` 均确认。）

## 5. 模型对应

| 代号 | 文件（`C:\AI\Model\` 下）| 大小 | 主要用途 |
|---|---|---|---|
| **GSQ-RCO-IQ3_XXS** | `IQ3_XXS\Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf`（15.5 GB）+ `...-00002-of-00002.gguf`（11.5 GB）+ `Qwen4-35B-A3B-UD-Q6_K_XL-00002-of-00002.gguf`（21.8 GB，PLE 分片）+ `mmproj-BF16.gguf`（0.9 GB）| 目录 47 GB | **Strata 最优**（196.6）；KVMem 对照 |
| **UD-IQ4_XS** | `IQ4_XS\Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf`（20.5 GB）+ `...-00002-of-00002.gguf`（11.5 GB）| 目录 30 GB | Strata 次选（174.3）；KVMem 对照 |

Strata 侧 `/v1/models` 里的模型 id：`qwen4-35b-a3b-gsq-rco-iq3_xxs` / `qwen4-35b-a3b-ud-iq4_xs`
（`--model` 启动参数传 `gsq-rco-iq3_xxs` / `UD-IQ4_XS`，`--family qwen4-35b-a3b`）。
KVMem 侧用 `KVMEM_MODEL` 环境变量指到 `-00001-of-00002.gguf`。

---

## 6. 复测方法

```bash
# Strata（本地 18301；--access lan → 要 Bearer key，脚本自动从 launch json 找）
python tests/bench_4combos.py 18301 "Strata+IQ3_XXS"

# KVMem（本地 18301，脚本自动读 C:\AI\api.key 里的 key）
python tests/bench_4combos.py 18301 "KVMem+IQ3_XXS"
```

- 三组 prompt：`numbers`（1..120 数字，200 tok）、`context16k`（520 段中文填充 ≈16,570 tok + 一句总结，200 tok）、
  `code`（C++20 SPSC ring buffer + 内存序解释，400 tok）。第 3 参数可选子集：`numbers` / `context16k` / `code`（如 `numbers`）。
- **16K 冷 prefill**：每次给填充文本加唯一随机前缀 `【编号 xxxxxxxx】\n` → 必然 cold；
  COLD 读 `timings.prompt_n`（应≈16,570）与 `prompt_per_second`；紧接着同文本再发一次记 WARM
  （Strata 命中会话缓存 `prompt_n=4`；KVMem 的 WARM `prompt_n` 仍 16,568 但 decode 65.3→77.8）。
- 短文本/代码：3 轮 64 tok 预热 → 5 轮取中位 & 最高。
- 噪声：同一配置跨时段可差 ±5–10%，**别跨天比**；预热前 2 轮常 66–87，第 3 轮起稳。
