# Memory Anywhere

**Stop feeding vector-DB slop to your coding agents. Share one 1.4ms, zero-dependency pointer memory tree across every AI client.**

[English](README.md) | [简体中文](README.zh-CN.md)

[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](#30-second-quick-start)
[![Dependencies: Zero](https://img.shields.io/badge/dependencies-zero%20(stdlib)-brightgreen.svg)](#why-not-a-vector-db)
[![Bench: 100% Hit / MRR 0.988](https://img.shields.io/badge/bench-100%25%20hit%20%7C%20MRR%200.988-brightgreen.svg)](#real-world-recall--association-metrics)
[![License: MITNC-1.1](https://img.shields.io/badge/License-MITNC--1.1-orange.svg)](LICENSE)

> **Pure Python 3 stdlib · Zero `pip install` · Zero vector DB · Zero embedding API · Zero client hooks · 100% local disk.**  
> **Tested on**: **Claude Code, DeepSeek Harness (`dsh`), Antigravity, QwenWork, WorkBuddy, Gemini CLI** — and compatible with Cursor, Claude Desktop, Codex, Windsurf, Cline, ZCode, or any stdio MCP / shell agent.

---

### Field-Tested at Scale (No Embeddings Needed)

| **96.3%** | **1.4 ms** | **≤ 4 hits** | **0 deps · $0 API** |
| :---: | :---: | :---: | :---: |
| Core hit rate across **702 rounds / 256 live nodes / 297 real queries** | Query latency on pure Python stdlib (`41+5` CI bench: **100% hit · MRR 0.988**) | **3 Core + 1 Cross-Branch/Cold** (~250–500 tokens, zero log dumps) | One self-contained folder; copy it to back up or switch machines |

### What It Looks Like in Practice (10-Second View)

One `memory_step` (or `step.py`) call atomically **saves your takeaway → reinforces used nodes → builds cross-branch links → recalls the next topic** with exact file pointers:

```text
> memory_step(query="TMCU2.5 CAN timeout", note="Godot headless error: run --import before --check-only", refs=["/proj/project.godot"], used="n-0001", baton="s1.xbew.a4c2")

Saved n-0042 (parent:n-0005 Godot CI)
Recall: TMCU2.5 / CAN / timeout
- n-0118 2026-12-24 [TMCU2.5 BSW] CAN 500ms timeout root cause: Com_Cfg.h Rx timeout flag disabled -> enable COM_RX_TIMEOUT | D:/proj/Com_Cfg.h#COM_RX_TIMEOUT
- n-0084 2026-12-26 TMCU2.5 SWRS baseline: switched to EEA4.0 26R3U1; OT2 stops pump/EXV | D:/proj/SWRS.md
- Assoc n-0037 2026-12-18 UDS multi-frame drop: STmin=0 overflows CANFD rx queue -> drain queue in filter mode | D:/proj/uds_ops.py
Next: on milestone/switch call memory_step(note="Title: 40-140 char takeaway", used="n-0118", baton="s2.xptl.118-84-37.dd84")
```

Notice what happens here:
- **Exact identifiers never blur** (`Com_Cfg.h`, `COM_RX_TIMEOUT`, `TMCU2.5` vs `TMCU2.0` — where embedding models routinely hallucinate near-neighbors).
- **Zero RAG rot**: nodes are **updated, superseded, archived, or given `valid_until` dates** with full revision history — old conclusions don't silently fight new ones.
- **Anti-echo-chamber**: every recall reserves 1 slot for a **cross-branch association or neglected cold node**, and rotates near-ties via a stateless baton.
- **Human-readable & self-maintaining**: auto-renders `memory/TREE.md`, and `tidy.py` flags duplicates, misplacements, deep chains, broken refs, and overlong/too-short summaries — with automatic backup and 1-command `undo`.

---

## Why Not a Vector DB?

Most AI memory tools fall into one of three traps: **(1) RAG rot** (dumping thousands of tokens of raw chunks where outdated facts outvote new ones), **(2) identifier blindness** (embedding models blur `TMCU2.0` vs `TMCU2.5` or exact register/signal names), or **(3) heavy plumbing** (Docker, vector DBs, native SQLite extensions, embedding API keys, or fragile client-specific hooks).

| Approach | Dependencies | What It Stores | Recall Cost & Precision | Maintenance & Anti-Rot |
|---|---|---|---|---|
| **Vector DB / Mem0 / Graph** | Vector DB + Embedding API / cloud | Flat chunks or triples | Extra API latency & cost; weak on exact symbols/IDs | Hard to prune; stale & new chunks collide |
| **Source-first DB (e.g. mnemotree)** | SQLite + FTS5 + `sqlite-vec` | Verbatim raw conversation logs | Up to ~8k tokens of raw chunks | Native binaries; logs accumulate fast |
| **Hook-based Memory (e.g. memoir)** | SDK + client hooks | Per-repo facts + branches | Hook injection + merge conflicts | Breaks across clients |
| **Memory Anywhere** | **Pure Python 3 stdlib (zero deps)** | **40–140 char pointer cards + file/URL `refs`** | **1 call (`step` / `memory_step`), ~1.4ms, ≤4 hits (~250–500 tokens)** | **Tree taxonomy + `tidy.py` + `repair-refs` + `undo`** |

> [!TIP]
> **Built for reusable experience, not daily logs**: Store **cross-project takeaways** (root causes, hard constraints, design decisions, env configs, path contracts) — never task checklists or chitchat. Progress already lives in git; keeping the tree strictly to distilled takeaways is why recall stays >96% accurate after 700+ rounds.

### Core Design Pillars

- **Pointer-first & recall-window tuned**: Nodes hold only `title + keywords (4–6, soft cap 8) + summary (40–140 chars ideal for zero recall truncation; soft warn 200; unified 300-char hard cap across `step.py` / `tree.py` / `tidy.py group` spilling full text into `work/notes/<id>.md`) + refs` (1 path per ref; auto-splits `;`/`,`).
- **Zero-hook, single-call step**: `step.py` / `memory_step` atomically **saves → reinforces → builds co-use edges → recalls the next topic**, ending with a `Next:` hint and a stateless self-validating baton; just **5 rules** of global prompt.
- **Tree taxonomy + identifier/alias recall**: `camelCase`/`snake_case`/acronym-number sub-token splitting + optional `memory/aliases.json` + tree-aware ancestor soft inheritance + degree-damped 2-hop association graph.
- **Concurrent, human-readable & self-maintaining**: Reentrant cross-platform file lock, auto-rendered `memory/TREE.md`, `step.py --stats` full health overview, `tidy.py repair-refs` broken/multi-path fixer, and 1-command `undo`.
- **Fresh windows per milestone**: Commit conclusions + `refs`, then open a clean window and recall them at full attention.

---

## 30-Second Quick Start

### 1. Clone (Zero Install)

```bash
git clone https://github.com/Aenyxis/memory-anywhere.git
cd memory-anywhere
```

*(Optional: verify everything on your machine in ~2 seconds with `python -B step.py --self-check && python -B bench/run_bench.py --check`.)*

> **Tip**: Keep your personal memory outside the git repo via `--root ~/.memory-anywhere` or `export MEMORY_ANYWHERE_ROOT=~/.memory-anywhere` (`memory/` and `work/` are gitignored by default).  
> **Requirements**: Python 3.9+, stdlib only (Windows / macOS / Linux; use `python3` if that's your alias).  
> **Output language (`--lang`)**: Bilingual (`auto` | `en` | `zh`); defaults to `auto` (follows chat language). Pass `--lang en|zh` or set `MEMORY_ANYWHERE_LANG` to lock.

### 2. Connect to Your AI Client (Fastest Path: MCP)

Print ready-to-paste configs for this machine (Claude Code, Cursor/Desktop `mcpServers`, ZCode, DeepSeek Harness; modifies nothing):

```bash
python step.py --root ~/.memory-anywhere --print-config
```

Or add directly to **Claude Code** in one line:

```bash
claude mcp add --scope user memory-anywhere -- python -B "/abs/path/to/memory-anywhere/mcp_server.py" --root "/abs/path/to/.memory-anywhere"
```

### 3. Or Use Directly via CLI (`step.py`)

```bash
# 1. Start or switch topic (recall only; comma or space separated)
python step.py --root ~/.memory-anywhere "Godot headless import error"

# 2. Commit a reusable lesson + recall next topic in one atomic call (pass back -b baton)
python step.py --root ~/.memory-anywhere "CI build" \
  -b "<baton>" \
  -n "Godot headless parse error: run --import once before --check-only [Godot,headless,import]" \
  -r "/path/to/project.godot" \
  -u n-0001

# 3. Update an existing node ("+" or "补充：" appends; otherwise replaces summary)
python step.py --root ~/.memory-anywhere "next topic" \
  -b "<baton>" \
  -n "n-0001 +also re-run --import after adding a new autoload"

# 4. Commit immediately on a new takeaway (omit query = commit only)
python step.py --root ~/.memory-anywhere -b "<baton>" -n "Title: 1-2 sentence takeaway" -r "/abs/path" -u n-0001

# 5. Time-limited fact (optional validity end date; '' clears on update)
python step.py --root ~/.memory-anywhere -b "<baton>" -n "Title: takeaway" --valid-until 2027-01-31

# 6. Specify or fix parent node anytime
python step.py --root ~/.memory-anywhere -n "n-0012" -p n-0047
```

On a fresh window's first call, omit `-b`/`baton`; after that, pass back the exact baton from the previous reply. A copy-pasted or fabricated baton fails verification and triggers `Recalibrate:`.

**Minimal walkthrough (fresh window → first takeaway → pass the baton back):**

```bash
# 1) First recall in a fresh window (empty tree, no -b)
python step.py --root ~/.memory-anywhere "Godot headless error"

# 2) Pass back the baton from step 1; commit + recall in one call
python step.py --root ~/.memory-anywhere "Godot headless error" \
  -b "<baton from step 1>" \
  -n "Godot headless error: run --import before --check-only [Godot,headless,import]" \
  -r "/path/to/project.godot"
```

Sample output of step 2 (`auto` follows English chat; IDs and paths are illustrative):

```text
Saved n-0001 (parent:root; fix parent via -n "n-0001" -p <id>)
Recall: Godot / headless / error
- n-0001 2026-12-15 Godot headless error: run --import before --check-only | /path/to/project.godot
Next: at milestone/verified stage run python step.py -b s2.xbew.1.b007 -n "Title: takeaway" -r "path" -u "n-0001" (update "n-0001 +extra") | Add "next topic" on switch
```

**CLI ⇄ MCP parameter map:**

| Purpose | CLI (`step.py`) | MCP (`memory_step` / `memory_show` / `memory_view`) |
| :--- | :--- | :--- |
| Recall / switch topic | positional arg or `--query` | `memory_step(query="...")` |
| Commit / update | `-n` / `--note` | `note` |
| Ref pointers (repeatable) | `-r` / `--ref` | `refs=[...]` |
| Used node IDs | `-u` / `--used` | `used` |
| Parent / reparent | `-p` / `--parent` | `parent` |
| Relay baton | `-b` / `--baton` | `baton` |
| Valid until | `--valid-until` | `valid_until` |
| Node details / canopy | `--show n-0001` / `--view` | `memory_show(id="n-0001")` / `memory_view(mode="view")` |

### 4. Maintenance Commands (Low Frequency)

```bash
python step.py --root ~/.memory-anywhere --view             # Canopy dashboard (todos, hot list, tidy hints)
python step.py --root ~/.memory-anywhere --show n-0001      # Full node details, refs & associative edges
python step.py --root ~/.memory-anywhere --check            # Read-only integrity & broken-ref check
python step.py --root ~/.memory-anywhere --archive n-0012   # Deprecate a wrong or obsolete node in one step
python step.py --root ~/.memory-anywhere --print-config     # Print ready-to-paste MCP configs for this machine
python step.py --root ~/.memory-anywhere --stats            # Full recall/baton/refs/summary/structure health
python step.py --root ~/.memory-anywhere --repair-refs      # Dry-run split multi-path & remap/drop broken refs
python step.py --root ~/.memory-anywhere --explain-query "topic specific_term"  # Explain scoring & selection
python step.py --root ~/.memory-anywhere --tidy             # Read-only maintenance report (incl. summary quality)
python step.py --root ~/.memory-anywhere --tidy --apply     # Backup, archive dormant leaves, prune weak edges
python step.py --root ~/.memory-anywhere --tidy undo        # Roll back to latest backup
```

### 5. Data Directory & Backups

```text
<DATA_DIR>/                    # recommended ~/.memory-anywhere (outside the git repo)
├─ memory/
│  ├─ tree.json                # primary data (written atomically)
│  ├─ TREE.md                  # human-readable outline (rendered on every commit)
│  ├─ events.jsonl             # event/recall/baton log (auto-rotates past 512 KB)
│  ├─ revisions/<id>.jsonl     # pre-change node snapshots
│  ├─ backup/tree-*.json       # automatic tidy --apply backups (latest 10 kept)
│  └─ .lock                    # cross-process file lock
└─ work/notes/<id>.md          # overflow notes when a summary passes 300 chars (body-searchable)
```

**Backup / migration**: `<DATA_DIR>` is fully self-contained — copy it to back up or move machines. `--tidy --apply` creates a backup automatically and `--tidy undo` restores the latest one. The file lock only serializes processes on the same machine/filesystem; sync across machines by copying the data directory.

---

## Connect to Any AI Client

Choose **MCP** (best for Claude Desktop, Cursor, Antigravity, Windsurf, ZCode, Cline) or **CLI** (best for shell-enabled coding agents — zero config!). Both share the exact same file lock and can be mixed freely across clients.

### Option A: MCP Server (`mcp_server.py`)

Exposes 3 tools (`memory_step`, `memory_show`, `memory_view`; the read-only two carry MCP `readOnlyHint` annotations so supporting clients skip permission prompts). The stdio server supports both the legacy `initialize` handshake and the **MCP 2026-07-28 stateless protocol**, and includes compact `instructions` in both initialize/discover results (clients honoring them need no global prompt; the prompt stays as fallback).

**Print ready-to-paste configs for this machine** (Claude Code, generic `mcpServers`, ZCode and DSH; modifies nothing — add `--lang en|zh` to lock language):

```bash
python step.py --root ~/.memory-anywhere --print-config
```

**Claude Code (user-scoped so cross-project memory works in every repo):**

```bash
claude mcp add --scope user memory-anywhere -- python -B "/abs/path/to/memory-anywhere/mcp_server.py" --root "/abs/path/to/.memory-anywhere"
```

Then append the 5-rule block from [GLOBAL_PROMPT.md](GLOBAL_PROMPT.md) to `~/.claude/CLAUDE.md` (and optionally copy [skills/memory-anywhere/SKILL.md](skills/memory-anywhere/SKILL.md) to `~/.claude/skills/memory-anywhere/SKILL.md`).

**Generic MCP clients (Claude Desktop / Cursor / Windsurf / Cline, etc.):**

```json
{
  "mcpServers": {
    "memory-anywhere": {
      "command": "python",
      "args": ["-B", "/abs/path/to/memory-anywhere/mcp_server.py", "--root", "/abs/path/to/.memory-anywhere"]
    }
  }
}
```

**Client-specific:**
- **Antigravity**: paste the JSON above in **Settings → MCP Manager**, or copy [integrations/antigravity-plugin/](integrations/antigravity-plugin/) to `~/.gemini/config/plugins/memory-anywhere/` (MCP + rules in one step; under lazy loading the server name is `memory-anywhere_memory-anywhere`).
- **ZCode / DeepSeek Harness (`dsh`)**: run `--print-config` for the exact shape (ZCode nests under `mcp.servers` in `~/.zcode/cli/config.json`; DSH gets a `cordis.patch.yml`). For DSH you can also add the stdio server in **Settings → MCP Manager**, or copy [integrations/dsh-bundle/](integrations/dsh-bundle/) and replace the placeholder paths (don't edit the profile's `cordis.yml` directly; prefer `python` on `PATH` and set `failOnStartupError: true`).

> **Security & Sandboxes**: Always pass explicit `--root` (or set `MEMORY_ANYWHERE_ROOT`) so data stays outside the code directory — tool schemas intentionally omit `root` to prevent prompt-injection redirection. Avoid `~/.zcode/cli/memories` (both use a `memory/` subfolder). In restricted-write sandboxes (e.g. DSH `workspace-write`), use MCP `memory_step` for writes; read-only CLI commands (`--check`, `--view`, `--show`, query-only `step.py`) fall back to lock-free reads automatically.

### Option B: CLI + 5-Rule Global Prompt

Append the 5-rule block from [GLOBAL_PROMPT.md](GLOBAL_PROMPT.md) to your client's global instructions (`~/.claude/CLAUDE.md`, `~/.dsh/AGENTS.md`, `~/.zcode/AGENTS.md`, `~/.gemini/GEMINI.md`, `~/.codebuddy/rules/`, `~/.qwenworkcn/awareness/main/AGENTS.md`, Cursor User Rules, etc.), or install the skill from [skills/memory-anywhere/SKILL.md](skills/memory-anywhere/SKILL.md) (DeepSeek Harness: `~/.dsh/skills/memory-anywhere/SKILL.md`; OpenCode / compatible clients: `~/.agents/skills/memory-anywhere/SKILL.md`).

---

## How `step` Works (Workflow & Internals)

### 1. The Two-Action Relay Loop

`step.py` (and MCP `memory_step`) drops the old "wait until wrap-up" habit in favor of two simple atomic actions: **recall on a new topic (`query`)**, and **evaluate a checkpoint immediately at each milestone** (takeaway confirmed, stage verified, or before switching sub-tasks/wrapping up) — pass `note` + `refs` only when a reusable takeaway emerged, else `used` and/or `query` without `note` (never log progress), combined into one call whenever both happen in the same turn.

```mermaid
flowchart TD
    Start(["Start / New Window"]) --> Recall["1. Recall Only<br/>query='topic specific_term'"]
    Recall --> Work["Execute Task"]

    Work -->|"Nothing new · same topic / chit-chat"| Work
    Work -->|"Nothing new · switch topic"| Recall
    Work -->|"Milestone · same topic"| Save["2. Checkpoint Only<br/>note + refs + used"]
    Work -->|"Milestone · switch topic"| Relay["3. Checkpoint + Recall (Relay)<br/>note + refs + used + query"]

    Save --> Work
    Save -->|"Wrap up / fresh window"| End(["End Session"])
    Relay --> Work
```

### 2. Single-Lock Atomic Pipeline

Each `step` / `memory_step` call runs in a single critical section:

1. **Lock & read-only fallback**: Reentrant cross-platform file lock (`msvcrt` / `fcntl` + thread lock); read-only queries fall back to lockless reads when the data dir is not writable in a sandbox.
2. **Commit stage (when `note` or `used` is given)**: Parses `Title: summary [kw1,kw2]` (`n-xxxx` replaces, `补充：` / `+` appends, follows `merged_into` automatically); auto-parents with a depth cap of `≤3` (reparent via `-p`); spills summaries appended past `300` chars to `work/notes/<id>.md` and links it as a `ref`; updates heat (new `+3`, `used` reinforced, direct parent `+1` only) and co-use edges, applies time-proportional 6h decay (≥1 step on calendar-day change, cap 6 per commit), atomically writes `memory/tree.json`, and renders `memory/TREE.md`; optional `valid_until` flags expiry without ever deleting.
3. **3-zone recall & baton**: Splits `query` into angles, scores metadata + local `refs` body fallback, and returns **≤3 core hits + 1 cross-branch association or neglected cold node**. Verifies/issues the stateless `baton` (v3, with an optional previous-turn shown-ID segment; salt includes `root_uid` / `root.created` / `tidy_ver`, so old-window batons refresh after tidy or a tree swap): normal turns stay quiet, `Reminder(s6):` appears every 6 steps, and missing/invalid/stale batons inject `Recalibrate:` / `Refresh:` (a fresh recall without a baton just issues `s1`), always ending with `Next:` (plus `Tidy suggested:` only when thresholds are exceeded).

### 3. Stateless Relay Baton (Zero-Hook Anti-Drift)

Long conversations suffer **Lost-in-the-Middle** attention decay: early rules get buried under code and logs, so agents drop habits or act on stale context. Memory Anywhere avoids **hooks and session files** via a compact self-validating baton carried in each window's own context:

```text
s<step>.<b36_min>[.<shown-ids>].<4-hex-sig>
# e.g. s2.1k9f.a4c2 (no shown nodes) / s2.xbew.1.b007 (previous turn showed n-0001)
```

- **`s<step>`**: Consecutive relay counter (`s1` → `s2` → ...); the server is stateless, so windows/subagents stay isolated.
- **`<b36_min>`**: Base-36 minutes since `2024-01-01 UTC` for idle/overnight detection.
- **`<shown-ids>`** (optional): Compact node numbers shown in the previous recall (e.g. `1` or `1-4-12`), used to soft-demote near-ties on the next turn; omitted when no nodes were shown.
- **`<4-hex-sig>`**: 4-hex SHA-256 tag salted with `root_uid` + `root.created` + `tidy_ver` — catches hallucinations/truncation and invalidates old windows after `tidy.py`, `undo`, or a tree/data-root swap.

**Tiered Fail-Open Recalibration** (never blocks reads or writes; injects reminders at the end of tool output where LLM attention is highest):

| Signal | Trigger | Action |
| :--- | :--- | :--- |
| **Normal (`ok`)** | Valid baton, non-periodic step | Quiet 1-line `Next:` with next `baton` |
| **Periodic (`remind`)** | Every 6 consecutive steps (`s6`, `s12`, …) | 1-line `Reminder(s6):` to counter long-context drift |
| **Idle / Cross-day (`stale`)** | Gap ≥ 60 min or calendar day changed | `Refresh:` (re-verify disk files) + reset to `s1` |
| **Invalid / Dropped (`calibrate`)** | Missing baton on write, bad sig, or `tidy_ver` changed | 2-line `Recalibrate:` (re-anchor core rules) + reset to `s1` |

Paired with **`merged_into` auto-following**, old windows referencing merged node IDs are transparently redirected to the surviving node.

### 4. Fresh-Window Handoff (Why Fresh Sessions Produce Higher Quality)

After 30–50 turns, a marathon chat is full of stale stack traces and superseded diffs — models forget rules or mix up old code versions. **A fresh window with Memory Anywhere delivers higher-quality continuity**: clean attention, distilled takeaways via `memory_step`, and the latest source of truth read from disk via `refs`. To hand off mid-task without losing progress:

1. **Write a handoff checklist** (`TODO.md` or `work/notes/handoff.md` listing *Done / Remaining / Key paths / Pitfalls*) and commit a pointer node via `memory_step(note="...", refs=["path/to/handoff.md"])`.
2. **Open a fresh window** with concrete project/task keywords (no need to mention `memory_step` — keywords trigger recall automatically; just don't open with a bare `"continue"`):
   ```text
   Continue <project / task keywords>: check the handoff checklist and latest files first, then proceed with the next unfinished item.
   ```

### 5. Retrieval & Tree-Aware Association Engine

`step.py`, `tree.py query`, and `--explain-query` share one zero-dependency scoring formula:

```text
final(u) = relevance(u) × prior(u) × novelty(u)
```

> Terms: **3-zone retrieval** = core trunk + 2-hop association spread + cold-node salvage; **Core threshold** = the raw (pre-IDF) match score bars; **Extra slot** = the 1 extra cross-branch association or cold node returned beyond the 3 Core hits.

- **Fielded match + IDF + body fallback**: Queries split into angles and score across `title` (`+4.0`), `keywords` (`+3.5` exact / `+2.0` boundary-safe substring), `summary` (`+2.0`), and gated token-overlap fallback (ASCII word boundaries keep `AI` out of `Email`; CJK needs ≥2 bigrams covering ≥ half an angle). Multi-word queries on trees with `≥6` nodes apply smooth BM25-IDF clamped to `[0.7, 1.3]` (normalized over matched angles only); Core eligibility still gates on the raw score. Only when an angle's best metadata hit is `<3.0` does it scan `refs` files (cached by `(path, mtime, size)`), adding a pointer score without dumping body text; all-uppercase acronyms (`CAN`/`PWM`) match case-sensitively in bodies.
- **Tree-aware soft inheritance & leaf-first selection**: A node inherits discounted ancestor scores (`0.5 × 0.7^depth`, averaged over uncovered angles, capped at `0.5 ×` own score, no re-propagation) only when its own metadata clears Core and covers ≥ half the angles. Cold leaves (e.g. `TMCU2.5 > CAN 500ms`) thus outrank a hot hub on `"TMCU2.5 CAN"`, while a broad `"TMCU2.5"` still returns the parent; once a descendant wins a Core slot, eligible ancestors give way, and a truncated `[Parent]` breadcrumb appears only when the parent isn't in the results.
- **Degree-damped 2-hop association graph**: Cross-branch auto-links (`+0.75`), same-turn co-use (`+1/(n-1)`), and manual links (`3.0`) form an undirected weighted graph; relevance propagates ≤2 hops by `0.35 × (1/√max(1, deg/2)) × w/(w+2)`, damping hubs and blocking hop-2 bounce-back.
- **Bounded prior, novelty & slots**: Heat is only a bounded tie-breaker (`prior ∈ [1.0, 1.3]`); baton v3 carries the previous turn's shown IDs with a `0.55` soft discount so near-ties rotate. Recall returns **3 Core + 1 Extra** (preferring a different top-level branch when within 60% of the top remaining score), lists nearest titles on zero hits, and `python step.py --explain-query "..."` prints the full breakdown (IDF weights, `inh=` scores).

---

## Performance Benchmarks

Measured on pure Python 3.12.10 stdlib (Windows, single JSON store, no extensions, current **3 Core + 1 Extra** engine with IDF, ancestor soft inheritance & hub degree damping):

| Tree Size | `tree.json` | `load` | `search` | Combined `step` (commit + query) | `tidy` (exact dup + full analysis) |
|---:|---:|---:|---:|---:|---:|
| 120 nodes | 86 KB | 1.4 ms | 3.0 ms | 20.9 ms | 2.3 ms |
| 1,000 nodes | 715 KB | 7.3 ms | 26.4 ms | 88.3 ms | 17.8 ms |
| 3,000 nodes | 2.09 MB | 20.7 ms | 83.2 ms | 270.4 ms | 62.3 ms |

> `tidy.py` uses an exact prefix-filtered inverted index for Jaccard duplicate detection (mathematically identical to full pairwise scan, ~14–100× faster at 500–3,000 nodes).

### Real-World Recall & Association Metrics

> **Reproducibility note**: The production numbers below are measured from the author's real multi-project engineering tree. For a deterministic, dependency-free retrieval regression gate, run `python -B bench/run_bench.py --check` (also executed in CI).

**Production engineering tree (702 rounds, 256 live nodes, 1,282 events, 297 queries)** + **41-case deterministic CI benchmark**:

| Metric | Result |
|---|---:|
| Production core hit rate (297 real queries / 256 live nodes) | **96.3%** (avg **3.85** items shown) |
| Deterministic CI regression gate (`bench/run_bench.py --check`, 41 pos + 5 neg) | **100.0%** core hit · **MRR 0.988** · **0** neg FP (**1.4 ms**/query) |
| Offline replay diversity (118-node / 325-round audit, 3 Core + 1 Extra) | **97.4%** core recall · **54** distinct extra nodes · **6.1%** max single-hub share |
| Core-eligible ancestor leak into Extra slot | **0** (down from 13 before selection calibration) |
| Average recall output size (3 Core + 1 Extra) | **~250–500 tokens** (pointer cards, never raw logs) |

---

## Scope & Trade-Offs

- **What it excels at**: Distilled cross-project experience — **root causes, user preferences/habits & hard constraints, recurring patterns/design decisions, environment/config changes, and path/interface contracts** (up to ~3,000–5,000 pointer nodes comfortably).
- **What it intentionally does NOT do**: Zero embedding dependencies, so it **does not perform zero-overlap cross-lingual semantic matching** (searching `"auth expired"` won't match a node containing only `"登录失效"`). Pass 2–4 concrete angles (e.g. `"OAuth token 登录失效"`) for high recall.
- **Time-limited facts & history**: Optional `valid_until` marks expiring environment/config facts (flagged in recall, never silently trusted or deleted); pre-change snapshots of replaced/merged nodes live in `memory/revisions/<id>.jsonl` (browse via `show`).

---

## FAQ

- **Will concurrent clients / subagents conflict?** On one machine they share a cross-platform reentrant file lock, so writes are serialized; read-only commands fall back to lockless reads when writes are blocked. There is no cross-machine sync service — copy the data directory to move or back it up.
- **Why didn't a query find a memory?** Retrieval is zero-dependency lexical matching plus association, not cross-lingual embedding search. Query with 2–4 concrete angles (keep acronyms uppercase, e.g. `"OAuth token 登录失效"`) and avoid filler like `debug` / `issue`; run `--explain-query "..."` to see how each angle scored.
- **Writes fail in my sandbox?** In restricted-write sessions (e.g. DSH `workspace-write`), commit through MCP `memory_step`; read-only CLI commands (`--check`, `--view`, `--show`, query-only `step.py`) automatically use lockless reads.

---

## Repository Layout

- `step.py` — Unified CLI stepper (single-lock commit + recall, heat/decay, overflow guard, health check)
- `mcp_server.py` — Zero-dependency stdio JSON-RPC 2.0 MCP server (`memory_step`, `memory_show`, `memory_view`)
- `tree.py` — Core memory tree engine (3-zone retrieval, cached tokenization, anti-chain auto-parenting, file lock, `TREE.md` renderer)
- `tidy.py` — Maintenance suite (exact prefix-filter duplicate scan, misplacement/deep-chain/wide-branch/bloat reports, `move`/`group`/`merge`/`--apply`/`undo`)
- `GLOBAL_PROMPT.md` / `RULES.md` / `skills/memory-anywhere/SKILL.md` — 5-rule global prompt, design rules, and agent skill
- `integrations/antigravity-plugin/` — Ready-to-copy Antigravity plugin template (`plugin.json`, `mcp_config.json`, `rules/AGENTS.md`)
- `integrations/dsh-bundle/` — Ready-to-edit DeepSeek Harness (`dsh`) config bundle (`cordis.patch.yml`, `package.json`, locale/docs)
- `bench/run_bench.py` — Deterministic synthetic retrieval regression gate (CI)
- `CHANGELOG.md` — Release history and changelog

## Contributing

Issues and PRs are welcome. Before submitting, run the same checks as CI: `python -B tree.py --self-check`, `step.py --self-check`, `tidy.py --self-check`, `mcp_server.py --self-check`, and `python -B bench/run_bench.py --check`. See [CHANGELOG.md](CHANGELOG.md) for release history.

## License

[MIT + No Capture License (MITNC-1.1)](LICENSE) — Source-Available License (`LicenseRef-MITNC-1.1`, not OSI Open Source).
