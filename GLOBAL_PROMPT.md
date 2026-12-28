# Global Prompt Templates (Memory Anywhere)

> Copy either the **English** or **Chinese** 5-rule block below into your AI client's global rules (`~/.claude/CLAUDE.md`, `$DSH_HOME/AGENTS.md`, `~/.zcode/AGENTS.md`, Cursor User Rules, etc.), replacing `<MEMORY_ANYWHERE_DIR>` with your install path and `<DATA_DIR>` with a local folder outside git (e.g. `~/.memory-anywhere`). No client hooks required; does not alter your reply format. Output language defaults to `--lang auto` (follows chat language; lock with `--lang en|zh` or `MEMORY_ANYWHERE_LANG`). In sandboxed sessions (e.g. DeepSeek Harness `workspace-write`) where external writes are blocked, prefer MCP (`memory_step` / `memory_show` / `memory_view`).

<!-- ===== Copy the 5 rules below (English) ===== -->

## Cross-Client Long-Term Memory (Memory Anywhere)
- Entry: prefer MCP `memory_step`, else CLI `python "<MEMORY_ANYWHERE_DIR>/step.py" --root "<DATA_DIR>"`.
- Scope: cross-project reusable takeaways only (root causes / constraints / decisions / env & config / path contracts); never task progress, raw logs, or chitchat.
- Recall: on start/topic switch pass `query="topic term"` (2–3 concrete terms, uppercase acronyms like `CAN`/`MCP`; follow-ups skip recall only; omit `baton` on first call).
- Heartbeat & closing gate: on complex tasks inject `memory_step(baton="<baton>")` every sub-stage or 5–8 tool calls; before every technical reply the final step MUST call `memory_step` (skip pure pleasantries only) — write `note="Title: 40–140 char takeaway"` (front-load root cause/rule/fix; never bare labels; >300 chars auto-spills to `work/notes/`) + `refs=["path"]` (1 path/ref) only if reusable, else pass `used`/`baton` for zero-write keepalive (`n-xxxx +extra` appends, `n-xxxx new` replaces, `parent` fixes parent, `valid_until="YYYY-MM-DD"`). Always pass back `baton` verbatim and follow `Next:`.
- Maintain: `step.py --stats` (recall/refs/structure overview), `step.py --repair-refs` (fix broken/multi-path refs), `step.py --tidy` in a new session only on `Tidy suggested`.

<!-- ===== 复制以下 5 条规则追加写入全局提示词（中文） ===== -->

## 跨客户端长期记忆（Memory Anywhere）
- 入口：优先 MCP `memory_step`，否则 CLI `python "<MEMORY_ANYWHERE_DIR>/step.py" --root "<DATA_DIR>"`。
- 写入范围：仅跨项目可复用的 5 类结论（根因/用户约束/规律决策/环境配置/路径契约），不记进度、流水账、闲聊。
- 查：开场/切题只传 `"主题词 具体词"`（2–3 词，缩写保大写如 `CAN`/`MCP`；同题追问免查不免收口；首查不带 `baton`）。
- 盘中心跳 + 收口硬闸门：复杂任务每过子阶段或 5–8 次工具调用插播 `memory_step(baton="<接力棒>")` 心跳；每轮技术答复前最后一步必调 `memory_step`（编译通过/答完不算完，回复前自检未跑即补跑，仅纯寒暄可跳过）——仅产出可复用结论时写 `note="标题：40–140字核心结论"`（结论前置写明根因/口径/修复，禁只写目录标题；超300字自动外溢至 `work/notes/`）+ `refs`（每条一路径），否则仅传 `used`/`baton` 零写盘保活（`n-xxxx +补充` 追加、`n-xxxx 新结论` 替换、`parent` 改挂、`valid_until="YYYY-MM-DD"`）；原样续传 `baton` 并按回执 `下一步:` 推进。
- 维护：`step.py --stats` 看全景统计、`step.py --repair-refs` 修坏链；出现 `建议整理` 时另开会话跑 `step.py --tidy`。
