# Memory Anywhere Core Rules

> **Positioning**: A zero-dependency, pointer-first cross-client memory tree with associative cross-branch recall. Pure Python 3 standard library — works anywhere via CLI (`step.py`) or stdio MCP (`mcp_server.py`) with zero client hooks.

---

## 1. Four Core Principles

1. **Store pointers and 1–2 sentence takeaways, never raw logs**: Each node holds only `title` + `keywords` (auto-extracted 4–6 terms, soft cap 8, or explicit `[k1,k2]` at the end of `-n`) + `summary` (**40–140 chars ideal** so recall displays without truncation; soft warning at 200, unified hard cap 300 across `step.py` / `tree.py` / `tidy.py group` with automatic overflow to `work/notes/<id>.md`, soft warning under 25 chars to catch bare labels; **lead with the concrete takeaway** in the first 100 chars — e.g. symptom+cause+fix or object+rule/value+condition, never a bare table-of-contents label) + `refs` (one path per ref; multi-path `;`/`,` strings are auto-split). Relative paths point under `work/`; external files must use absolute paths. Prefer `path` or `path#symbol` (e.g. `src/fan.c#sensor_debounce`) over line numbers (`:120-150`), which drift when code changes — both anchor forms are supported by body fallback and `--check`.
2. **Reusable experience only (never task progress or raw logs)**: Store only **cross-client / cross-project reusable** knowledge: (1) root causes & pitfalls (symptom + cause + fix), (2) user preferences, habits & hard constraints, (3) recurring patterns, design trade-offs & decisions, (4) environment/config changes, and (5) reusable paths, commands, and interface contracts. Never record task progress, raw execution logs, or chitchat.
3. **One self-bootstrapping stepper (`step.py` / `memory_step`) with stateless relay baton (`-b` / `baton`)**:
   - Start / switch topic (recall only): `python step.py "topic specific_term"` (2–3 concrete terms, avoid generic filler, keep acronyms uppercase; comma or space separated; issues a self-validating stateless `baton`);
   - Next stage (commit previous + recall next): `python step.py "next topic" -b "<baton>" -n "Title: takeaway" -r "path" -u "old_id"`;
   - Checkpoint only (omit query = commit only): `python step.py -b "<baton>" -n "..." -u "..."`;
   - Update existing topics with `-n "n-xxxx new takeaway"` (or `-n "n-xxxx 补充：..."` / `-n "n-xxxx +..."` to append); omit `-n` if there is nothing worth remembering;
   - Override or fix parent anytime with `-p <parent_id>` (on add, or `-n "n-xxxx" -p <parent_id>` to reparent).
4. **Position by topic, rank by heat**: Tree position expresses topic hierarchy only (never moved by heat). Output stays concise and never hijacks the assistant's reply format.

---

## 2. Built-in Mechanisms

- **Compact 3-zone retrieval (≤4 results) + identifier & alias support**: Up to **3 Core** hits (metadata scoring with cached tokenization, `camelCase`/`PascalCase`/`snake_case`/acronym-number sub-token splitting, optional bidirectional `memory/aliases.json` query expansion, and weak-angle local `refs` body fallback) + **1 Cross-Branch Association / Cold** hit (hard-capped at `n_core + n_extra ≤ 4`), stamped with `YYYY-MM-DD` updated dates and ending with a 1-line `Next:` / `下一步:` syntax hint.
- **Anti-chain auto-parenting with confidence guard**: Weighted toward title/keywords with adaptive IDF dampening of high-frequency generic terms; `-u` hint bonus applies only when real semantic overlap exists (preventing blind cross-topic attachment); ambiguous cross-branch ties fall back to `root`; deep leaves (depth ≥ 3) attach as siblings; auto-parenting caps at depth 3.
- **Direct-parent heat propagation & time-proportional decay**: Used nodes gain `+3` (`used+1`), direct parent gains `+1` (deduplicated per round, soft cap `30`). Global `-1` decay accumulates per elapsed **6 hours** (at least one step across calendar days, capped at 30 steps per commit; floor `0`, `pin` floor `3`, skipping nodes newly added, used, or their direct parent in the same round; `--force-decay` overrides).
- **Unified summary quality guard**: All write paths (`step.py`, `tree.py add/update`, `tidy.py group`) enforce the 300-char hard limit (spilling full text into `work/notes/<id>.md` attached as a `ref`), warn softly above 200 chars or below 25 chars (bare labels), and `tidy.py` reports overlong (>200 / >300) and short (<25) summaries for cleanup. Explicit keyword updates cap at 8.
- **Validity dates & revision history**: Nodes may carry `valid_until` (`YYYY-MM-DD`); expired nodes are flagged `[已过期]` / `[EXPIRED]` on recall and in `show`/`tidy` but are never auto-deleted. Replacing a summary (via CLI/step) or merging nodes appends the pre-change snapshot to `memory/revisions/<id>.jsonl`, shown in `show` history.
- **Archived-parent safety**: Archiving a parent re-parents active children to its parent (never leaving active nodes under a hidden archived subtree); attaching to archived parents is rejected and `--check` reports such bad states.
- **Stateless self-validating relay baton (v3) & `merged_into` following**: Each `step` / `memory_step` call verifies and issues `s<step>.<b36_min>[.<shown-ids>].<4-hex-sig>` (the optional segment carries the previous turn's shown node numbers for soft novelty demotion; zero extra state files; safe for multi-window & subagent concurrency; salt includes `root_uid`, `root.created`, and `tidy_ver`). A missing baton on write, an invalid baton, or a stale baton triggers a compact `Recalibrate:` or `Refresh:` (and every 6 consecutive steps emits a 1-line `Reminder(s6):`) without blocking execution; a first recall with no baton simply issues `s1`. Updates/used/parent references automatically follow `merged_into` after tidy merges; `show` follows the redirect too.
- **Dual-era MCP server**: keeps legacy `initialize` for existing clients and implements MCP 2026-07-28 stateless requests (`server/discover`, per-request `_meta` protocol version, `resultType`/cache hints) with compact `instructions` embedded in initialize/discover results. Read-only tools do not create directories or lock files.
- **Cross-platform concurrent file lock**: Reentrant `tree.tree_lock()` (Windows `msvcrt` / POSIX `fcntl` + thread lock) protects single-pass read/commit/query/write across concurrent sessions and subagents.
- **Diagnostics & Ref Repair**: `step.py --stats` reports recall/baton/refs/content/structure health in one view; `step.py --check` checks integrity; `tidy.py repair-refs` (alias `step.py --repair-refs`) splits multi-path refs and repairs moved/dead paths with automatic backup; `step.py --explain-query "..."` explains scoring; `bench/run_bench.py --check` is a 41-case regression gate.

---

## 3. Separate Maintenance (`tidy.py`)

Only when output shows `Tidy suggested:` / `建议整理:` (≥30 new nodes since last tidy, or any parent with ≥12 active direct children), run in a separate session:

```bash
python step.py --tidy           # Read-only report (duplicates, misplacements, wide branches, stale summaries, kw bloat, deep chains)
python step.py --tidy merge <keep> <drop>
python step.py --tidy move  <id> --to <parent>
python step.py --tidy --apply   # Auto-backup, archive dormant leaves (>=30 rounds or >=30 days), decay & prune weak associations
python step.py --tidy undo      # Instant rollback to latest backup
python step.py --stats          # Event/recall/baton statistics
python step.py --explain-query "topic specific_term"   # Explain scoring & selection
```
