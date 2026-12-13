# Global Prompt Templates (Memory Anywhere)

> Copy either the **English** or **Chinese** 5-line block below into your AI client's global rules (`~/.claude/CLAUDE.md`, `$DSH_HOME/AGENTS.md`, Cursor User Rules, etc.), replacing `<MEMORY_ANYWHERE_DIR>` with your install path and `<DATA_DIR>` with a local folder outside git (e.g. `~/.memory-anywhere`). No client hooks required; does not alter your reply format. Output language defaults to `--lang auto` (follows chat language; lock with `--lang en|zh` or `MEMORY_ANYWHERE_LANG`). In sandboxed sessions (e.g. DeepSeek Harness `workspace-write`) where external writes are blocked, prefer MCP (`memory_step` / `memory_show` / `memory_view`).

<!-- ===== Copy the 5 lines below (English) ===== -->

## Cross-Client Long-Term Memory (Memory Anywhere)
- **Entry**: Prefer MCP `memory_step` when connected (required for writes in sandboxed sessions like DSH `workspace-write`); otherwise CLI `python "<MEMORY_ANYWHERE_DIR>/step.py" --root "<DATA_DIR>"`. Store **cross-project / cross-client reusable** root causes, user hard constraints, and path/interface contracts; leave transient project details to native client memory.
- **Start / switch topic (recall only)**: `step.py "topic risk_keyword"` (comma or space separated; returns ≤2 core + 1 cross-branch/cold + 1-line next-step hint; skip on follow-ups and chitchat).
- **Next stage / wrap-up (commit + recall)**: `step.py ["next topic"] -n "Title: 1-sentence takeaway" -r "path_or_url" -u "used_id"` (`-n "n-xxxx new takeaway"` updates; add `-p <parent_id>` if auto-parenting picks the wrong parent; omit query to commit only; omit `-n` if nothing new).
- **Maintain**: Only when output shows `🌿 [Tidy Suggested]`, run `step.py --tidy` in a separate session.

<!-- ===== 复制以下 5 行追加写入全局提示词（中文） ===== -->

## 跨客户端长期记忆（Memory Anywhere）
- **入口**：已接 MCP 时优先调用 `memory_step`（DSH 默认 `workspace-write` 等受限沙箱写入必走 MCP）；无 MCP 时用 CLI `python "<MEMORY_ANYWHERE_DIR>/step.py" --root "<DATA_DIR>"`。只存**跨客户端/跨项目复用**的排错根因、用户硬约束、环境路径与契约，项目内细节留给客户端原生记忆。
- **开场/切题只搜**：`step.py "主题词 风险词"`（逗号或空格分隔；返回 2 核心 + 1 跨枝联想/冷枝 + 底部 1 行下一步提示；同题追问与闲聊跳过）。
- **切题/收尾先结再搜**：`step.py ["下个话题"] -n "标题：1句结论" -r "路径或URL" -u "真用到的旧id"`（`-n "n-xxxx 新结论"` 自动更新旧节点；挂错时加 `-p 正确父id` 改挂；省略查询词即仅结算收尾；无新结论不写 `-n`，不硬记）。
- **整理**：仅出现「🌿 建议整理」时另开会话跑 `step.py --tidy`。
