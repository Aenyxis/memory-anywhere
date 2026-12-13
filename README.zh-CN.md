# Memory Anywhere

**零依赖、指针优先的跨客户端 AI 记忆树 —— 只要有终端或 MCP，在任何 AI 客户端里都能共用同一棵本地记忆树。**

[English](README.md) | [简体中文](README.zh-CN.md)

[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](#快速上手)
[![Dependencies: Zero](https://img.shields.io/badge/dependencies-zero%20(stdlib)-brightgreen.svg)](#为什么做-memory-anywhere)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

> **纯 Python 3 标准库、零第三方依赖、零客户端 Hook**，不 `pip install`、不起向量库、不调 Embedding API。  
> **已实测客户端**：**Claude Code、DeepSeek Harness (`dsh`)、Antigravity、千问 QwenWork、WorkBuddy、Gemini CLI**。  
> **理论兼容（作者尚未逐一实测）**：Claude Desktop、Cursor、Codex、Windsurf、Cline、ZCode 及任意支持终端或标准 stdio MCP 的 AI 客户端——如接入遇到问题或有更好的客户端专属配置方式，欢迎提 Issue / PR 同步更新！

---

## 为什么做 Memory Anywhere？

现有 AI 记忆方案大多落在三个坑里：① 往上下文硬塞数千 Token 原始对话日志；② 绑死单个客户端的 Hook 机制，换工具就废；③ 需要配向量库、SQLite 二进制扩展或云服务。

**Memory Anywhere 的架构目标很纯粹：极致的轻量与兼容性——只用零依赖的轻量脚本，实现持续、无感、低负担的长期记忆。** 不起守护进程、不装向量库、不写客户端 Hook，而是靠单次脚本/MCP 调用完成「结算 + 检索」，并由**返回值自带动态提示**（`[下一步]` 语法、软纠偏、`🌿` 整理信号）引导 AI 自行维持闭环。对**个人开发者**而言，这一架构优势尤为突出：不需要任何复杂的环境依赖，克隆即用，在不同终端、IDE 和多个 AI 客户端之间切来切去，始终无缝共用同一棵本地记忆树。

| 方案类型 | 依赖要求 | 存什么 | 召回成本与机制 | 跨客户端成本 |
|---|---|---|---|---|
| **MemTree（论文实现）** | LLM + Embedding API | 生成摘要 + 向量 | 每次读写都要调外部模型 | 高（API Key 与管线） |
| **原文存档库（如 mnemotree）** | SQLite + FTS5 + `sqlite-vec` | 原始对话全文 | 单次塞入最高 ~8k tokens 原文 | 中（需二进制扩展） |
| **Git / Hook 记忆（如 memoir）** | SDK + 客户端 Hook | 分仓事实 + 分支历史 | Hook 注入 + 语义合并冲突 | 高（绑客户端/分仓割裂） |
| **扁平 MCP 图谱 / Mem0** | 向量库 / 云服务或扁平 JSONL | 三元组或文本块 | 暴露 8–15 个 CRUD 工具，图谱易膨胀 | 中–高 |
| **Memory Anywhere** | **纯 Python 3 标准库（零依赖）** | **指针卡片（1–2 句结论 + 文件/URL 指针）** | **单次调用（`step` / `memory_step`），≤3 条（~200–400 tokens）+ 返回值动态提示自举** | **零 Hook，随处可用** |

### 核心设计特点

1. **指针优先，极低 Token 税（~200–400 Tokens/次）**  
   节点只存 `标题 + 关键词 + 1–2 句结论 + refs 指针`，详录正文留在项目目录或 `work/`。使用「补充」追加超过 300 字时，旧摘要会自动移入 `work/notes/<id>.md` 并挂为 `ref`（仍可被正文兜底搜到），彻底防止摘要膨胀成大段日志。
2. **零 Hook、单命令原子步进闭环**  
   彻底告别各客户端五花八门且拖慢工具调用的 Hook。用一次调用（`step.py` 或 MCP `memory_step`）原子完成 **结算上一步 → 链路加分 → 共现连边 → 检索下一步**，全局提示词只需 **5 行**。
3. **返回值自带动态反馈（按需下发，零常驻提示词膨胀）**  
   不用把长篇使用手册和整理规则塞进 `CLAUDE.md` / `AGENTS.md`，工具回显直接做「按需自举」：检索末尾自带 1 行 `[下一步]` 语法提示（MCP 下自动改写为 `memory_step(...)` 写法）；`⚠` 软纠偏只在命中场景时浮现（改挂父节点、高相似去重、摘要偏长/超长溢出、只读沙箱降级，平时完全静默）；仅在新增节点或宽枝达到阈值（`≥30` 新节点或单枝 `≥12` 子节点）时才提示 `🌿 [建议整理]`，并明确提醒日常任务跳过、另开会话整理，不打断手头工作。
4. **树形归类 + 跨枝联想反回音室（2 核心 + 1 跨枝/冷枝）**  
   树位置只表达**主题归属**（自动挂载防链表化：深层叶子改挂兄弟、最深 3 层，支持 `-p` 随时改挂）；热分只负责**排序**（仅回传直接父节点 `+1` + 6h 冷却衰减）。每次检索返回 **≤2 核心**（元数据 + 本地 `refs` 正文兜底）+ **1 跨枝联想或冷枝打捞**，主动唤醒跨项目的隐性关联。
5. **多会话并发安全、人类可读、自维护**  
   跨平台可重入文件锁（Windows `msvcrt` / POSIX `fcntl` + 线程锁）保护读写；每次落盘同步生成可读大纲 `memory/TREE.md`；内置 `tidy.py` 巡检重复、挂错、宽枝、过深链、摘要过时与关键词膨胀，支持自动备份和一键 `undo`。

---

## 快速上手

### 1. 克隆并自检（无需安装依赖）

```bash
git clone https://github.com/Aenyxis/memory-anywhere.git
cd memory-anywhere

python -B tree.py --self-check
python -B step.py --self-check
python -B tidy.py --self-check
python -B mcp_server.py --self-check
```

> **建议**：通过 `--root ~/.memory-anywhere` 或环境变量 `MEMORY_ANYWHERE_ROOT` 把个人记忆目录放在代码仓库之外（`memory/` 与 `work/` 默认已在 `.gitignore` 中忽略，防误提交隐私）。  
> **输出语言（`--lang`）**：CLI 与 MCP 回显均支持中英双语（`auto` | `zh` | `en`），默认 `auto` 自动跟随当前对话语言；安装配置时可通过 `--lang zh` / `--lang en`（配合 `--print-config` 会自动写入配置）或环境变量 `MEMORY_ANYWHERE_LANG` 锁定语言。

### 2. 日常 CLI 用法（全在一个 `step.py` 里）

```bash
# ① 开场 / 切题（只搜下一步，逗号或空格分隔均可；返回 2 核心 + 1 跨枝联想/冷枝）
python step.py --root ~/.memory-anywhere "Godot 无头 报错"

# ② 记新坑 + 搜下一步（单次加锁原子结算并检索）
python step.py --root ~/.memory-anywhere "CI 打包" \
  -n "Godot无头报错：首次check-only前须先--import [Godot,headless,import]" \
  -r "/path/to/project.godot" \
  -u n-0001

# ③ 更新旧节点（以 n-xxxx 开头；加 "+" 或 "补充：" 追加，否则替换原摘要）
python step.py --root ~/.memory-anywhere "下个话题" \
  -n "n-0001 补充：新增 autoload 后也要重跑 --import"

# ④ 收尾仅结算（省略查询词即可；无新坑可只传 -u 给旧节点加分）
python step.py --root ~/.memory-anywhere -n "标题：1-2句结论" -r "/abs/path" -u n-0001
python step.py --root ~/.memory-anywhere -u n-0001

# ⑤ 指定或随手修正挂载父节点（新增指定 / 配合 n-xxxx 挪位）
python step.py --root ~/.memory-anywhere -n "n-0012" -p n-0047
```

**返回值示例（CLI 中文对话，`auto` 自动跟随语言）：**

```text
[结算 #42] 新增 `n-0018`(父:n-0001 Godot工具链，挂错可 -n "n-0018" -p 正确父id) | 加分:n-0018(+3→3),n-0001(+1→12) | 衰减:跳过(6h内)
  ⚠ 与 `n-0006`(CI重建缓存避坑) 相似(58%)，同主题下次可直接 `-n "n-0006 新结论"`
[检索] CI / 打包
- `n-0006` [2026-12-11] CI重建缓存避坑 — 无头代码生成前先清构建目录，再执行 make -B -j | /path/to/ci_build.py
- [跨枝联想] `n-0011` [2026-12-08] 协议矩阵迁移检查清单 — 更新协议矩阵后须复核生成的绑定文件 | work/2026-11-26-migration.md
[下一步] 切题/下阶段: `python step.py "新话题" [-n "标题：结论" -r "路径" -u "旧id"]` | 结束仅结算: 省略查询词
🌿 [建议整理] 距上次整理新增 30 个节点，1 个宽枝(如 `n-0001` 有 12 子) → 找空档另开一个整理任务跑 `python tidy.py`（日常任务无需处理）
```

> **返回值动态反馈说明（未触发时完全静默，零常驻 Token 负担）**：
> - **`[下一步]`**：检索末尾自动附带下阶段调用语法；经由 MCP 调用时，`mcp_server.py` 会自动改写为 `调用 memory_step(query=..., note=..., refs=[...], used=...)`，免去模型死记长规范。
> - **`🌿 [建议整理]`**：仅在距上次整理新增 `≥30` 个节点或单枝直接子节点达 `≥12` 个时浮现，且明确指示模型「日常任务无需处理，找空档另开整理会话」，不打断主线工作。
> - **非拦截软纠偏（`⚠` 与改挂提示）**：仅在命中具体情形时当场给出一步修正指令——自动挂载防偏位（`-p 正确父id`）、新增与旧节点高相似（`≥45%`）、摘要超 `200` 字提醒 / 追加超 `300` 字自动溢出至 `work/notes/<id>.md`，以及只读沙箱降级提示。

### 3. 低频维护命令

```bash
python step.py --root ~/.memory-anywhere --view           # 树冠工作台（待办/热榜/整理提示）
python step.py --root ~/.memory-anywhere --show n-0001    # 查看单节点详情、refs 与联想边
python step.py --root ~/.memory-anywhere --check          # 只读完整性与断链体检
python step.py --root ~/.memory-anywhere --archive n-0012 # 一步作废/归档误记或过期节点
python step.py --root ~/.memory-anywhere --print-config   # 按当前机器绝对路径打印可复制的 MCP 配置
python step.py --root ~/.memory-anywhere --tidy           # 只读整理报告（出现 🌿 建议整理 时再跑）
python step.py --root ~/.memory-anywhere --tidy --apply   # 备份后归档沉寂叶子与修剪弱联想
python step.py --root ~/.memory-anywhere --tidy undo      # 一键回滚到最近备份
```

---

## 接入任意 AI 客户端（MCP 或 CLI 二选一）

CLI 与 MCP 共用同一把跨平台文件锁，可在多个客户端和子代理间自由混用。

### 方式 A：MCP 接入（推荐 Claude Desktop / Cursor / Antigravity / Windsurf / Cline）

提供 3 个工具，并内置标准 MCP `annotations`（`memory_show` / `memory_view` 标为 `readOnlyHint: true`，支持该规范的客户端可免弹权限确认）：`memory_step`（结算+检索）、`memory_show`（单节点详情）、`memory_view`（树冠工作台/体检）。

**一行生成当前机器可复制配置（不改任何本机文件；可选 `--lang auto|zh|en`，默认 `auto` 跟随对话语言）：**

```bash
python step.py --root ~/.memory-anywhere --print-config
# 如需锁定输出语言（如 en 或 zh）：
python step.py --root ~/.memory-anywhere --lang zh --print-config
```

**Claude Code 一行接入（加 `--scope user` 让跨项目记忆全局生效）：**

```bash
claude mcp add --scope user memory-anywhere -- python -B "/abs/path/to/memory-anywhere/mcp_server.py" --root "/abs/path/to/.memory-anywhere"
```

然后将 [GLOBAL_PROMPT.md](GLOBAL_PROMPT.md) 中的 5 行规则追加到 `~/.claude/CLAUDE.md`（可选：把 [skills/memory-anywhere/SKILL.md](skills/memory-anywhere/SKILL.md) 复制到 `~/.claude/skills/memory-anywhere/SKILL.md`）。

**Antigravity（Settings → MCP 管理器 vs 插件目录）：**

- **仅接 MCP**：在 **Settings → MCP 管理器**粘贴下方通用 `mcpServers` JSON（务必显式带上 `--root`）。
- **推荐插件目录安装（MCP + 全局规则一步到位）**：将 [integrations/antigravity-plugin/](integrations/antigravity-plugin/) 复制到 `~/.gemini/config/plugins/memory-anywhere/`（含 `plugin.json`、`mcp_config.json`、`rules/AGENTS.md`）并替换路径占位符。Antigravity 懒加载下的服务名为 `memory-anywhere_memory-anywhere`（模板 `rules/AGENTS.md` 已写明）；建议保持默认 lazy 加载（即使开启 eager 注入 `toolSummary`，`mcp_server.py` 也会安全忽略未知字段）。

**通用 MCP 客户端配置（Claude Desktop / Cursor / Windsurf / Cline 等）：**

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

**DeepSeek Harness (`dsh`)：**

可在 **Settings → MCP 管理器**直接添加（`stdio`，命令 `python`，参数 `["-B", "/abs/path/to/memory-anywhere/mcp_server.py", "--root", "/abs/path/to/.memory-anywhere"]`），或通过最小配置型 bundle + `plugin_manager install_bundle` 接入（**不要**直接编辑 profile 根目录的 `cordis.yml`，DSH 由各 bundle 的 patch 自动组合该文件；建议用 PATH 中的 `python` 而非写死某版本绝对路径，并设 `failOnStartupError: true` 避免启动失败静默消失）：

```yaml
# cordis.patch.yml（同目录 package.json 声明 "dsh": {"bundle": {"patch": "./cordis.patch.yml"}}）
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

> **安全与避坑**：务必显式通过 `--root` 或环境变量 `MEMORY_ANYWHERE_ROOT` 把数据目录放在代码目录之外，工具参数刻意不暴露 `root` 以防提示注入改写目录；在受限写入沙箱（如 DSH 默认 `workspace-write` 会话）中，写入请走 MCP `memory_step`，只读 CLI 命令（`--check` / `--view` / `--show` / 纯检索）会自动无锁只读降级。

### 方式 B：CLI 接入（适合所有带终端的客户端）

把 [GLOBAL_PROMPT.md](GLOBAL_PROMPT.md) 中的 **5 行规则**追加到对应客户端的全局规则（`~/.claude/CLAUDE.md`、`$DSH_HOME/AGENTS.md` / `~/.dsh/AGENTS.md`、`~/.gemini/GEMINI.md`、`~/.qwenworkcn/awareness/main/AGENTS.md`、`~/.codebuddy/rules/`、Cursor User Rules 等），或直接安装 [skills/memory-anywhere/SKILL.md](skills/memory-anywhere/SKILL.md)（DeepSeek Harness 放入 `~/.dsh/skills/memory-anywhere/SKILL.md`；OpenCode 等兼容客户端放入 `~/.agents/skills/memory-anywhere/SKILL.md`）。

---

## 实测性能（纯 Python 3.12 标准库，单 JSON 文件）

| 节点规模 | `tree.json` | 读树 | 检索 | 完整 `step`（结算+检索） | `tidy`（精确查重+全树巡检） |
|---:|---:|---:|---:|---:|---:|
| 120 节点 | 95 KB | 8 ms | 2.6 ms | 18 ms | 12 ms |
| 1,000 节点 | 784 KB | 16 ms | 24 ms | 133 ms | ~45 ms |
| 3,000 节点 | 2.3 MB | 27 ms | 65 ms | 315 ms | ~117 ms |

> `tidy.py` 采用精确前缀过滤倒排索引做 Jaccard 查重（结果与全对扫描数学等价，500–3,000 节点提速 14–100 倍）。

### 真实多项目检索与联想实测

基于多项目工程记忆树离线回放（**118 活跃节点、10 个主干、325 轮、649 条事件、115 次查询**）：

| 实测指标 | 结果 |
|---|---:|
| 核心命中率（≥1 核心） | **99.1%**（114 / 115） |
| 平均检索耗时（含本地 `refs` 正文兜底） | **17.2 ms** |
| 单次检索平均输出体量 | **约 719 字符（~200–400 tokens）** |
| 第 3 位联想结果与当前查询直接相关占比 | **77.1%**（81 / 105） |
| 第 3 位去重节点多样性（反回音室） | **53 个** |
| 单一热门节点（Hub）最高占比 | **9.6%**（11 / 115） |
| 第 3 位构成（同枝联想 / 跨枝联想 / 冷枝打捞） | **63 / 42 / 10**（含 4 次 2 跳联想） |

---

## 适用边界

- **最擅长**：跨项目、跨客户端复用的高密度工程经验（排错根因、工具链避坑、用户硬约束、路径与接口契约），**≤3,000–5,000 个指针节点**体验非常流畅。
- **刻意不做**：零依赖不引入向量模型，因此**不做零字面重合的跨语种纯语义召回**（如仅搜「登录失效」召不回只写 `OAuth token expired` 的节点），建议查询时给 2–4 个具体角度词（如 `"OAuth token 登录失效"`）。
- **与客户端原生记忆分工**：项目内临时进度留给客户端原生记忆，只把值得跨会话/跨工具复用的硬经验沉淀进 Memory Anywhere。
- **ZCode 兼容说明（未实测）**：ZCode 理论上可通过标准 stdio MCP（`~/.zcode/cli/config.json`）或 CLI 接入，但此前测试时持续提示与 ZCode 原生记忆冲突、尚未完成端到端实测，且同时开启容易导致上下文中出现重复记忆。如确需尝试，请避免把 `--root` 放进 `~/.zcode/cli/memories`（两边共用 `memory/` 子目录名），并注意关闭或明确区分其原生记忆；欢迎跑通的用户提 Issue / PR 补充实测配置。

---

## 目录结构

- `step.py` — 统一 CLI 步进器（单次加锁结算 + 检索、热分/衰减、溢出保护、体检）
- `mcp_server.py` — 零依赖 stdio JSON-RPC 2.0 MCP 服务（`memory_step`、`memory_show`、`memory_view`）
- `tree.py` — 核心记忆树引擎（三区检索、分词缓存、防链表化挂载、跨平台文件锁、`TREE.md` 渲染）
- `tidy.py` — 维护工具套件（精确前缀过滤查重、挂错/过深链/宽枝/膨胀巡检、`move`/`group`/`merge`/`--apply`/`undo`）
- `GLOBAL_PROMPT.md` / `RULES.md` / `skills/memory-anywhere/SKILL.md` — 5 行全局提示词、核心规则与技能文件
- `integrations/antigravity-plugin/` — 开箱即用的 Antigravity 插件模板（`plugin.json`、`mcp_config.json`、`rules/AGENTS.md`）
- `CHANGELOG.md` — 版本更新日志

## License

[MIT](LICENSE)
