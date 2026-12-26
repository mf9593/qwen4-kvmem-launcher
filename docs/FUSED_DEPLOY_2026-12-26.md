# Qwen4-35B-A3B 无审查 × OpenCode 融合版：完整部署记录（RTX 3060 12GB / B560M，2026-12-26）

> 记录一台 **RTX 3060 12GB + 48GB DDR4-3200 + B560M** 机器上，把 **SC117 无审查（abliterated）底模** 与
> **OpenCode 特调 LoRA** 合成一个可服务模型（下称「融合版 / 模型混搭版」）的全过程、启动参数、实测数据、
> 与 GitHub 公开数据的对比，以及所有踩过的坑。
>
> 本仓库不包含模型权重、引擎二进制与 API key；本文只记录文件名、大小、SHA-256 与可复现命令。
> 所有测试 `temperature=0`、`reasoning_effort` 默认 high（除特别注明），本地端口 `127.0.0.1:18301`。

---

## 0. 一句话结论

| 项目 | 结果 |
|---|---|
| 模型混搭 | SC117 abliterated `GSQ-RCO-IQ3_XXS` trunk **+** OpenCode LoRA（rank32/alpha64，40 个全注意力张量）合并 → **Q8_0**；PLE 查表用 **Q8_0**（21.76GB，高精度）；mmproj-BF16 |
| 速度（512K） | 同题基准 short **118.0~120.3** / code **129.2~129.6** / long **133.1~142.3** tok/s（slots 5838）；256K code **136.8~137.0**（slots 6184） |
| 真实 OpenCode（26 万 token 上下文） | decode **97.8~110.3** tok/s，监控 run-average **100.6** tok/s；prefill 约 1,188 tok/s；GPU 99% / 166W / 67°C / VRAM 11.0GiB |
| 质量（智商） | `code_eval` **8/8**、`code_eval2` **6/6**（一次 5/6 偶发）、迷你 IQ **18/18**（含 30K 双针 PASS） |
| 150 tok/s 稳态 | **未达到**：3060 12GB 显存/PCIe 墙（专家槽 5838/10240，约 57%），调参与换引擎均未突破 |
| 相对无审查原版 | 速度基本持平（short −3~4%、code 持平、long 在噪声内），代码难题 +2 题（4/6→6/6），画质/角色保持无审查 |

---

## 1. 测试环境（脱敏：主板仅保留型号 B560M）

| 部件 | 配置 |
|---|---|
| CPU | Intel i5-11400（6C12T） |
| **主板** | **B560M**（仅记录型号） |
| 内存 | 48GB DDR4-3200（2×16GB 双通道 + 16GB 单通道 Flex） |
| 显卡 | NVIDIA RTX 3060 12GB（sm_86，28 SM；功耗墙 170W，GPU 满载 166W；负载时 PCIe 4.0 x16；显示器接核显） |
| 驱动 / CUDA | NVIDIA 驱动 **621.47**，CUDA 13.5 运行时 |
| 系统 | Windows 11 x64 |
| 磁盘 | D: NVMe（Strata 数据/模型 prepared）、C: 系统盘、E: HDD（备份/临时） |
| 推理栈 | Strata 0.2.41 桌面/启动器；control 包 0.1.83（`C:\AI\_strata\control183`）；q4-lite 引擎 **0.1.93**（`strata.exe` / `strata-vision.exe`，CUDA 13） |
| 本地 feed | `C:\AI\_strata`（本机直连 GitHub 不通，启动必须带 `--feed "C:\AI\_strata"`） |
| 模型存储 | 模型源目录 `C:\AI\Model\...`；Strata prepared trunk 在 `D:\Strata-data\models\qwen4-35b-a3b\prepared\...`；DFlash2 draft pack 在 `D:\Strata-data\dflash2\qwen4-35b-a3b-dflash2.q4_0-selq4.pack` |

> 2026-12-26 外置迁移：`C:\AI → D:\C_AI`、`C:\KVMem → D:\KVMem`、`C:\python312 → D:\python312`，原路径改为目录联接，本文所有 `C:\AI\...` 命令仍然有效。迁移细节见 §5.6。

---

## 2. 模型混搭清单与校验

### 2.1 组成

| 组件 | 文件 / 规格 | 字节数 | 说明 |
|---|---|---:|---|
| 底模 trunk | `Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-abliterated-00001-of-00002.gguf` | 15,537,914,144 | SC117 abliterated（无审查）GSQ-RCO IQ3_XXS，40 层 MoE（30 GDN + 10 QSA） |
| PLE 查表 | `Qwen4-35B-A3B-UD-Q6_K_XL-00002-of-00002.gguf` | 21,760,487,616 | 仅 1 个张量 `per_layer_token_embd.weight` `[128, 160003584]`，**Q8_0 高精度**（不是旧文档里的 Q4） |
| 视觉塔 | `mmproj-BF16.gguf` | 902,822,144 | `--vision on`（12GB 卡自动走 CPU 视觉塔，不占显存） |
| OpenCode LoRA | `Qwen4-35B-A3B-opencode-adapted-lora-F16.gguf`（`harness-hub/Qwen4-35B-A3B-opencode-adapted`） | 13,768,288 | SHA-256 `6010d95f5b70d9715f9abea5edad642f5148fa489263f83919629a8c21574a7e`；rank 32 / alpha 64；80 个 `lora_a/lora_b`，覆盖 10 个 full-attention 层 `blk.{3,7,11,...,39}` 的 `attn_q/k/v/output` 共 40 个张量 |
| 合并后 trunk | `trunk40-GSQ-RCO-IQ3_XXS-abliterated.gguf` | **15,145,631,040** | 40 个张量 dequant→+LoRA delta→**Q8_0**；其余 981 个张量逐字节原样复制；1021 个张量；32 字节对齐重建偏移；比原 trunk +94,502,912B |
| 备份 | 同目录 `trunk40-GSQ-RCO-IQ3_XXS-abliterated.orig.gguf` | 15,051,128,128 | 原无审查 prepared trunk（未合并） |
| 备份 | 同目录 `trunk40-GSQ-RCO-IQ3_XXS-abliterated-opencode-bf16.gguf` | 15,401,221,440 | BF16 合并中间版（慢 4~5%，已弃用） |

### 2.2 合并公式与脚本

`scripts/build_adapted_trunk_cli.py`（本仓库内，通用 CLI）：

```bash
python scripts/build_adapted_trunk_cli.py \
  "D:/Strata-data/models/qwen4-35b-a3b/prepared/GSQ-RCO-IQ3_XXS-abliterated/trunk40-GSQ-RCO-IQ3_XXS-abliterated.orig.gguf" \
  "D:/lora_test/Qwen4-35B-A3B-opencode-adapted-lora-F16.gguf" \
  "D:/lora_test/trunk40-GSQ-RCO-IQ3_XXS-abliterated-opencode-q8.gguf" \
  --dtype q8_0 --alpha 64 --rank 32
```

- 对每个 LoRA 目标张量：`dequantize(IQ3_XXS) + (lora_b @ lora_a) * (alpha/rank)`，再用 gguf `quants.quantize` 写成 **Q8_0**。
- **为什么不是 BF16**：Strata 加载 BF16 注意力张量时本来就会转 Q8_0 服务（日志 `is BF16 in the file: served as Q8_0 like its siblings`），还要留 BF16 副本占显存；直接写 Q8_0 后精度路径不变，但 expert slots 从 5375 回到 **5838**，512K code 125.3→129.2、long 137.8→142.3（+4~5%）。
- 标准模型也做了同样处理：`prepared\GSQ-RCO-IQ3_XXS\trunk40-GSQ-RCO-IQ3_XXS.gguf` = 标准 IQ3_XXS + OpenCode Q8 合并版（原版备份 `.orig.gguf`，BF16 备份 `-opencode-bf16.gguf`），所以桌面 `512K-Strata-IQ3_XXS.bat` 现在实际跑的是「标准模型 + OpenCode 特调」，不是未改动的纯原版。
- 回退：停止服务后，把 `.orig.gguf` 覆盖同名 `.gguf` 即可恢复未融合版本。

### 2.3 PLE 精度验证（为什么默认 Q8 就够）

对无审查版 PLE 表（21.76GB，Q8_0）与 41GB BF16 表（`Qwen4-35B-A3B-ngram-BF16.gguf`，40,960,917,696B，源在 `D:\AI\IQ3_XXS_ngram\`）随机抽 6 块各 512 个 Q8_0 block 逐值对比：

| 指标 | 数值 |
|---|---:|
| mean\|BF16\| | ≈0.196 |
| mean\|Q8−BF16\| | ≈0.00111 |
| 平均相对误差 | **0.56%**（纯 Q8_0 量化噪声，6 块一致） |

结论：无审查底模的 PLE 与官方 BF16 表同源（abliteration 没有改 PLE），Q8_0 已经是高精度；41GB BF16 表占盘/内存更大且此前实测速度更慢（256K BF16 脚本 long 124.6 vs 默认 122.0 同档），默认不启用。

---

## 3. 部署过程（从零到可用）

### 3.1 放置与准备

1. 模型文件放入 `C:\AI\Model\IQ3_XXS_abliterated\`（或迁移后的 `D:\C_AI\Model\...`，旧路径经目录联接仍可用）。
2. 运行一次 `strata launch --model-path "C:\AI\Model\IQ3_XXS_abliterated" --model gsq-rco-iq3_xxs-abliterated ...`，让 Strata 生成 prepared 目录 `D:\Strata-data\models\qwen4-35b-a3b\prepared\GSQ-RCO-IQ3_XXS-abliterated\`（含 `trunk40-*.gguf`、`expert-profile-40x256.bin`、`mtp-rt-blk40`）。
3. 备份 prepared trunk 为 `.orig.gguf`，用 §2.2 的脚本生成合并 Q8_0 trunk，移入 prepared 同名位置。
4. 把 `Qwen4-35B-A3B-opencode-adapted-lora-F16.gguf` 放在 `D:\lora_test\`（只需合并时读取）。

### 3.2 启动参数（融合版 512K 主用）

桌面脚本：`512K-Strata-融合版.bat`（与 `512K-Strata-IQ3_XXS-abliterated.bat` 内容相同）、`256K-Strata-融合版.bat`。
关键命令（GBK/CRLF，`C:\AI\api.key` 只读入环境变量，不出现在命令行）：

```bat
cd /d C:\AI\_strata\control183
set /p STRATA_API_KEY=<C:\AI\api.key
call bin\strata.cmd launch ^
  --model-path "C:\AI\Model\IQ3_XXS_abliterated" ^
  --model gsq-rco-iq3_xxs-abliterated --family qwen4-35b-a3b ^
  --context 524288 --vision on --tune skip --access lan ^
  --api-key-env STRATA_API_KEY --port 18301 --no-tui --yes ^
  --feed "C:\AI\_strata" --drafting dflash2 ^
  --set pool-workers=4 --kv q4_0 --set prefill=2048 --set vram-reserve-mib=200
```

引擎实际收到的关键参数（来自 engine log）：

```
--serve --pack D:\Strata-data\packs\qwen4-35b-a3b-gsq-rco-iq3_xxs-abliterated
--native D:\Strata-data\models\qwen4-35b-a3b\prepared\GSQ-RCO-IQ3_XXS-abliterated\trunk40-GSQ-RCO-IQ3_XXS-abliterated.gguf
--native-dense-gguf <同上> --ple-gguf C:\AI\Model\IQ3_XXS_abliterated\Qwen4-35B-A3B-UD-Q6_K_XL-00002-of-00002.gguf
--expert-profile ...\expert-profile-40x256.bin --expert-cache auto --kv q4_0 --vision
--max-context 524288 --kv-resident 16384 --pool-workers 4 --prefill 2048 --vram-reserve-mib 200
--draft dflash2 --draft-model D:\Strata-data\dflash2\qwen4-35b-a3b-dflash2.q4_0-selq4.pack
--draft-fallback none --mtp-draft-vocab D:\Strata-data\dflash2\draft_vocab.bin
--spec 6 --draft-conf 0.35 --draft-tap block-input --conversation-cache-min-free-mib 8192
```

- 256K 脚本只把 `--context` 改为 `262144`，其余同上。
- 桌面脚本启动后自动 `_api_info.bat` 打印 API 地址/模型名/密钥提示；`--access lan` 绑定 0.0.0.0；`/v1/*` 必须带 `Authorization: Bearer <api.key>`（`/health` 免鉴权）。
- 一次只能运行一个引擎（12GB 显存）；换脚本或换模型前先 `strata.cmd launch --stop`。
- 停止/重启：`cd /d C:\AI\_strata\control183 && python\python.exe strata.py launch`（首次约 15~24s 就绪，重启约 24s）；引擎异常掉线（stale owner_host_lost）时用同样命令重新 `launch`。

### 3.3 OpenCode 接入

`%USERPROFILE%\.config\opencode\opencode.jsonc` 增加本地 provider（示例，不含密钥）：

```jsonc
{
  "provider": {
    "local-strata": {
      "npm": "@ai-sdk/openai-compatible",
      "name": "Strata local",
      "options": { "baseURL": "http://127.0.0.1:18301/v1", "apiKey": "<从 api.key 填入>" },
      "models": {
        "qwen4-35b-a3b-gsq-rco-iq3_xxs-abliterated": { "name": "Qwen4 fused (uncensored+OpenCode)" }
      }
    }
  }
}
```

- 标准融合版模型名是 `qwen4-35b-a3b-gsq-rco-iq3_xxs`；无审查融合版是 `qwen4-35b-a3b-gsq-rco-iq3_xxs-abliterated`。
- `temperature=0`、`reasoning_effort` 默认 high；OpenCode 的 `websearch/webfetch` 关闭（本地无外网工具依赖）。
- 真实会话 26 万 token 时每轮复用 262K+ 前缀，增量只读几十~几百 token（prefill 单次 0.2~0.7s），会话缓存（conversation cache）需要足够 RAM（当前 4GB 级预算 + 引擎 pinned 内存）。

---

## 4. 实测数据

### 4.1 速度（同题基准 bench2：short 480 / code 520 / long 260 tokens 上限，temperature 0，n=4/4/2 中位 tok/s）

| 版本（512K 除注明） | slots | short | code | long |
|---|---:|---:|---:|---:|
| 纯标准原版 IQ3_XXS（未融合，参考） | 5901 | 123.2~126.2 | 127.9~130.5 | 121.5~135.7 |
| 标准 + OpenCode 特调（当前标准脚本实际） | 5375 | 118.8~121.4 | 127.4~130.1 | 110.7~120.1 |
| 融合 BF16 trunk（中间版，已弃用） | 5375 | 117.0 | 125.3 | 137.8 |
| **融合 Q8_0 trunk（最终，512K）** | **5838** | **118.0~120.3** | **129.2~129.6** | **133.1~142.3** |
| **融合 Q8_0 trunk（最终，256K）** | **6184** | 118.4~118.7 | **136.8~137.0** | 136.4 |

- 说明：long 仅 n=2，波动大（历史同配置单次可到 168）；short/code 稳定。模型在 512K 槽位 5838/10240，256K 时 6184/10240（KV 占用更小 → 专家槽更多 → 写代码略快）。
- 对照历史：`512K-Strata-IQ3_XXS` 上 KVMem/旧引擎数字见仓库 README（那是不同测试套件的 numbers/code 口径，不能与本表横比）。

### 4.2 深上下文与真实 OpenCode 负载

| 场景 | 数据 |
|---|---|
| 5.7 万 token 冷提示（57,445 tok） | prefill **39.6s（1450 tok/s）**；decode **127.5 / 125.5** tok/s；KV streaming VRAM 命中 **90.9~94.0%**，回读 RAM 仅 165~219 MiB/请求；会话缓存命中后 32ms |
| 真实 OpenCode 26 万 token 上下文（近期 6 条请求） | prompt 256,245~264,202 token（复用 99%+），输出 437~2685 token，decode **97.8~110.3** tok/s，草稿接受率 **58~68%**，KV 显存命中 **92.7%**，prefill 平均 ~1,188 tok/s |
| 监控截图（同一时刻） | decode run-average **100.6 tok/s**，prefill 1,188 tok/s，GPU 99%，VRAM 11.0 GiB，67°C，166W（170W 墙） |

> 100.6 不是融合降速：同配置 short 118~120、code 129~137；上下文到 26 万后受注意力与草稿接受率影响自然回落到 ~100。

### 4.3 调参 A/B（均未超过默认，留作反例）

| 改动（融合 Q8 512K 或注明） | slots | short | code | long | 结论 |
|---|---:|---:|---:|---:|---|
| 默认 DFlash2 `--spec 6 --draft-conf 0.35` | 5838 | 118.0~120.3 | 129.2~129.6 | 133.1~142.3 | **最优** |
| MTP `--drafting mtp`（自动 spec 3） | 5721 | **126.0** | 128.9 | 127.0 | 短问答 +6.8%，code 持平，长文略低 |
| MTP spec 2（`--set spec=2`） | 5721 | 113.1 | 110.8 | 104.6 | 全面 −10~18%，弃 |
| MTP spec 4（历史测试，标准底模） | — | 113.9 | 128.5 | 141.0 | 无优势，弃 |
| DFlash2 `--draft-conf 0.65 --spec 5`（512K） | 5839 | 105.2 | 112.2 | 134.3 | 官方槽位分档建议不适用本机，−6~9% |
| DFlash2 `--draft-conf 0.5`（256K） | 6184 | 114.5 | 139.0 | 135.2 | code 噪声内略高，整体无稳赢 |
| `--kv-resident 524288` 全 KV 驻留（512K） | **3355** | 102.3 | 113.5 | 98.6 | KV 占 ~2.8GiB VRAM 抢走专家槽，−12~22%，大坑 |
| `--kv-resident 524288` 深提示 57K | 3355 | — | — | — | deep decode 99.5（默认 127.5） |
| `--prefill 1024 --vram-reserve-mib 64`（256K） | 6305 | 119.1 | 119.5 | — | 槽多了 121 但 prefill 变小反而掉速，弃 |
| Q8_0 trunk 合并（对比 BF16） | 5375→5838 | 117.0→118.0+ | 125.3→129.2 | 137.8→142.3 | **有效的 +4~5%** |

### 4.4 智商 / 质量（temperature 0，reasoning high；`_code_eval` 8 题、`_code_eval2` 6 题、迷你 IQ 18 题含 30K 双针）

| 版本 | code_eval（8） | code_eval2（6） | 迷你 IQ（8+6+3+双针） |
|---|---:|---:|---|
| **融合 Q8（最终）** | **8/8** | **6/6**（首跑 5/6 偶发 `regex_match`，复跑 6/6） | **18/18，双针 PASS** |
| 融合 BF16（中间版） | 8/8 | 6/6 | 18/18，双针 PASS |
| 无审查原版（未融合 LoRA） | 7/8（败 median_two_sorted） | 4/6（败 regex_match、min_window_substring） | 18/18，双针 PASS |
| 标准 + OpenCode 特调（标准脚本实际） | 7/8（败 median_two_sorted） | 5/6（败 regex_match） | 17/17；双针旧题面 bug（第二针插到文本外），新题面未复测 |
| 纯标准原版（未融合） | 未测（只测速度） | 未测 | 未测 |

- 融合版相对无审查原版：难题 4/6→6/6；相对标准+OpenCode：code 8/8 vs 7/8、难题 6/6 vs 5/6，各多 1 题；迷你 IQ 双方均满分。样本小（8+6+18），只能说明**融合未降智、略优**，不能夸大。
- `ADAPT_FETCH` 等 sm_86 加速路径不是逐位确定，同一道题 `regex_match` 会出现 5/6↔6/6 的偶发波动；正式评估建议多次取多数。

### 4.5 与 GitHub 公开数据对比

**A. 本仓库（`mf9593/qwen4-kvmem-launcher`）历史数据**（2026-12-24，PCIe 4.0 + DDR4-3200）：
- Strata + GSQ-RCO-IQ3_XXS（512K）numbers 短文本中位 204.9 / 最高 210.0，code 124.4，16K 冷 prefill 1472 tok/s；
- KVMem + IQ3_XXS（196K）numbers 100.6，code 81.2；
- 这些是旧脚本 `tests/bench_4combos.py` 的 numbers/code 口径（短输出、默认/指定思考不同），与本页 bench2 的 480/520/260 token 题面**不能直接横比**；同机相对关系是：Strata 融合版 bench2 118~137 属于同一性能档（26 万上下文实时 100 tok/s）。

**B. GitHub 社区基准库 `lifeidle/qwen4-35b-a3b-benchmarks`**（2026-12 采集 164 条实测；口径：硬件 × 量化 × 引擎，多处标注 ⚠ 衍生权重/自测/短提示峰值，跨行不可直接比较）：

| 来源行（均 RTX 3060 12GB 或同显存档） | 引擎 / 量化 / 条件 | 公开 tok/s |
|---|---|---:|
| 玩客笔记 #N2 | llama.cpp b12973，UD-Q4_K_M + MTP Q8_0，调优（n-max2 + b1024 + cache5120），120K needle 6/6；16.04→28.08→40.49 | 40.49（终态） |
| Jeena #N1 | llama.cpp master，UD-IQ2_XXS（11.9GB），MoE 缓存 + MTP n=1 | ~71 |
| llamaperf #96 | **Basalt** MTP 4 tokens，UD-Q4_K_XL（⚠ abliterated 微调） | 75.0 gen |
| llamaperf #89 | invram-run，Gauss8D 2.13-bit 极限量化 | 86.5 平均（峰值 136） |
| Magnitude #45 | v0.3.20 自测，NVFP4 44GB，PCIe 3.0 SSD 流式（⚠ 自测非横比） | 77 |
| 同量化参照 #98/#103 | RX 9070 XT 16GB，Strata + GSQ-RCO IQ3_XXS + DFlash2 | 171~174（16GB 卡，非 3060） |

**对比结论**：
1. 公开数据中**没有**「RTX 3060 12GB + Strata + GSQ-RCO-IQ3_XXS + 无审查 + OpenCode 融合」的直接实测行；本文是首条该组合的 3060 12GB 公开记录。
2. 在 3060 12GB 上，GitHub 社区各引擎公开记录大致在 **40~86 tok/s**（短输出/峰值口径另有 136），本机融合版在同题基准达到 **118~137 tok/s**，长上下文 26 万 token 实时 **~100 tok/s**；在 12GB 同卡上属于明显更高的引擎档。注意各来源量化、上下文、是否 abliterated、测试题面不同，这不是严格横比，仅作量级参考。
3. 本次与 GitHub 旧数据的差异主线：**引擎从 llama.cpp/Basalt/Magnitude 换到 Strata q4-lite 0.1.93 + DFlash2**（+ 合理 Q8_0 融合）带来最大收益；**仅换轻量引擎/量化**（KVMem、Basalt 30 系 fork、Seppia）均低于 Strata。

### 4.6 150 tok/s 目标与其他引擎实测

- **150 tok/s 稳态写代码在 3060 12GB 不可达**。瓶颈：12GB 只能放 5838/10240（57%）个专家槽（256K 时 6184/10240），其余每步走 PCIe/RAM（探针 25.1GB/s），DFlash2 接受率约 60%，GPU 99% / 166W（170W 墙）。长文单次采样出现过 142~168 tok/s 峰值，但不稳定，不能算稳态。
- 其他引擎实测（同卡同题）：
  - **Seppia v0.8.5**（`seppia-windows-x86_64-cu134.zip`，SHA 校验通过）：IQ3_XXS 128K = short 88.9 / code 107.3 / long 115.0；IQ4_XS = 83.2/87.1/69.0；BF16 草稿器更慢 78.5/96.8/111.1 — **慢 17~25%**。
  - **Basalt**（官方 Blackwood/sm_120 专用；3060 走社区 sm86 fork）：公开实测 3060 12GB MTP 56~84 tok/s（UD-Q4_K_M）、33.65GiB 自转包 — **慢 1.5~2.3 倍**。
  - **Neutrino-2**：不是 Qwen4 引擎，是 Fermion 把 Inkling-2-Mini 26.4B 压到 4.8GB 的另一个模型 + 自家运行时；NVIDIA 单流 L4 ~40 / A100 ~80 / H100 ~105 tok/s，且不能加载 Qwen4 GGUF/无审查/OpenCode LoRA — 无提速。
  - **LookAtMyQuant 3.5GB**：靠 SSD 流式冷专家（每 token 60~141MB 读盘），基于蒸馏 2-bit 档；第三方 L4 实测冷路径 1.24~1.50 tok/s（全驻 VRAM 31.5），只用于 4~8GB 内存机型 — 不适用。
  - PolyStrata 0.2.20 未实测（已有安装包；社区 2060 6G 92 tok/s）。

---

## 5. 踩坑记录（完整）

### 5.1 合并 / 量化
1. **Strata q4_lite 0.1.93 没有 `--lora`**；llama.cpp b9050 不认 `qwen4exp`；b13714 加 `--lora` 跑 IQ4_XS 只有 ~14.9 tok/s → 必须离线把 LoRA 合并进 trunk，再用 Strata 原服务。
2. **不要把 40 个注意力张量写成 BF16**：直接 15.4GB、+350MB，slots 5375（比原版少 526），code 125.3。**写成 Q8_0** 只 +94.5MB，slots 5838，code 129.2；引擎本身按 Q8_0 服务这些张量，精度不会更差。
3. `gguf.quants.quantize` 对 Q4_K 等类型会 `NotImplementedError`；合并后先写 Q8_0/BF16（本脚本写 Q8_0），不要指望转回 Q4。
4. LoRA 目标名必须匹配 trunk 的 40 个 `.lora_a` 基名（`blk3/7/…/39 + attn_q/k/v/output`）；缺一个就报错中止，别静默跳过。
5. PLE 文件是 11.5GB/21.76GB 的第二分片：旧 README 曾写 `UD-Q6_K_XL`/Q4，实测无审查版该文件里只有 `per_layer_token_embd.weight` Q8_0（21.76GB）；BF16 41GB 表与它同源（0.56% 误差），**不是越高清越好**（更占盘/内存，历史测速更慢）。

### 5.2 启动与参数
6. **本机直连 GitHub 不通，`--feed "C:\AI\_strata"` 不能省**，否则 `strata.cmd launch` 卡在检查/更新；本机 feed 已签名。
7. **`--kv-resident` 是全 KV 驻留 / 流式的开关**：默认 `16384` 只把窗口放 VRAM，其余 KV 驻 pinned RAM 流式读取——实测 5.7 万 token 时 VRAM 命中 90.9~94%，RAM 回读每请求仅 0.16~0.22GB，decode 125~127 毫秒级；改成 `524288` 全驻留反而吃掉 2.8GiB 显存、slots 3355、全面降到 98~113。文章里“驻留过小会深上下文掉到 22 tok/s”是 V100 + int8 + 旧引擎的经验，不要照搬到 3060 + q4_0 + 0.1.93。
8. **`--context` 只声明上限，不直接占显存**；实际占显存的是 `--kv-resident` 窗口与专家缓存。512K 实际比 256K 慢约 3~5%，因为 KV 窗口/槽位少。
9. **DFlash2 调参**：`--spec 6 --draft-conf 0.35`（512K）最优；把 conf 提到 0.65/spec 调 5 或把 `--prefill` 降到 1024/`vram-reserve` 64 增槽（6305）都会掉速 6~20%。当前引擎实际参数是 `--spec 6 --draft-conf 0.35`（`/metrics` 的 `spec: 8` 是上限字段，`mtp_max: 6` 为窗口上限，按卡自动）。
10. **MTP 想换要先 `--drafting mtp --set spec=N`**：MTP spec3 short 更快（126.0）但 code 持平、长文略低；spec2 全面更差（104~113），spec4 也无增益。OpenCode 写代码继续用 DFlash2。
11. **`--set` 参数会写进 launch json 的 `user_args`**，下次启动不带 `--set` 才会恢复；测完要检查 `%LOCALAPPDATA%\Strata\launch\...json` 的 `user_args` 无残留（否则 spec/kv-resident/prefill 会一直带着）。
12. **服务掉线/隔夜 stale owner_host_lost**：用 `C:\AI\_strata\control183\python\python.exe strata.py launch ...` 重启；桌面 bat 会重写 `--drafting`，不要只改 json。重启后旧会话缓存会清空，26 万上下文需重预填约 2~4 分钟。
13. `/v1/models` 也要 `Authorization: Bearer <api.key>`（401 不是服务坏）；`/health` 免鉴权可用于脚本探活。
14. 看截图理解：**监控的 run average 是混合了长上下文和思考 token 的真实均值**（本机 26 万 token OpenCode 负载 100.6），不是短问答峰值；短问答 118~137、16 万以上 ~100 是同机正常梯度。GPU 99% / 166W / 67°C 接近功耗墙，不是异常过热。

### 5.3 质量与安全
15. 无审查只改 SC117 底模，不改 PLE（已验证 Q8 表与 BF16 同源）；OpenCode LoRA 只动 10 个 full-attention 层的 q/k/v/o，不动 embedding/路由/专家/视觉塔，所以不会破坏工具调用/看图（`--vision on` 正常）。
16. 质量评测有偶发：`regex_match` 在 Q8 融合版首次 5/6、复跑 6/6，`median_two_sorted` 是标准版 7/8 的失分点；小样本不可当百分比智商；要比较请固定题面+多次取多数。
17. 先测再声称：150 t/s 目标、Seppia/Basalt/Neutrino 等外部引擎都别信“宣传峰值”，必须同题、同温度、同上下文口径实测（本次全部实测后均否掉）。

### 5.4 存储与硬链接
18. `Model\` 里大量硬链接：`Qwen4-35B-A3B-UD-Q6_K_XL-00002` 2 链接、`GSQ-RCO-…00001` 2 链接、`mmproj-BF16` 3 链接（以及 3 个 `ngram` 目录联接指向 `D:\AI\IQ3_XXS_ngram`）。**直接跨盘复制会变成多份实体**：表观大小 ~128.35GiB（去重后 91.93GiB），D 盘 115GiB 会被塞爆。必须按 inode 分组去重、在目标盘重建硬链接、还原 junction。
19. `C:\AI` 中 21.76GB 的 PLE 分片通过硬链接复用（无重复数据）；`ngram` 目录联接不要递归跟随（`os.walk` 会走进去重复统计 41GB BF16 表）。
20. 2026-12-26 迁移 `C:\AI → D:\C_AI`、`C:\KVMem → D:\KVMem`、`C:\python312 → D:\python312`：用 Python（inode/hardlink 组 + SHA256 逐文件）复制校验后再删原目录，最后建目录联接。
    - 用 Python `subprocess.run(['cmd','/c','mklink',...])` 建 `C:\AI` 时报 `无效开关 - "AI"`；**改用 PowerShell `New-Item -ItemType Junction -Path C:\AI -Target D:\C_AI`（或 cmd 加引号）成功**。
    - 直接 Python `shutil.rmtree` 被 WorkBuddy 批量删除闸门（>50 文件）拦截；经用户确认后 `rm -rf` 又会进回收站（C 盘不释放）。最终只解析并删掉本次迁移产生的 `$I/$R` 条目（13915 条，包含按路径的硬链接重复副本 ~129GB），回收站里其他 150 条原有条目保持不动，C 盘从 50G → **142G 可用**，D 盘 22G 可用（97% 满，注意）。
    - `C:\Intel`（仅空目录 GfxCPLBatchFiles，系统显卡缓存占位）保留不动。
    - 迁移后所有旧路径命令照常工作；若删除原目录后联接创建失败，数据仍在 `D:\C_AI`，可用 PowerShell 重建联接或把目录改回 `C:\AI`。

### 5.5 测试方法坑
21. bench 的 `decode_tok_s` 来自 `/metrics` 的 `requests[].decode_tok_s`（引擎口径，不含 prefill）；深上下文要看 KV streaming 日志中的 VRAM 命中率与 RAM 回读，不要只看总 tok/s。
22. 长时间重启对比要保证模型/参数完全一致（核对 engine log 的 `--spec/--draft-conf/--kv-resident/--vram-reserve-mib`），并注意桌面/后台程序占显存与 GPU（本机 12GB 余量仅 ~0.4GB）。
23. 量测 57K/26 万 token 深上下文：新建 prompt 时加唯一随机前缀可以区分冷 prefill 与会话缓存命中；本文 57K 冷 prefill 39.6s，缓存后 32ms，不要拿缓存命中衡量 prefill 速度。

### 5.6 其他已否方向
24. **Seppia**：`--vram-budget 12gb --quant kv=seal2 --embed-host on --drafter hybrid --drafter-path RadixArk_DFlash2` 能跑（~20s 加载），但同 IQ3_XXS 同题 88.9/107.3/115.0，慢于 Strata；官方高数据对应 3090/4090 24GB 全驻。zip 校验过，保留在 `D:\seppia_win`。
25. **Basalt**：只支持 Blackwell sm_120/sm_121；3060 的社区 sm86 fork 实测 56~84 tok/s，且 .basalt 包 33.65GiB 更吃盘；30 系无原生 FP4。不换。
26. **1M 上下文**：文章 V100 单卡 1M 只慢 7~12% 属“容量型掉速”，本机 1024K 脚本早先实测 short 115.8 / code 127.4 / long 110.4，比 512K 慢 8~10%；需要 1M 用 `1024K-Strata-IQ3_XXS.bat`（标准版），但不提速。
27. **Neutrino-2 / LookAtMyQuant**：前者不是 Qwen4 引擎且是另一个模型（4.8GB、community license、单流 NVIDIA L4 ~40 tok/s），后者靠 SSD 冷专家换内存（每 token 60~141MB，第三方 L4 实测 1.2~1.5 tok/s）——对“有 48GB RAM + 12GB 显存、要速度”的机器均无用。

---

## 6. 可复现 / 回退一览

| 文件/脚本 | 作用 |
|---|---|
| `scripts/build_adapted_trunk_cli.py` | 通用 LoRA → GGUF trunk 合并（dequant→+delta→Q8_0/BF16），重建偏移；本文核心脚本（本仓库） |
| `D:\lora_test\Qwen4-35B-A3B-opencode-adapted-lora-F16.gguf` | OpenCode 特调 LoRA（SHA256 见 §2.1） |
| `D:\Strata-data\models\qwen4-35b-a3b\prepared\GSQ-RCO-IQ3_XXS-abliterated\` | 融合 Q8 trunk + `.orig.gguf` / `-opencode-bf16.gguf` 备份 |
| `D:\Strata-data\models\qwen4-35b-a3b\prepared\GSQ-RCO-IQ3_XXS\` | 标准模型的 Q8 合并 trunk + `.orig.gguf` 备份 |
| `D:\h3_work\test_fused*.py` / `test_kvres_full.py` / `eval_*.log` / `iq_*.json` | 速度/质量/深上下文原始测试脚本与输出 |
| `D:\h3_work\strata_ab\results\*.json` | 速度基准原始 JSON |
| `D:\h3_work\migrate_c_to_d.py` / `c_move.log` | C→D 迁移（复制+校验+硬链接+联接）脚本与日志 |
| `D:\seppia_win`、`D:\polystrata_win\x`、`D:\seppia_dl\RadixArk_DFlash2` | 已下载的外部引擎/草稿器（未采用） |

**回退融合**：停服务 → 用 `.orig.gguf` 覆盖 prepared 中同名 `.gguf` → 重启；**回退 C 盘迁移**：把 `C:\AI` 的目录联接删掉，将 `D:\C_AI` 移回/复制回 `C:\AI`（原文件保持校验一致）。

---

## 7. 许可与声明

- 本页为实测记录，不含模型权重、引擎二进制、API 密钥、主板厂商/序列号等敏感信息；硬件主板仅记录型号 **B560M**。
- 模型与引擎许可遵循各自上游（Qwen4-35B-A3B Apache-2.0、Strata/MIT、OpenCode 适配 LoRA 以其 HF 仓库卡为准、DFlash2 草稿器以其上游卡为准）；无审查（abliterated）与融合权重属于衍生修改，仅本地个人研究使用，请遵守当地法律与上游使用条款。
- 数据采集时间：2026-12-26（11:00~13:55 GMT+8）。机器为共享桌面环境，存在 ±5~10% 轮间波动。
