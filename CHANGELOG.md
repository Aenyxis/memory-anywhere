# Changelog

All notable changes to **Memory Anywhere** are documented in this file.

## v1.4.0 (2026-12-26) — Field-Data Hardening: Identifier Recall, Auto-Parent Guard, Ref Repair & Unconditional Relay

### Improvements (driven by 239-node / 669-round production audit)
- **Compound identifier & alias recall (`tree.py`)**: `tokenize()` and `_score_candidates()` split `camelCase`, `PascalCase`, `snake_case`, `kebab-case`, and letter-digit boundaries (e.g. `SnrCalClntTforEmCircFltSts`, `CDD_FH_SNR_CHILLER_REF_FLT`, `VBATT_Switch`, `PTC12`), while `extract_keywords()` extracts informative sub-tokens from >24-char identifiers. `parse_query()` handles Chinese punctuation (`，`/`、`/`；`/`｜`). Optional `memory/aliases.json` expands queries bidirectionally. `_pick_results()` enforces a hard `≤ n_core + n_extra` cap.
- **Auto-parenting confidence guard (`tree.py`)**: `suggest_parent()` applies adaptive IDF dampening to high-DF generic tokens, requires real semantic overlap before adding `-u` (`hint_ids`) bonus, and falls back to `root` on ambiguous cross-branch ties (`PARENT_MARGIN = 0.6`).
- **Unconditional `Next:` + zero-write baton heartbeat (`step.py`, `mcp_server.py`)**: every `step` invocation (including empty args, ignored `-r`/`-p`, or baton-only keepalive) returns a state-aware `Next:` directive and valid `baton`; prompts add mid-task heartbeat injection (every sub-stage or 5–8 tool calls) plus a pre-reply closing gate.
- **Ref repair & unified diagnostics (`tidy.py`, `step.py`)**: added `tidy.py repair-refs [--remap OLD=NEW] [--drop-broken] [--apply]` (also via `step.py --repair-refs`, auto-backup + undoable); tightened `KW_SOFT_LIMIT` (12 → 8) and default `max_k` (8 → 6); unified `tidy` deep-chain metrics (`deep`, `deep_total`, `max_depth`) and folded structure/quality health into `step.py --stats`.
- **41-case regression benchmark (`bench/run_bench.py`)**: expanded from 12 to 41 positive + 5 negative cases covering DBC signal names, Chinese punctuation, `aliases.json`, strict `≤4` cap, and auto-parenting regression checks (100% core hit, MRR 0.988, 0 negative FP).

## v1.3.1 (2026-12-15) — Retrieval Calibration, Selection Fixes & Query Prompt Hygiene

### Fixes
- **Ancestor-inheritance calibration**: inheritance now requires the node's own metadata to clear the Core threshold and cover at least half of the query angles; inherited scores are averaged over uncovered angles, capped at `0.5 ×` own score, and excluded from association-graph propagation. This prevents multi-angle queries from inflating a one-angle leaf over direct multi-angle matches and stops body-only/weak-fallback hits from unlocking full ancestor context.
- **Consistent ancestor suppression**: `_select_core_rows` now computes folded ancestors from the final Core set (no longer truncated by the `n_core` early `break`), only folds Core-eligible ancestors, and is shared by `search_compact` and `tree.py query` so folded parents cannot leak into extra/association/cold slots.
- **Raw core gate & IDF normalization**: Core eligibility uses the unweighted raw match score (`raw_ms`) while IDF weights only affect ordering; `_angle_idf_weights` normalizes over matched angles only so an unmatched angle no longer lowers other weights. `--explain-query` now prints per-angle IDF weights.
- **Body fallback acronyms**: all-uppercase ASCII query angles (`CAN`, `PWM`, …) match local `refs` body text case-sensitively, avoiding false hits on English modal `can`; `build_graph` symmetrizes legacy one-way `assoc` edges.

### Refinements
- **Compact breadcrumbs**: `[Parent]` breadcrumbs are shown only when the parent is not itself among the returned results; titles are stripped and ellipsis-truncated at 16 chars instead of leaving trailing whitespace.
- **Query guidance alignment**: server instructions, tool schema, `GLOBAL_PROMPT.md`, `README*`, `RULES.md`, `SKILL.md`, and DSH bundle docs now consistently recommend 2–3 concrete terms, no generic filler, and uppercase acronyms (`CAN`/`MCP`).
- **Updated benchmarks**: refreshed `README.md` / `README.zh-CN.md` with current 120 / 1,000 / 3,000-node latency benchmarks and 118-node real-world 3+1 replay metrics (97.4% core recall, 6.1% max hub share, 0 eligible ancestor leaks).
- **Regression coverage**: added self-check cases for coverage-gated inheritance, body-only non-inheritance, ancestor suppression beyond `n_core`, IDF core-gate stability, acronym body matching, plus benchmark cases for parent overview vs multi-angle leaf queries.

## v1.3.0 (2026-12-15) — Tree-Aware Retrieval, Multi-Word IDF & Hub Damping

### New capabilities
- **Tree-aware soft inheritance & leaf-first selection**: when a child node matches at least one query angle on its own, it inherits discounted ancestor hits (`0.5 × 0.7^depth`) for uncovered angles—allowing cold specific leaves to outrank max-heat parent hubs on multi-angle queries while broad parent overview queries still return the parent. Once a descendant wins a Core slot, its ancestors are folded out of Core/extra slots and surfaced as a compact `[Parent]` breadcrumb on the leaf line; `--explain-query` displays `inh=` scores.
- **Multi-word lightweight BM25-IDF**: multi-angle queries on trees with `≥6` nodes apply smooth IDF weights clamped to `[0.7, 1.3]` so rare technical terms outweigh ubiquitous project names.
- **Hub degree damping & hop-2 no-bounce**: `_propagate` damps high-degree hubs by `1/√max(1, deg/2)` and prevents hop-2 bounce-back to the immediate sender.
- **Documentation**: added the Retrieval & Tree-Aware Association Engine section to `README.md` and `README.zh-CN.md`.

### Correctness fixes
- **CJK token-overlap fallback**: restored pure-Chinese token fallback by requiring `≥2` overlapping CJK bigrams covering `≥` half the angle (instead of ASCII `len >= 4`).
- **Archived-node health check & localization**: `--check` now skips `valid_until` and broken-ref checks on `archived` nodes; English recall truncation markers are localized (`…[truncated; use memory_show/--show]`); `_decode_prev` matches non-4-digit legacy IDs against `nodes`.

## v1.2.2 (2026-12-15) — Hard Broken-Ref Gate, Empty-Result Guidance & Unified Ranking

### Correctness & ranking fixes
- **Hard broken-ref gate**: `--check` now treats broken local refs on pinned/hot nodes (seen ≥10 or used ≥5) as RED failures instead of warnings, and `--check --strict` fails on any warning; `step.py`/`memory_step` writes warn on missing local refs at insert time.
- **Empty-result guidance & truncation marker**: zero-result recalls list the nearest titles (by bag overlap, else hottest nodes) so users can re-query; summaries over 140 chars carry a `…[截断]` marker instead of silent truncation; the token-overlap fallback now requires ≥half the angle's tokens and one hit of length ≥4, so nonsense words no longer match via a single 2-gram in long text.
- **Stats & body-cache refinements**: `--stats` counts batons on commit events only (first-query "missing" is expected, not drift), reads rotated archives, and labels the archive count; body fallback caches file texts by `(path, mtime, size)` for long-lived MCP processes; running against the default script-dir root with an empty tree prints a warning to pass `--root`.
- **Unified ranking engine**: `step.py`, `tree.py query`, and `--explain-query` now share one scorer — `relevance × prior × novelty`, where relevance is raw match plus body hits propagated 2 hops along the association graph, prior bounds heat to `[1, 1.3]` (tie-breaker only, no more cross-level dominance by hot weak matches), and novelty discounts the previous step's shown nodes by `0.55`. The old five-factor diffusion, separate cold-pool formula, and additive heat bonus are removed; the extra slot takes the top remaining node, preferring a different trunk only when its score is within 60% of the best. Relay baton v3 carries the last shown node ids in the signed payload (v2 batons still verify via fallback salt); `search_compact`/`explain_compact` accept `demote_ids`.

## v1.2.1 (2026-12-14) — Decay Cap, No-Op Append Fix & Benchmark Coverage

### Refinements
- **Decay cap safety**: lowered `MAX_DECAY_STEPS` from `30` to `6` in `step.py` so multi-day idle gaps no longer wipe non-pinned heat scores (`SCORE_CAP=30`) to zero in a single commit.
- **True no-op empty append & archive revision**: `step.py` now validates empty append markers (`+`, `补充：`) and cycle-creating reparents before recording a revision or boosting node heat/use counts; `step.py --archive` now records a pre-archive revision snapshot to match `tree.py update --status archived`.
- **Matching & Windows UID consistency**: `_kw_match` enforces ASCII word boundaries on ≥4-char keyword substring matches (`build` no longer matches `rebuild` while keeping `build-cache`); `_with_root_uid` normalizes Windows path casing before hashing legacy roots.
- **Benchmark coverage**: added Chinese/mixed-language recall cases and negative false-positive gates (`ai`/`build` vs `Email rebuild pipeline`) to `bench/run_bench.py`.
- **CLI/MCP parity & events rotation**: `step.py` accepts `--query` as an alias of the positional query (parity with MCP `memory_step query=`); `events.jsonl` now rotates at 512 KB into at most 2 timestamped archives under `memory/` instead of growing unbounded. Version metadata is `1.2.1`.

## v1.2.0 (2026-12-14) — Correctness Hardening, Time Validity & Diagnostics

### Correctness fixes
- **No silent summary loss**: empty append markers (`补充`, `补充：`, `+`) are rejected as no-ops with a warning; merge rejects archived/already-merged nodes, refuses `merged_into` cycles, and migrates association weights symmetrically; post-commit derived-file failures (`TREE.md` / `events.jsonl`) are warnings instead of false failures; `tidy undo` removes the backup only after the restored tree has been saved; `show` now follows `merged_into` redirects and displays revision history.
- **Archived-parent safety**: archiving a parent promotes active children, writing under archived parents is rejected, and `--check` flags active nodes under archived parents or cyclic `merged_into` chains.
- **MCP robustness**: malformed params/arguments return JSON-RPC errors instead of crashing the stdio server; read-only tools no longer create `memory/` or `.lock`; short ASCII queries use word boundaries (`AI` no longer matches `Email`/`Rebuild`); baton salt includes a persisted `root_uid`.

### New capabilities
- **MCP dual-era support**: legacy `initialize` + MCP 2026-07-28 stateless `server/discover` / per-request `_meta` / cache hints, with compact server `instructions` in both initialize and discover results.
- **Time validity & revision history**: optional `valid_until` (`YYYY-MM-DD`) via CLI/MCP; expired nodes flagged on recall/show/tidy; pre-change snapshots appended to `memory/revisions/<id>.jsonl` on replace/merge and browsable through `show`.
- **Time-proportional decay**: -1 per elapsed 6 hours (at least one step on a calendar-day change, capped at 30 steps per commit); tidy dormancy also considers 30 days, not only rounds.
- **Diagnostics**: `step.py --stats`, `step.py --explain-query "..."`, and `bench/run_bench.py --check` (synthetic retrieval regression gate wired into CI); CI covers Python 3.9–3.13.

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
