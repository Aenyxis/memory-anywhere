# Global Prompt Templates (Memory Anywhere)

> Copy either the **English** or **Chinese** 5-rule block below into your AI client's global rules (`~/.claude/CLAUDE.md`, `$DSH_HOME/AGENTS.md`, `~/.zcode/AGENTS.md`, Cursor User Rules, etc.), replacing `<MEMORY_ANYWHERE_DIR>` with your install path and `<DATA_DIR>` with a local folder outside git (e.g. `~/.memory-anywhere`). No client hooks required; does not alter your reply format. Output language defaults to `--lang auto` (follows chat language; lock with `--lang en|zh` or `MEMORY_ANYWHERE_LANG`). In sandboxed sessions (e.g. DeepSeek Harness `workspace-write`) where external writes are blocked, prefer MCP (`memory_step` / `memory_show` / `memory_view`).

<!-- ===== Copy the 5 rules below (English) ===== -->

## Cross-Client Long-Term Memory (Memory Anywhere)
- Entry: prefer MCP `memory_step`, else CLI `python "<MEMORY_ANYWHERE_DIR>/step.py" --root "<DATA_DIR>"`.
- Scope: store only cross-project reusable takeaways (root causes / user preferences & constraints / patterns & decisions / env & config / path & interface contracts); never record task progress, raw logs, or chitchat.
- Recall: on fresh start or topic switch, pass `query="topic specific_term"` only (2–3 concrete terms, no generic filler like `debug`/`issue`, keep acronyms uppercase like `CAN`/`MCP`; skip on follow-ups and chitchat).
- Milestone step: at each milestone (takeaway confirmed, stage verified, or before switching sub-tasks/wrapping up), evaluate `memory_step` in that same turn — pass `note="Title: 1-sentence takeaway"` + `refs=["path_or_url"]` only if a reusable Scope takeaway emerged, else pass `used="used_id"` and/or `query="next topic"` without `note`, or skip if none apply (never log task progress). CLI: `step.py ["next topic"] -b "<baton>" -n ... -r ... -u ...`; `n-xxxx +extra` appends, `n-xxxx new` replaces, `parent="<id>"` fixes parent; `valid_until="YYYY-MM-DD"` for time-limited facts; pass back `baton` verbatim, omit on a fresh window's first recall.
- Maintain: only when `Tidy suggested` appears, run `step.py --tidy` in a separate session.

<!-- ===== 复制以下 5 条规则追加写入全局提示词（中文） ===== -->

## 跨客户端长期记忆（Memory Anywhere）
- 入口：优先 MCP `memory_step`，否则 CLI `python "<MEMORY_ANYWHERE_DIR>/step.py" --root "<DATA_DIR>"`。
- 写入范围：仅跨项目可复用的 5 类结论（根因/用户偏好与约束/规律决策/环境配置/路径契约），不记任务进度、流水账、闲聊。
- 查：开场或切题只传 `"主题词 具体词"`（2–3 个实体/术语词，不塞 `排查/问题` 等泛词，专有缩写保大写如 `CAN`/`MCP`；同题追问与闲聊跳过）。
- 里程碑步进：每过里程碑（确认结论、阶段验证通过、切子任务或收尾前）当轮即刻检视并调用 `memory_step`——仅产出上述可复用结论时写 `note="标题：1句结论"` + `refs=["路径或URL"]`，否则仅传 `used="旧id"` 和/或 `query="下个话题"`（不写 `note`），三者皆无则跳过（严禁凑进度日志）。CLI 等价：`step.py ["下个话题"] -b "<接力棒>" -n ... -r ... -u ...`；`n-xxxx +补充` 追加，`n-xxxx 新结论` 替换，`parent="父id"` 改挂；时效性结论加 `valid_until="YYYY-MM-DD"`；后续原样带回 `baton`，新窗口首次检索不带。
- 维护：仅出现 `建议整理` 时另开会话跑 `step.py --tidy`。
