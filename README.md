# Memory Anywhere

**Zero-dependency, pointer-first cross-client memory tree for AI coding agents — works anywhere via CLI or MCP.**

[English](README.md) | [简体中文](README.zh-CN.md)

[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](#quick-start)
[![Dependencies: Zero](https://img.shields.io/badge/dependencies-zero%20(stdlib)-brightgreen.svg)](#why-memory-anywhere)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

> Share one lightweight local memory tree across AI coding agents with a shell or stdio MCP — **no `pip install`, no vector DB, no embedding API, no client hooks**.  
> **Tested on**: **Claude Code, DeepSeek Harness (`dsh`), Antigravity, QwenWork, WorkBuddy, Gemini CLI**.  
> **Theoretically compatible (not individually tested)**: Claude Desktop, Cursor, Codex, Windsurf, Cline, ZCode, and any standard stdio MCP / CLI agent — if you hit a client quirk or have a dedicated integration recipe, please open an issue or PR!

---

## Why Memory Anywhere?

Most AI memory tools fall into one of three traps: (1) dumping thousands of tokens of raw chat logs back into context, (2) locking you into one client's fragile hook system, or (3) requiring Docker, SQLite native extensions, or cloud vector services.

**Memory Anywhere is built for extreme lightness and universal compatibility: turning a few zero-dependency scripts into continuous, frictionless, low-overhead long-term memory.** Instead of running background daemons, vector databases, or client-specific hooks, a single script/MCP call commits and recalls while **self-prompting return cues** (`[Next]` syntax, non-blocking nudges, and on-demand `🌿` tidy hints) keep the agent in the loop automatically. For **solo and individual developers**, this architecture shines most: no complex infrastructure or environment setup — just clone and use one shared local memory tree seamlessly across every CLI, IDE, and AI client you switch between.

| Approach | Dependencies | What It Stores | Recall Cost & Mechanism | Cross-Client Friction |
|---|---|---|---|---|
| **MemTree (academic)** | LLM + Embedding API | Generated summaries + vectors | Extra LLM & embedding calls every write/query | High (API key & pipeline) |
| **Source-first DB (e.g. mnemotree)** | SQLite + FTS5 + `sqlite-vec` | Verbatim raw conversation logs | Up to ~8k tokens of raw chunks | Medium (native binaries) |
| **Git-style / Hook Memory (e.g. memoir)** | SDK + client hooks | Per-repo semantic facts + branches | Hook injection + schema/merge conflicts | High (breaks across clients) |
| **Flat MCP Knowledge Graph / Mem0** | Vector DB / cloud or flat JSONL | Entities/relations or raw text chunks | 8–15 CRUD tools; graphs bloat without pruning | Medium–High |
| **Memory Anywhere** | **Pure Python 3 stdlib (zero deps)** | **Pointer cards (1–2 sentence takeaway + file/URL refs)** | **1 call (`step` / `memory_step`), ≤3 results (~200–400 tokens) + self-prompting return cues** | **Zero hooks — works anywhere** |

### Core Design Pillars

1. **Pointer-First, Ultra-Low Token Tax (~200–400 tokens/recall)**  
   Nodes store only `title`, `keywords`, a `1–2 sentence takeaway`, and `refs` (file paths or URLs) — full documents live in your repo or `work/`. Appending past 300 chars automatically spills the prior summary into `work/notes/<id>.md` and links it as a `ref`, so the tree never bloats into a log dump.
2. **Zero-Hook, Atomic Single-Call Stepper**  
   No fragile `PostToolUse` / `SessionStart` hooks that differ across clients and add 150–230 ms to every tool call. One command (`step.py` or MCP `memory_step`) **commits the previous step, reinforces used nodes, builds co-use edges, and recalls the next topic** — keeping global instructions to just **5 lines**.
3. **Self-Prompting Return Cues (On-Demand Feedback, Zero Static Prompt Bloat)**  
   Instead of stuffing long manuals into `CLAUDE.md` / `AGENTS.md`, tool output guides the agent dynamically: every recall ends with a 1-line `[Next]` syntax hint (auto-adapted to `memory_step(...)` under MCP); non-blocking `⚠` cues surface only when triggered (reparent fix, near-duplicate warning, summary length/spill notice, read-only fallback); and `🌿 [Tidy Suggested]` appears only past tree thresholds (`≥30` new nodes or `≥12` children in one branch), telling the agent to tidy in a separate session without interrupting active work.
4. **Tree Taxonomy + Anti-Echo-Chamber Recall (`2 Core + 1 Cross-Branch/Cold`)**  
   Tree position reflects **topic only** (anti-chain auto-parenting caps depth at 3 and attaches deep leaves as siblings); heat (`score`, with 6h cooled decay) controls **ranking only**. Every query returns up to **2 core hits** (metadata + local `refs` body fallback) plus **1 cross-branch association or neglected cold node** to surface forgotten connections across projects.
5. **Concurrent, Human-Readable & Self-Maintaining**  
   Reentrant cross-platform file locking (`msvcrt` on Windows / `fcntl` on POSIX + thread lock) keeps multi-session and subagent writes safe. Every commit renders a human-readable `memory/TREE.md`, and `tidy.py` detects duplicates, misplacements, wide branches, stale parent summaries, keyword bloat, and deep chains — with automatic backups and 1-command `undo`.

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

# 2. Commit a reusable lesson + recall next topic in one atomic call
python step.py --root ~/.memory-anywhere "CI build" \
  -n "Godot headless parse error: run --import once before --check-only [Godot,headless,import]" \
  -r "/path/to/project.godot" \
  -u n-0001

# 3. Update an existing node ("+" or "补充：" appends; otherwise replaces summary)
python step.py --root ~/.memory-anywhere "next topic" \
  -n "n-0001 +also re-run --import after adding a new autoload"

# 4. Wrap up (omit query = commit only)
python step.py --root ~/.memory-anywhere -n "Title: 1-2 sentence takeaway" -r "/abs/path" -u n-0001

# 5. Specify or fix parent node anytime
python step.py --root ~/.memory-anywhere -n "n-0012" -p n-0047
```

**Example Output (CLI, English chat via `auto`):**

```text
[Commit #42] added `n-0018`(parent:n-0001 Godot Toolchain, fix parent via -n "n-0018" -p <id>) | boost:n-0018(+3→3),n-0001(+1→12) | decay:skip(<6h)
  ⚠ Similar to `n-0006`(CI rebuild cache) (58%); next time update directly via `-n "n-0006 new takeaway"`
[Recall] CI / build
- `n-0006` [2026-12-11] CI rebuild cache pitfall — clean build dir before headless codegen, then run make -B -j | /path/to/ci_build.py
- [Cross-branch] `n-0011` [2026-12-08] Schema migration checklist — verify generated bindings after protocol matrix updates | work/2026-11-26-migration.md
[Next] Switch/next stage: `python step.py "next topic" [-n "Title: takeaway" -r "path" -u "used_id"]` | Commit only: omit query
🌿 [Tidy Suggested] 30 new nodes since last tidy, 1 wide branch(es) (e.g. `n-0001` has 12 children) -> run `python step.py --tidy` in a separate session (skip during normal work)
```

> **Dynamic Return Cues (silent unless triggered — zero static prompt tax)**:
> - **`[Next]`**: Auto-appended after recall so the agent stays in the loop; under MCP, `mcp_server.py` automatically rewrites it to `call memory_step(query=..., note=..., refs=[...], used=...)`.
> - **`🌿 [Tidy Suggested]`**: Emitted only when `≥30` new nodes accumulate since the last tidy or a branch reaches `≥12` direct children, explicitly instructing the agent to skip it during normal work and tidy in a separate session.
> - **Non-blocking `⚠` & reparent nudges**: Shown only when relevant — auto-parenting fix (`-p <id>`), near-duplicate match (`≥45%`), long summary (`>200` chars) / auto-spill (`>300` chars to `work/notes/<id>.md`), or read-only sandbox fallback.

### 3. Maintenance Commands (Low Frequency)

```bash
python step.py --root ~/.memory-anywhere --view             # Canopy dashboard (todos, hot list, tidy hints)
python step.py --root ~/.memory-anywhere --show n-0001      # Full node details, refs & associative edges
python step.py --root ~/.memory-anywhere --check            # Read-only integrity & broken-ref check
python step.py --root ~/.memory-anywhere --archive n-0012   # Deprecate a wrong or obsolete node in one step
python step.py --root ~/.memory-anywhere --print-config     # Print ready-to-paste MCP configs for this machine
python step.py --root ~/.memory-anywhere --tidy             # Read-only maintenance report
python step.py --root ~/.memory-anywhere --tidy --apply     # Backup, archive dormant leaves, prune weak edges
python step.py --root ~/.memory-anywhere --tidy undo        # Roll back to latest backup
```

---

## Connect to Any AI Client

Choose **MCP** (best for Claude Desktop, Cursor, Antigravity, Windsurf, Cline) or **CLI** (best for shell-enabled coding agents — zero config!). Both share the exact same file lock and can be mixed freely across clients.

### Option A: MCP Server (`mcp_server.py`)

Exposes 3 focused tools with standard MCP `annotations` (`readOnlyHint` on `memory_show` / `memory_view` so supporting clients skip unnecessary permission prompts): `memory_step` (commit + recall), `memory_show` (inspect node), and `memory_view` (dashboard / health check).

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

Then append the 5-line block from [GLOBAL_PROMPT.md](GLOBAL_PROMPT.md) to `~/.claude/CLAUDE.md` (and optionally copy [skills/memory-anywhere/SKILL.md](skills/memory-anywhere/SKILL.md) to `~/.claude/skills/memory-anywhere/SKILL.md`).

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

> **Security & Sandboxes**: Always pass explicit `--root` (or set `MEMORY_ANYWHERE_ROOT`) so your data stays cleanly outside the code directory — tool schemas intentionally omit `root` to prevent prompt-injection redirection. In restricted-write sandboxes (such as DSH's default `workspace-write` session), use MCP `memory_step` for writes; read-only CLI commands (`--check`, `--view`, `--show`, query-only `step.py`) automatically fall back to lock-free reads.

### Option B: CLI + 5-Line Global Prompt

Append the 5-line block from [GLOBAL_PROMPT.md](GLOBAL_PROMPT.md) to your client's global instructions (`~/.claude/CLAUDE.md`, `$DSH_HOME/AGENTS.md` / `~/.dsh/AGENTS.md`, `~/.gemini/GEMINI.md`, `~/.codebuddy/rules/`, `~/.qwenworkcn/awareness/main/AGENTS.md`, Cursor User Rules, etc.), or install the skill from [skills/memory-anywhere/SKILL.md](skills/memory-anywhere/SKILL.md) (DeepSeek Harness: `~/.dsh/skills/memory-anywhere/SKILL.md`; OpenCode / compatible clients: `~/.agents/skills/memory-anywhere/SKILL.md`).

---

## Performance Benchmarks

Measured on pure Python 3.12 stdlib (Windows, single JSON store, no extensions):

| Tree Size | `tree.json` | `load` | `search` | Combined `step` (commit + query) | `tidy` (exact dup + full analysis) |
|---:|---:|---:|---:|---:|---:|
| 120 nodes | 95 KB | 8 ms | 2.6 ms | 18 ms | 12 ms |
| 1,000 nodes | 784 KB | 16 ms | 24 ms | 133 ms | ~45 ms |
| 3,000 nodes | 2.3 MB | 27 ms | 65 ms | 315 ms | ~117 ms |

> `tidy.py` uses an exact prefix-filtered inverted index for Jaccard duplicate detection (mathematically identical to full pairwise scan, ~14–100× faster at 500–3,000 nodes).

### Real-World Recall & Association Metrics

Measured on a multi-project engineering tree (**118 active nodes, 10 top branches, 325 rounds, 649 events, 115 queries**):

| Metric | Result |
|---|---:|
| Core recall (≥1 core hit) | **99.1%** (114 / 115) |
| Average query latency (incl. local `refs` body fallback) | **17.2 ms** |
| Average recall output size | **~719 chars (~200–400 tokens)** |
| Direct query relevance in Slot-3 associations | **77.1%** (81 / 105) |
| Distinct nodes surfaced in Slot 3 (anti-echo-chamber diversity) | **53** |
| Single-hub max share in Slot 3 | **9.6%** (11 / 115) |
| Slot-3 breakdown (assoc / cross-branch / cold salvage) | **63 / 42 / 10** (incl. 4 two-hop recalls) |

---

## Scope & Trade-Offs

- **What it excels at**: Distilled cross-project engineering memory — root causes, hardware/toolchain pitfalls, user hard constraints, file paths, and interface contracts across multiple AI clients (**up to ~3,000–5,000 pointer nodes** comfortably).
- **What it intentionally does NOT do**: Because it has zero embedding/vector dependencies, it **does not perform pure cross-lingual or zero-overlap semantic synonym matching** (searching `"auth expired"` will not match a node containing only `"登录失效"` unless they share a term, keyword, or co-use edge). Pass 2–4 concrete angles (e.g. `"OAuth token 登录失效"`) for high recall.
- **Native memory coexistence**: Keep transient per-repo TODOs and scratchpads in your client's native memory; promote only durable, reusable lessons to Memory Anywhere.
- **ZCode note (untested)**: While ZCode theoretically supports stdio MCP (`~/.zcode/cli/config.json`) or CLI integration, earlier setup attempts repeatedly triggered conflicts with ZCode's native memory system — and running both together can inject duplicate memory context — so it has not been verified end-to-end. If you try it, avoid placing `--root` inside `~/.zcode/cli/memories` (both use a `memory/` subfolder) and disable or separate ZCode's built-in memory; PRs or issues with a verified setup are welcome.

---

## Repository Layout

- `step.py` — Unified CLI stepper (single-lock commit + recall, heat/decay, overflow guard, health check)
- `mcp_server.py` — Zero-dependency stdio JSON-RPC 2.0 MCP server (`memory_step`, `memory_show`, `memory_view`)
- `tree.py` — Core memory tree engine (3-zone retrieval, cached tokenization, anti-chain auto-parenting, file lock, `TREE.md` renderer)
- `tidy.py` — Maintenance suite (exact prefix-filter duplicate scan, misplacement/deep-chain/wide-branch/bloat reports, `move`/`group`/`merge`/`--apply`/`undo`)
- `GLOBAL_PROMPT.md` / `RULES.md` / `skills/memory-anywhere/SKILL.md` — 5-line global prompt, design rules, and agent skill
- `integrations/antigravity-plugin/` — Ready-to-copy Antigravity plugin template (`plugin.json`, `mcp_config.json`, `rules/AGENTS.md`)
- `CHANGELOG.md` — Release history and changelog

## License

[MIT](LICENSE)
