# Memory Anywhere Core Rules

> **Positioning**: A zero-dependency, pointer-first cross-client memory tree with associative cross-branch recall. Pure Python 3 standard library — works anywhere via CLI (`step.py`) or stdio MCP (`mcp_server.py`) with zero client hooks.

---

## 1. Four Core Principles

1. **Store pointers and 1–2 sentence takeaways, never raw logs**: Each node holds only `title` + `keywords` (auto-extracted 4–8 terms, or explicit `[k1,k2]` at the end of `-n`) + `summary` (1–2 sentences) + `refs`. Relative paths point under `work/`; external files must use absolute paths. Prefer `path` or `path#symbol` (e.g. `src/fan.c#sensor_debounce`) over line numbers (`:120-150`), which drift when code changes — both anchor forms are supported by body fallback and `--check`.
2. **Clear boundary with native client memory**: Store only **cross-client / cross-project reusable** knowledge: (1) root causes & pitfalls (symptom + cause + fix), (2) user-corrected hard constraints & preferences, (3) reusable environment paths, commands, and interface contracts. Leave transient project progress to native client memory.
3. **One self-bootstrapping stepper (`step.py` / `memory_step`)**:
   - Start / switch topic (recall only): `python step.py "topic risk_term"` (comma or space separated);
   - Next stage (commit previous + recall next): `python step.py "next topic" -n "Title: takeaway" -r "path" -u "old_id"`;
   - Wrap-up (omit query = commit only): `python step.py -n "..." -u "..."`;
   - Update existing topics with `-n "n-xxxx new takeaway"` (or `-n "n-xxxx 补充：..."` / `-n "n-xxxx +..."` to append); omit `-n` if there is nothing worth remembering;
   - Override or fix parent anytime with `-p <parent_id>` (on add, or `-n "n-xxxx" -p <parent_id>` to reparent).
4. **Position by topic, rank by heat**: Tree position expresses topic hierarchy only (never moved by heat). Output stays concise and never hijacks the assistant's reply format.

---

## 2. Built-in Mechanisms

- **Compact 3-zone retrieval (≤3 results)**: Up to **2 Core** hits (metadata scoring with cached tokenization + weak-angle local `refs` body fallback) + **1 Cross-Branch Association / Cold** hit (1–2 hops along co-use & manual links, ranked by edge strength + multi-core triangulation + query relevance + mild parent/child & hub dampening + cross-trunk boost, yielding to relevant cold nodes over weak zero-match edges), stamped with `[YYYY-MM-DD]` updated dates and ending with a 1-line `[Next]` / `[下一步]` syntax hint (auto-adapted to `memory_step(...)` under MCP).
- **Anti-chain auto-parenting**: Weighted toward title/keywords (weak summary weight), boosted by `-u` used nodes and their ancestors; deep leaves (depth ≥ 3) attach as siblings; auto-parenting caps at depth 3.
- **Direct-parent heat propagation & cooled decay**: Used nodes gain `+3` (`used+1`), direct parent gains `+1` (deduplicated per round, soft cap `30`). Global `-1` decay (floor `0`, `pin` floor `3`, skipping nodes newly added or reinforced in the same round) runs at most once every **6 hours** or across calendar days (`--force-decay` overrides).
- **Summary overflow guard**: Appending past 300 chars automatically spills the prior summary into `work/notes/<id>.md` (attached as a `ref`, still searchable via body fallback) and caps explicit keyword updates at 12.
- **Cross-platform concurrent file lock**: Reentrant `tree.tree_lock()` (Windows `msvcrt` / POSIX `fcntl` + thread lock) protects single-pass read/commit/query/write across concurrent sessions and subagents.

---

## 3. Separate Maintenance (`tidy.py`)

Only when output shows `🌿 [Tidy Suggested]` / `🌿 [建议整理]` (≥30 new nodes since last tidy, or any parent with ≥12 active direct children), run in a separate session:

```bash
python step.py --tidy           # Read-only report (duplicates, misplacements, wide branches, stale summaries, kw bloat, deep chains)
python step.py --tidy merge <keep> <drop>
python step.py --tidy move  <id> --to <parent>
python step.py --tidy --apply   # Auto-backup, archive dormant leaves, decay & prune weak associations
python step.py --tidy undo      # Instant rollback to latest backup
```
