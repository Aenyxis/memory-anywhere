# Memory Anywhere 记忆树连接

把 Memory Anywhere 按 stdio 方式挂到 DeepSeek Harness（DSH），让每个会话都能读写同一棵跨客户端指针记忆树。

## 它做什么

- 通过 `@deepseek-ai/dsh-mcp-client` 启动 `<MEMORY_ANYWHERE_DIR>/mcp_server.py`，数据目录为 `<DATA_DIR>`。
- 向模型暴露三个工具：`mcp__memory-anywhere__memory_step`（一次调用完成存档与检索，并签发无状态接力棒 `baton`）、`memory_show`（查看单节点）、`memory_view`（树冠工作台 / 只读体检）。
- 记忆树只存 1–2 句结论 + 关键词 + 指针路径，正文留在项目文件或 `work/` 里，单次召回约 200–500 token。

## 用法

- 开场/切题：`memory_step(query="主题词 具体词")`（2–3 个具体实体/术语词，勿塞排查/问题等泛词，专有缩写保大写如 `CAN`/`MCP`；≤3 核心 + 1 跨枝/冷枝；新窗口首次调用不带 `baton`）。
- 里程碑步进：每过里程碑（确认结论、阶段验证通过、切子任务或收尾前）当轮检视 `memory_step`——仅产出跨项目可复用结论时写 `note="标题：结论"` + `refs=["路径"]`（`n-xxxx +补充` 追加、`n-xxxx 新结论` 替换；可用 `valid_until="YYYY-MM-DD"` 标注有效期），否则仅传 `used="旧id"` 和/或 `query`（无则跳过，不记进度流水账）。
- 维护：`memory_view(mode="view"|"check")`；仅出现 `建议整理:` 时另开会话跑 `step.py --tidy`；`step.py --stats` / `--explain-query` 可用于诊断。

## 已知边界

- 依赖 `Python 3.9+`；`cordis.patch.yml` 默认使用 PATH 上的 `python`，换机器或升级时确认该命令可用即可。
- 只做本机单机共享，不做嵌入/向量检索，跨语言近义查询需要改用 2–4 个具体角度词。
- 走 MCP 时由 Harness 主进程拉起子进程，可读写数据目录；在 DSH 会话里用 shell 直接跑 `step.py` 写操作会受工作区沙箱限制（只读命令自动降级为无锁读取），写入优先 MCP。
