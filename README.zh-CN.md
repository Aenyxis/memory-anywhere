# Memory Anywhere

**零依赖、指针优先的跨客户端 AI 记忆树 —— 只要有终端或 MCP，在任何 AI 客户端里都能共用同一棵本地记忆树。**

[English](README.md) | [简体中文](README.zh-CN.md)

[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](#快速上手)
[![Dependencies: Zero](https://img.shields.io/badge/dependencies-zero%20(stdlib)-brightgreen.svg)](#为什么做-memory-anywhere)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

> **纯 Python 3 标准库、零第三方依赖、零客户端 Hook**，不 `pip install`、不起向量库、不调 Embedding API。  
> **已实测客户端**：**Claude Code、DeepSeek Harness (`dsh`)、Antigravity、千问 QwenWork、WorkBuddy、Gemini CLI**。  
> **理论兼容（作者尚未逐一实测）**：Claude Desktop、Cursor、Codex、Windsurf、Cline、ZCode 及任意支持终端或标准 stdio MCP 的 AI 客户端——如接入遇到问题或有更好的客户端专属配置方式，欢迎提 Issue / PR 同步更新！

> [!IMPORTANT]
> **使用定位：这不是进度条，也不是流水账本** — Memory Anywhere 是用来总结和沉淀**跨项目可复用的通用经验**的（踩坑根因、用户偏好与硬约束、规律与架构决策、环境配置、路径契约）。**请不要用来记任务进度、打卡清单或“今天干了什么”的流水账**——进度可以直接从代码仓库与 git 记录里看出来；只存经得起复用的结论，记忆树才能长期保持高信噪比、越用越准。

---

## 为什么做 Memory Anywhere？

现有 AI 记忆方案大多落在三个坑里：① 往上下文硬塞数千 Token 原始对话日志；② 绑死单个客户端的 Hook 机制，换工具就废；③ 需要配向量库、SQLite 二进制扩展或云服务。

| 方案类型 | 依赖要求 | 存什么 | 召回成本与机制 | 跨客户端成本 |
|---|---|---|---|---|
| **MemTree（论文实现）** | LLM + Embedding API | 生成摘要 + 向量 | 每次读写都要调外部模型 | 高（API Key 与管线） |
| **原文存档库（如 mnemotree）** | SQLite + FTS5 + `sqlite-vec` | 原始对话全文 | 单次塞入最高 ~8k tokens 原文 | 中（需二进制扩展） |
| **Git / Hook 记忆（如 memoir）** | SDK + 客户端 Hook | 分仓事实 + 分支历史 | Hook 注入 + 语义合并冲突 | 高（绑客户端/分仓割裂） |
| **扁平 MCP 图谱 / Mem0** | 向量库 / 云服务或扁平 JSONL | 三元组或文本块 | 暴露 8–15 个 CRUD 工具，图谱易膨胀 | 中–高 |
| **Memory Anywhere** | **纯 Python 3 标准库（零依赖）** | **指针卡片（1–2 句结论 + 文件/URL 指针）** | **单次调用（`step` / `memory_step`），≤4 条（~200–500 tokens）** | **零 Hook，随处可用** |

### 核心设计特点

1. **指针优先，极低 Token 税（~200–500 Tokens/次）**  
   节点只存 `标题 + 关键词 + 1–2 句结论 + refs 指针`，详录正文留在项目目录或 `work/`。使用「补充」追加超过 300 字时，旧摘要会自动移入 `work/notes/<id>.md` 并挂为 `ref`（仍可被正文兜底搜到），彻底防止摘要膨胀成大段日志。
2. **零 Hook、单命令自举步进 + 无状态接力棒（`baton`）**  
   彻底告别各客户端五花八门且拖慢工具调用的 Hook。用一次调用（`step.py` 或 MCP `memory_step`）原子完成 **存档本轮结论 → 链路加分 → 共现连边 → 检索下一步**，返回值末尾自带状态感知的 1 行 `下一步:` 提示与 3 段无状态接力棒（`s<步数>.<时间>.<4位校验码>`）——正常连续推进静默不打扰（每 6 步附 1 行周期提醒），写入时掉棒、篡改、隔夜超时或树刚整理过会自动注入精简规则校准（新窗口首次纯检索不带棒时静默签发 `s1`），全局提示词只需 **5 条规则**。
3. **树形归类 + 跨枝联想反回音室（3 核心 + 1 跨枝/冷枝）**  
   树位置只表达**主题归属**（自动挂载防链表化：深层叶子改挂兄弟、最深 3 层，支持 `-p` 随时改挂）；热分只负责**排序**（仅回传直接父节点 `+1` + 按真实经过时间累积的 6h 衰减）。每次检索返回 **≤3 核心**（元数据 + 本地 `refs` 正文兜底）+ **1 跨枝联想或冷枝打捞**，主动唤醒跨项目的隐性关联。
4. **多会话并发安全、人类可读、自维护**  
   跨平台可重入文件锁（Windows `msvcrt` / POSIX `fcntl` + 线程锁）保护读写；每次落盘同步生成可读大纲 `memory/TREE.md`；内置 `tidy.py` 巡检重复、挂错、宽枝、过深链、摘要过时与关键词膨胀，支持自动备份和一键 `undo`。
5. **推荐按阶段多开新窗口接力（防止长会话注意力丢失）**  
   对话一长，模型注意力必然被历史噪音稀释，不仅费 Token，还容易忘掉开头规则或出现幻觉。Memory Anywhere 刻意提倡 **“干完一个里程碑就新开干净窗口”** 的工作流：每完成一个关键阶段就即刻写入核心结论与 `refs` 文件指针，新窗口开场用 `step` / `memory_step` 一键捞回结论并按指针读最新正本，用满格注意力无缝续接。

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
> **输出语言（`--lang`）**：CLI 与 MCP 回显均支持中英双语（`auto` | `zh` | `en`），默认 `auto` 自动跟随当前对话语言；安装配置时可通过 `--lang zh` / `--lang en`（`--print-config` 会把这些参数带进打印出的配置，但不会修改任何本机文件）或环境变量 `MEMORY_ANYWHERE_LANG` 锁定语言。

### 2. 日常 CLI 用法（全在一个 `step.py` 里）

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

### 3. 低频维护命令

```bash
python step.py --root ~/.memory-anywhere --view           # 树冠工作台（待办/热榜/整理提示）
python step.py --root ~/.memory-anywhere --show n-0001    # 查看单节点详情、refs 与联想边
python step.py --root ~/.memory-anywhere --check          # 只读完整性与断链体检
python step.py --root ~/.memory-anywhere --archive n-0012 # 一步作废/归档误记或过期节点
python step.py --root ~/.memory-anywhere --print-config   # 按当前机器绝对路径打印可复制的 MCP 配置
python step.py --root ~/.memory-anywhere --stats          # 事件/召回/接力棒统计
python step.py --root ~/.memory-anywhere --explain-query "主题词 具体词"  # 解释查询打分与最终选择
python step.py --root ~/.memory-anywhere --tidy           # 只读整理报告（出现 建议整理 时再跑）
python step.py --root ~/.memory-anywhere --tidy --apply   # 备份后归档沉寂叶子与修剪弱联想
python step.py --root ~/.memory-anywhere --tidy undo      # 一键回滚到最近备份
```

---

## 接入任意 AI 客户端（MCP 或 CLI 二选一）

CLI 与 MCP 共用同一把跨平台文件锁，可在多个客户端和子代理间自由混用。

### 方式 A：MCP 接入（推荐 Claude Desktop / Cursor / Antigravity / Windsurf / ZCode / Cline）

提供 3 个工具，并内置标准 MCP `annotations`（`memory_show` / `memory_view` 标为 `readOnlyHint: true`，支持该规范的客户端可免弹权限确认）：`memory_step`（结算+检索）、`memory_show`（单节点详情）、`memory_view`（树冠工作台/体检）。

stdio 服务同时兼容 **legacy `initialize` 握手** 与 **MCP 2026-07-28 无会话协议**（`server/discover`、每请求 `_meta` 协议版本、`resultType`/缓存提示）；initialize 与 discover 结果都会带上精简 server `instructions`，支持该机制的客户端无需手工安装全局提示词（全局提示词仍作为后备）。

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

然后将 [GLOBAL_PROMPT.md](GLOBAL_PROMPT.md) 中的 5 条规则追加到 `~/.claude/CLAUDE.md`（可选：把 [skills/memory-anywhere/SKILL.md](skills/memory-anywhere/SKILL.md) 复制到 `~/.claude/skills/memory-anywhere/SKILL.md`）。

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

**ZCode 专用写法（`~/.zcode/cli/config.json`）：**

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

也可直接复制 [integrations/dsh-bundle/](integrations/dsh-bundle/) 这份待填路径的 bundle，把 `<MEMORY_ANYWHERE_DIR>` / `<DATA_DIR>` 替换成本机路径（含 `package.json`、`cordis.patch.yml`、多语言文案、说明与图标）。

> **安全与避坑**：务必显式通过 `--root` 或环境变量 `MEMORY_ANYWHERE_ROOT` 把数据目录放在代码目录之外，工具参数刻意不暴露 `root` 以防提示注入改写目录；不要把数据目录放进 `~/.zcode/cli/memories`（两边均使用 `memory/` 子目录名会冲突）；在受限写入沙箱（如 DSH 默认 `workspace-write` 会话）中，写入请走 MCP `memory_step`，只读 CLI 命令（`--check` / `--view` / `--show` / 纯检索）会自动无锁只读降级。

### 方式 B：CLI 接入（适合所有带终端的客户端）

把 [GLOBAL_PROMPT.md](GLOBAL_PROMPT.md) 中的 **5 条规则**追加到对应客户端的全局规则（`~/.claude/CLAUDE.md`、`$DSH_HOME/AGENTS.md` / `~/.dsh/AGENTS.md`、`~/.zcode/AGENTS.md`、`~/.gemini/GEMINI.md`、`~/.qwenworkcn/awareness/main/AGENTS.md`、`~/.codebuddy/rules/`、Cursor User Rules 等），或直接安装 [skills/memory-anywhere/SKILL.md](skills/memory-anywhere/SKILL.md)（DeepSeek Harness 放入 `~/.dsh/skills/memory-anywhere/SKILL.md`；OpenCode 等兼容客户端放入 `~/.agents/skills/memory-anywhere/SKILL.md`）。

---

## `step` 步进工作流与原理

### 1. 双动作接力循环

`step.py`（及 MCP `memory_step`）不再依赖“等收尾再总结”，而是收敛为两个极简原子动作：**新话题带 `query`（查）**、**每过一个里程碑当轮带 `note`（存档）**；两者同轮撞上时合为一次调用。

```mermaid
flowchart TD
    Start(["开场 / 新窗口"]) --> Recall["① 仅检索（Recall）<br/>query='主题词 具体词'"]
    Recall --> Work["执行任务"]
    Work --> Next{"本轮结束时状态？"}

    Next -.->|"无新经验 · 同题追问/闲聊"| Work
    Next -->|"无新经验 · 切新话题"| Recall
    Next ==>|"有里程碑 · 暂不切题"| Save["② 仅存档（Checkpoint）<br/>note + refs + used"]
    Next ==>|"有里程碑 · 切下个话题"| Both["③ 存档 + 查下一步（Relay）<br/>note + refs + used + query"]

    Save --> EndOrCont{"继续还是换窗？"}
    EndOrCont -.->|"继续当前任务"| Work
    EndOrCont -->|"收尾 / 换新窗口接力"| End(["结束本会话"])

    Both ==>|"带着新记忆进入下个任务"| Work
```

### 2. 单次调用内部流水线（原子加锁）

每次调用 `step` / `memory_step` 在同一把锁内按顺序完成：

1. **跨平台锁与只读降级**：获取可重入文件锁（Windows `msvcrt` / POSIX `fcntl` + 线程锁）；若在受限沙箱里无写权限，纯检索自动降级为无锁只读。
2. **写入结算阶段（传入 `note` 或 `used`）**：
   - 解析 `标题：摘要 [词1,词2]`（或按 `n-xxxx` 替换 / `补充：` 追加更新旧节点；若旧节点已在整理中并入新节点，自动沿 `merged_into` 跟随）。
   - 防链表化自动挂父（树深上限 3 层，深层叶子改挂兄弟；挂错可随时用 `-p` 改挂）。
   - 摘要追加超过 `300` 字时，自动把旧摘要溢出到 `work/notes/<id>.md` 并挂为 `ref`，保持主树轻量。
   - 执行热分更新（新节点 `+3`、用到的旧节点加分、仅直接父节点 `+1`）、建立共现连边（`links`）、按真实时间累积衰减（每满 6h 一步，跨自然日至少一步，单次提交最多 30 步），最后原子写盘 `memory/tree.json` 并渲染可读大纲 `memory/TREE.md`。可用可选 `valid_until` 标记有时效的节点；过期只在召回中标注，从不自动删除。
3. **三区检索与无状态接力棒签发**：
   - 传入 `query` 时切分多角度关键词，融合元数据与 `refs` 本地正文兜底打分，返回 **≤3 核心 + 1 跨枝联想或冷枝打捞**。
   - 校验并签发 3 段无状态接力棒（`-b` / `baton`，零额外本地文件，天然支持多窗口与子代理并发；盐值混入 `root_uid`、`root.created` 与 `tidy_ver`，整理或换树后旧窗口老棒自动失效刷新）：正常接力静默递增（每 6 步附 1 行 `周期提醒(s6):`）；写入掉棒、无效或跨日超时按需注入 `校准:` 或 `刷新:`（纯查询首次不带棒时静默签发 `s1`），末尾附状态感知的 `下一步:` 提示与按需 `建议整理:`。

### 3. 无状态接力令牌（零 Hook 防漂移机制）

长对话中模型容易触发 **Lost-in-the-Middle（中间信息注意力衰减）**——开场规则被大量代码和日志稀释后，开始漏调记忆、写流水账或沿用过期上下文。Memory Anywhere **不依赖客户端 Hook、不落盘任何 session 文件**，通过一枚由各窗口上下文自行托管的 **3 段自校验无状态接力棒**完成防漂移：

```text
s<步数>.<36进制分钟>.<4位校验码>    # 例：s2.1k9f.a4c2（仅 ~12 字符，约 2–3 Token）
```

- **`s<步数>`**：连续接力计数（`s1` → `s2` → …）。服务端完全无状态，多窗口与子代理各自携带自己的令牌，天然隔离、互不覆盖。
- **`<36进制分钟>`**：以 `2024-01-01 UTC` 为起点的分钟级时间戳，用于检测长时间静默或跨自然日。
- **`<4位校验码>`**：混入 `root_uid`、`root.created` 与 `tidy_ver` 盐值的 SHA-256 截断签名——既防模型抄错/胡编，也能在 `tidy.py` 整理、`undo` 回滚或换树/换数据根后自动让旧窗口的老令牌失效。

**分级 Fail-Open 纠偏策略**（永不阻断正常读写，仅在工具返回值末尾——即大模型注意力最强的位置——按需注入不同强度的提醒）：

| 状态 | 触发条件 | 纠偏动作 |
| :--- | :--- | :--- |
| **正常推进（`ok`）** | 验签通过且非周期步 | 静默输出极简 1 行 `下一步:`（含新 `baton`） |
| **周期提醒（`remind`）** | 每连续接力 6 步（`s6`、`s12`…） | 附 1 行 `周期提醒(s6):`，对抗长对话规则稀释 |
| **超时/跨日（`stale`）** | 间隔 ≥ 60 分钟或跨自然日 | 输出 `刷新:`（提醒先核对磁盘最新文件）并重置 `s1` |
| **掉棒/失效（`calibrate`）** | 写入漏传、篡改或 `tidy_ver` 变更 | 输出 2 行 `校准:`（重申 5 类边界与反流水账）并重置 `s1` |

配合 **`merged_into` 自动跟随**，即使旧窗口里还记着整理前被合并掉的老节点 ID，后续更新、`used` 加分与挂父也会自动重定向到存活目标节点，不丢数据、不报错。

### 4. 长会话换窗接力指南（为什么新窗口经验质量更高）

跑了 30–50 轮的长会话里，上下文堆满了过期报错和反复试错的旧代码，模型不仅容易忘掉开头规则，还常把改过几版的旧实现记混。**新开干净窗口接力反而质量更高**：新会话零噪音、注意力 100% 满格，通过 `memory_step` 精准捞回 1–2 句硬结论，再按 `refs` 直接读取磁盘最新正本，决策更稳、更省 Token。

如果任务做到一半上下文过长、需要中途换窗且不想丢中间进度，按两步交接即可：

1. **写一份交接清单并存档**：在当前窗口让 AI 把「已完成 / 未完成 / 关键文件路径 / 已确认坑点」写入项目 `TODO.md` 或 `work/notes/handoff.md`，并调用 `memory_step(note="...", refs=["交接清单路径"])` 落盘。
2. **新开窗口，首句带上具体项目/任务关键词即可**（无需手写 `memory_step`，带上关键词就会自动触发开场检索，只要避免只发「继续」两个字）：
   ```text
   继续推进 <项目名/任务关键词>：先核对交接清单和最新代码，然后接着完成下一项未完成任务。
   ```

### 5. 检索与树形联想算法

`step.py`、`tree.py query` 与 `--explain-query` 共用同一套零依赖评分公式：

```text
final(u) = relevance(u) × prior(u) × novelty(u)
```

1. **分字段词法匹配 + 多词轻量 IDF + 正文兜底**：查询词切分为多角度，依次按标题（`+4.0`）、关键词（完全相等 `+3.5` / 有效子串 `+2.0`）、摘要（`+2.0`）和词袋兜底打分（英文强制词边界，避免 `AI` 命中 `Email`、`build` 命中 `rebuild`；中文兜底要求 ≥2 个中文 bigram 且覆盖 ≥ 一半查询词）。节点数 `≥6` 的多词查询会自动乘以平滑 BM25-IDF 权重（钳位 `[0.7, 1.3]`，均值只按有命中的角度归一化，未命中角度不再拖低其他权重），让稀缺错误码/术语压过泛项目名；核心门槛仍按未经 IDF 缩放的原始匹配分判定。仅当某角度全树最高分 `<3.0` 时，才扫描 `refs` 指向的本地文本文件（按 `(path, mtime, size)` 进程内缓存），只给指针加分、永不回传正文；全大写 ASCII 缩写（如 `CAN`/`PWM`）在正文中按原大小写匹配。
2. **树形分类器（祖先软继承 + 子胜父让位 + 父面包屑）**：先全局匹配（避免硬剪枝漏掉只写细节词的叶子），再按树层级分析关系——仅当子节点元数据自身达核心门槛且覆盖至少一半查询角度时，才以 `0.5 × 0.7^depth` 软继承祖先未覆盖角度；继承值取未覆盖角度均值、封顶 `0.5 ×` 自身分，且不再沿联想图二次传播。这样冷门末端叶子（如 `TMCU2.5 > CAN 500ms`）在查 `"TMCU2.5 CAN"` 时仍能压过高热工程父节点，同时避免多角度下继承分随角度数线性放大、纯正文/弱兜底解锁继承；纯查 `"TMCU2.5"` 仍返回父总览。若末端后代已入选核心位，其达标的祖先自动让出核心/补充槽；仅在父节点本身不在结果中时，才以清理截断后的 `[父标题]` 短面包屑保留归属上下文。
3. **度数阻尼 2 跳联想图**：建节点跨枝近邻连线（`+0.75`）、同轮共用节点共现边（`+1/(n-1)`）与手工虫洞（`3.0`）组成无向加权图。相关度沿图传播最多 2 跳：`0.35 × (1/√max(1, deg/2)) × w/(w+2)`——对高连接数 Hub 做类 PPR 度数阻尼、并禁止第 2 跳原路回弹自激，让零字面重合的强关联经验也能浮出水面。
4. **有界热度先验、接力棒轮换与选位**：热度只做有界乘数先验（`prior ∈ [1.0, 1.3]`），只当近分 tie-breaker、永不跨级霸榜；接力棒 v3 在签名中无状态携带上轮展示 ID，次轮对其施加 `0.55` 软折扣，强匹配保位、近分自动轮换。日常返回 **3 核心 + 1 补充位**（剩余最高分若有不同一级主干且达其 `60%` 以上则优先跨枝），零命中时列出最接近标题引导改词；随时可用 `python step.py --explain-query "..."` 查看任意查询的完整打分拆解（含 IDF 权重与 `inh=` 继承分）。

---

## 实测性能（纯 Python 3.12.10 标准库，单 JSON 文件，当前 3+1 引擎含 IDF / 软继承 / 度数阻尼）

| 节点规模 | `tree.json` | 读树 | 检索 | 完整 `step`（结算+检索） | `tidy`（精确查重+全树巡检） |
|---:|---:|---:|---:|---:|---:|
| 120 节点 | 86 KB | 1.4 ms | 3.0 ms | 20.9 ms | 2.3 ms |
| 1,000 节点 | 715 KB | 7.3 ms | 26.4 ms | 88.3 ms | 17.8 ms |
| 3,000 节点 | 2.09 MB | 20.7 ms | 83.2 ms | 270.4 ms | 62.3 ms |

> `tidy.py` 采用精确前缀过滤倒排索引做 Jaccard 查重（结果与全对扫描数学等价，500–3,000 节点提速 14–100 倍）。

> **可复现性说明**：以下数字是作者真实多项目记忆树的历史实测，并非由仓库测试自动生成。仓库提供确定性、零依赖的检索回归门禁 `python -B bench/run_bench.py --check`（CI 也会运行）。

### 真实多项目检索与联想实测

基于多项目工程记忆树离线回放（**118 活跃节点、10 个主干、325 轮、649 条事件、115 次历史查询**，紧凑 **3 核心 + 1 补充位** 模式）：

| 实测指标 | 结果 |
|---|---:|
| 核心命中率（≥1 核心） | **97.4%**（112 / 115） |
| 平均检索耗时（含本地 `refs` 正文兜底） | **13.7 ms**（热缓存 13.5 ms） |
| 单次检索平均输出体量（3 核心 + 1 补充位） | **约 1,049 字符（~350–550 tokens）** |
| 补充位与当前查询直接相关占比 | **73.8%**（79 / 107） |
| 补充位去重节点多样性（反回音室） | **54 个** |
| 单一热门节点（Hub）最高占比（启用度数阻尼） | **6.1%**（7 / 115） |
| 补充位构成（同枝联想 / 跨枝联想 / 冷枝打捞） | **15 / 56 / 36**（含 2 次 2 跳联想） |
| 达标父节点漏进补充位 | **0 次**（校准前为 13 次） |
| 2–3 词规范查询抽测（同 118 节点工程树） | **Top-1 100.0%**（10 / 10） |
| 确定性回归门禁（`bench/run_bench.py --check`） | 核心命中 **100.0%**，**MRR 1.000**，负例误召 **0**（0.25 ms/次） |

---

## 适用边界

- **最擅长**：跨项目、跨客户端复用的高密度经验——**排错根因、用户喜好/习惯与硬约束、总结出的规律与决策经验、环境/配置变更、路径与接口契约**，**≤3,000–5,000 个指针节点**体验非常流畅。
- **刻意不做**：零依赖不引入向量模型，因此**不做零字面重合的跨语种纯语义召回**（如仅搜「登录失效」召不回只写 `OAuth token expired` 的节点），建议查询时给 2–4 个具体角度词（如 `"OAuth token 登录失效"`）。
- **只存经验，不记任务进度与流水账**：任务进度本身容易从代码仓库与文件状态识别，记忆树刻意**不记录任务进度和过程流水账**，只沉淀能跨会话/跨项目复用的硬经验与指针，长期保持高信噪比。
- **长会话防漂移（无状态接力棒）**：采用零 Hook 设计，每次调用 `step` / `memory_step` 都会签发 3 段无状态接力棒（`-b` / `baton`）并在末尾附带自包含的 `下一步:` 引导；正常长对话静默递增不打扰（每 6 步附 1 行周期提醒），写入掉棒、令牌失效、隔夜超时或树刚整理过会自动注入精简规则校准（纯查询首次不带棒时静默签发 `s1`）。如习惯超长会话且所用客户端支持 Hook，也可按需自配轻量提醒 Hook。
- **时效结论与历史**：可选 `valid_until` 标记会过期的环境/配置事实；过期节点会在召回时被标注警示，而不是被静默信任或删除。替换摘要或合并节点时，改动前快照会追加到 `memory/revisions/<id>.jsonl`（可通过 `show` 查看历史）。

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

## License

[MIT](LICENSE)
