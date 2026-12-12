# Qwen4-35B-A3B · KVMem 优化启动器

给 [KVMem PolyStrata](https://github.com/kvmem/kvmem) 引擎写的中文启动器与参数调优方案，针对 **RTX 3060 12GB + 32GB 内存** 这类消费级配置。

> 本仓库**只包含启动脚本与配置文档**，不包含模型权重、推理引擎本体和 Python 运行时。
> 你需要自行准备 KVMem v0.20.poly1 与 Qwen4-35B-A3B 的 GGUF。

---

## 为什么需要它

KVMem 官方启动器参数很多，且默认值在 12GB 卡上不一定合适。这个脚本做了几件事：

- **一行命令带完整参数**，不用每次翻文档拼命令行
- **参数冲突提前拦截**（`max` / `pool` / `ctx` 三者越界直接拒绝启动，不会让你等 1 分钟加载完才报错）
- **防升级丢改动**：每次启动自动检查 `server.py` 里那行关键补丁，丢了自动补回（见 `PATCH.md`）
- **中文说明**：所有参数含义、实测数据、踩过的坑都写清楚了

---

## 快速开始

### 1. 前置条件

| 项目 | 要求 |
|---|---|
| 引擎 | KVMem v0.20.poly1（PolyStrata 后端）|
| 模型 | Qwen4-35B-A3B Q4_K_M GGUF + `mmproj-BF16.gguf`（看图需要）|
| 显卡 | NVIDIA CUDA，建议 12GB+ |
| 内存 | 32GB（低于 32GB 会频繁换页）|
| Python | 引擎自带的 `runtime/python` 即可 |

### 2. 修改路径

打开 `kvmem_start.py`，改顶部这几行成你自己的路径：

```python
ROOT = r"C:\KVMem\kvmem-v0.20.poly1"                      # 引擎目录
PY = os.path.join(ROOT, "runtime", "python", "python.exe")
MODEL = r"C:\AI\Models\Qwen4-35B-A3B\...-00001-of-00002.gguf"
MMPROJ = r"C:\AI\Models\Qwen4-35B-A3B\mmproj-BF16.gguf"
```

`GPU` 不用改 —— 脚本会自动探测第一块 CUDA 卡，多卡时用 `KVMEM_GPU="GPU-xxxx"` 指定。

### 3. 启动

```bash
# 日常（局域网 + 密钥）
python kvmem_start.py lan 2 q8_0 max=32768 tb=8192 pool=131072 sess=1

# 只看配置、不启动（强烈建议先用这个预演）
python kvmem_start.py lan 2 q8_0 max=32768 tb=8192 pool=131072 sess=1 dry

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
pool 必须 ≤ ctx
max + 8192 必须 ≤ ctx
```

---

## 实测数据（RTX 3060 12GB / 32GB DDR4-2667）

### 推荐配置 `lan 2 q8_0 max=32768 tb=8192 pool=131072 sess=1`

| 项目 | 结果 |
|---|---|
| 文本 decode | **72–74 tok/s**（区间 68–77.5）|
| prefill | 640–690 tok/s |
| MTP 接受率 | 88–93%，每步产出 1.42–1.44 token |
| 看图（首张 / 连续）| **8.9 秒 / 1.2 秒** |
| 显存占用 | 约 10.3 GB / 12 GB |
| 长输入 57837 token | prefill 688 tok/s，耗时 84 秒，内存峰值 52% |

### 长输入表现（共享池 131072）

| 输入 token | prefill | 耗时 | 内存峰值 |
|---|---|---|---|
| 23,837 | 647 tok/s | 37 s | 安全 |
| **57,837** | **688 tok/s** | 84 s | **52%（安全线内）** |
| 170,037 | 452 tok/s | 377 s | **95%（危险）** |

**安全线：单次输入 ≤ 10 万 token（约 18 万汉字）。**

---

## 踩过的坑（负优化，别再试）

全部同机实测：

| 尝试 | 期望 | 实测 | 结论 |
|---|---|---|---|
| `mtp` drafts 2→3 | 更快 | **47.8 tok/s**（vs 58.2）| ❌ 效率比 0.50→0.43 |
| `vision=keep` | 看图常驻 | **40.0 tok/s**（vs 69.2）| ❌ 文本 -40% |
| `max=65536` | 长输出 | 58.2–69.2（**-8%**）| 🟡 确有代价 |
| `pool=262144` | 全窗口记忆 | 内存必爆 | ❌ 单份 KV 约 5.9 GB |
| `--vision-elastic-mib` 调小 | 挤显存 | +252 MiB | 🟡 收益 <3% |

---

## 已知限制

1. **单次输入 >10 万 token 会把内存打到 90%+** —— 整机换页，所有程序卡顿
2. **超过 `pool` 的输入会被压缩** —— 能读进去不报错，但中间细节不保真
3. **`sess=1` 的代价** —— 多对话切换时第二份要重新 prefill
4. **中文约 1.88 字/token** —— 128K token ≈ 24 万汉字，别按 1 字 1 token 算
5. **速度天花板约 75 tok/s** —— 瓶颈是内存带宽搬运 34GB 模型，非算力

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

## 许可

本仓库的启动脚本与文档为 **MIT License**（见 `LICENSE`）。

上游依赖的许可：
- **KVMem** — Apache-2.0
- **PolyStrata** — MIT（Copyright © 2026 Niko1221 and the Strata contributors；© 2026 VecSzn and the PolyStrata contributors）

本仓库不包含上述项目的任何代码，仅在运行时调用。
