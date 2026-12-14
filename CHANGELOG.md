# Changelog

All notable changes to **Memory Anywhere** are documented in this file.

## v1.1.0 (2026-12-14) — Stateless Relay Baton & Drift Recalibration

### Stateless Relay Baton & Drift Control (`step.py`, `tidy.py`, `mcp_server.py`)
- **3-segment self-validating baton (`s<step>.<b36_min>.<4-hex-sig>`)**: Zero extra state files; safe for multi-window and subagent concurrency; signs payload with `root.created` and `tidy_ver`.
- **Tiered Fail-Open recalibration**: A missing baton on write or an invalid baton (including post-tidy `tidy_ver` bumps) emits `Recalibrate:`; idle gaps (≥60 min) or cross-day jumps emit `Refresh:` and reset to `s1`; a first recall with no baton silently issues `s1`; every 6 consecutive steps emits a 1-line `Reminder(s6):`, while normal steps stay minimal (`Saved`/`Recall:`/`Next:`) and print `baton` once.
- **`merged_into` auto-following**: `step.py` (`update`, `used`, `parent`) and `tree.py` (`update`, `show`) automatically follow `merged_into` chains after `tidy.py merge`; `tidy.py undo` monotonically bumps `tidy_ver` to invalidate stale batons.
- **Validation & observability**: Missing `used` IDs now emit warnings and still return a valid baton (no silent empty output); `events.jsonl` logs `baton` verification state; `_should_decay` respects `now_ts`; compact recall defaults to `3 Core + 1 Cross-Branch / Cold`.
- **Docs, packaging & client rules**: Version metadata aligned to `1.1.0` (`mcp_server.py`, plugin manifests, DSH bundle); global prompt is MCP-first and clarifies first-call baton omission plus "no new takeaway, no note"; Antigravity rules consistently use the lazy `call_mcp_tool` dispatcher; added the ready-to-edit `integrations/dsh-bundle/` template.

## v1.0.0 (2026-12-13) — Initial Release

### Core Engine (`tree.py`)
- **Zero-dependency pointer-first memory tree**: Pure Python 3 stdlib storage (`memory/tree.json`, auto-rendered `memory/TREE.md`, append-only `memory/events.jsonl`) with reentrant cross-platform file locking (`msvcrt` on Windows / `fcntl` on POSIX + thread lock).
- **3-zone retrieval (`2 Core + 1 Cross-Branch / Cold`)**: Cached query/node tokenization, comma and space-delimited query parsing, local `refs` body fallback (supporting `#symbol` and `:line` anchors), and `[YYYY-MM-DD]` date stamps on recall lines.
- **Cross-branch association & diffusion**: Title/keyword-based cross-branch auto-association with high-df filtering, co-use graph reinforcement, and unified 1–2 hop ranking combining edge strength, multi-core triangulation, query relevance, mild direct-family/hub dampening, cross-trunk boost, and relevant cold-branch fallback.
- **Anti-chain auto-parenting**: Title/keyword-weighted parent suggestion boosted by `-u` used nodes and their ancestors, capping auto-parenting at depth 3 and attaching deep leaves as siblings.

### Unified Stepper (`step.py`)
- **Single-call atomic stepper**: Combines committing the previous step, reinforcing used nodes (`+3` self / `+1` direct parent, soft cap `30`), building co-use edges, 6-hour cooled decay (skipping nodes added or reinforced in the same round), and recalling the next topic in a single lock pass.
- **Safe updates & overflow protection**: Supports replacing or appending (`+...` / `补充：...`) existing nodes, instant reparenting via `-p` / `--parent` with cycle protection, automatic overflow of summaries past 300 chars into `work/notes/<id>.md`, and 1-step deprecation via `--archive <id>`.
- **Built-in setup & diagnostics**: Includes `--view`, `--show <id>`, `--check`, `--print-config` (ready-to-paste configs for Claude Code `--scope user`, generic MCP clients, ZCode, and DeepSeek Harness), and lock-free read-only fallback for restricted-write sandboxes.

### MCP Server (`mcp_server.py`) & Integrations
- **Zero-dependency stdio JSON-RPC 2.0 MCP server**: Exposes `memory_step`, `memory_show`, and `memory_view` with standard MCP tool `annotations` (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`), compatible with both NDJSON and `Content-Length` framing.
- **Bilingual output (`--lang auto|zh|en`)**: Defaults to `auto` (follows the current chat turn language across CLI and MCP sessions), overridable via `--lang` or `MEMORY_ANYWHERE_LANG`.
- **Client templates & prompts**: Includes 5-rule [GLOBAL_PROMPT.md](GLOBAL_PROMPT.md), [RULES.md](RULES.md), [skills/memory-anywhere/SKILL.md](skills/memory-anywhere/SKILL.md), and ready-to-copy [integrations/antigravity-plugin/](integrations/antigravity-plugin/).

### Maintenance & Verification (`tidy.py` & CI)
- **Self-maintaining `tidy.py`**: Exact prefix-filtered inverted index for Jaccard duplicate detection, misplacement, wide-branch, deep-chain (>4 levels), stale-summary, and keyword-bloat reports, plus `move`, `group`, `merge`, `--apply`, and automatic backup/`undo`.
- **End-to-end self-checks & CI**: Built-in `--self-check` suites across `tree.py`, `step.py`, `tidy.py`, and `mcp_server.py` (with Windows restricted-token safe temp directories) running on a 3-OS × Python 3.11–3.13 GitHub Actions matrix.
