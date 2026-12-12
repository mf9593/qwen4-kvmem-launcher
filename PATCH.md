# 上游补丁说明：修复 `/v1/models` 返回空列表

## 问题现象

客户端（Cline / OpenCode / Cherry Studio 等）连接后报 **「获取模型列表失败」**，或一直转圈不发请求。

## 根因

KVMem 采用**懒加载**。模型未加载时，`/v1/models` 的处理逻辑是：

```python
data = [model, ...] if loaded else []
```

只有当以下三个条件之一成立时模型才会被标记为「已加载」：

- `switch_on_request`
- `idle_unload_s`
- `engine.unloaded`

默认配置里前两个都是关闭的，第三个为假 → 返回 `{"data": []}`。

**死锁链条**：客户端拿到空数组 → 认为服务不可用 → 不发首个请求 → 模型永远不加载 → 永远返回空。

## 补丁

在引擎的运行配置里打开 `switch_on_request`，让 `/v1/models` 在**未加载状态**也列出模型 id：

**文件**：`<KVMem根目录>/tools/polystrata/server.py`
**位置**：`config = { ... }` 字典内（v0.20.poly1 约在第 445–447 行）

```python
        # #38: list the model in /v1/models while it is still unloaded, so a
        # client that enumerates models before its first request sees the id.
        "switch_on_request": True,
```

只需要这一行。插入位置紧跟 `"env": {...}` 之后、`"warm_start": False` 之前。

## 自动修复

`kvmem_start.py` 每次启动都会做一次自检：

1. 探测 `server.py` 的换行符（拒绝混合行尾）
2. 定位插入锚点 `"warm_start"`
3. 断言改动前后行数只差 0 或 1
4. **写前备份**到 `%TEMP%\pre_bits\kvmem_server.py.autofix.<时间戳>.bak`
5. 写后字节回读校验

手动触发：

```bash
python kvmem_start.py fix     # 只补丁，不启动
python kvmem_start.py dry     # 检查但不动文件
```

## 升级 KVMem 后

新版本可能已经修了这个问题。**先 `diff` 再决定要不要覆盖**：

```bash
# 别直接覆盖！先看新版有没有这行
grep -n "switch_on_request" <新版>/tools/polystrata/server.py
```

- 新版已有 → 什么都不用做
- 新版仍缺 → 跑 `python kvmem_start.py fix`
- 想手动改 → 按上面的位置插入那一行

## 验证

不发送任何推理请求，直接查列表：

```bash
curl -s -H "Authorization: Bearer <密钥>" http://127.0.0.1:18200/v1/models
```

应返回：

```json
{"object": "list", "data": [{"id": "Qwen4-35B-A3B", "status": {"value": "unloaded"}, ...}]}
```

`status` 是 `unloaded` 也正常 —— 关键是 `data` **不是空数组**。
