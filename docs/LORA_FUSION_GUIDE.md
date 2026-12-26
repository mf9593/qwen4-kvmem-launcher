# Qwen4-35B-A3B × OpenCode LoRA 无损融合指南（只传 13.1 MB 关键文件，不传 15 GB 模型）

> **English quick summary**: This repo ships **only the 13.1 MiB LoRA adapter GGUF** (`adapters/Qwen4-35B-A3B-opencode-adapted-lora-F16.gguf`, Apache-2.0, upstream `harness-hub/Qwen4-35B-A3B-opencode-adapted`) and a Python merger script (`scripts/build_adapted_trunk_cli.py`). Clone (or download those two small files), bring your own local Qwen4-35B-A3B GGUF or Strata prepared trunk, and merge locally in minutes: `pip install gguf numpy`, then `python scripts/build_adapted_trunk_cli.py SRC.gguf ADAPTERS.gguf OUT.gguf --dtype q8_0`. Only the 40 full-attention Q/K/V/O matrices are updated via float32 `W + (alpha/rank) * (B @ A)`; all other tensors are copied byte-identically.

---

## 1. 核心理念：不传模型，只传“配方 + 关键小文件”

融合后的 trunk GGUF 有 **15 GB** 左右，不适合放进 Git 仓库（GitHub 单文件超 50 MB 警告、超 100 MB 拒绝，也不应重复分发底模权重）。
而 OpenCode 特调的增量信息**全部封装在一个 13.14 MiB 的 LoRA 适配器里**。因此本仓库的分享方式是：

- **仓库直接附带的小文件**：
  - `adapters/Qwen4-35B-A3B-opencode-adapted-lora-F16.gguf`（**13,768,288 字节**，SHA256 `6010d95f5b70d9715f9abea5edad642f5148fa489263f83919629a8c21574a7e`，Apache-2.0，上游归属见 `adapters/NOTICE.md`）
  - `scripts/build_adapted_trunk_cli.py`（LoRA → GGUF 离线合并器）
  - `scripts/fetch_lora.py`（可选：只下载并校验那 13.1 MiB LoRA，不下载任何模型）
- **使用者本地已有的文件**（不需要传给我们，也不需要重新下载）：
  - Qwen4-35B-A3B 的底模 GGUF 分片 1（标准后端用）**或** Strata prepared trunk `trunk40-*.gguf`（Strata 后端用）。
- **合并后的模型落在哪里**：完全在使用者自己硬盘上本地生成。**从下载 13 MB 小文件到合出 15 GB 融合模型，全程不需要传输任何大模型文件。**

---

## 2. 上游 OpenCode 适配器与融合数学原理

### 2.1 上游信息（官方一手数据）

- 上游仓库：https://huggingface.co/harness-hub/Qwen4-35B-A3B-opencode-adapted
- 作用：专为 **OpenCode** 编程 Agent 强化学习训练的 LoRA（TRL AsyncGRPO，训练步 140/150），一个权重适配 `low` / `high` / `xhigh` 三种思考强度。
- 训练目标参数：`LoRA r = 32, alpha = 64, dropout = 0`，只作用于 `q_proj / k_proj / v_proj / o_proj`；MoE 专家、线性注意力层、Embedding 和视觉塔全部冻结。
- 上游官方评测结果（vLLM + OpenCode 2.2.7）：
  - 解决单个任务所需的**输出 token 减少**：SWE-bench Pro 减少 **24%~34%**，Terminal-Bench 2.1 减少 **30%~45%**（含思考 token）。
  - **工具调用次数减少**：Terminal-Bench 2.1 减少 12%~20%，SWE-bench Pro 减少 9%~15%。
  - 无预算限制时平均准确率变化在 **±3 分以内**（95% 置信区间包含 0）。
- 上游自己也在模型卡里说明：评测时就是先把 LoRA **合并进底模权重**再跑（公式 `W + (alpha / r) · B · A`，float32 计算），并提供了一个合并好的 GGUF 仓库 `harness-hub/Qwen4-35B-A3B-opencode-adapted-GGUF` 供参考。我们的脚本则是**让你在自己已有的量化底模上本地完成合并**。

### 2.2 GGUF 合并公式与张量范围

脚本自动扫描 LoRA 文件中所有以 `.lora_a` 结尾的张量，找到对应基名（例如 `blk.3.attn_q.weight` 对应 `blk.3.attn_q.weight.lora_a` 和 `.lora_b`）：

```
W_fp32   = dequantize(W_src, src_type)                  # 读原权重并反量化为 float32
delta    = (lora_b @ lora_a) * (alpha / rank)            # 矩阵乘 + 缩放 (64/32 = 2.0)，float32
W_merged = quantize(W_fp32 + delta, out_type)            # 加和后重新量化（推荐 out_type = Q8_0）
```

在 `Qwen4-35B-A3B` 的 GGUF 张量命名下，命中的恰好是 **10 个全注意力层 × 4 个投影 = 40 个张量**：

- 层号：`blk.{3, 7, 11, 15, 19, 23, 27, 31, 35, 39}`（脚本按 LoRA 里的 `.lora_a` 动态枚举，不写死层号）
- 后缀：`attn_q.weight`、`attn_k.weight`、`attn_v.weight`、`attn_output.weight`

**其余全部张量（例如 Strata prepared trunk 1021 个中的其余 981 个，或原始分片 1 的其余 871 个）一个字节都不改**，以 32 MiB 块流式复制；随后重写 GGUF tensor info 段里的类型与偏移（严格按 **32 字节对齐**），因此不会破坏 GGUF v3 布局。输出前还会做一次元数据自检并打印整个文件的 **SHA-256**。若目标输出文件已存在，脚本**拒绝覆盖**直接退出，避免误毁已有权重。

---

## 3. 两个关键经验：为什么选 Q8_0 输出，以及 PLE 查表怎么办

### 3.1 合并张量写 `q8_0`，不要写 `bf16`（实测教训）

我们第一次融合写的是 `--dtype bf16`（官方公式合并到 BF16），结果反而更慢：

| 融合输出精度 | 文件比原 trunk 增量 | 显存专家槽（512K 上下文） | 写代码实测影响 | 判定 |
|---|---:|---:|---|---|
| BF16 | +350.1 MB（15,401,221,440 B） | **5375**（从 5901/5838 掉下来） | 掉专家槽且占显存 | 🔴 不推荐 |
| **Q8_0（本脚本现默认）** | **仅 +94.5 MB（15,145,631,040 B）** | **回到 5838**（几乎无损原槽位） | 比 BF16 融合快约 **4~5%** | 🟢 **推荐** |

原因：Strata 的 q4-lite 引擎加载 BF16 注意力权重时**本来就会转成 Q8_0 去服务**，你在磁盘上存一份 BF16 副本，不仅文件更大，加载后还会额外吃 ~255 MB 显存，把专家挤出 VRAM。

### 3.2 “高精度查表”（PLE / n-gram 表）不用融合，现成 Q8_0 表就是高精度

底模旁边的 PLE 表（`per_layer_token_embd.weight`，形如 `...UD-Q6_K_XL-00002-of-00002.gguf` 或 `ngram/` 目录下的表，大小约 **21.76 GB**）：
- **它不参与 LoRA**：LoRA 没训 PLE，abliteration（去审查）也没改 PLE。
- **“表是不是被量化坏了”实测验证**：文件名虽然叫 `UD-Q6_K_XL`，但里面那唯一的张量 `per_layer_token_embd.weight` 实际类型就是 **Q8_0**（形状 `[128, 160003584]`）。我们随机抽取 6 块与 41 GB 的 BF16 原表（`Qwen4-35B-A3B-ngram-BF16.gguf`）逐元素对比，**平均相对误差只有 0.56%**——这就是 Q8_0 量化本身的理论噪声水平，两者**同源**。
- **结论**：PLE 查表直接保留你现有的 **Q8_0 表**即可，不需要额外下载 41 GB 的 BF16 表，更不需要对 PLE 表做任何融合。

---

## 4. 快速开始（只下小文件 + 本地底模）

### 4.1 安装 Python 依赖

只需要纯 Python 的 `gguf` 和 `numpy`（不需要 PyTorch、不需要显卡参与合并，CPU 跑即可）：

```bash
python -m pip install gguf numpy
```

### 4.2 拿到那 13.1 MiB 的 LoRA 关键文件（任选其一）

- **方式 A（推荐，最快）**：仓库里已经直接附带了，clone 后就在 `adapters/` 目录下：
  ```bash
  git clone https://github.com/mf9593/qwen4-kvmem-launcher.git
  cd qwen4-kvmem-launcher
  ```
  如果不想 clone 整个仓库，也可以直接从 GitHub 页面单独下载 `adapters/` 里的 `.gguf` 和 `scripts/build_adapted_trunk_cli.py` 这两个小文件放在同一文件夹即可。
- **方式 B（只用脚本，不拉仓库）**：用脚本自动从上游下载并校验 SHA256（13.1 MiB）：
  ```bash
  python scripts/fetch_lora.py ./lora_dir
  ```
  国内直连 HuggingFace 慢时，也可以在浏览器通过镜像下载同名文件，再用 `fetch_lora.py` 检查哈希，或手动核对：
  ```bash
  python -c "import hashlib;print(hashlib.sha256(open(r'Qwen4-35B-A3B-opencode-adapted-lora-F16.gguf','rb').read()).hexdigest())"
  # 必须等于 6010d95f5b70d9715f9abea5edad642f5148fa489263f83919629a8c21574a7e
  ```

### 4.3 场景 A：融合进 Strata prepared trunk（Strata 用户，实测 124~137 t/s）

> 适用于 Strata q4-lite 后端。Strata 的 `trunk40-*.gguf` 是预处理过的主干（已剥离 MTP `blk.40`），融合后**继续给 Strata 用**。

假设：
- 原 trunk 为 `D:\Strata-data\models\qwen4-35b-a3b\prepared\GSQ-RCO-IQ3_XXS-abliterated\trunk40-GSQ-RCO-IQ3_XXS-abliterated.gguf`
- LoRA 在 `adapters\Qwen4-35B-A3B-opencode-adapted-lora-F16.gguf`

```bat
:: 1. 停掉正在运行的 Strata（在 control 目录执行 strata launch --stop）
:: 2. 先备份原 trunk（只需备份一次）
cd /d D:\Strata-data\models\qwen4-35b-a3b\prepared\GSQ-RCO-IQ3_XXS-abliterated
copy trunk40-GSQ-RCO-IQ3_XXS-abliterated.gguf trunk40-GSQ-RCO-IQ3_XXS-abliterated.orig.gguf

:: 3. 合并输出到新文件（不要直接写同名覆盖，脚本也会拒绝覆盖已存在文件）
python C:\path\to\repo\scripts\build_adapted_trunk_cli.py ^
  trunk40-GSQ-RCO-IQ3_XXS-abliterated.gguf ^
  C:\path\to\repo\adapters\Qwen4-35B-A3B-opencode-adapted-lora-F16.gguf ^
  trunk40-GSQ-RCO-IQ3_XXS-abliterated-fused-q8.gguf ^
  --dtype q8_0

:: 4. 看到 "verified OK" 和 OUT sha256 后，把原文件改名留底、新文件改成原 trunk 文件名
ren trunk40-GSQ-RCO-IQ3_XXS-abliterated.gguf trunk40-before-fused.bak.gguf
ren trunk40-GSQ-RCO-IQ3_XXS-abliterated-fused-q8.gguf trunk40-GSQ-RCO-IQ3_XXS-abliterated.gguf

:: 5. 重启你的 Strata 启动脚本（例如桌面 512K 脚本）
```

- **磁盘与内存要求**：合并前确保输出盘至少有 **16 GB** 空余；合并内存峰值通常在 **2 GB** 以内（逐张量处理，40 个合并张量合计几十 MB 临时数组，其余流式复制）。在 NVMe SSD 上全程约 **1~3 分钟**。
- **如何回滚**：停服务，把 `trunk40-GSQ-RCO-IQ3_XXS-abliterated.orig.gguf`（或 `.bak.gguf`）复制回原名 `trunk40-GSQ-RCO-IQ3_XXS-abliterated.gguf`，重启即可。
- **标准 trunk 融合也可同样操作**：把路径换成 `prepared\GSQ-RCO-IQ3_XXS\trunk40-GSQ-RCO-IQ3_XXS.gguf` 即可在“标准原版 Qwen4 + OpenCode LoRA”上融合（我们也实测过，512K slots 同样为 5838）。

### 4.4 场景 B：融合进原始 GGUF 分片 1（llama.cpp / PolyStrata 等标准 GGUF 后端）

如果你想在 **llama.cpp**（如本仓库实测过的 build 13714）或 **PolyStrata** 上跑“OpenCode 融合权重”（它们不吃 Strata 的 prepared trunk），就把 LoRA **直接融进原始底模分片 1**（它完整保留了 911 个原始张量与 MTP `blk.40`）：

```bash
python scripts/build_adapted_trunk_cli.py \
  "/path/to/model/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-abliterated-00001-of-00002.gguf" \
  "adapters/Qwen4-35B-A3B-opencode-adapted-lora-F16.gguf" \
  "D:/fused_gguf/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-abliterated-00001-of-00002.gguf" \
  --dtype q8_0
```

加载时分片 2（PLE 表）有两种干净接法（**不要复制 21.76 GB 的表**，用硬链接/符号链接或参数指定）：

- **方式 1（同目录链接，兼容所有版本 llama.cpp）**：保持输出分片 1 的文件名与原分片 1 一致，在同一个输出目录 `D:\fused_gguf\` 里给原 PLE 文件建一个同前缀的分片 2 硬链接（Windows 无需管理员）：
  ```bat
  mklink /H "D:\fused_gguf\Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-abliterated-00002-of-00002.gguf" "C:\AI\Model\IQ3_XXS_abliterated\Qwen4-35B-A3B-UD-Q6_K_XL-00002-of-00002.gguf"
  llama-server.exe -m "D:\fused_gguf\Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-abliterated-00001-of-00002.gguf" --port 8080 -ngl 99 -cmoe
  ```
  （若链接目标 PLE 文件名原就叫 `...-00002-of-00002.gguf`，硬链接名与它原名一致即可；跨盘符时改用目录软链接或方式 2。）
- **方式 2（显式参数，跨盘任意路径）**：新版 llama.cpp（≥ build 13714）和 PolyStrata 支持 `--shard` 参数直接跨盘指定其它分片路径（**逗号分隔写在一个参数里**）：
  ```bash
  llama-server.exe -m "D:/fused_gguf/...00001-of-00002.gguf" --shard "C:/path/to/PLE-file.gguf" --port 8080
  ```

> **诚实说明（未测边界）**：我们在 **Strata q4-lite 0.1.93** 后端上对融合 trunk 做了完整的速度/智商 A/B（下表）。场景 B（标准 GGUF 融合分片给 llama.cpp / PolyStrata 用）的合并逻辑与 Strata 版完全一致、脚本层面兼容，但**融合后的 GGUF 在这两个后端上的速度我们没有单独跑 A/B**，不预先承诺提速幅度（融合本身在 Strata 上也是“质量提升、速度基本持平”）。

---

## 5. 我们在 Strata 后端上的实测融合结果（RTX 3060 12GB · B560M · 48GB RAM）

底模：SC117 `GSQ-RCO-IQ3_XXS` 去审查版；融合：OpenCode LoRA（40 张量）→ **Q8_0** trunk；PLE 保持 **Q8_0** 表。

| 指标 | 未融合去审查原版 | **融合 Q8_0 版（本方法）** | 变化与结论 |
|---|---|---|---|
| 512K 显存专家槽 | 5901（或同批 5838） | **5838** | 🟢 槽位基本无损（BF16 写法会掉到 5375） |
| 512K short decode（4 发中位） | 123.2 ~ 123.8 t/s | **116.8 ~ 120.3 t/s**（暖机批次 122.8 t/s） | 🟡 融合本身不提速，基本持平/略低 1~3% |
| 512K code decode（4 发中位） | 127.9 ~ 128.2 t/s | **129.2 ~ 135.6 t/s** | 🟢 code 持平或略好 |
| 512K long decode | 130.1 ~ 135.7 t/s | **133.1 ~ 136.6 t/s** | 🟢 正常区间 |
| 256K code decode（4 发中位） | — | **136.8 ~ 137.1 t/s**（slots 6184） | 🟢 实测可达 137 |
| 短文本强规律峰值（计数 1→300） | — | **212.5 t/s**（草稿接受率 94%） | 🟡 特殊可预测文本爆发，非日常问答 |
| **`code_eval`（8 题编程）** | **7/8** | **8/8** | 🟢 提升 |
| **`code_eval2`（6 题进阶编程）** | **4/6** | **6/6**（首轮偶发 5/6，复跑 6/6） | 🟢 提升（非确定性轻微波动） |
| **迷你 IQ 测试（18 题 + 30K 双针召回）** | **18/18** | **18/18**（双针 PASS） | 🟢 满通过 |

结论：**融合 OpenCode LoRA 的价值在于“提升编程质量、减少推理绕弯子”，而不是提高 tok/s**；速度上它与未融合底模处在同一档（512K code ~130 t/s、256K code ~137 t/s），26 万 token 真实 OpenCode 会话里约为 **100 t/s**（DFlash2 接受率与 KV 流式深度的正常表现）。

---

## 6. 许可与合规

- 本仓库附带的 LoRA 文件版权归原发布方 `harness-hub` 所有，许可证 **Apache-2.0**，上游信息与本文件校验哈希见 `adapters/NOTICE.md`。
- Qwen4-35B-A3B 底模许可证为 Apache-2.0；无审查底模（SC117 abliterated）请自行遵守其对应上游仓库的许可证与使用条款。
- 合并后的权重由使用者在本机生成，本仓库不托管任何 15 GB 以上的模型权重文件。
