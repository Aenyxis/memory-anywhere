# Memory Anywhere

**Zero-dependency, pointer-first cross-client memory tree for AI coding agents — works anywhere via CLI or MCP.**

[English](README.md) | [简体中文](README.zh-CN.md)

[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](#quick-start)
[![Dependencies: Zero](https://img.shields.io/badge/dependencies-zero%20(stdlib)-brightgreen.svg)](#why-memory-anywhere)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

> Share one lightweight local memory tree across AI coding agents with a shell or stdio MCP — **no `pip install`, no vector DB, no embedding API, no client hooks**.  
> **Tested on**: **Claude Code, DeepSeek Harness (`dsh`), Antigravity, QwenWork, WorkBuddy, Gemini CLI**.  
> **Theoretically compatible (not individually tested)**: Claude Desktop, Cursor, Codex, Windsurf, Cline, ZCode, and any standard stdio MCP / CLI agent — if you hit a client quirk or have a dedicated integration recipe, please open an issue or PR!

> [!IMPORTANT]
> **Not a task tracker or daily logbook**: Memory Anywhere is built to distill **cross-project reusable experience** (root causes, hard constraints, architectural patterns, environment setups, path contracts). **Do not use it to log task progress, step-by-step checklists, or "what I did today" ledgers** — progress already lives in your repo and git history; keeping the tree strictly to reusable takeaways is what keeps recall sharp and token cost low.

---

## Why Memory Anywhere?

Most AI memory tools fall into one of three traps: (1) dumping thousands of tokens of raw chat logs back into context, (2) locking you into one client's fragile hook system, or (3) requiring Docker, SQLite native extensions, or cloud vector services.

| Approach | Dependencies | What It Stores | Recall Cost & Mechanism | Cross-Client Friction |
|---|---|---|---|---|
| **MemTree (academic)** | LLM + Embedding API | Generated summaries + vectors | Extra LLM & embedding calls every write/query | High (API key & pipeline) |
| **Source-first DB (e.g. mnemotree)** | SQLite + FTS5 + `sqlite-vec` | Verbatim raw conversation logs | Up to ~8k tokens of raw chunks | Medium (native binaries) |
| **Git-style / Hook Memory (e.g. memoir)** | SDK + client hooks | Per-repo semantic facts + branches | Hook injection + schema/merge conflicts | High (breaks across clients) |
| **Flat MCP Knowledge Graph / Mem0** | Vector DB / cloud or flat JSONL | Entities/relations or raw text chunks | 8–15 CRUD tools; graphs bloat without pruning | Medium–High |
| **Memory Anywhere** | **Pure Python 3 stdlib (zero deps)** | **Pointer cards (1–2 sentence takeaway + file/URL refs)** | **1 call (`step` / `memory_step`), ≤4 results (~200–500 tokens)** | **Zero hooks — works anywhere** |

### Core Design Pillars

1. **Pointer-First, Ultra-Low Token Tax (~200–500 tokens/recall)**  
   Nodes store only `title`, `keywords`, a `1–2 sentence takeaway`, and `refs` (file paths or URLs) — full documents live in your repo or `work/`. Appending past 300 chars automatically spills the prior summary into `work/notes/<id>.md` and links it as a `ref`, so the tree never bloats into a log dump.
2. **Zero-Hook, Single-Call Self-Bootstrapping Stepper + Stateless Relay Baton (`baton`)**  
   No fragile `PostToolUse` / `SessionStart` hooks that differ across clients and add 150–230 ms to every tool call. One command (`step.py` or MCP `memory_step`) **saves the current takeaway, reinforces used nodes, builds co-use edges, and recalls the next topic** — ending with a context-aware `Next:` hint and a 3-segment stateless `baton` (`s<step>.<time>.<4-hex-sig>`). Normal long runs stay quiet (with a 1-line reminder every 6 steps); a dropped baton on write, corrupted batons, overnight gaps, or post-tidy changes automatically trigger a compact rule refresh — all with just **5 rules of global prompt**.
3. **Tree Taxonomy + Anti-Echo-Chamber Recall (`3 Core + 1 Cross-Branch/Cold`)**  
   Tree position reflects **topic only** (anti-chain auto-parenting caps depth at 3 and attaches deep leaves as siblings); heat (`score`, with time-proportional 6h decay) controls **ranking only**. Every query returns up to **3 core hits** (metadata + local `refs` body fallback) plus **1 cross-branch association or neglected cold node** to surface forgotten connections across projects.
4. **Concurrent, Human-Readable & Self-Maintaining**  
   Reentrant cross-platform file locking (`msvcrt` on Windows / `fcntl` on POSIX + thread lock) keeps multi-session and subagent writes safe. Every commit renders a human-readable `memory/TREE.md`, and `tidy.py` detects duplicates, misplacements, wide branches, stale parent summaries, keyword bloat, and deep chains — with automatic backups and 1-command `undo`.
5. **Fresh-Session Relay Over Marathon Chats (Prevent Attention Drift)**  
   Long conversations inevitably dilute an agent's attention, inflate token cost, and increase hallucination or forgotten rules. Memory Anywhere is explicitly designed around **frequent fresh windows per milestone**: commit durable takeaways + `refs` pointers as you finish each stage, then open a clean new window and let `step` / `memory_step` restore the exact conclusions and file pointers with 100% fresh attention.

---

## Quick Start

### 1. Clone & Self-Check (Zero Install)

```bash
git clone https://github.com/Aenyxis/memory-anywhere.git
cd memory-anywhere

python -B tree.py --self-check
python -B step.py --self-check
python -B tidy.py --self-check
python -B mcp_server.py --self-check
```

> **Tip**: Keep your personal memory outside the git repo via `--root ~/.memory-anywhere` or `export MEMORY_ANYWHERE_ROOT=~/.memory-anywhere` (`memory/` and `work/` are also gitignored by default).  
> **Output language (`--lang`)**: All CLI & MCP output is bilingual (`auto` | `en` | `zh`). Default is `auto` (automatically follows the language of your current chat turn / input text). To lock a fixed language during install, pass `--lang en` / `--lang zh` (including with `--print-config`) or set `MEMORY_ANYWHERE_LANG=en|zh`.

### 2. Daily CLI Usage (One Command, Four Optional Slots)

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

**Example Output (English chat, `auto`):**

```text
Saved n-0018 (parent:n-0001 Godot Toolchain; fix parent via -n "n-0018" -p <id>)
Recall: CI / build
- n-0006 2026-12-11 CI rebuild cache pitfall: clean build dir before headless codegen, then run make -B -j | /path/to/ci_build.py
- Cross n-0011 2026-12-08 Schema migration checklist: verify generated bindings after protocol matrix updates | work/2026-11-26-migration.md
Next: python step.py -b s2.1k9h.9f3a -n "Title: takeaway" -r "path" -u "n-0018" (update "n-0018 +extra") | Add "next topic" on switch
```

### 3. Maintenance Commands (Low Frequency)

```bash
python step.py --root ~/.memory-anywhere --view             # Canopy dashboard (todos, hot list, tidy hints)
python step.py --root ~/.memory-anywhere --show n-0001      # Full node details, refs & associative edges
python step.py --root ~/.memory-anywhere --check            # Read-only integrity & broken-ref check
python step.py --root ~/.memory-anywhere --archive n-0012   # Deprecate a wrong or obsolete node in one step
python step.py --root ~/.memory-anywhere --print-config     # Print ready-to-paste MCP configs for this machine
python step.py --root ~/.memory-anywhere --stats            # Event/recall/baton statistics
python step.py --root ~/.memory-anywhere --explain-query "topic specific_term"  # Explain scoring & selection
python step.py --root ~/.memory-anywhere --tidy             # Read-only maintenance report
python step.py --root ~/.memory-anywhere --tidy --apply     # Backup, archive dormant leaves, prune weak edges
python step.py --root ~/.memory-anywhere --tidy undo        # Roll back to latest backup
```

---

## Connect to Any AI Client

Choose **MCP** (best for Claude Desktop, Cursor, Antigravity, Windsurf, ZCode, Cline) or **CLI** (best for shell-enabled coding agents — zero config!). Both share the exact same file lock and can be mixed freely across clients.

### Option A: MCP Server (`mcp_server.py`)

Exposes 3 focused tools with standard MCP `annotations` (`readOnlyHint` on `memory_show` / `memory_view` so supporting clients skip unnecessary permission prompts): `memory_step` (commit + recall), `memory_show` (inspect node), and `memory_view` (dashboard / health check).

The stdio server supports **both** the legacy `initialize` handshake and the **MCP 2026-07-28 stateless protocol** (`server/discover`, per-request `_meta` protocol version, `resultType`/cache hints); both initialize and discover results include compact server `instructions` so clients that honor them get the memory rules without a global prompt (the prompt remains a fallback).

**Generate ready-to-paste config for your machine (optional `--lang auto|en|zh`, default `auto` follows chat language):**

```bash
python step.py --root ~/.memory-anywhere --print-config
# Or lock MCP & CLI output to English or Chinese:
python step.py --root ~/.memory-anywhere --lang en --print-config
```

**Claude Code (user-scoped so cross-project memory works in every repo):**

```bash
claude mcp add --scope user memory-anywhere -- python -B "/abs/path/to/memory-anywhere/mcp_server.py" --root "/abs/path/to/.memory-anywhere"
```

Then append the 5-rule block from [GLOBAL_PROMPT.md](GLOBAL_PROMPT.md) to `~/.claude/CLAUDE.md` (and optionally copy [skills/memory-anywhere/SKILL.md](skills/memory-anywhere/SKILL.md) to `~/.claude/skills/memory-anywhere/SKILL.md`).

**Antigravity (Settings → MCP Manager vs Plugin Directory):**

- **Quick MCP-only setup**: paste the generic `mcpServers` JSON below in **Settings → MCP Manager** (always include explicit `--root`).
- **Recommended full plugin setup (MCP + global rules together)**: copy [integrations/antigravity-plugin/](integrations/antigravity-plugin/) to `~/.gemini/config/plugins/memory-anywhere/` (`plugin.json`, `mcp_config.json`, `rules/AGENTS.md`) and replace the placeholder paths. Under Antigravity's lazy MCP loading, the server name is prefixed as `memory-anywhere_memory-anywhere` (already declared in the template `rules/AGENTS.md`); keep lazy loading enabled (if eager loading injects `toolSummary`, `mcp_server.py` also safely ignores unknown fields).

**Generic MCP Clients (Claude Desktop / Cursor / Windsurf / Cline, etc.):**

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

**ZCode (`~/.zcode/cli/config.json`):**

```json
{
  "mcp": {
    "servers": {
      "memory-anywhere": {
        "type": "stdio",
        "command": "python",
        "args": ["-B", "/abs/path/to/memory-anywhere/mcp_server.py", "--root", "/abs/path/to/.memory-anywhere"]
      }
    }
  }
}
```

**DeepSeek Harness (`dsh`):**

Add via **Settings → MCP Manager** (`stdio`, command `python`, args `["-B", "/abs/path/to/memory-anywhere/mcp_server.py", "--root", "/abs/path/to/.memory-anywhere"]`), or install a minimal config bundle via `plugin_manager install_bundle` (do **not** edit the profile's `cordis.yml` directly — DSH assembles it from bundle patches; prefer `command: python` on `PATH` instead of a version-pinned Python path, and set `failOnStartupError: true` so startup errors surface immediately):

```yaml
# cordis.patch.yml (paired with package.json containing "dsh": {"bundle": {"patch": "./cordis.patch.yml"}})
- insert:
    - id: mcp-memory-anywhere
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: memory-anywhere
        transport: stdio
        command: python
        args: ['-B', '/abs/path/to/memory-anywhere/mcp_server.py', '--root', '/abs/path/to/.memory-anywhere']
        failOnStartupError: true
```

Or copy the ready-to-edit bundle at [integrations/dsh-bundle/](integrations/dsh-bundle/) and replace `<MEMORY_ANYWHERE_DIR>` / `<DATA_DIR>` with your paths (it includes `package.json`, `cordis.patch.yml`, locale strings, docs and an icon).

> **Security & Sandboxes**: Always pass explicit `--root` (or set `MEMORY_ANYWHERE_ROOT`) so your data stays cleanly outside the code directory — tool schemas intentionally omit `root` to prevent prompt-injection redirection. Avoid placing `--root` inside `~/.zcode/cli/memories` (both use a `memory/` subfolder). In restricted-write sandboxes (such as DSH's default `workspace-write` session), use MCP `memory_step` for writes; read-only CLI commands (`--check`, `--view`, `--show`, query-only `step.py`) automatically fall back to lock-free reads.

### Option B: CLI + 5-Rule Global Prompt

Append the 5-rule block from [GLOBAL_PROMPT.md](GLOBAL_PROMPT.md) to your client's global instructions (`~/.claude/CLAUDE.md`, `$DSH_HOME/AGENTS.md` / `~/.dsh/AGENTS.md`, `~/.zcode/AGENTS.md`, `~/.gemini/GEMINI.md`, `~/.codebuddy/rules/`, `~/.qwenworkcn/awareness/main/AGENTS.md`, Cursor User Rules, etc.), or install the skill from [skills/memory-anywhere/SKILL.md](skills/memory-anywhere/SKILL.md) (DeepSeek Harness: `~/.dsh/skills/memory-anywhere/SKILL.md`; OpenCode / compatible clients: `~/.agents/skills/memory-anywhere/SKILL.md`).

---

## How `step` Works (Workflow & Internals)

### 1. The Two-Action Relay Loop

`step.py` (and MCP `memory_step`) drops the old "wait until wrap-up" habit in favor of two simple atomic actions: **recall on a new topic (`query`)**, and **checkpoint immediately at each milestone (`note` + `refs`)** — combined into one call whenever both happen in the same turn.

```mermaid
flowchart TD
    Start(["Start / New Window"]) --> Recall["1. Recall Only<br/>query='topic specific_term'"]
    Recall --> Work["Execute Task"]
    Work --> Next{"Turn outcome?"}

    Next -.->|"Nothing new · follow-up / chitchat"| Work
    Next -->|"Nothing new · switch topic"| Recall
    Next ==>|"Milestone · same topic"| Save["2. Checkpoint Only<br/>note + refs + used"]
    Next ==>|"Milestone · next topic"| Both["3. Checkpoint + Recall (Relay)<br/>note + refs + used + query"]

    Save --> EndOrCont{"Continue or fresh window?"}
    EndOrCont -.->|"Continue current task"| Work
    EndOrCont -->|"Wrap up / fresh-window handoff"| End(["End Session"])

    Both ==>|"Enter next task with recalled context"| Work
```

### 2. Single-Lock Atomic Pipeline

Each `step` / `memory_step` call executes in a single critical section:

1. **Lock & Read-Only Fallback**: Acquires a reentrant cross-platform file lock (`msvcrt` / `fcntl` + thread lock). Read-only queries automatically fall back to lockless read if the data directory is not writable in a sandbox.
2. **Commit Stage (when `note` or `used` is provided)**:
   - Splits `Title: summary [kw1,kw2]` (or updates `n-xxxx` via replace / `+` append, automatically following `merged_into` if a node was merged during tidy).
   - Auto-parents with anti-chain depth cap (`≤3` levels; deep leaves attach as siblings; reparent anytime via `-p`).
   - Automatically spills summaries appended past `300` chars into `work/notes/<id>.md` and links it as a `ref`.
   - Applies heat boost (new node `+3`, `used` nodes reinforced, direct parent `+1` only), builds co-use edges (`links`), accumulates time-proportional decay (one step per elapsed 6h, at least one on a calendar-day change, capped at 30 per commit), atomically writes `memory/tree.json`, and renders `memory/TREE.md`. Optional `valid_until` marks time-limited nodes; expired nodes are flagged but never auto-deleted.
3. **3-Zone Recall & Stateless Relay Baton**:
   - When `query` is provided, tokenizes multi-angle query terms, scores node metadata + local `refs` body fallback, and returns **≤3 core hits + 1 cross-branch association or neglected cold node**.
   - Verifies and issues a 3-segment stateless `baton` (`-b` / `baton`, zero extra local files, naturally safe for multi-window and subagent fan-out; salt includes `root_uid`, `root.created`, and `tidy_ver` so old-window batons auto-refresh after tidy or tree replacement). Normal turns stay quiet (with a 1-line `Reminder(s6):` every 6 steps); an invalid/stale baton or a missing baton on write injects a compact `Recalibrate:` or `Refresh:` (a fresh recall without a baton just issues `s1`), followed by a state-aware `Next:` line and `Tidy suggested:` only when thresholds are exceeded.

### 3. Stateless Relay Baton (Zero-Hook Anti-Drift)

Long conversations suffer from **Lost-in-the-Middle** attention decay: early system rules get buried under code and logs, causing agents to drift into logging task progress or dropping tool habits. Memory Anywhere solves this **without client hooks or session files** via a compact 3-segment self-validating baton carried in each window's own context:

```text
s<step>.<b36_min>.<4-hex-sig>    # e.g. s2.1k9f.a4c2 (~12 chars, 2–3 tokens)
```

- **`s<step>`**: Consecutive relay step counter (`s1` → `s2` → ...), isolated per window/subagent because the server stores no session state.
- **`<b36_min>`**: Base-36 minute timestamp (since `2024-01-01 UTC`) for idle/overnight detection.
- **`<4-hex-sig>`**: 4-hex SHA-256 tag salted with `root_uid` + `root.created` + `tidy_ver` — catches LLM hallucinations/truncation and auto-invalidates stale windows after `tidy.py` restructures, `undo`, or a tree/data-root swap.

**Tiered Fail-Open Recalibration** (never blocks reads or writes; injects reminders right at the end of tool output where LLM attention is highest):

| Signal | Trigger | Action |
| :--- | :--- | :--- |
| **Normal (`ok`)** | Valid baton, non-periodic step | Quiet 1-line `Next:` with next `baton` |
| **Periodic (`remind`)** | Every 6 consecutive steps (`s6`, `s12`, …) | 1-line `Reminder(s6):` to counter long-context drift |
| **Idle / Cross-day (`stale`)** | Gap ≥ 60 min or calendar day changed | `Refresh:` (re-verify disk files) + reset to `s1` |
| **Invalid / Dropped (`calibrate`)** | Missing baton on write, bad sig, or `tidy_ver` changed | 2-line `Recalibrate:` (re-anchor core rules) + reset to `s1` |

Paired with **`merged_into` auto-following**, any old window referencing a node ID merged during `tidy.py merge` is transparently redirected to the surviving target node.

### 4. Fresh-Window Handoff (Why Fresh Sessions Produce Higher Quality)

A 30–50 turn marathon chat fills the context window with stale stack traces, superseded diffs, and diluted instructions — causing models to forget early rules or confuse old code versions with current files. Opening a **fresh window** with Memory Anywhere often delivers **higher-quality continuity**: the new session starts with 100% clean attention, pulls only the distilled takeaways via `memory_step`, and reads the latest source of truth directly from disk via `refs`.

When a long session gets crowded mid-task and you want to hand off cleanly without losing in-progress state:

1. **Write a short handoff checklist** in the current window (e.g. `TODO.md` or `work/notes/handoff.md` listing *Done / Remaining / Key file paths / Pitfalls*) and commit a pointer node via `memory_step(note="...", refs=["path/to/handoff.md"])`.
2. **Open a fresh window** with concrete project/task keywords (no need to mention `memory_step` — concrete keywords automatically trigger recall; just avoid opening with a bare `"continue"`):
   ```text
   Continue <project / task keywords>: check the handoff checklist and latest files first, then proceed with the next unfinished item.
   ```

### 5. Retrieval & Tree-Aware Association Engine

`step.py`, `tree.py query`, and `--explain-query` share one zero-dependency scoring formula:

```text
final(u) = relevance(u) × prior(u) × novelty(u)
```

1. **Fielded Lexical Match + Lightweight IDF + Body Fallback**: Queries split into angles and score each node across `title` (`+4.0`), `keywords` (`+3.5` exact / `+2.0` boundary-safe substring), `summary` (`+2.0`), and a gated token-overlap fallback (ASCII word boundaries prevent `AI` ⊂ `Email` or `build` ⊂ `rebuild`; CJK requires ≥2 overlapping bigrams covering ≥half the angle). Multi-word queries on trees with `≥6` nodes apply smooth BM25-style IDF weights clamped to `[0.7, 1.3]` (normalized over matched angles only, so unmatched angles never drag down other weights) so rare technical terms outweigh ubiquitous project names; Core eligibility still gates on the raw, unweighted match score. Only when an angle's best metadata hit is `<3.0` does the engine scan local `refs` files (cached by `(path, mtime, size)`), adding a pointer score without ever dumping raw file text into the prompt; all-uppercase ASCII acronyms such as `CAN`/`PWM` match case-sensitively in body files.
2. **Tree-Aware Soft Inheritance & Leaf-First Selection**: The tree acts as an implicit taxonomy without fragile hard pruning. A node inherits discounted ancestor scores (`0.5 × 0.7^depth`) only when its own metadata clears the Core threshold and it covers at least half the query angles; inheritance averages over uncovered angles, is capped at `0.5 ×` its own score, and does not re-propagate along the association graph. This lets a cold specific leaf (e.g. `TMCU2.5 > CAN 500ms`) outrank a max-heat project hub on `"TMCU2.5 CAN"` while preventing multi-angle inflation, body-only unlocking, and broad `"TMCU2.5"` queries still returning the parent. Once a descendant wins a Core slot, its core-eligible ancestors are folded out of the Core/extra slots; a cleanly truncated `[Parent]` breadcrumb is shown only when the parent is not itself among the results.
3. **Degree-Damped 2-Hop Association Graph**: Cross-branch auto-links (`+0.75`), same-turn co-use edges (`+1/(n-1)`), and manual links (`3.0`) form an undirected graph. Relevance propagates up to 2 hops with `0.35 × (1/√max(1, deg/2)) × w/(w+2)`—damping high-degree hubs and blocking hop-2 bounce-back to the sender—so strongly associated notes can surface even with zero literal keyword overlap.
4. **Bounded Prior, Baton Novelty & Slot Selection**: Heat acts only as a bounded tie-breaker (`prior ∈ [1.0, 1.3]`, never overriding stronger matches). Relay baton v3 carries the previous turn's shown node IDs and applies a `0.55` soft novelty discount so near-ties rotate across consecutive turns while dominant matches stay on top. Compact recall returns **3 Core + 1 Extra** (preferring a different top-level branch when within 60% of the top remaining score), and zero-hit queries list the nearest titles for quick query refinement. Inspect any query's exact breakdown (including IDF weights and `inh=` scores) anytime via `python step.py --explain-query "..."`.

---

## Performance Benchmarks

Measured on pure Python 3.12.10 stdlib (Windows, single JSON store, no extensions, current **3 Core + 1 Extra** engine with IDF, ancestor soft inheritance & hub degree damping):

| Tree Size | `tree.json` | `load` | `search` | Combined `step` (commit + query) | `tidy` (exact dup + full analysis) |
|---:|---:|---:|---:|---:|---:|
| 120 nodes | 86 KB | 1.4 ms | 3.0 ms | 20.9 ms | 2.3 ms |
| 1,000 nodes | 715 KB | 7.3 ms | 26.4 ms | 88.3 ms | 17.8 ms |
| 3,000 nodes | 2.09 MB | 20.7 ms | 83.2 ms | 270.4 ms | 62.3 ms |

> `tidy.py` uses an exact prefix-filtered inverted index for Jaccard duplicate detection (mathematically identical to full pairwise scan, ~14–100× faster at 500–3,000 nodes).

> **Reproducibility note**: The numbers below are historical measurements from the author's real multi-project tree, not generated by the repository test suite. For a deterministic, dependency-free retrieval regression gate, run `python -B bench/run_bench.py --check` (also executed in CI).

### Real-World Recall & Association Metrics

Measured on a multi-project engineering tree (**118 active nodes, 10 top branches, 325 rounds, 649 events, 115 historical queries**, compact **3 Core + 1 Extra** mode):

| Metric | Result |
|---|---:|
| Core recall (≥1 core hit) | **97.4%** (112 / 115) |
| Average query latency (incl. local `refs` body fallback) | **13.7 ms** (13.5 ms warm cache) |
| Average recall output size (3 Core + 1 Extra) | **~1,049 chars (~350–550 tokens)** |
| Direct query relevance in Extra slot | **73.8%** (79 / 107) |
| Distinct nodes surfaced in Extra slot (anti-echo-chamber diversity) | **54** |
| Single-hub max share in Extra slot (with hub degree damping) | **6.1%** (7 / 115) |
| Extra-slot breakdown (assoc / cross-branch / cold salvage) | **15 / 56 / 36** (incl. 2 two-hop recalls) |
| Core-eligible ancestor leak into Extra slot | **0** (down from 13 before selection calibration) |
| Clean 2–3 term domain queries (spot-check on same 118-node tree) | **100.0%** Top-1 (10 / 10) |
| Deterministic regression gate (`bench/run_bench.py --check`) | **100.0%** core hit, **MRR 1.000**, **0** false positives (0.25 ms/query) |

---

## Scope & Trade-Offs

- **What it excels at**: Distilled cross-project experience — **root causes, user preferences/habits & hard constraints, recurring patterns/design decisions, environment/config changes, and path/interface contracts** across multiple AI clients (**up to ~3,000–5,000 pointer nodes** comfortably).
- **What it intentionally does NOT do**: Because it has zero embedding/vector dependencies, it **does not perform pure cross-lingual or zero-overlap semantic synonym matching** (searching `"auth expired"` will not match a node containing only `"登录失效"` unless they share a term, keyword, or co-use edge). Pass 2–4 concrete angles (e.g. `"OAuth token 登录失效"`) for high recall.
- **Experience only, no task progress or logs**: Task progress is already easy to read from the codebase and file state. Memory Anywhere intentionally **does not record task progress or raw execution logs**, keeping the tree high-signal and focused strictly on reusable experience and pointers.
- **Long-session drift & stateless baton**: Because Memory Anywhere is zero-hook and prompt-driven, every `step` / `memory_step` call issues a 3-segment stateless `baton` and a self-contained `Next:` line. Normal long runs stay quiet (with a 1-line reminder every 6 steps) without nagging; a dropped baton on write, corrupted batons, overnight/60-min gaps, or post-tidy changes automatically trigger a compact rule refresh. If you prefer extra reminders in a hook-capable client, you can still add a lightweight client hook of your own.
- **Time-limited facts & history**: Optional `valid_until` marks environment/config facts that expire; expired nodes are surfaced with a warning instead of being silently trusted or deleted. Replaced summaries and merged nodes keep pre-change snapshots in `memory/revisions/<id>.jsonl` (browsable via `show`).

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

## License

[MIT](LICENSE)
