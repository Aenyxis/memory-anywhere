---
name: memory-anywhere
description: >-
  Use when calling the local Memory Anywhere cross-client memory tree
  (`step.py` or MCP `memory_step`) to recall past cross-project lessons,
  paths, or constraints, or to commit reusable conclusions. Trigger on
  explicit mentions of memory-anywhere / 记忆树, or at the start, verified
  milestones, and topic switches of non-trivial tasks.
---

# Memory Anywhere Stepper Skill

> Replace `<MEMORY_ANYWHERE_DIR>` with the repo path and `<DATA_DIR>` with a local data folder outside git (e.g. `~/.memory-anywhere`, or set `MEMORY_ANYWHERE_ROOT`). Output language defaults to `--lang auto` (follows chat language; override via `--lang en|zh` or `MEMORY_ANYWHERE_LANG`). Zero client hooks required; works via MCP (`memory_step` / `memory_show` / `memory_view`) or CLI (`step.py`). In sandboxed sessions (e.g. DeepSeek Harness default `workspace-write`) where CLI writes outside the workspace are blocked, prefer MCP `memory_step` (read-only CLI commands still fall back cleanly).

## Daily Usage

```bash
# 1. Start / switch topic (recall only: <=3 core + 1 cross-branch/cold)
python "<MEMORY_ANYWHERE_DIR>/step.py" "topic specific_term"

# 2. Next stage (commit previous + recall next in 1 atomic step; pass back -b baton)
python "<MEMORY_ANYWHERE_DIR>/step.py" "next topic" -b "<baton>" -n "Title: 1-2 sentence takeaway" -r "/abs/path/or/work/file.md" -u "old_id"

# 3. Update an existing node (prefix with n-xxxx; use "+..." or "补充：..." to append, otherwise replace)
python "<MEMORY_ANYWHERE_DIR>/step.py" "next topic" -b "<baton>" -n "n-0004 +also re-run --import after adding autoload"

# 4. Milestone checkpoint only (omit query = checkpoint only; optional [kw1,kw2] at end of -n)
python "<MEMORY_ANYWHERE_DIR>/step.py" -b "<baton>" -n "Title: takeaway [kw1,kw2]" -r "/path/to/file" -u "old_id"
python "<MEMORY_ANYWHERE_DIR>/step.py" -b "<baton>" -u "old_id"
# Optional validity end date for time-limited environment/config facts ('' clears on update):
python "<MEMORY_ANYWHERE_DIR>/step.py" -b "<baton>" -n "Title: takeaway" --valid-until 2027-01-31

# 5. Specify or fix parent node anytime
python "<MEMORY_ANYWHERE_DIR>/step.py" -n "n-0012" -p n-0047

# 6. Maintenance (dashboard / inspect node / health check / tidy / diagnostics)
python "<MEMORY_ANYWHERE_DIR>/step.py" --view
python "<MEMORY_ANYWHERE_DIR>/step.py" --show n-0001
python "<MEMORY_ANYWHERE_DIR>/step.py" --check
python "<MEMORY_ANYWHERE_DIR>/step.py" --archive n-0012
python "<MEMORY_ANYWHERE_DIR>/step.py" --print-config
python "<MEMORY_ANYWHERE_DIR>/step.py" --stats
python "<MEMORY_ANYWHERE_DIR>/step.py" --explain-query "topic specific_term"
python "<MEMORY_ANYWHERE_DIR>/step.py" --tidy [--apply | undo]
```

## Boundaries

- **Check at each milestone** (takeaway confirmed, stage verified, or before switching sub-tasks/wrapping up) in that same turn — do not wait until session end. Pass `note` + `refs` **only** for **cross-client / cross-project reusable** takeaways: (1) root causes & pitfalls, (2) user preferences/habits & hard constraints, (3) recurring patterns, design trade-offs & decisions, (4) environment/config changes, and (5) reusable paths, commands & interface contracts. If no new reusable takeaway emerged, pass `used` and/or `query` without `note` (or skip if none apply) — never record task progress, raw logs, or chitchat.
- Pass back the stateless `baton` (`-b` / `baton`) verbatim on subsequent calls; omit on a fresh window's first recall.
- Keep summaries concise and concrete (**40–140 chars ideal** for zero recall truncation; front-load root cause/rule/fix and avoid bare labels). All write paths (`step.py`, `tree.py`, `tidy.py group`) enforce the 300-char hard limit by spilling full text to `work/notes/<id>.md` linked as a `ref`, and warn softly on >200 or <25 chars; replaced summaries and merged nodes are snapshotted in `memory/revisions/<id>.jsonl` (visible in `show`).
- Keep `query` to **2–3 concrete entity/term words** (e.g. `"project specific_term"`): avoid generic filler (`debug`, `issue`, `排查`, `问题`) that triggers noisy body fallback, and keep acronyms uppercase (`CAN`/`MCP`) while using lowercase for regular words.
- Skip on follow-ups in the same topic and casual chat; do not append memory banners to user replies.
- Mark time-limited facts with `valid_until="YYYY-MM-DD"` (CLI `--valid-until`); expired nodes are flagged on recall and in `tidy`/`show`, not auto-deleted.
- Run `step.py --tidy` in a separate session only when `Tidy suggested` / `建议整理` appears.
