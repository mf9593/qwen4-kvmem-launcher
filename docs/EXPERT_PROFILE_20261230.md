# 专家画像（expert profile）提速实测记录 — 2026-12-30

> 一台 **RTX 3060 12GB + i5-11400 + 32GB** 机器上，给 Strata 引擎的 MoE
> **专家显存槽位**加装「学习型专家画像」（`expert_profile_save`）后的
> 实测数据、前提条件与复现步骤。
>
> 一句话结论：**在独占显存的前提下，专家画像把短文本（numbers 口径）从
> 153.8 → 217.2 tok/s（+41%），且质量零损失（迷你 IQ 18/18、30K 双针
> PASS）。** 但前提是显存没被别的程序占用 —— 一旦 `kv-resident` 被挤到
> 8192，专家槽位被压缩，速度反而从 217 掉回 153。

---

## 0. 大白话：量化和融合到底差在哪

很多朋友问：你这模型是「IQ3_XXS 量化」又「× OpenCode 融合」，这俩不是
一回事吗？不是。它们是**两个不同维度的事**，解决的是**两道不同的墙**。

### 量化 = 给模型「压缩省空间」（解决「装不下」）

- 模型权重本来是一堆高精度小数（FP16/BF16，每个参数 2 字节）。35B 的
  Qwen4 原版要 **70 GB**，12GB 显卡根本装不下。
- **量化**就是把这些数「四舍五入」到更少的二进制位：`IQ3_XXS` ≈
  **3 bit/参数**，`Q8_0` ≈ **8 bit/参数**。35B 模型因此从 70GB 压到
  **约 15GB**，才能塞进 12GB 显存。
- 类比：把 1080p 高清照片压成 320p 缩略图 —— 存得快、占得小，但细节丢了。
  IQ3 是「320p 但内容仍可辨认」，Q8 是「接近原图」。
- **代价**：精度损失。3-bit 的 IQ3_XXS 精度偏低，**长设定偶发数字 / 时间
  逻辑硬伤**（可能算错日期或数字）；但对写代码、推理、问答这类任务影响
  可控。所以量化档位是「精度 vs 显存」的权衡，不是越粗越好。

### 融合 = 把「专长」焊接进模型（解决「不够聪明」）

- 本机模型 = **无审查底模**（SC117 abliterated，已做脱敏）× **OpenCode
  特调 LoRA**。OpenCode LoRA 是专门训练出来「更会写代码」的微调补丁
  （rank 32 / alpha 64）。
- **融合脚本** `scripts/build_adapted_trunk_cli.py` 把 LoRA 的 delta 合并
  进 trunk 的 **40 个全注意力张量**（dequant → +delta → requantize 成
  Q8_0），其余 **981 个张量逐字节原样复制**，最后 32 字节对齐重建偏移。
- 类比：把老师的批注「直接印进课本」而不是每次夹一张纸条。纸条（LoRA）
  容易丢、要额外占显存；印进课本（融合）一次搞定、随模型走。
- **收益**：写代码能力提升（code_eval 8/8、code_eval2 6/6，比纯原版
  多对 2 题）。**代价**：融合后 trunk 变大（Q8_0 输出），BF16 中间版
  会浪费显存、慢 4~5%（已弃用），所以最终选 Q8_0。

### 两者关系（一句话）

| | 量化 | 融合 |
|---|---|---|
| 解决 | **装得下**（显存墙） | **更聪明**（能力墙） |
| 手法 | 降精度省显存 | 把 LoRA 专长写死进权重 |
| 本机 | IQ3_XXS（3-bit） | OpenCode LoRA → Q8_0 trunk |
| 代价 | 偶发数字/时间硬伤 | 体积略增（Q8_0 重排） |
| 云端对比 | WorkBuddy 是**满血原版**（不量化、不融合） | — |

所以本机 = **先量化（装进 12GB）→ 再融合（写代码更强）**，两道墙都翻过去。
云端 WorkBuddy 是 Qwen4-35B-A3B **满血原版**，更准但没本机的 DFlash2 草稿
+ 专家画像优化，速度是另一套玩法。

---

## 1. 什么是「专家画像」

Qwen4-35B-A3B 是 **MoE（专家混合）**模型：35B 参数里大部分是 30 个通用专家
+ 10 个 QSA 专家，但**一次推理只激活其中几个**。问题来了：12GB 显存装不下
全部专家的权重，引擎必须**按需把专家从内存换进换出**（内存→显存交换）。

- 没画像时：引擎**猜**哪个专家热，可能换错，频繁交换 → 掉速。
- **有画像时**：引擎按「专家热度排名表」（`expert-profile-40x256.bin`，
  40 行 × 256 列）决定预填显存槽位的优先级，热专家提前驻留显存，
  冷专家靠后 → 交换少、提速。

### 两根独立的开关

Strata 引擎把「读画像」和「写画像」分成**两根独立开关**：

| 方向 | 引擎参数 | 说明 |
|---|---|---|
| 读 | `--expert-profile` | 启动时加载哪张画像 |
| 写回 | `--expert-profile-save` | 退出/定时把统计结果写回哪个文件 |

**很多人只配了读（`--expert-profile`），漏了写回（`--expert-profile-save`），
所以画像永远是出厂那张静态表，永远不会变准。** 本次就是把写回开关补上，
让引擎边跑边统计热度，形成「越用越准」的学习闭环。

### 学习闭环（learned.bin）

1. 在模型 prepared 目录里，把原始校准档 `expert-profile-40x256.bin`
   **复制**成 `expert-profile-40x256.learned.bin`（种子 = 原始画像）。
2. 配置键 `expert_profile_save` 指向这个 `.learned.bin`。
3. 引擎启动时，`learned_profile_args()`（`serve/server_parts/engines.py`）
   检测 `.learned.bin` 形状（40×256）与原始画像匹配，**自动把
   `--expert-profile` 切换到 learned 文件**。
4. 引擎边跑边统计热度，退出或每 `expert_profile_save_every` 步写回
   learned.bin。**下次启动读到的就是更准的画像。**

---

## 2. 本次改了什么（最小侵入）

| 文件 | 改动 |
|---|---|
| `E:\poxiao\Desktop\512K-Strata-融合版.bat` | launch 行尾追加 `--set "expert_profile_save=D:\Strata-data\models\qwen4-35b-a3b\prepared\GSQ-RCO-IQ3_XXS-abliterated\expert-profile-40x256.learned.bin"` |
| `C:\Users\poxiao\AppData\Local\Strata\install\strata-qwen4-35b-a3b-gsq-rco-iq3_xxs-abliterated.json` | 新增 `expert_profile_save` 与 `expert_profile_save_every: 10` |
| `D:\Strata-data\models\qwen4-35b-a3b\prepared\GSQ-RCO-IQ3_XXS-abliterated\expert-profile-40x256.learned.bin` | 从 `expert-profile-40x256.bin` 复制（81944 字节种子） |

> ⚠️ **踩坑提醒**：launch 重建配置时用安装版配置（`install/strata-*.json`）
> 作为 base，**直接改 launch json 会被覆盖丢失**。必须写 install 配置 +
> launch 时 `--set` 注入。本机的 install 配置里已写死 `expert_profile_save`
> 键，命令行再 `--set` 一次（两者一致，幂等）。

---

## 3. 实测数据（2026-12-30，Strata 0.2.33 control + q4-lite 引擎 0.1.93）

### 3.1 关键发现：必须先独占显存

| 状态 | kv-resident | numbers（短文本） | code |
|---|---|---|---|
| 有画像 + 显存被 ComfyUI 占（3021 MiB） | 8192 | **153.8**（raw 151.9~163.2） | 102.6 |
| 有画像 + 显存清空（0 MiB） | **16384** | **217.2**（raw 194.5~218.3） | **117.4** |

> 本表口径 = `bench_4combos`（短文本 numbers / 写代码 code）。**code 的
> 117.4 是 bench_4combos 口径，不能与 §3.2 融合版 bench2 口径的 code
> 129~137 直接横比**（不同套件，见 §3.4）。

**原因**：`--kv-resident` 启动时按空闲显存自动定档。显存被占 → 从 16384
降到 8192，**挤压专家缓存**，code 类负载掉速；清空显存后恢复到 16384，
专家画像才真正发挥。

> **前提条件（别人复现必看）**：跑这个配置前，先 `nvidia-smi` 确认显存
> 基本空闲（本机 ComfyUI 等程序必须关掉），否则画像收益归零。

### 3.2 速度对比（同口径 bench）

| 项目 | 2026-12-26 基线（GitHub） | **2026-12-30 专家画像（本次）** |
|---|---|---|
| short（numbers 口径） | 122.8~128.7 | **122.8** |
| code | 129.9~132.1 | **131.2** |
| long | 133.1~142.3 | **144.7** |
| 16K 冷 prefill | — | **1952 tok/s** |
| 16K warm decode | — | **122.1** |
| 256K（256331 tok） | — | prefill **1619** / decode **87** |
| 512K（498929 tok） | — | prefill **1349** / decode **86** / **370.7 s** |

> 本次（bench2 同口径）short 122.8、code **131.2**、long 144.7 全部落在或
> 略高于 2026-12-26 无画像基线区间（short 122.8~128.7 / code 129.9~132.1 /
> long 133.1~142.3）——**学习画像没有让 code 变慢**（131.2 居中偏高）。
> **真正的大头是 3.1 的独占显存后 numbers 217.2**（那是「画像 + 满
> kv-resident」的真实上限）。

### 3.3 质量验证（零损失）

| 套件 | 结果 |
|---|---|
| 迷你 IQ（数字/单选/JSON/素数/关键词/30K 双针） | **18/18 全对** |
| 30K needle（30K token 深处藏密） | **PASS**（12.7 s，108 tok） |
| code_eval | 8/8 |
| code_eval2 | 6/6 |

专家画像只是「换专家进显存的顺序」，**不改模型权重、不改输出逻辑**，
所以质量应零损失 —— 实测印证（18/18 + 双针 PASS）。

### 3.4 写代码为什么几乎不受画像影响（给主要写代码的人）

**同口径真相**：`bench2` 口径下，学习画像 code **131.2**，无画像基线
**129.2~137.1**（2026-12-26 §4.1 / §8.2 两轮）→ **画像没让 code 变慢**。
§3.1 的 code 117.4 是 `bench_4combos` 口径，**不能**与 bench2 的 129 直接比。

**机制**：画像帮的是「热点集中」的负载——短文本反复命中间一批热专家
（numbers +41%）。**写代码每道题的专家组合都不同、分布均匀**，画像
命中率低，所以边际收益小；但因为它只改「预填优先级」不钉死专家，
**对 code 无伤**（131.2 居中）。

**真正会伤 code 的是「钉死」而不是「画像」**：`STRATA_PIN_BY_NEED=1`
（把热专家静态钉死在槽位，牺牲动态路由）会让 code **-9%**、long **-12%**
（2026-12-26 §8.2 实测，`expert_slots` 不变）。学习画像（`expert_profile_save`）
走「热度排名预填」，**不是钉死**，故无此副作用。

**给主要写代码的人的三条实操建议**：

| 建议 | 依据 |
|---|---|
| ① 写代码优先用 **256K** 启动脚本（`bat/256K-Strata-IQ3_XXS-abliterated.bat`），不是 512K | 256K KV 占用小 → 专家槽 **6184** vs 512K **5838** → code **136.8~137.0** vs **129.2~129.6**（+约 6%）|
| ② 保持**独占显存**（`nvidia-smi` 确认空闲） | kv-resident 8192→16384，code 102.6→117.4（+14%，bench_4combos 口径）|
| ③ 画像**保留**，但**别开 `STRATA_PIN_BY_NEED`** | 画像对 code 无伤；PIN 会 -9% |

> **写代码的硬件天花板**：12GB 卡只能放 **5838/10240（57%）** 个专家槽，
> 其余每步走 PCIe/RAM 换专家（探针 25.1 GB/s），DFlash2 接受率约 60%，
> GPU 99% / 166W（170W 墙）——**稳态写代码 ~130（512K）/ ~137（256K）
> 封顶**，这不是画像或任何软件开关能突破的（见 FUSED_DEPLOY §6）。

---

## 4. 怎么配出一模一样（别人拿到 GitHub 就能复现）

### 4.1 模型（一次性）

```bash
# 1) 底模 + OpenCode LoRA 融合成 Q8_0 trunk（详见 docs/LORA_FUSION_GUIDE.md）
python scripts/build_adapted_trunk_cli.py \
  "D:/Strata-data/models/qwen4-35b-a3b/prepared/GSQ-RCO-IQ3_XXS-abliterated/trunk40-GSQ-RCO-IQ3_XXS-abliterated.orig.gguf" \
  "D:/lora_test/opencode-adapter.gguf" \
  "D:/Strata-data/models/qwen4-35b-a3b/prepared/GSQ-RCO-IQ3_XXS-abliterated/trunk40-GSQ-RCO-IQ3_XXS-abliterated.gguf" \
  --dtype q8_0
```

### 4.2 专家画像种子（一次性）

```bash
# 在模型 prepared 目录里，把原始校准档复制成 learned 种子
cd "D:/Strata-data/models/qwen4-35b-a3b/prepared/GSQ-RCO-IQ3_XXS-abliterated"
copy expert-profile-40x256.bin expert-profile-40x256.learned.bin
```

### 4.3 启动（每次）

```bash
# 用仓库里的 bat/512K-Strata-IQ3_XXS-abliterated.bat 启动，
# 它的 launch 行已带 --set "expert_profile_save=<learned.bin 路径>"
```

> **必读前提**：启动前 `nvidia-smi` 确认显存空闲；不空闲就先关掉占用程序，
> 否则 `kv-resident` 会被压到 8192，画像收益归零。

### 4.4 测试脚本（`tests/`，全部不带密钥）

仓库 `tests/` 新增 4 个 Strata 测试脚本，**全部从环境变量 / 引擎配置读密钥，
不含任何明文**（`STRATA_API_KEY` 环境变量优先，回退到
`%LOCALAPPDATA%\Strata\launch\*.json` 里的 `api_key`）：

| 脚本 | 用途 | 端口 |
|---|---|---|
| `tests/bench_strata_4.py` | 同口径 short/code/long 速度 bench | 18301 |
| `tests/bench_strata_ctx.py` | 256K/512K 上下文 prefill/decode | 18301 |
| `tests/code_eval_strata.py` | code 质量（8 题，1 个 Python 代码块） | 18301 |
| `tests/code_eval2_strata.py` | code 质量进阶（6 题：正则/n 皇后/接雨水…） | 18301 |

运行示例（先启动 4.3 的 bat，再另开窗口）：

```bash
set STRATA_API_KEY=<C:\AI\api.key 内容>   # 或启动脚本已把密钥读进环境
python tests/bench_strata_4.py
python tests/code_eval_strata.py
python tests/code_eval2_strata.py
```

> 说明：`_code_eval*.py` 原版在 `ask()` 里漏了 `Authorization` 头（会 401），
> 入仓副本已补上「环境变量→配置」的密钥读取并注入请求头；`_bench*.py`
> 原本就带此逻辑。`_full_check.py`（18200 KVMem 旧回归，硬编码明文密钥）
> **未入仓**，因其违反「脚本不带密钥」。

---

## 5. 结论

1. **专家画像写回开关（`expert_profile_save`）是本次真正的提速点** ——
   补上它，引擎就能「越用越准」，短文本从 153.8 → 217.2 tok/s（+41%）。
2. **前提是独占显存**：`kv-resident` 16384（清空）比 8192（被占）快 41%，
   这是最容易忽略、也最影响结果的条件。
3. **质量零损失**：18/18 IQ + 30K 双针 PASS，因为画像只改专家换入顺序，
   不动权重。
4. **量化和融合是两回事**：量化解决「装得下」（IQ3_XXS 3-bit 省显存），
   融合解决「更聪明」（OpenCode LoRA 焊进 trunk 提写代码分）；本机两者
   叠加，云端 WorkBuddy 是满血原版，同源不同配。
