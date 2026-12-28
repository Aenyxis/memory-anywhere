# Memory Anywhere

**告别向量库噪音与 RAG 腐烂：用一棵 1.4ms、零依赖的本地指针记忆树，让所有 AI 编程客户端共享同一份长期经验。**

[English](README.md) | [简体中文](README.zh-CN.md)

[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](#30-秒快速上手)
[![Dependencies: Zero](https://img.shields.io/badge/dependencies-zero%20(stdlib)-brightgreen.svg)](#为什么不用向量库)
[![Bench: 100% 命中 / MRR 0.988](https://img.shields.io/badge/bench-100%25%20hit%20%7C%20MRR%200.988-brightgreen.svg)](#真实多项目检索与联想实测)
[![License: MITNC-1.1](https://img.shields.io/badge/License-MITNC--1.1-orange.svg)](LICENSE)

> **纯 Python 3 标准库 · 零 `pip install` · 零向量库 · 零 Embedding API · 零客户端 Hook · 100% 本机落盘无网络请求。**  
> **已实测客户端**：**Claude Code、DeepSeek Harness (`dsh`)、Antigravity、千问 QwenWork、WorkBuddy、Gemini CLI** —— 同时兼容 Cursor、Claude Desktop、Codex、Windsurf、Cline、ZCode 及任意标准 stdio MCP / 终端 Agent。

---

### 700+ 轮真实研发实战数据（无向量库、无外部模型）

| **96.3%** | **1.4 ms** | **≤ 4 条结果** | **0 依赖 · 0 API 费** |
| :---: | :---: | :---: | :---: |
| **702 轮 / 256 活跃节点 / 297 次真实查询** 核心命中率 | 纯 Python 标准库查询延迟（`41+5` CI 回归：**100% 命中 · MRR 0.988**） | **3 核心 + 1 跨枝联想/冷枝**（~250–500 tokens，绝不倒灌日志） | 整个记忆目录自包含，拷贝文件夹即可备份或跨机迁移 |

### 10 秒看懂实际效果

单次调用 `memory_step`（或 `step.py`）原子完成 **存档 → 旧节点加分 → 共现连边 → 召回下一步**，返回带精准路径指针的极简卡片：

```text
> memory_step(query="TMCU2.5 CAN 超时", note="Godot无头报错：首次check-only前须先--import", refs=["/proj/project.godot"], used="n-0001", baton="s1.xbew.a4c2")

已存 n-0042 (父:n-0005 Godot CI)
检索: TMCU2.5 / CAN / 超时
- n-0118 2026-12-24 [TMCU2.5 BSW] CAN 500ms 超时根因: Com_Cfg.h Rx 超时标志未使能 -> 开启 COM_RX_TIMEOUT | D:/proj/Com_Cfg.h#COM_RX_TIMEOUT
- n-0084 2026-12-26 TMCU2.5 需求基准: 切至 EEA4.0 26R3U1；OT2 停水泵与 EXV 驱动 | D:/proj/SWRS.md
- 联想 n-0037 2026-12-18 UDS 多帧丢帧: STmin=0 溢出 CANFD 队列 -> 过滤模式一次扫完队列 | D:/proj/uds_ops.py
下一步: 里程碑/切题调 memory_step(note="标题：40-140字核心结论", used="n-0118", baton="s2.xptl.118-84-37.dd84")
```

你能一眼看到它和普通 RAG 的区别：
- **精确标识符绝不糊成一团**：`Com_Cfg.h`、`COM_RX_TIMEOUT`、`TMCU2.5` vs `TMCU2.0` 精准区分（Embedding 向量检索最容易在这里翻车）。
- **天然抗 RAG 腐烂**：支持**覆盖更新、追加、归档、`valid_until` 有效期**与修订快照，新旧口径不会在库里互相打架。
- **反回音室召回**：每次强制保留 1 个**跨枝联想或冷枝打捞位**，并用无状态接力棒自动轮换近分节点。
- **人眼可读、自动体检整理**：同步渲染 `memory/TREE.md`；`tidy.py` 一键查重复、挂错、过深链、断链及过长/偏短摘要，自带备份与一键 `undo`。

---

## 为什么不用向量库？

在个人与工程 Agent 的长期记忆场景（几百到几千条高密度经验）下，常见方案往往掉进三个坑：**① RAG 腐烂**（旧口径和原始日志越堆越厚，新旧结论互相打架）；**② 标识符失明**（向量模型擅长“猫≈宠物”，却经常把 `TMCU2.0`/`TMCU2.5` 或相似寄存器/信号名混为一谈）；**③ 部署重、绑死客户端**（要装 Docker/向量库/Embedding API 或依赖脆弱的客户端 Hook）。

| 方案类型 | 依赖要求 | 存什么 | 召回成本与精度 | 整理与防腐烂能力 |
|---|---|---|---|---|
| **向量库 / Mem0 / 图谱** | 向量库 + Embedding API / 云服务 | 文本块或三元组 | 每次调用有模型延迟与费用；精确符号/型号召回弱 | 黑盒难整理，新旧文本块易冲突 |
| **原文存档库（如 mnemotree）** | SQLite + FTS5 + `sqlite-vec` | 原始对话全文 | 单次塞入最高 ~8k tokens 原文 | 需二进制扩展，日志膨胀快 |
| **Hook 记忆（如 memoir）** | SDK + 客户端 Hook | 分仓事实 + 分支历史 | Hook 注入 + 合并冲突 | 换客户端即失效 |
| **Memory Anywhere** | **纯 Python 3 标准库（零依赖）** | **40–140 字指针卡片 + 文件/URL `refs`** | **单次调用，~1.4ms，≤4 条（~250–500 tokens）** | **树形归类 + `tidy.py` + `repair-refs` + `undo`** |

> [!TIP]
> **专为“可复用经验”而生，不是进度条或流水账**：只存**跨项目可复用结论**（踩坑根因、用户偏好与硬约束、规律与架构决策、环境配置、路径契约），不记任务进度与闲聊——进度已经在 git 里了，保持高信噪比正是 700+ 轮后依然保持 96.3% 命中率的秘诀。

### 核心设计特点

- **指针优先 + 召回窗口对齐**：节点只存 `标题 + 关键词（4–6 词，软上限 8）+ 摘要（40–140 字最佳、召回零截断；软警 200；全写入口 step/tree/tidy group 统一 300 字硬限外溢至 work/notes/<id>.md）+ refs`（每条一路径，自动拆 `;`/`,`）。
- **零 Hook 单命令步进**：`step.py` / `memory_step` 一次调用原子完成 **存档 → 加分 → 共现连边 → 检索下一步**，末尾附 `下一步:` 与无状态自校验接力棒；全局提示词只需 **5 条规则**。
- **树形归类 + 标识符/同义词增强**：`camelCase`/`snake_case`/字母数字复合标识符拆词 + 可选 `memory/aliases.json` + 树形祖先软继承 + 度数阻尼 2 跳联想扩散。
- **并发安全、可读、自维护**：跨平台可重入文件锁、同步渲染 `memory/TREE.md`、`--stats` 全景健康看板、`--repair-refs` 坏链/粘连修复，以及 `tidy.py` 巡检与一键 `undo`。
- **按里程碑换新窗口**：写完结论与 `refs` 后开干净窗口一键捞回，告别长对话注意力稀释。

---

## 30 秒快速上手

### 1. 克隆仓库（零依赖、无需安装）

```bash
git clone https://github.com/Aenyxis/memory-anywhere.git
cd memory-anywhere
```

*（可选：2 秒内跑完本机自检与回归基准：`python -B step.py --self-check && python -B bench/run_bench.py --check`。）*

> **建议**：通过 `--root ~/.memory-anywhere` 或环境变量 `MEMORY_ANYWHERE_ROOT` 把个人记忆目录放在代码仓库之外（`memory/` 与 `work/` 默认已在 `.gitignore` 中忽略）。  
> **运行环境**：Python 3.9+、仅标准库（Windows / macOS / Linux 通用，macOS/Linux 可按习惯用 `python3`）。  
> **输出语言（`--lang`）**：中英双语（`auto` | `zh` | `en`），默认 `auto` 跟随当前对话语言；传 `--lang zh|en` 或设 `MEMORY_ANYWHERE_LANG` 可锁定语言。

### 2. 接入 AI 客户端（最快方式：MCP）

一行打印当前机器可直接粘贴的配置（含 Claude Code / Cursor / 通用 `mcpServers` / ZCode / DSH；不改本机文件）：

```bash
python step.py --root ~/.memory-anywhere --print-config
```

或直接在 **Claude Code** 一行接入：

```bash
claude mcp add --scope user memory-anywhere -- python -B "/abs/path/to/memory-anywhere/mcp_server.py" --root "/abs/path/to/.memory-anywhere"
```

### 3. 或直接用 CLI（全在一个 `step.py` 里）

```bash
# ① 开场 / 切题（只搜下一步，逗号或空格分隔均可；返回 ≤3 核心 + 1 跨枝联想/冷枝）
python step.py --root ~/.memory-anywhere "Godot 无头 报错"

# ② 记新经验 + 搜下一步（单次加锁原子结算并检索；带回上次的 -b 接力棒）
python step.py --root ~/.memory-anywhere "CI 打包" \
  -b "<接力棒>" \
  -n "Godot无头报错：首次check-only前须先--import [Godot,headless,import]" \
  -r "/path/to/project.godot" \
  -u n-0001

# ③ 更新旧节点（以 n-xxxx 开头；加 "+" 或 "补充：" 追加，否则替换原摘要）
python step.py --root ~/.memory-anywhere "下个话题" \
  -b "<接力棒>" \
  -n "n-0001 补充：新增 autoload 后也要重跑 --import"

# ④ 有新结论即刻仅写入（省略查询词即可；无新坑可只传 -u 给旧节点加分）
python step.py --root ~/.memory-anywhere -b "<接力棒>" -n "标题：1-2句结论" -r "/abs/path" -u n-0001
python step.py --root ~/.memory-anywhere -b "<接力棒>" -u n-0001

# ⑤ 时效性结论（可选有效期止；更新时传空串可清除）
python step.py --root ~/.memory-anywhere -b "<接力棒>" -n "标题：结论" --valid-until 2027-01-31

# ⑥ 指定或随手修正挂载父节点（新增指定 / 配合 n-xxxx 挪位）
python step.py --root ~/.memory-anywhere -n "n-0012" -p n-0047
```

新窗口首次调用不带 `-b`/`baton`；之后每次原样传回上轮输出的新 baton。照抄示例或伪造的 baton 会验签失败并触发 `校准:`。

**最小示例（新窗口 → 写第一条结论 → 带回接力棒）：**

```bash
# 1) 新窗口首次检索：树为空，不带 -b
python step.py --root ~/.memory-anywhere "Godot 无头 报错"

# 2) 带上上一步输出的 baton，存档 + 检索一步完成
python step.py --root ~/.memory-anywhere "Godot 无头 报错" \
  -b "<上一步输出的 baton>" \
  -n "Godot无头报错：首次check-only前须先--import [Godot,headless,import]" \
  -r "/path/to/project.godot"
```

第 2 步的示例输出（`auto` 跟随中文对话；编号与路径仅为示意）：

```text
已存 n-0001 (父:root; 改父用 -n "n-0001" -p <id>)
检索: Godot / 无头 / 报错
- n-0001 2026-12-15 Godot无头报错: 首次check-only前须先--import | /path/to/project.godot
下一步: 里程碑/验证后 python step.py -b s2.xbew.1.b007 -n "标题：1句结论" -r "路径" -u "n-0001"（更新 "n-0001 +补充"）| 切题加 "新话题"
```

**CLI 与 MCP 参数对照：**

| 用途 | CLI (`step.py`) | MCP (`memory_step` / `memory_show` / `memory_view`) |
| :--- | :--- | :--- |
| 检索 / 切题 | 位置参数或 `--query` | `memory_step(query="...")` |
| 写入 / 更新 | `-n` / `--note` | `note` |
| 关联指针（可多个） | `-r` / `--ref` | `refs=[...]` |
| 用到的旧节点 | `-u` / `--used` | `used` |
| 指定或改挂父节点 | `-p` / `--parent` | `parent` |
| 接力棒 | `-b` / `--baton` | `baton` |
| 有效期止 | `--valid-until` | `valid_until` |
| 单节点 / 工作台 | `--show n-0001` / `--view` | `memory_show(id="n-0001")` / `memory_view(mode="view")` |

### 4. 低频维护命令

```bash
python step.py --root ~/.memory-anywhere --view           # 树冠工作台（待办/热榜/整理提示）
python step.py --root ~/.memory-anywhere --show n-0001    # 查看单节点详情、refs 与联想边
python step.py --root ~/.memory-anywhere --check          # 只读完整性与断链体检
python step.py --root ~/.memory-anywhere --archive n-0012 # 一步作废/归档误记或过期节点
python step.py --root ~/.memory-anywhere --print-config   # 按当前机器绝对路径打印可复制的 MCP 配置
python step.py --root ~/.memory-anywhere --stats          # 全景统计（召回/接力棒/refs/摘要/结构健康）
python step.py --root ~/.memory-anywhere --repair-refs    # 预演拆分粘连 refs 与重映射/清理失效路径
python step.py --root ~/.memory-anywhere --explain-query "主题词 具体词"  # 解释查询打分与最终选择
python step.py --root ~/.memory-anywhere --tidy           # 只读整理报告（含摘要过长/偏短体检）
python step.py --root ~/.memory-anywhere --tidy --apply   # 备份后归档沉寂叶子与修剪弱联想
python step.py --root ~/.memory-anywhere --tidy undo      # 一键回滚到最近备份
```

### 5. 数据目录与备份

```text
<DATA_DIR>/                    # 建议 ~/.memory-anywhere（放在 git 仓库外）
├─ memory/
│  ├─ tree.json                # 主数据（原子写入）
│  ├─ TREE.md                  # 同步渲染的人类可读大纲
│  ├─ events.jsonl             # 事件/召回/接力棒日志（超 512KB 自动轮转）
│  ├─ revisions/<id>.jsonl     # 节点改动前快照
│  ├─ backup/tree-*.json       # tidy --apply 自动备份（保留最近 10 份）
│  └─ .lock                    # 跨进程文件锁
└─ work/notes/<id>.md          # 追加超 300 字时溢出的详细笔记（正文兜底可搜）
```

**备份 / 迁移**：整个 `<DATA_DIR>` 自包含，直接复制即可换机器或备份；`--tidy --apply` 前会自动生成备份，`--tidy undo` 可回滚最近一份。文件锁只在同一台机器 / 同一文件系统内串行化，多机同步请手动拷贝数据目录。

---

## 接入任意 AI 客户端（MCP 或 CLI，可混用）

CLI 与 MCP 共用同一把跨平台文件锁，可在多个客户端和子代理间自由混用。

### 方式 A：MCP 接入（推荐 Claude Desktop / Cursor / Antigravity / Windsurf / ZCode / Cline）

提供 3 个工具（`memory_step`、`memory_show`、`memory_view`，后两者带 MCP `readOnlyHint` annotations，支持该规范的客户端可免权限确认）。stdio 服务同时兼容 legacy `initialize` 握手与 **MCP 2026-07-28 无会话协议**，并在 initialize / discover 结果中附带精简 `instructions`（支持该机制的客户端无需手写全局提示词，全局提示词仍作后备）。

**一行生成当前机器可直接粘贴的配置**（含 Claude Code / 通用 `mcpServers` / ZCode / DSH；不改本机文件，加 `--lang zh|en` 可锁定语言）：

```bash
python step.py --root ~/.memory-anywhere --print-config
```

**Claude Code 一行接入（加 `--scope user` 让跨项目记忆全局生效）：**

```bash
claude mcp add --scope user memory-anywhere -- python -B "/abs/path/to/memory-anywhere/mcp_server.py" --root "/abs/path/to/.memory-anywhere"
```

然后将 [GLOBAL_PROMPT.md](GLOBAL_PROMPT.md) 中的 5 条规则追加到 `~/.claude/CLAUDE.md`（可选：把 [skills/memory-anywhere/SKILL.md](skills/memory-anywhere/SKILL.md) 复制到 `~/.claude/skills/memory-anywhere/SKILL.md`）。

**通用 MCP 客户端（Claude Desktop / Cursor / Windsurf / Cline 等）：**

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

**客户端专属：**
- **Antigravity**：在 **Settings → MCP 管理器**中粘贴上面的 JSON；或复制 [integrations/antigravity-plugin/](integrations/antigravity-plugin/) 到 `~/.gemini/config/plugins/memory-anywhere/`（MCP + 规则一步到位；lazy 加载下服务名为 `memory-anywhere_memory-anywhere`）。
- **ZCode / DeepSeek Harness (`dsh`)**：直接运行 `--print-config` 获取对应结构（ZCode 为 `~/.zcode/cli/config.json` 里的 `mcp.servers`，DSH 为 `cordis.patch.yml`）。DSH 也可在 **Settings → MCP 管理器**按 stdio 添加，或复制 [integrations/dsh-bundle/](integrations/dsh-bundle/) 并替换占位路径（不要直接编辑 profile 的 `cordis.yml`；建议用 PATH 中的 `python` 并设 `failOnStartupError: true`）。

> **安全与避坑**：务必显式通过 `--root` 或环境变量 `MEMORY_ANYWHERE_ROOT` 把数据目录放在代码目录之外（工具参数刻意不暴露 `root` 以防提示注入改写目录）；不要把数据目录放进 `~/.zcode/cli/memories`（两边均使用 `memory/` 子目录名会冲突）；在受限写入沙箱（如 DSH 默认 `workspace-write` 会话）中，写入请走 MCP `memory_step`，只读 CLI 命令（`--check` / `--view` / `--show` / 纯检索）会自动无锁只读降级。

### 方式 B：CLI 接入（适合所有带终端的客户端）

把 [GLOBAL_PROMPT.md](GLOBAL_PROMPT.md) 中的 **5 条规则**追加到客户端的全局规则文件（`~/.claude/CLAUDE.md`、`~/.dsh/AGENTS.md`、`~/.zcode/AGENTS.md`、`~/.gemini/GEMINI.md`、`~/.qwenworkcn/awareness/main/AGENTS.md`、`~/.codebuddy/rules/`、Cursor User Rules 等），或安装 [skills/memory-anywhere/SKILL.md](skills/memory-anywhere/SKILL.md)（DSH 放 `~/.dsh/skills/memory-anywhere/SKILL.md`；OpenCode 等放 `~/.agents/skills/memory-anywhere/SKILL.md`）。

---

## `step` 步进工作流与原理

### 1. 双动作接力循环

`step.py`（及 MCP `memory_step`）不再依赖“等收尾再总结”，而是收敛为两个极简原子动作：**新话题带 `query`（查）**、**每过一个里程碑（确认结论、阶段验证通过、切子任务或收尾前）当轮检视并步进**——仅产出跨项目可复用结论时写 `note` + `refs`，无新结论可仅传 `used` 和/或 `query`（不凑进度日志）；存档与切题同轮撞上时合为一次调用。

```mermaid
flowchart TD
    Start(["开场 / 新窗口"]) --> Recall["① 仅检索（Recall）<br/>query='主题词 具体词'"]
    Recall --> Work["执行任务"]

    Work -->|"无新经验 · 同题/闲聊"| Work
    Work -->|"无新经验 · 换话题"| Recall
    Work -->|"有里程碑 · 换话题"| Relay["③ 存档 + 查下一步（Relay）<br/>note + refs + used + query"]
    Work -->|"有里程碑 · 同题"| Save["② 仅存档（Checkpoint）<br/>note + refs + used"]

    Save --> Work
    Save -->|"收尾 / 换新窗口"| End(["结束本会话"])
    Relay --> Work
```

### 2. 单次调用内部流水线（原子加锁）

每次调用 `step` / `memory_step` 在同一把锁内按顺序完成：

1. **加锁与只读降级**：获取可重入跨平台文件锁（Windows `msvcrt` / POSIX `fcntl` + 线程锁）；受限沙箱无写权限时，纯检索自动降级为无锁只读。
2. **写入结算（传 `note` 或 `used`）**：解析 `标题：摘要 [词1,词2]`（`n-xxxx` 替换、`补充：` / `+` 追加，自动跟随 `merged_into`）；自动挂父防链表化（树深 ≤3 层，可用 `-p` 改挂）；追加超 `300` 字时旧摘要溢出到 `work/notes/<id>.md` 并挂为 `ref`；更新热分（新节点 `+3`、`used` 加分、直接父节点 `+1`）与共现连边，按真实时间累积 6h 衰减（跨自然日至少一步、单次最多 6 步），原子写盘 `memory/tree.json` 并渲染 `memory/TREE.md`；`valid_until` 仅标注过期、从不自动删除。
3. **三区检索与接力棒签发**：传 `query` 时按多角度切词、融合元数据与 `refs` 本地正文兜底，返回 **≤3 核心 + 1 跨枝联想或冷枝打捞**；校验并签发无状态 `baton`（v3，含可选的上一轮展示 ID 段；盐值混入 `root_uid` / `root.created` / `tidy_ver`，整理或换树后旧棒自动失效），正常静默推进（每 6 步附 1 行周期提醒），掉棒、失效或跨日按需注入 `校准:` / `刷新:`，末尾附 `下一步:` 与按需 `建议整理:`。

### 3. 无状态接力令牌（零 Hook 防漂移机制）

长对话会触发 **Lost-in-the-Middle（中间信息注意力衰减）**：开场规则被代码和日志稀释后，模型开始漏调记忆、写流水账或沿用过期上下文。Memory Anywhere **不依赖 Hook、不落盘 session 文件**，靠各窗口上下文自行托管的紧凑自校验接力棒防漂移：

```text
s<步数>.<36进制分钟>[.<上轮展示ID>].<4位校验码>
# 例：s2.1k9f.a4c2（未展示节点） / s2.xbew.1.b007（上轮展示了 n-0001）
```

- **`s<步数>`**：连续接力计数（`s1` → `s2` → …）；服务端无状态，多窗口与子代理互不覆盖。
- **`<36进制分钟>`**：以 `2024-01-01 UTC` 为起点的分钟时间戳，用于检测长时间静默或跨日。
- **`<上轮展示ID>`**（可选）：上轮召回展示过的节点编号（紧凑写法，如 `1` 或 `1-4-12`），供下一轮对近分结果做软折扣；无展示节点时省略。
- **`<4位校验码>`**：混入 `root_uid`、`root.created` 与 `tidy_ver` 的 SHA-256 截断签名，防抄错/胡编，并在整理、`undo` 或换树后自动让旧令牌失效。

**分级 Fail-Open 纠偏策略**（永不阻断读写，仅在工具返回值末尾按需注入提醒）：

| 状态 | 触发条件 | 纠偏动作 |
| :--- | :--- | :--- |
| **正常推进（`ok`）** | 验签通过且非周期步 | 静默输出极简 1 行 `下一步:`（含新 `baton`） |
| **周期提醒（`remind`）** | 每连续接力 6 步（`s6`、`s12`…） | 附 1 行 `周期提醒(s6):`，对抗长对话规则稀释 |
| **超时/跨日（`stale`）** | 间隔 ≥ 60 分钟或跨自然日 | 输出 `刷新:`（提醒先核对磁盘最新文件）并重置 `s1` |
| **掉棒/失效（`calibrate`）** | 写入漏传、篡改或 `tidy_ver` 变更 | 输出 2 行 `校准:`（重申 5 类边界与反流水账）并重置 `s1` |

配合 **`merged_into` 自动跟随**，旧窗口里的已被合并节点 ID 会自动重定向到存活目标节点。

### 4. 长会话换窗接力指南（为什么新窗口经验质量更高）

跑了 30–50 轮的长会话堆满过期报错与旧代码，模型容易忘规则、记混旧实现。**新开干净窗口接力质量更高**：新会话零噪音，用 `memory_step` 捞回硬结论，再按 `refs` 读磁盘最新正本，更稳也更省 Token。中途换窗可按两步交接：

1. **写交接清单并存档**：把「已完成 / 未完成 / 关键文件路径 / 已确认坑点」写进项目 `TODO.md` 或 `work/notes/handoff.md`，并调用 `memory_step(note="...", refs=["交接清单路径"])` 落盘。
2. **新开窗口，首句带具体项目/任务关键词**（无需手写 `memory_step`，带上关键词会自动触发开场检索，避免只发「继续」）：
   ```text
   继续推进 <项目名/任务关键词>：先核对交接清单和最新代码，然后接着完成下一项未完成任务。
   ```

### 5. 检索与树形联想算法

`step.py`、`tree.py query` 与 `--explain-query` 共用同一套零依赖评分公式：

```text
final(u) = relevance(u) × prior(u) × novelty(u)
```

> 术语：**三区检索** = 核心主枝 + 2 跳联想扩散 + 冷枝打捞；**核心门槛** = 未经 IDF 缩放的原始匹配分达标；**补充位** = 3 条核心之外多返回的 1 条跨枝联想或冷枝。

- **分字段匹配 + IDF + 正文兜底**：查询切成多角度，按标题 `+4.0`、关键词（相等 `+3.5` / 有效子串 `+2.0`）、摘要 `+2.0` 和词袋兜底打分（英文强制词边界避免 `AI` 命中 `Email`；中文要求 ≥2 个 bigram 且覆盖 ≥ 一半查询词）。节点 ≥6 的多词查询乘平滑 BM25-IDF（钳位 `[0.7, 1.3]`，仅按命中角度归一化）；核心门槛仍按原始分判定。仅当某角度全树最高分 `<3.0` 时扫描 `refs` 本地文件（按 `(path, mtime, size)` 缓存），只给指针加分、不回传正文；全大写缩写（`CAN`/`PWM`）正文按大小写匹配。
- **树形软继承与子胜父让位**：子节点元数据达核心门槛且覆盖至少一半角度时，才以 `0.5 × 0.7^depth` 继承祖先未覆盖角度（取均值、封顶 `0.5 ×` 自身分，不再沿联想图传播）。冷门叶子（如 `TMCU2.5 > CAN 500ms`）因此能在 `"TMCU2.5 CAN"` 上压过热门父节点，纯查 `"TMCU2.5"` 仍返回父总览；后代入选核心位时其达标祖先让位，仅在父节点不在结果时附截断的 `[父标题]` 面包屑。
- **度数阻尼 2 跳联想图**：跨枝近邻 `+0.75`、共现边 `+1/(n-1)` 与手工边 `3.0` 构成无向加权图；相关度最多传播 2 跳 `0.35 × (1/√max(1, deg/2)) × w/(w+2)`，对高连接 Hub 做度数阻尼并禁止第 2 跳原路回弹。
- **有界先验、轮换与选位**：热度仅作 `prior ∈ [1.0, 1.3]` 的 tie-breaker；接力棒 v3 无状态携带上轮展示 ID 并施加 `0.55` 软折扣，近分自动轮换。返回 **3 核心 + 1 补充位**（剩余最高分若来自不同一级主干且达其 `60%` 优先跨枝），零命中列出最接近标题；可用 `python step.py --explain-query "..."` 查看完整打分拆解（含 IDF 与 `inh=` 继承分）。

---

## 实测性能

基于纯 Python 3.12.10 标准库（Windows，单 JSON 文件，无外部扩展，当前 **3 核心 + 1 补充位**引擎含 IDF、树形软继承与度数阻尼）：

| 节点规模 | `tree.json` | 读树 | 检索 | 完整 `step`（结算+检索） | `tidy`（精确查重+全树巡检） |
|---:|---:|---:|---:|---:|---:|
| 120 节点 | 86 KB | 1.4 ms | 3.0 ms | 20.9 ms | 2.3 ms |
| 1,000 节点 | 715 KB | 7.3 ms | 26.4 ms | 88.3 ms | 17.8 ms |
| 3,000 节点 | 2.09 MB | 20.7 ms | 83.2 ms | 270.4 ms | 62.3 ms |

> `tidy.py` 采用精确前缀过滤倒排索引做 Jaccard 查重（结果与全对扫描数学等价，500–3,000 节点提速 14–100 倍）。

### 真实多项目检索与联想实测

> **可复现性说明**：以下生产数据来自作者真实多项目工程记忆树；仓库同时提供确定性、零依赖的检索回归门禁 `python -B bench/run_bench.py --check`（CI 每次提交自动执行）。

**真实工程记忆树（702 轮、256 活跃节点、1,282 条事件、297 次查询）** + **41-case 确定性 CI 回归**：

| 实测指标 | 结果 |
|---|---:|
| 生产环境核心命中率（297 次真实查询 / 256 活跃节点） | **96.3%**（平均展示 **3.85** 条） |
| 确定性 CI 回归门禁（`bench/run_bench.py --check`，41 正例 + 5 负例） | 核心命中 **100.0%** · **MRR 0.988** · 负例误召 **0**（**1.4 ms**/次） |
| 离线回放多样性（118 节点 / 325 轮审计，3 核心 + 1 补充位） | 核心召回 **97.4%** · 补充位去重 **54** 节点 · 单一 Hub 最高占比 **6.1%** |
| 达标父节点漏进补充位 | **0 次**（校准前为 13 次） |
| 单次检索平均输出体量（3 核心 + 1 补充位） | **~250–500 tokens**（指针卡片，绝不倒灌日志） |

---

## 适用边界

- **最擅长**：跨项目、跨客户端复用的高密度经验——**排错根因、用户喜好/习惯与硬约束、总结出的规律与决策经验、环境/配置变更、路径与接口契约**（≤3,000–5,000 个指针节点体验流畅）。
- **刻意不做**：零依赖不引入向量模型，**不做零字面重合的跨语种纯语义召回**（如仅搜「登录失效」召不回只写 `OAuth token expired` 的节点）；建议查询时给 2–4 个具体角度词（如 `"OAuth token 登录失效"`）。
- **时效结论与历史**：可选 `valid_until` 标记会过期的环境/配置事实（过期只在召回时标注警示，不会被静默信任或删除）；替换摘要或合并节点时，改动前快照追加到 `memory/revisions/<id>.jsonl`（可通过 `show` 查看历史）。

---

## 常见问题（FAQ）

- **多个客户端 / 子代理同时写会冲突吗？** 同一台机器上共用一把跨平台可重入文件锁，写入按序排队；只读命令在写权限受限时会自动降级为无锁只读。多机之间不提供同步服务，直接拷贝数据目录即可。
- **为什么搜不到某条记忆？** 检索是零依赖词法匹配 + 联想，不做跨语种向量召回。查询时给 2–4 个具体角度词（专有名词/缩写保大写，如 `"OAuth token 登录失效"`），避开「排查」「问题」这类泛词；用 `--explain-query "..."` 可看每个词命中与否及打分拆解。
- **沙箱里无法写入？** 受限写入环境（如 DSH `workspace-write`）中请用 MCP `memory_step` 存档；只读 CLI 命令（`--check` / `--view` / `--show` / 纯检索）会自动走无锁只读。

---

## 目录结构

- `step.py` — 统一 CLI 步进器（单次加锁结算 + 检索、热分/衰减、溢出保护、体检）
- `mcp_server.py` — 零依赖 stdio JSON-RPC 2.0 MCP 服务（`memory_step`、`memory_show`、`memory_view`）
- `tree.py` — 核心记忆树引擎（三区检索、分词缓存、防链表化挂载、跨平台文件锁、`TREE.md` 渲染）
- `tidy.py` — 维护工具套件（精确前缀过滤查重、挂错/过深链/宽枝/膨胀巡检、`move`/`group`/`merge`/`--apply`/`undo`）
- `GLOBAL_PROMPT.md` / `RULES.md` / `skills/memory-anywhere/SKILL.md` — 5 条规则全局提示词、核心规则与技能文件
- `integrations/antigravity-plugin/` — 开箱即用的 Antigravity 插件模板（`plugin.json`、`mcp_config.json`、`rules/AGENTS.md`）
- `integrations/dsh-bundle/` — 待填路径的 DeepSeek Harness（`dsh`）配置 bundle 模板（`cordis.patch.yml`、`package.json`、文案/说明）
- `bench/run_bench.py` — 确定性合成检索回归门禁（CI）
- `CHANGELOG.md` — 版本更新日志

## 参与贡献

欢迎提 Issue / PR。提交前请跑与 CI 相同的自检：`python -B tree.py --self-check`、`step.py --self-check`、`tidy.py --self-check`、`mcp_server.py --self-check`，以及 `python -B bench/run_bench.py --check`；版本记录见 [CHANGELOG.md](CHANGELOG.md)。

## License

[MIT + No Capture License (MITNC-1.1)](LICENSE) — 源码可用协议（`LicenseRef-MITNC-1.1`，非 OSI 开源许可证）。
