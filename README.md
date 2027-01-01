# Qwen4-35B-A3B · KVMem 优化启动器

**中文** | [English](README.en.md)

给 [KVMem PolyStrata](https://github.com/kvmem/kvmem) 引擎写的中文启动器与参数调优方案，针对 **RTX 3060 12GB + 32GB 内存** 这类消费级配置。

> 本仓库**只包含启动脚本、复原脚本与配置文档**，不包含模型权重、推理引擎本体和 Python 运行时。
> 下载地址、精确字节数与 SHA-256 都在 [`manifest/restore.json`](manifest/restore.json)，
> 逐步复原见 [`REPRODUCE.md`](REPRODUCE.md)。

> **2026-12-26 更新**：完成 **无审查（SC117 abliterated）× OpenCode 特调 LoRA 融合版**（Q8_0 trunk + Q8_0 PLE，Strata q4-lite 0.1.93 + DFlash2）部署与实测：512K code 129~135 / 256K code 137 tok/s，26 万级上下文 ~100 tok/s，质量 code_eval 8/8、code_eval2 6/6、迷你 IQ 18/18。完整过程、参数、GitHub 数据对比与踩坑见 **[docs/FUSED_DEPLOY_2026-12-26.md](docs/FUSED_DEPLOY_2026-12-26.md)**（含下午新增锁页核验、PolyStrata A/B、220 峰值测试与 DeepSeek 后端实测；硬件主板仅记型号 B560M）。
>
> **🔧 本地一键融合（只传 13.1 MB LoRA，不传模型）**：本仓库已直接附带 OpenCode LoRA 适配器小文件（`adapters/Qwen4-35B-A3B-opencode-adapted-lora-F16.gguf`，13.14 MiB，Apache-2.0）与合并脚本 `scripts/build_adapted_trunk_cli.py`（默认 Q8_0 输出、带结构自检与 SHA-256）。拿你自己的本地底模 GGUF 或 Strata trunk 几分钟即可在本地融合，完整步骤与回滚见 **[docs/LORA_FUSION_GUIDE.md](docs/LORA_FUSION_GUIDE.md)**。
>
> **2026-12-27 补充**：新增「限定本机硬件、只判断是否存在更快提速方案」的交接与验收口径、脱敏硬件/环境规格、无密钥启动与恢复 512K 命令，以及 Qwen4 / Brilliance / H3 满血 / INT8 1080p / DeepSeek 0 元组合的完整实测与**已否定清单**：**[docs/HANDOFF_20261227.md](docs/HANDOFF_20261227.md)**、**[docs/REJECTED_20261227.md](docs/REJECTED_20261227.md)**；原始数据另见 `docs/QWEN4_LOCAL_20261227.md`、`docs/BRILLIANCE_20261227.md`、`docs/H3_BENCH_20261227.md`（主板仍仅记 B560M，无密钥与私人路径）。
>
> **2026-12-28 更新**：实测把 `--set prefill=2048` 提到 **8192**，长文预填稳定 **+30~35%**（57K 39.4s→30.0s，15.7K 10.7s→7.7s），short/code decode 不变；`bat/` 7 个 Strata 启动脚本与标准恢复脚本已切换为 `prefill=8192`，详见 **[docs/PREFILL_8192_20261228.md](docs/PREFILL_8192_20261228.md)**。另见 **[docs/STATUS_20261228.md](docs/STATUS_20261228.md)**（三后端两模型现状、上下文/输出上限、thinking none/high A/B、Tundra 0.1.95 部署法与实测、写小说测试）。
>
> **2027-01-01 更新**：用 Strata **官方基准套件**（`strata_bench.py --long --runs 3`）实测并与官方收录的 3060+3080 双卡基准同口径对比：**预填充全面领先**（4K 1,958 vs 1,008 tok/s，16K 2,090 vs 1,734，32K 2,043 vs 1,942），解码同档（short chat 104.4 vs 124.8，agent 191.8 vs 178.1，区间重叠）；引擎 0.1.100（最新 release v0.2.48）。另实测 seppia v0.8.7（IQ3_XXS 83/101/94 wall tok/s、UD-Q4_K_XL 22~29，均不敌融合版）与视频流行调参（kv-resident 0 / kv-grow / ple-io direct 等 A/B 全噪声），原始数据见 **[docs/GITHUB_BENCH_20270101.md](docs/GITHUB_BENCH_20270101.md)** 与 [docs/bench-20270101-rtx3060/](docs/bench-20270101-rtx3060/)。

---

## 为什么需要它

KVMem 官方启动器参数很多，且默认值在 12GB 卡上不一定合适。这个脚本做了几件事：

- **一行命令带完整参数**，不用每次翻文档拼命令行
- **参数冲突提前拦截**（`max` / `pool` / `ctx` 三者越界直接拒绝启动，不会让你等 1 分钟加载完才报错）
- **防升级丢改动**：每次启动自动检查 `server.py` 里那行关键补丁，丢了自动补回（见 `PATCH.md`）
- **中文说明**：所有参数含义、实测数据、踩过的坑都写清楚了

---

## 三种复原方式

| 方式 | 做法 | 适合 |
|---|---|---|
| 全自动 | `python scripts/bootstrap.py` | 推荐。下载 + 校验 + 解压 + 生成密钥一条命令 |
| 手动 | 按 `REPRODUCE.md` §2 逐个下载并校验 | 想自己控制下载器 |
| 交给 AI | 把 `REPRODUCE.md` §3 的指令块 + 仓库链接发给 AI | 完全不熟悉命令行的情况 |

`bootstrap.py` 只用标准库，支持断点续传（模型分片走 HF 的 LFS CDN，中断后重跑只补剩余部分，不重下 20GB），下载完成严格校验 SHA-256。

```bash
python scripts/bootstrap.py --dry      # 先看计划，不写任何文件
python scripts/bootstrap.py            # 真正执行
python scripts/bootstrap.py --mirror   # Hugging Face 不通时走镜像
```

---

## 快速开始

### 1. 前置条件

| 项目 | 要求 |
|---|---|
| 引擎 | KVMem v0.20.poly1（PolyStrata 后端）|
| 模型 | Qwen4-35B-A3B `UD-Q4_K_M` + `mmproj-BF16.gguf` + `mtp-…-Q8_0.gguf` |
| 显卡 | NVIDIA CUDA，建议 12GB+ |
| 内存 | 32GB（低于 32GB 会频繁换页）|
| 磁盘 | 80GB 空闲（下载包 + 解压引擎 + 模型）|
| Python | 引擎自带的 `runtime/python` 即可 |

### 2. 路径

默认值与参考机器一致。每一项都可以用环境变量覆盖，**换盘符不用改代码**：

```bat
set KVMEM_ROOT=C:\KVMem\kvmem-v0.20.poly1
set KVMEM_MODEL_DIR=D:\Models\Qwen4-35B-A3B
set KVMEM_MMPROJ=D:\Models\Qwen4-35B-A3B\mmproj-BF16.gguf
```

`mmproj` 默认跟随模型目录，不会再出现"模型换了、mmproj 还指着旧路径"的错位。

`GPU` 不用改 —— 脚本会自动探测第一块 CUDA 卡，多卡时用 `KVMEM_GPU="GPU-xxxx"` 指定。

### 3. 启动

```bash
# 日常（局域网 + 密钥）
python kvmem_start.py lan 2 q8_0 headroom hmib=1024 defer=4 max=32768 tb=8192 pool=196608 sess=1 ctx=200704

# 只看配置、不启动（强烈建议先用这个预演）
python kvmem_start.py lan 2 q8_0 headroom hmib=1024 defer=4 max=32768 tb=8192 pool=196608 sess=1 ctx=200704 dry

# 只跑自检
python kvmem_start.py fix
```

### 4. 配置密钥

**不要把密钥写进代码。** 脚本按这个顺序取：

1. 环境变量 `KVMEM_API_KEY`
2. 同目录下的 `api.key` 文件
3. 都没有 → 自动生成一个 24 字节随机密钥，写入 `api.key` 并打印出来

首次启动记下打印的密钥，客户端用 `Authorization: Bearer <密钥>` 或 `x-api-key: <密钥>`。

---

## 参数速查

### 位置参数（顺序固定）

| 位次 | 名称 | 取值 | 默认 | 说明 |
|---|---|---|---|---|
| 1 | 模式 | `speed` / `quality` / `long` / `lan` | `long` | speed=16K 窗口；quality=32K+10K sink；long=256K 本机；lan=256K+对外监听+密钥 |
| 2 | mtp_drafts | `0`–`3` | `2` | MTP 投机草稿数。**实测 2 最优** |
| 3 | kv_type | `q8_0` / `f16` / `int8` / `fp8` | `q8_0` | KV 量化，q8_0 最省显存 |

### 开关词（不是 `key=value`，位置随意）

| 词 | 作用 | 建议 |
|---|---|---|
| **`headroom`** | 在 `elastic` 之上，把稳态 decode 期间闲置的显存也借给专家缓存 | ✅ **默认加上**，配合 `hmib=1024` |
| **`defer=N`** | CPU 没来得及送的专家，让 GPU 跑下一层时**异步算完再合并** | ✅ **默认加 `defer=4`**，无损 +9.3% |
| **`elastic`** | 把空闲的 prompt 显存借给专家缓存（`headroom` 已隐含它）| 单独用也行，但没有长上下文加速 |
| `lan` | 对外监听 `0.0.0.0` 并强制密钥校验 | 需要局域网访问时加 |
| `dry` | 只解析参数、打印配置，不启动服务 | 每次改参数后先跑这个 |
| `fix` | 只补 `server.py` 那行补丁，不启动 | 客户端报「获取模型列表失败」时用 |

### 命名参数

| 参数 | 取值 | 作用 |
|---|---|---|
| `ctx=NNNN` | 整数 | 覆盖上下文窗口 |
| `max=NNNN` | 整数 | 单次输出上限 |
| `tb=NNNN` | 整数 | 思考预算上限（`0`=不限制）|
| `effort=X` | `none`/`minimal`/`low`/`medium`/`high`/`xhigh`/`max` | 推理档位，**优先于** `think=` |
| `think=X` | `default`/`off`/`on` | 思考开关（只能到两档）|
| `name=X` | 字母数字 `._-` | 模型 id，默认 `Qwen4-35B-A3B` |
| `vision=X` | `gpu`/`keep`/`cpu`/`none` | 视觉塔驻留方式 |
| `vidle=NN` | 秒 | 视觉塔闲置卸载（仅 `vision=gpu`）|
| `pool=NNNN` | 整数 | **KV 共享池**，输入+输出共用 |
| `sess=NN` | 1–16 | 历史缓存份数，默认 4，`1` 最省内存 |
| `hmib=NNN` | 0–1024 | `headroom` 的借用上限（MiB），worker 默认 128。**要提速就设 1024** |

### `vision=` 四种模式

| 值 | 行为 | 显存 | 备注 |
|---|---|---|---|
| `gpu`（默认）| 按需加载，闲置后卸载 | 临时 1284 MiB | **推荐**，连续看图 1.2 秒 |
| `keep` | 常驻 | 恒定 1284 MiB | ⚠️ 实测文本慢 40%，不建议 |
| `cpu` | 跑 CPU | 0 | 显存极紧时用 |
| `none` | 关闭 | 0 | 不发图时最省 |

### 约束关系（脚本会自动校验）

```
最小生成预算 = max + 8192
pool 必须 ≥ 最小生成预算
pool + 1024 必须 ≤ ctx   # server.py 自己留 1024 token 的 reserve
max + 8192 必须 ≤ ctx
```

---

### 模型升级：UD-IQ4_XS（2026-12-16）

模型从 `UD-Q4_K_M`（35.2 GB）换成 `UD-IQ4_XS`（29.8 GB）：32 GB 内存刚好装得下，
NVMe page file 缺页消失。实测 **107.9 tok/s 中位 / 111.8 峰值**（200 tok 贪心解码），
代码类 prompt **92.8 tok/s**。

| 场景 | Q4_K_M（35.2 GB）| **UD-IQ4_XS（29.8 GB）** |
|---|---|---|
| numbers 200 tok | 99.0 | **107.9 中位 / 111.8 峰值** |
| code_explain 200 tok | ~72 | **92.8 / 95.8** |
| 模型体积 | 35.2 GB（超内存 3.2 GB，走 page file）| **29.8 GB（全进 32GB RAM，零缺页）** |

用法（环境变量切换模型，其余参数不变）：

```bat
set KVMEM_MODEL=C://AI//Model//IQ4_XS//Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf
python kvmem_start.py lan 2 q8_0 headroom hmib=1024 defer=4 max=32768 tb=8192 pool=196608 sess=1 ctx=200704
```

下载源：ModelScope `unsloth/Qwen4-35B-A3B-GGUF` 的 `UD-IQ4_XS/` 两个分片
（00001 20.5 GB + 00002 11.5 GB）。

精度对照（Unsloth 官方 300 题：GSM8K+MATH-500+CRUXEval-O+MMLU-Pro）：
`UD-IQ4_XS` 95.2% vs BF16 95.3%，与 `Q4_K_M` 同级（差 0.2 个百分点内）。
代价是 Top-1 一致率 91.8% vs 93.2%（-1.4%）。

---

## 双引擎 × 两模型：4 种搭配（2026-12-24 复测更新）

除了 KVMem，也能用 **Strata** 跑同一个 Qwen4-35B-A3B。两个模型（3.25 bpw 的
`GSQ-RCO-IQ3_XXS` 和 4.5 bpw 的 `UD-IQ4_XS`）各配两引擎 = **4 种搭配**，脚本在 [`bat/`](bat/)。
实测 `temperature=0`，压测脚本 [`tests/bench_4combos.py`](tests/bench_4combos.py)，**每套连测两轮**。

> **测试环境：PCIe 4.0 ×16 + DDR4-3200 双通道**
> - CPU / 主板 / 显卡：i5-11400 / B560M / RTX 3060 12GB（**负载时显卡链路为 PCIe 4.0 x16**，空闲自动降 Gen1）
> - 内存：**DDR4-3200**（12-23 复测为 2×16GB 对称双通道 3200；12-24 扩为 **3×16GB=48GB**，其中 32GB 双通道 + 16GB 单通道 Flex 模式，频率仍为 3200）
> - 系统盘：NVMe SSD；Windows 11
> - 软件版本：Strata **0.2.41 / q4-lite 引擎 0.1.93**（`--drafting dflash2 --kv q4_0 --prefill 8192`）；KVMem **v0.20.poly1**（`defer=4`）
> - 对比旧数据（GitHub 2026-12-17/18）的平台：**H510 主板（PCIe 3.0 x16）+ DDR4-2666（标称 2667）32GB**，Strata **0.2.33 / q4-lite 0.1.81**
> - 说明：12-24 测试时桌面有少量常驻后台活动（模拟器、下载服务等），decode 指标存在 ±5~10% 轮间波动。下表 numbers/code 为两轮共 10 次的合并中位/最高，prefill 与冷→暖 decode 为两轮均值。

### 最新实测（2026-12-24，PCIe 4.0 + DDR4-3200 环境）

| 搭配（最终配置） | 短文本 numbers（中位 / 最高） | **16K 冷 prefill**（均值） | 16K decode 冷→暖（均值） | 写代码 code（中位 / 最高） |
|---|---|---|---|---|
| **Strata + GSQ-RCO-IQ3_XXS**（512K，reserve 200） | 204.9 / 210.0 | 1472 tok/s | 108.2→120.0 | 124.4 / 130.3 |
| Strata + UD-IQ4_XS（512K，reserve 64） | 167.2 / 170.1 | 1298 tok/s | 70.7→80.2 | 97.8 / 99.7 |
| KVMem + GSQ-RCO-IQ3_XXS（196K，defer 4） | 100.6 / 103.4 | 841 tok/s | 67.3→79.0 | 81.2 / 85.0 |
| KVMem + UD-IQ4_XS（196K，defer 4） | 99.8 / 103.6 | 820 tok/s | 58.0→73.7 | 78.0 / 84.1 |

### 与 GitHub 旧数据对比（PCIe 3.0 + DDR4-2667 → PCIe 4.0 + DDR4-3200）

| 搭配 | 短文本 numbers 中位：旧 → 新 | 16K 冷 prefill：旧 → 新 | 16K 暖 decode：旧 → 新 | code 中位：旧 → 新 |
|---|---|---|---|---|
| Strata + IQ3_XXS（512K） | 196.2 → **204.9**（+4.4%） | 1279 → **1472**（+15.1%） | 118.2 → 120.0（+1.5%） | 116.5 → **124.4**（+6.8%） |
| Strata + IQ4_XS（512K） | 179.3 → 167.2（−6.7%） | 1163 → **1298**（+11.6%） | 95.1 → 80.2（−15.7%） | 95.5 → **97.8**（+2.4%） |
| KVMem + IQ3_XXS（196K） | 106.9 → 100.6（−5.9%） | 815 → **841**（+3.2%） | 77.8 → 79.0（+1.5%） | 84.0 → 81.2（−3.3%） |
| KVMem + IQ4_XS（196K） | 90.1 → **99.8**（+10.7%） | 648 → **820**（+26.5%） | 58.1 → 73.7（+26.8%） | 63.3 → **78.0**（+23.1%） |

**怎么读这张表（硬件升级与引擎升级尽量拆开看）**：
- **收益最明显的是 prefill（读提示词）**：4 套 prefill 全部上涨（+3.2% ~ +26.5%）。12-23 用未升级的 Strata 0.2.33 / 引擎 0.1.81 单独做硬件前后对照时，也测到 16K prefill **+20.6%**、BF16 PLE prefill **+59.7%**，证明 prefill 提速主要来自 **PCIe 3.0 → PCIe 4.0**。DDR4-2666 → 3200 提升理论带宽约 20%，对本负载几乎无感。
- **decode 基本不吃 PCIe 4.0**：Strata 专家缓存命中率接近 100%，decode 主要受显存带宽与草稿接受率影响；短文本 numbers 本轮中位最高 **204.9（峰值 210.0）**，但轮间会波动，日常持续 decode 仍在 110~130 档。
- **IQ4_XS 在 Strata 0.1.93 上的部分指标回落**（numbers 179.3→167.2、16K 暖 decode 95.1→80.2）：混杂了引擎从 0.1.81 升到 0.1.93 与后台负载/内存非对称因素，不能全算到 PCIe 4.0 头上。12-23 曾测到的 IQ4 prefill 异常回落（959）本次恢复到 1298，确认当时是临时现象。
- **KVMem 引擎本身未变，更吃内存与后台状态**：12-23 刚升级到 2×16GB 对称双通道 3200 时，KVMem IQ3 曾测到 numbers **113.7 / 118.5**、prefill **864**、code **90.1**；12-24 扩成 3 根（Flex 非对称）且后台负载较多时回落到 100.6 / 841。旧新对比里的差异包含这部分测试条件变化。

### 同机补充搭配实测（2026-12-24，同一 PCIe 4.0 / 3200 环境）

| 补充搭配 | 启动脚本 | 短文本 numbers（中位 / 最高） | 16K 冷 prefill（均值） | 16K decode 冷→暖 | 写代码 code（中位 / 最高） |
|---|---|---|---|---|---|
| **Strata + IQ3_XXS**（256K） | `bat/256K-Strata-IQ3_XXS.bat` | 194.4 / 196.4 | 1468 tok/s | 110.0→122.2 | 123.2 / 124.1 |
| **Strata + IQ3_XXS + BF16 PLE**（512K） | 桌面 BF16 脚本（未入库，需本地 BF16 PLE 目录） | 192.9 / 202.1 | 1402 tok/s | 100.7→109.4 | 107.8 / 112.5 |
| **KVMem + IQ3_XXS**（256K） | `bat/256K-KVMem-IQ3_XXS.bat` | 98.3 / 100.9 | 847 tok/s | 64.7→74.8 | 80.2 / 84.2 |

- **BF16 PLE 词表没换来可测的质量差异**：同题测试（数学、逻辑、代码单测、严格 JSON、8.26 万 token 三针检索）默认 PLE 与 BF16 PLE **全部通过且一致（6/6）**；而默认 PLE（实际加载 `UD-Q6_K_XL` 的 11.52GB 词表，不是旧注释写的 Q8）在 numbers、code、长 prefill 和启动速度（62s vs 88s）上全面更快。
- **Strata 25.6 万 token 超长冷 prompt**：默认 PLE **prefill 1303 tok/s / decode 82**，BF16 PLE **1270 tok/s / decode 73**（完整 512K prefill 本轮未重跑）。
- **KVMem 196K → 256K**：只慢约 1~3%（未复现早期临时记录的 decode 17），但在 256K 窗口下 decode、prefill 和 4.4 万 token 检索总耗时（59s vs 32s）仍全面落后于 Strata。

### q4-lite 引擎版本 A/B：`0.1.89` vs `0.1.93`（2026-12-24 21:01 交叉两轮严格测试）

同一测试环境（PCIe 4.0 ×16 + DDR4-3200）。固定同一个桌面脚本 `bat/512K-Strata-IQ3_XXS.bat`、同一个 Control（0.1.93），
只切换 `q4-lite` 引擎版本；四轮加载的 PLE 词表（`UD-Q6_K_XL`）和**引擎启动参数逐项比对 100% 相同**。
顺序严格交叉：`0.1.89 r1 → 0.1.93 r1 → 0.1.89 r2 → 0.1.93 r2`，每次启动连跑 2 次 `tests/bench_4combos.py`，即每版本 **20 个短文本/code 样本**、**4 次 16K 冷 prefill**。

| 指标 | q4-lite `0.1.89` | q4-lite `0.1.93` | 对比 |
|---|---|---|---|
| numbers decode 合并中位 / 最高 | 191.55 / 207.8（均值 196.5） | **206.3 / 207.8**（均值 204.9） | **0.1.93 中位 +7.7%** |
| numbers 四次测量的各自中位 | 206.3 / 207.1 / **190.4 / 190.3**（双峰波动） | **206.4 / 206.0 / 207.0 / 206.1** | **0.1.93 四次全部稳过 200；0.1.89 两轮掉到 ~190** |
| 16K 冷 prefill 均值 | **1650 tok/s**（1649 / 1678 / 1629 / 1644） | 1479.5 tok/s（1459 / 1497 / 1456 / 1506） | **0.1.89 快 11.5%**（0.1.93 慢 10.3%，区间完全不重叠） |
| 16K decode 冷 / 暖均值 | 106.1 / 118.0 | 109.6 / 119.5 | 基本持平（0.1.93 略高 1~3%） |
| code decode 中位 / 最高 | 119.8 / 122.5 | 121.8 / 122.5 | 基本持平（0.1.93 中位略升 1.7%） |

**怎么选**（v0.2.41 官方日志核对后补充）：
- **日常短对话 / 写代码建议留在 `0.1.93`**（0.2.41 默认引擎）：短文本 numbers 稳定 ~206，且包含官方 6~16GB 显存卡 prefill 崩溃修复（#10916/#11075/#11106）、RTX 30 系 128K 长上下文召回 5/5 修复且速度不变（#10804）。
- 若只追求纯长 prompt 读取速度（16K 输入可快约 1.1 秒）且不介意短文本 numbers 在 ~190 与 ~207 之间波动，可临时切回 `0.1.89`。
- 解释了此前 `0.2.40` 测试零提速的原因：官方承认旧 feed 有 bug（#11057），把 Qwen4 用户一直钉在 `0.1.89`，升 0.2.40 时 Qwen4 引擎文件根本没换，直到 `0.2.41` 才换到 `0.1.93`。

**启动参数与版本说明**：
当前 `bat/` 下 Strata 脚本保持 `--drafting dflash2 --set pool-workers=4 --kv q4_0 --set prefill=8192 --set vram-reserve-mib=200`（IQ4_XS 用 `reserve 64`），512K 窗口 `--context 524288`，另有 **256K 备份脚本** `bat/256K-Strata-IQ3_XXS.bat` 与 **KVMem 256K** 脚本 `bat/256K-KVMem-IQ3_XXS.bat`。
历史 0.2.33 上曾建议手动 pin q4-lite 引擎 0.1.81（当时 0.1.83 有 −14% 回归）；本次 0.2.41 直接跑默认激活的 **0.1.93** 引擎（`strata tune auto` 已实测确认当前参数在 quick 模式下即最优）。

Strata 与 KVMem 脚本都用 `lan`（0.0.0.0，局域网可连）且共用端口 `18301`（同一时间只能跑一个引擎）→ 客户端需带 API key：脚本默认从 `C:\AI\api.key` 读取并传给 `--api-key-env STRATA_API_KEY`（KVMem 读 `KVMEM_API_KEY`），key 一致。

**看图（vision）**：Strata 各 bat 开 `--vision on`（12GB 卡自动走 CPU 视觉塔，不占显存不减速）；IQ4_XS 目录带 `mmproj-BF16.gguf`；KVMem 两档 `images on`。详见 [`docs/STRATA.md`](docs/STRATA.md)。

**实测监控（2026-12-18 测试）**：303K/512K 上下文长对话，RTX 3060 12GB 上长上下文 decode 80–85 tok/s（短增量瞬时 114），VRAM 命中 96–98%，PCIe 仅 1.4–2.8%：

![Strata 监控：303K/512K 长上下文实测（RTX 3060 12GB，2026-12-18）](docs/images/strata-monitor-3060-303k-2026-12-18.png)

*Strata 自带监控页（2026-12-18 本机测试）：GSQ-RCO-IQ3_XXS · 512K · 上下文 303K/512K · 61°C · PCIe Gen3 x16 · Prompt 复用 99%（300K 历史续聊每轮只读新增几十~几百 token，整轮 4.7–23.6 s）。*


详细参数解释、怎么 pin 引擎、踩坑记录（`--kv nvfp4` / Basalt 3060 不可用、`no-pool`、`tune`、
`kv-resident`、pool-workers 1–11 扫描…）、两模型对应与质量/能力对比（≈ DeepSeek-V4.1-Flash 的
78–82%）见 **[`docs/STRATA.md`](docs/STRATA.md)**。

---
## 实测数据（历史数据：PCIe 3.0 + DDR4-2667 / 32GB，2026-12-18 平台）

### 推荐配置 `lan 2 q8_0 headroom hmib=1024 defer=4 max=32768 tb=8192 pool=196608 sess=1 ctx=200704`

| 项目 | 结果 |
|---|---|
| 文本 decode（短请求稳态）| **99.6 tok/s 中位，最高 100.7**（defer=4；不加时 91.1）|
| 同上，`elastic` 版 | 88.3 tok/s（88.8 / 81.6 / 88.3）|
| 同上，都不加 | 76.5 tok/s（79.2 / 76.5 / 63.4）|
| **8.5 万 token 上下文** | **50.9 → 58.6 → 60.9 tok/s**（连续第 1/2/3 次）|
| 8.5 万 token，`elastic` 版 | 32.7 tok/s |
| **16 万 token 上下文** | **41.9 → 48.8 tok/s**（完整保留，显存反而只有 10.2–10.4 GB）|
| **10.7 万 token 上下文** | **33–36 tok/s**（真实 agent 会话实测）|
| 4.2 万 token 上下文 | 45.9 → 52.1 → 59.9 tok/s |
| prefill（冷启动）| 535–740 tok/s；16 万 token 全量重算要 **280–400 秒** |
| prefill（连续对话增量）| **1–2 秒**（缓存命中，只处理新增的几十 token）|
| MTP 接受率 | **99–100%**，每步产出 1.50 token（旧分片只有 85–87% / 1.40）|
| expert cache 命中率 | 8.5 万时 93.5%，10.7 万时 53–73% |
| 看图（首张 / 连续）| **3.6 秒 / 0.73 秒** |
| 显存占用 | 静态 10.4–10.9 GB / 12 GB（KV 按需增长，8K 时 10.4、42K 时 10.9）|
| 长输入 57837 token | prefill 688 tok/s，耗时 84 秒，内存峰值 52% |

**`headroom hmib=1024` 是长上下文的解药。** 它把 decode 期间闲置的显存借给 MoE 专家缓存，
上限 1 GB（worker 默认只有 128 MiB）。实测：

- 8.5 万 token 上下文：32.7 → **50.9–60.9 tok/s**（+56% ~ +86%）
- 10.7 万 token 上下文：33–36 tok/s，而 `elastic` 在 8.5 万时也只有 32.7
- 短请求：持平（波动 ±20，测不出差异）
- 看图：不受影响，首张 3.6 秒 / 连续 0.73 秒

借来的显存在 decode 结束后归还，所以**查显存快照看不出它生效** —— 只有速度会变。

### 长输入表现（共享池 196608）

| 输入 token | prefill | 耗时 | 内存峰值 |
|---|---|---|---|
| 23,837 | 647 tok/s | 37 s | 安全 |
| **57,837** | **688 tok/s** | 84 s | **52%（安全线内）** |
| 170,037 | 452 tok/s | 377 s | **95%（危险）** |

**安全线：单次输入 ≤ 10 万 token（约 18 万汉字）。**

### `defer=` 是唯一无损的免费提速

worker 的说明原文：

> a CPU-missed expert whose min rank in a decode / verify call is >= N is computed
> asynchronously while the card runs the next layer and merged there

CPU 没及时送上来的专家，不阻塞等待，而是让 GPU 先算下一层，那个专家同时在后台算完再合并。
**算的东西一个不少，只是把等待的空档填上了。**

实测（`temperature=0` 固定输出，A/B 对比）：

| 项 | `defer=-1`（关闭）| **`defer=4`** |
|---|---|---|
| 短文本 200 token | 91.1 tok/s | **99.6（峰值 100.7）** |
| 4.1 万上下文 | 65.9 | **72.1** |
| 输出 SHA-256 | `2d41d0b5…` | **`2d41d0b5…` 完全一致** |

**逐字节相同**，不是「差不多」。所以它和下面这些有本质区别：

| 参数 | 机制 | 输出 |
|---|---|---|
| `--defer-rank` | 异步重叠调度 | ✅ 完全一致 |
| `--tail-skip` / `--route-top` | 跳过排名靠后的专家 | ❌ 改答案 |
| `--cold-q2-lut` | 冷专家压到 2-bit | ❌ 改精度 |

复现方法：`temperature=0` + `top_k=1` 跑同一 prompt，对比两次输出字符串的 SHA-256。
**别用默认温度对比** —— 随机性会盖掉真实差异。

### 🔴 分片 1 必须用 2026-12-07 之后的版本

分片 1 里含 **block 40，也就是 MTP 头**。Unsloth 在 2026-12-07 替换过它，两个版本**字节数完全一样**
（23,664,328,800），但性能差一档：

| 指标 | 旧版（e726deb2…）| **新版（d37d1909…）** |
|---|---|---|
| MTP 接受率 | 85–87% | **99–100%** |
| 512 token decode | 70.8 tok/s | **86.7（最高 89.3）** |
| 4.1 万上下文 | 45.9–59.9 | **65.9** |
| 每步产出 | 1.40 token | **1.50 token** |

**换新版 = +22% 速度**，而且长上下文同样受益。

⚠️ **两个版本大小完全相同，靠文件大小分辨不出来**。必须校验 SHA-256：

```bash
certutil -hashfile Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf SHA256
# 必须等于 d37d19099ff3c2eebc58c0bea9e0919fb4a1a4697d61e6081660762489b5f433
```

### 大文件下载走 ModelScope 的 API 端点

`hf-mirror.com` 只有 **600 KB/s**（22 GB 要 11 小时）。ModelScope 的 **API 端点**能到 **17.8 MB/s**（22 分钟）：

```
https://modelscope.cn/api/v1/models/unsloth/Qwen4-35B-A3B-GGUF/repo?Revision=master&FilePath=UD-Q4_K_M%2F...
```

注意：打它的 `resolve` 端点（或直接用 aria2c）会卡在 17 MiB 不动，**必须走 `/api/v1/.../repo?FilePath=` 这个形式**。
已实测：8 段并行、每段独立 Range 请求，总带宽 17.8 MB/s，再多连接不会更快。

### `ctx` 与 `pool` 怎么定

```
ctx      200,704   ← 窗口：允许发送多长
pool     196,608   ← 池子：输入 + 输出共用，实际保留多少
max       32,768   ← 输出预留
reserve    1,024   ← server.py 自己留的 → 所以 ctx ≥ pool + 1024
──────────────────────────────────────────────────
输入可用 = pool − max = 163,840（160K）
```

**`ctx` 是「允许发送」，`pool` 才是「记住多少」。** 超 `pool` 静默压缩，超 `ctx` 被 server.py 拒绝。

实测发现一个反直觉结论：**把 `pool` 提高，长上下文反而更快。**

| 16 万 token 会话 | `pool=131072`（压缩到 98K）| `pool=196608`（完整 160K）|
|---|---|---|
| decode | 37–39 tok/s | **41.9–48.8 tok/s** |
| 显存占用 | 10,788 MiB | **10,202–10,380 MiB** |

原因：压缩后的 KV 全部挤在显存里，占着专家缓存的位置；完整的 KV 会有一部分溢到
主机内存（`--host-mib 20480`），把显存让给专家。**32 GB 内存的机器上，内存比显存便宜。**

⚠️ 代价是冷启动：16 万 token 会话首次建立要 **280–400 秒**（全量重算）。
建好之后连续对话只要 **1–2 秒**。一旦换会话或被别的请求打断（`sess=1` 只有一个槽位），
下次要重付这笔钱。

### 思考强度 `effort=` 实测

同一道鸡兔同笼题，`max_tokens=256`，七个档位**答案完全一样**（鸡 23 / 兔 12），代价差 20 倍：

| effort | 输出 token | 耗时 | 思考字数 | 适合 |
|---|---|---|---|---|
| `none` | 13 | 2.5 s | 0 | 工具调用、简单问答 |
| **`minimal`** | 15 | **1.1 s** | 0 | ✅ **性价比最高，推荐默认** |
| `low` | 62 | 2.9 s | 85 | 写代码、多步推理 |
| `medium` | 125 | 4.1 s | 201 | 中等难度 |
| `high` | 81 | 2.4 s | 126 | 复杂分析、疑难排查 |
| `xhigh` | 87 | 2.4 s | 146 | 很少需要 |
| `max` | 158 | 4.2 s | 277 | 简单题也硬思考，不建议 |

**简单题上思考是纯浪费** —— 七档答案一字不差。

**难题上思考会挤占正文额度。** 同一道 LRU 缓存题，`max_tokens=4096`：

| effort | 输出 | 思考字数 | 答案字数 | 结束原因 |
|---|---|---|---|---|
| `none` | 3056 | 0 | **9129** | stop（完整）|
| `low` | 4096 | 6747 | 5587 | **length（截断）** |
| `high` | 4096 | 11394 | **2018** | **length（截断）** |

思考先吃掉 `max_tokens`，正文就被截掉了 —— 这正是客户端「回答空白、只剩思考」的成因。

本仓库的 `max=32768` + `tb=8192` 组合是安全的：思考最多用掉 8192，正文还剩 24576。

思考**不会降低出词速度**（都是 decode），它只让总 token 数翻倍。长输出实测 25–35 tok/s，
低于短请求的 72 tok/s，那是 KV 变长后每步要读更多历史，与思考无关。

---

## 踩过的坑（负优化，别再试）

全部同机实测：

| 尝试 | 期望 | 实测 | 结论 |
|---|---|---|---|
| `mtp` drafts 2→3 | 更快 | **47.8 tok/s**（vs 58.2）| ❌ 效率比 0.50→0.43 |
| `vision=keep` | 看图常驻 | **40.0 tok/s**（vs 69.2）| ❌ 文本 -40% |
| `max=65536` | 长输出 | 58.2–69.2（**-8%**）| 🟡 确有代价 |
| `pool=262144` | 全窗口记忆 | 内存必爆 | ❌ 单份 KV 约 5.9 GB |
| `pool` 131072→98304 | 腾显存提速 | **速度无变化** | 🟡 KV 按需增长，上限本就没用完 |
| `--vision-elastic-mib` 调小 | 挤显存 | +252 MiB | 🟡 收益 <3% |
| 隐藏环境变量 `STRATA_FAST_ATTN=1` | 快速 attention 路径 | 102.4（-5.1%）| ❌ 空壳（或只对特定量化）|
| 隐藏环境变量 `STRATA_DENSE_I8_TC=1` | INT8 tensor core | 99.0（-8.2%）| ❌ 空壳 |
| 隐藏环境变量 `STRATA_POLY_EXPERT_TILES=8` | 专家分块 | 103.6（-4.0%）| ❌ 空壳 |
| 隐藏变量 `STRATA_NV_Q4=1`（文章里的）| 切 FAST 模式 +27% prefill | — | ❌ **本 worker 二进制里没有**（grep `NV_Q4` 0 命中）|
| Seppia 引擎（v0.7.0, IQ4_XS + DFlash2 + `--vram-budget auto/11gb/10gb`）| 12GiB 卡 280 tok/s（3090 限显存档）| **全部 OOM**：GPU OOM ×2（`cudaEventSynchronize`）+ pinned host RAM 不足（layer 38, 144 MiB）| ❌ **32GB RAM 不够 offload**（IQ4_XS 29.8GB 已满，pinned 拿不到）|
| Seppia + IQ3_XXS | 小模型省内存 | `unsupported ggml_type 21`（不认 IQ3_XXS 格式）| ❌ 无第三种模型可选 |

---

### 隐藏环境变量批量筛查（135 选 30，2026-12-16）

从 worker 二进制 `strata-poly.exe` grep 出全部 **135 个 `STRATA_*` 环境变量**（文档里一个都没有），
挑 30 个"像性能开关"的（EXPDEC / EXPERIMENT / POLY / Q / DEFER / GDN / FDEC 系列）自动化跑了一轮：
每个变量单独重启 → ready → 2 轮 warm + 3×200 tok 测 → 杀进程。

| 结论 | 数据 |
|---|---|
| ❌ **30/30 无效**（0 个正收益）| 最高 `STRATA_ROUTE_TAIL_SKIP` 3 轮中位 112.1 → **5 轮复核 107.6**（基线 107.9，噪声）|
| 最差 | `STRATA_FREEZE_EXPERTS` 47.5（−56%）|
| 其余 | 82–106（低于基线或持平）|

和文章（3090）"7 条里只有 1 条真能用"的结论一致：**135 个里绝大多数是空壳或只对特定量化/构建生效**。
文章里那个真开关 `STRATA_NV_Q4=1` 不在本 worker 构建里（`NV_Q4` 0 命中）。

教训：一次只改一个、重启后先跑基准；**本机实测前 2 轮是预热（66–87），第 3 轮起稳定（104+）**，
与文章"重启后第一组最快、热了就掉"**相反** —— 所以 3 轮口径容易出假阳性（ROUTE_TAIL_SKIP 就是）。

---
## 已知限制

1. **单次输入 >10 万 token 会把内存打到 90%+** —— 整机换页，所有程序卡顿
2. **超过 `pool` 的输入会被压缩** —— 能读进去不报错，但中间细节不保真
3. **`sess=1` 的代价** —— 多对话切换时第二份要重新 prefill
4. **中文约 1.88 字/token** —— 128K token ≈ 24 万汉字，别按 1 字 1 token 算
5. **速度随上下文加深而衰减，这是 12 GB 的硬约束** —— 短请求 99.6 tok/s（峰值 100.7），4 万时 72.1，
   16 万时 45.9。瓶颈是 KV 挤占专家缓存后，MoE 专家要走 PCIe。`defer=4` 和 `headroom hmib=1024`
   能缓解，但消不掉。要回到满速只有清空上下文
6. **长上下文没法再用 BasinKV 提速** —— BasinKV（稀疏 KV 卸载）上游已支持多序列（#585/#569）、
   QSA 索引和 Q8_0 热块（#653），但当前 wrapper 把它列进 `reserved`，且上游 **#507 / #573**
   报告长 prefill（15K–47K token）时 NVIDIA Xid 13 崩溃、CUDA context 被污染，两条都还开着。
   **16 万停在 45.9 tok/s 是这个限制的结果，不是参数没调。**

---

## 故障排查

| 现象 | 原因 | 处理 |
|---|---|---|
| 客户端「获取模型列表失败」 | `/v1/models` 返回空数组 | 跑 `python kvmem_start.py fix`，详见 `PATCH.md` |
| 图片报 400 `needs text beside the image` | 纯图无文字，或客户端插了空字符串 text | **图片旁边必须打字** |
| 回答空白只有思考 | 思考吃光 `max_tokens` | 提高 `max` 或降低 `tb` |
| 速度忽快忽慢 | 专家未预热 / 内存换页 | 前 4–6 轮属正常；持续慢查内存 |
| GPU 0% 但客户端转圈 | 推理已结束，慢在客户端渲染 | 查 `health`，200 即服务正常 |

自查命令：

```bash
curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:18200/health
curl -s -H "Authorization: Bearer <密钥>" http://127.0.0.1:18200/props
```

---

## 仓库结构

```
kvmem_start.py            启动器本体
start-example.bat         双击即用的 .bat 示例
bat/                      四搭配最终最优解脚本（Strata×2 + KVMem×2，2026-12-17）
docs/STRATA.md            第二引擎 Strata：4 搭配表、参数解释、踩坑记录、模型对应
scripts/bootstrap.py      下载 + 校验 + 解压 + 生成密钥（断点续传）
manifest/restore.json     机器可读清单：URL、字节数、SHA-256、参数、验收项、已知坑
tests/                    6 个只读探针（见下，新增 bench_4combos.py）
REPRODUCE.md              逐步复原手册（中英对照）
PATCH.md                  唯一必需的上游补丁，带上下文
THIRD-PARTY.md            未随仓库分发内容的来源与许可
```

6 个探针，均只读、可反复跑：

| 脚本 | 验证什么 |
|---|---|
| `tests/quick_bench.py` | 稳态 decode 速度（前 6 轮预热丢弃）|
| `tests/bench_mtp.py` | 投机解码是否真的生效（每步产出 token 数）|
| `tests/bench_4combos.py` | 四搭配横向：numbers / 16K 上下文 / code 三项 decode+prefill；`python tests/bench_4combos.py <port> "<label>"` |
| `tests/probe_vision.py` | 多模态请求的 content 结构要求 |
| `tests/long_prompt_test.py` | 远超 40960 token 的输入能否完整接收 |
| `tests/full_check.py` | 13 项回归：health、models、流式、看图、tools、三档 effort、401、400、stop 序列 |

密钥不在脚本里：从 `KVMEM_API_KEY` 或同目录 `api.key` 读取，都没有时留空（本机模式无密钥也能跑）。

---

## 许可

本仓库的启动脚本、复原脚本与文档为 **MIT License**（见 `LICENSE`）。

上游依赖的许可：
- **KVMem** — Apache-2.0
- **PolyStrata** — MIT（Copyright © 2026 Niko1221 and the Strata contributors；© 2026 VecSzn and the PolyStrata contributors）
- **Qwen4-35B-A3B** 及其 GGUF 量化 — Apache-2.0

本仓库不包含上述项目的任何代码或权重，仅在运行时调用。
来源、上游 commit 与补丁链、以及"为什么不分发权重"的说明见 [`THIRD-PARTY.md`](THIRD-PARTY.md)。
