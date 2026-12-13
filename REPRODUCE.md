# 复原手册 / Restore Guide

> **一句话 / In one line**：把这个仓库的链接发给任意 AI agent，它读完
> `README.md` + 本文件 + `manifest/restore.json` 就能在一台干净的 Windows
> 机器上从零搭起同样的服务。
> Send this repository to any AI agent. With `README.md`, this file and
> `manifest/restore.json` it can rebuild the same server on a clean Windows machine.

本文件是**操作性**文档：只讲怎么装、怎么验、怎么排错。
参数为什么这么设、踩过哪些负优化，见 [`README.md`](README.md)。

This file is operational: install, verify, troubleshoot. For *why* the
parameters are what they are, and which optimizations backfired, see
[`README.en.md`](README.en.md).

---

## 0. 仓库里有什么、没有什么

| 有 | 说明 |
|---|---|
| `kvmem_start.py` | 启动器，全部参数解析与预检 |
| `scripts/bootstrap.py` | 复原脚本，下载 + 校验 + 解压 + 生成密钥 |
| `manifest/restore.json` | **机器可读清单**：URL、字节数、SHA-256、参数、验收命令 |
| `tests/*.py` | 5 个探针：基准、MTP、看图、长输入、13 项全量回归 |
| `README.md` / `README.en.md` / `PATCH.md` / `THIRD-PARTY.md` | 文档 |

| 没有 | 为什么 | 从哪拿 |
|---|---|---|
| 4 个 `.gguf`（35 GB） | 体积 + 许可卫生 | Hugging Face，见 §2 |
| KVMem 引擎（746 MB） | 体积 + 上游版本化发布 | GitHub Release，见 §2 |
| `api.key` | 机器专属密钥 | 本地生成 |

**磁盘需求：至少 80 GB 空闲**（下载的 zip + 解压后的引擎 + 模型）。

You get: launcher, restore script, machine-readable manifest, five test
probes, docs. You do not get: weights, engine binaries, or a key.
**Budget 80 GB of free disk.**

---

## 1. 硬件要求 / Hardware

| 项目 | 参考机器（实测） | 最低要求 |
|---|---|---|
| GPU | RTX 3060 **12 GB** | NVIDIA CUDA 12 GB（RTX 20/30/40、V100）|
| 内存 | 32 GB DDR4-2667 | 32 GB |
| CPU | i5-11400 | 任意 6 核 |
| 系统 | Windows 10/11 x64 | Windows 10/11 x64 |
| Python | 引擎自带 3.12.13 | 引擎自带，无需另装 |

⚠️ **显卡不要同时接显示器。** 参考机器的桌面跑在核显上，独显 12 GB
全部给模型。若独显同时驱动桌面，会先被合成器吃掉 1–2 GB，下文所有显存
数字都要打折。

⚠️ Keep the discrete GPU off the desktop. On the reference machine the desktop
runs on the iGPU so the full 12 GB belongs to the model. A card that also drives
the display loses 1–2 GB to the compositor.

显存档位对照 / VRAM tiers:

| 显存 | 量化 | 预期 |
|---|---|---|
| 8 GB | `UD-IQ3_XXS`（非本仓库实测） | 很紧，`vision=cpu`，`max=8192` |
| **12 GB** | **`UD-Q4_K_M`（本仓库实测）** | 占 10.9 / 12 GB，短请求 88.3 tok/s，42K 上下文 46–60 |
| 16 GB | `UD-Q4_K_M` | 宽裕，`pool` 可到 196608 |
| 24 GB | `UD-Q5_K_M` / `UD-Q6_K` | `pool=262144`、`max=65536` 可行 |

---

## 2. 需要下载的东西（精确清单）

5 个文件，共 **36.17 GB**。全部校验过，字节数与 SHA-256 见
`manifest/restore.json`。

### 2.1 引擎（1 个）

| 项 | 值 |
|---|---|
| 文件名 | `kvmem-v0.20.poly1-windows-x64-nvidia-rtx20-30-40-v100-polystrata.zip` |
| 大小 | **746,546,600** 字节 |
| SHA-256 | `c58fbfbc33dddbe4534f2005ce172563cca86c266b44d6e1bd95a24b8fb4ebca` |
| 下载 | <https://github.com/kvmem/kvmem/releases/tag/v0.20.poly1> |
| 官方校验 | 同页有 `...zip.sha256`（内容与本值一致）|
| 解压到 | `C:\KVMem` → 得到 `C:\KVMem\kvmem-v0.20.poly1\` |

压缩包内**已有一层** `kvmem-v0.20.poly1/` 目录，直接解压到 `C:\KVMem` 即可，
不要解压后再手动改名。

其他平台（AMD RX6000/7000/9000、RTX 50 系）在同页有各自构建，本仓库只在
NVIDIA 20/30/40 上验证过。

### 2.2 模型（4 个）

仓库：<https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF>（Apache-2.0，量化自
`Qwen/Qwen4-35B-A3B`）

| 放置文件名 | HF 路径 | 字节数 | SHA-256（前 16 位）|
|---|---|---|---|
| `Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf` | `UD-Q4_K_M/…00001-of-00002.gguf` | 23,664,328,800 | `d37d19099ff3c2ee` |
| `Qwen4-35B-A3B-UD-Q4_K_M-00002-of-00002.gguf` | `UD-Q4_K_M/…00002-of-00002.gguf` | 11,520,258,240 | `419b93856e79a6f2` |
| `mmproj-BF16.gguf` | `mmproj-BF16.gguf` | 902,822,144 | `db3ccef727493272` |
| `mtp-Qwen4-35B-A3B-Q8_0.gguf` | `MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf` | 2,006,805,984 | `09ee7bbed8eb6e81` |

下载地址模板（按速度排序）：

```
1) ModelScope API 端点   17.8 MB/s   ← 快，22 GB 约 22 分钟
   https://modelscope.cn/api/v1/models/unsloth/Qwen4-35B-A3B-GGUF/repo
     ?Revision=master&FilePath=<URL 编码后的路径，如 UD-Q4_K_M%2Fxxx.gguf>

2) hf-mirror.com         0.6 MB/s    ← 慢，22 GB 要 11 小时
   https://hf-mirror.com/unsloth/Qwen4-35B-A3B-GGUF/resolve/main/<路径>

3) huggingface.co        常被阻断
```

⚠️ ModelScope 的 `resolve` 端点（和指向它的 aria2c）会卡在 17 MiB 不动，
**必须走 `/api/v1/.../repo?FilePath=` 这种形式**，并自己分段并行（8 段够了，再多也不快）。
`scripts/bootstrap.py` 默认走 2)，慢但稳；下载分片 1 时建议用手动方式走 1)。

**四个文件都必须放在同一目录**，两个主分片必须并排，文件名不要改。

> 🔴 **第一个分片必须用 2026-12-07 之后的版本**

> 该分片含 **block 40 —— MTP 头**。Unsloth 在 2026-12-07 替换过它，两个版本**字节数完全相同**
> （23,664,328,800），但性能差一档：
>
> | 指标 | 旧版 `e726deb2…` | **新版 `d37d1909…`** |
> |---|---|---|
> | MTP 接受率 | 85–87% | **99–100%** |
> | 512 token decode | 70.8 tok/s | **86.7（最高 89.3）** |
> | 4.1 万上下文 | 45.9–59.9 | **65.9** |
>
> **换新版 = +22% 速度。** 因为大小一样，**靠文件大小分辨不出来，必须校验 SHA-256**：
>
> ```bash
> certutil -hashfile Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf SHA256
> # 必须等于 d37d19099ff3c2eebc58c0bea9e0919fb4a1a4697d61e6081660762489b5f433
> ```
>
> 哈希不符就是旧版，删掉重下。别用"能跑就行"糊过去 —— 那是 22% 的速度。
> 其余三个文件与上游完全一致。
>
> The first shard's block 40 was replaced upstream more than once without any
> size change. Treat its SIZE as the hard check and its hash as advisory. The
> other three files match exactly.

---

## 3. 三种复原方式

### 方式 A：全自动（推荐）

```bash
python scripts/bootstrap.py --dry          # 先看计划，不写任何文件
python scripts/bootstrap.py                # 下载 + 校验 + 解压 + 生成密钥
python scripts/bootstrap.py --mirror       # HF 不通时走镜像
python scripts/bootstrap.py --skip-engine  # 只下模型
```

脚本特性：

- 只用标准库，引擎自带的 Python 就能跑
- **断点续传**：模型分片走 Hugging Face 的 LFS CDN，支持 HTTP Range，
  中断后重跑只补剩下的部分，不重下 22 GB。
  服务器若不理会 Range（镜像上的小文件会这样），脚本检测到状态码是 200
  而非 206 时自动降级为整文件重下 —— 不会把两段拼成一个长度错误的文件。
- 下载完成**严格校验** SHA-256，不符自动重试（最多 3 次）
- 已存在的文件按"字节数 + 哈希"跳过，可反复运行
- 生成 `api.key`（32 字节随机），不覆盖已有文件；`--dry` 不写任何文件

### 方式 B：手动

1. 按 §2 下载 5 个文件并各自校验：
   ```bash
   certutil -hashfile kvmem-v0.20.poly1-windows-x64-nvidia-rtx20-30-40-v100-polystrata.zip SHA256
   certutil -hashfile Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf SHA256
   ```
2. 引擎 zip 解压到 `C:\KVMem`
3. 4 个 `.gguf` 放到 `C:\AI\Models\Qwen4-35B-A3B\`
4. `kvmem_start.py` 放到 `C:\AI\`
5. 若目录不同，设环境变量（**不用改代码**）：
   ```bat
   set KVMEM_ROOT=C:\KVMem\kvmem-v0.20.poly1
   set KVMEM_MODEL_DIR=D:\Models\Qwen4-35B-A3B
   ```

### 方式 C：交给 AI

把下面整段连同仓库链接发给任意 AI agent：

```text
你要在一台 Windows 机器上复原一个本地大模型推理服务。仓库：
https://github.com/mf9593/qwen4-kvmem-launcher

按这个顺序做，不要跳步：
1. 读 manifest/restore.json。它是唯一事实来源，里面有全部下载 URL、
   精确字节数、SHA-256、目标路径、启动参数、验收命令和已知故障。
2. 确认硬件：NVIDIA 显卡 ≥12GB 显存、≥32GB 内存、≥80GB 空闲磁盘。
   用 nvidia-smi 看显存，用 systeminfo 看内存。
3. 运行 python scripts/bootstrap.py --dry 看计划，确认无误后去掉 --dry 执行。
   它会下载 36.17 GB 并逐个校验。Hugging Face 不通时加 --mirror。
4. 首次启动前先预演：
   python kvmem_start.py lan 2 q8_0 headroom hmib=1024 defer=4 max=32768 tb=8192 pool=196608 sess=1 ctx=200704 dry
   必须打印出"上下文=200704 生成预算=196608"且不报路径错误。
5. 正式启动（去掉 dry），等约 60 秒出现 ready: 行。窗口不能关。
6. 逐项跑 manifest 里 validation 的 7 项检查：
   tests/quick_bench.py、tests/bench_mtp.py、tests/probe_vision.py、
   tests/full_check.py（应为 13/13 通过）、tests/long_prompt_test.py。
7. 任何一项失败，先去 manifest 的 pitfalls 按症状查，不要先改参数。
   pool= / max= / tb= / sess= 在 12GB 卡上已是实测最优值，非硬件差异不要动。
8. 最后报告：哪些检查通过、哪些失败、失败项的具体报错原文。
```

---

## 4. 目录布局 / Layout

```
C:\KVMem\
└── kvmem-v0.20.poly1\          ← 引擎（解压即得，勿改名）
    ├── VERSION                 应为 0.20.poly1
    ├── runtime\python\python.exe
    ├── tools\polystrata\server.py
    ├── workers\polystrata\
    │   ├── strata-poly.exe     主推理
    │   └── strata-vision.exe   视觉塔
    └── backends\polystrata\

C:\AI\
├── kvmem_start.py              ← 本仓库
├── api.key                     ← bootstrap 生成，勿外传
└── Models\Qwen4-35B-A3B\
    ├── Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf
    ├── Qwen4-35B-A3B-UD-Q4_K_M-00002-of-00002.gguf
    ├── mmproj-BF16.gguf
    └── mtp-Qwen4-35B-A3B-Q8_0.gguf
```

`api.key` 已写进 `.gitignore`，不会误提交。

---

## 5. 首次启动

```bash
# 1) 预演：只解析参数，不启动（1 秒出结果，先在这里排错）
python kvmem_start.py lan 2 q8_0 headroom hmib=1024 defer=4 max=32768 tb=8192 pool=196608 sess=1 ctx=200704 dry

# 2) 正式启动
python kvmem_start.py lan 2 q8_0 headroom hmib=1024 defer=4 max=32768 tb=8192 pool=196608 sess=1 ctx=200704
```

预期输出关键行：

```
启动参数: 模式=long  MTP=2  KV=q8_0  上下文=200704  生成预算=196608  监听=0.0.0.0  端口=18200
已启用密钥校验：客户端需带 Authorization: Bearer 或 x-api-key 头。
...
ready: ...
```

- 加载约 60 秒；没出现 `ready:` 就是还没好
- 窗口必须保持打开，关窗即停服务
- 局域网地址和 API 密钥都印在 banner 里
- 端口固定 **18200**

客户端接法（OpenAI 兼容）：

```
Base URL : http://<机器IP>:18200/v1
Model    : Qwen4-35B-A3B          （= 启动时的 name=，不是 HF 上的名字）
Header   : Authorization: Bearer <api.key 内容>
```

> `/v1/models` 在首个请求之前返回空列表，这是设计行为。客户端若先枚举模型
> 再发请求，会拿到空列表就放弃 —— 启动器每次启动都会自动补上
> `switch_on_request` 开关来避免这个死锁，见 `PATCH.md`。

---

## 6. 验收清单 / Acceptance

全部通过才算复原完成。每项都在 `tests/` 里，或一条 curl 搞定。

| # | 检查 | 命令 | 通过标准 |
|---|---|---|---|
| 1 | 服务存活 | `curl -s -o NUL -w "%{http_code}" http://127.0.0.1:18200/health` | `200` |
| 2 | 模型已注册 | `curl -s -H "Authorization: Bearer <KEY>" http://127.0.0.1:18200/v1/models` | 含 `Qwen4-35B-A3B` |
| 3 | 文本出词 | `python tests/quick_bench.py` | 12GB 卡稳态中位数 > 90 tok/s（参考机器 99.6，最高 100.7）|
| 4 | MTP 生效 | `python tests/bench_mtp.py` | 每步产出 > 1.3 token（1.0 = MTP 没加载）|
| 5 | 看图 | `python tests/probe_vision.py` | 图+文通过；纯图报 400 且提示需配文字 |
| 6 | 全量回归 | `python tests/full_check.py` | **13/13 通过** |
| 7 | 长输入 | `python tests/long_prompt_test.py` | 远超 40960 token 的输入被完整接收 |

`full_check.py` 覆盖的 13 项：health、models、流式输出、看图、`tools` 定义、
三档 effort、无密钥 401、空输入 400、`stop` 序列等。

只读探针，不改任何配置，可反复跑。

---

## 7. 参数速查

完整说明见 [`README.md`](README.md)。最常用的：

```bash
# 位置参数：模式 mtp_drafts kv_type
python kvmem_start.py long 2 q8_0

# 常用命名参数
max=32768      单次输出上限（含思维链）
tb=8192        思维链硬上限，不设则按 max 的 3/4 自动算
pool=196608    KV 额度（输入 + 输出共用），须 ≥ max+8192，且 pool+1024 ≤ ctx
ctx=200704     窗口，必须 ≥ pool + 1024（server.py 自己留 1024 的 reserve）
sess=1         历史缓存份数，1 最省内存
ctx=65536      覆盖窗口（64K 比 256K 预填快 4 倍）
effort=minimal 推理档位 none/minimal/low/medium/high/xhigh/max
               简单题七档答案一字不差，minimal 最快（13 token / 1.1 秒）；
               求快用 none 或 minimal，难题才值得上 low / high
vision=gpu     视觉塔按需加载（keep 实测慢 40%，别用）

# 开关词（不是 key=value，位置随意）
headroom       稳态 decode 期间借显存给专家缓存 —— 务必加，配下面的 hmib=
hmib=1024      headroom 的借用上限（MiB），worker 默认只有 128，设满才有效
defer=4        专家延迟计算阈值 —— 无损 +9.3%，输出逐字节一致（实测见 README）
elastic        只借 prompt 期的空闲显存，长上下文收益小（headroom 隐含它）
```

**12 GB 卡上这组值已是实测最优**：`headroom hmib=1024 defer=4 max=32768 tb=8192 pool=196608 sess=1 ctx=200704`。

> `headroom` 借的显存在 decode 结束就归还，所以**看显存快照看不出它生效**，只有速度会变。
> 实测 8.5 万 token 上下文：`elastic` 32.7 tok/s → `headroom hmib=1024` 50.9–60.9 tok/s。

> `pool` 是 KV 额度上限，不是预分配。实测 8K 上下文占 10.4 GB、42K 占 10.9 GB，
> 说明 KV 按需增长、上限从未用满 —— 把它调小**不会**提速，只会提前触发压缩。

---

## 8. 故障排查

| 现象 | 原因 | 处理 |
|---|---|---|
| 客户端「获取模型列表失败」 | `/v1/models` 返回空数组 | `python kvmem_start.py fix`，或重启一次（启动器每次自动修）|
| 图片报 `400 KVMem query needs text beside the image` | 纯图，或客户端塞了空字符串 text | 图片旁边必须有非空文字 |
| 回答空白、只有思维链 | 思考吃光 `max_tokens` | 提高 `max`，或降 `tb`，或用 `effort=low` |
| 速度只有 50 tok/s | MTP 头没加载 | 确认 `mtp-Qwen4-35B-A3B-Q8_0.gguf` 在位且 `MTP=2` |
| 速度 40 tok/s 且显存恒定多 1.3 GB | 用了 `vision=keep` | 改回 `vision=gpu` |
| 前 4–6 轮明显慢 | 专家缓存冷 | 正常，`quick_bench.py` 已跳过预热轮 |
| 内存打到 90%+ 整机卡 | 单次输入超 10 万 token | 拆小输入；安全线是 10 万 token |
| `参数冲突: pool=… 超过上下文窗口` | `pool` > `ctx` | 二者取一调小 |
| `参数冲突: max=… 已超过上下文` | `max+8192` > `ctx` | 降 `max` 或加 `ctx=` |
| GPU 0% 但客户端转圈 | 推理已结束，慢在客户端渲染 | 查 `/health` 是 200 就正常 |

---

## 9. 完整性自检（可选）

引擎解压后自带 5111 行的 `SHA256SUMS`，可逐文件核对：

```bash
cd C:\KVMem\kvmem-v0.20.poly1
type VERSION                        :: 应为 0.20.poly1
type BUILD-INFO.json                :: 记录上游 commit df2c3ff3 与 5 个补丁
C:\KVMem\kvmem-v0.20.poly1\runtime\python\python.exe -V   :: Python 3.12.13
```

引擎来源：`kvmem/kvmem` v0.20.poly1 基于
`simplexai-labs/PolyStrata` commit `df2c3ff3`（v0.2.20-poly.10）打 5 个补丁构建。
补丁链写在 `BUILD-INFO.json` 里，包含 `polystrata-vision-overlay`（开放 GPU
弹性视觉）等。这份信息对排查"为什么我的视觉开关行为和官方文档不一样"很关键。

---

## 10. 许可

本仓库脚本与文档：**MIT**（见 `LICENSE`）。
上游：KVMem **Apache-2.0**、PolyStrata **MIT**、Qwen4-35B-A3B 及其量化 **Apache-2.0**。
本仓库不分发权重与引擎二进制，来源与许可明细见 [`THIRD-PARTY.md`](THIRD-PARTY.md)。
