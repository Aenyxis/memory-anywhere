#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tree.py —— Memory Anywhere 轻量指针记忆树核心引擎（纯 Python 标准库，跨客户端通用）。

核心设计:
  - 一棵无限深度的树承载全部功能: 对话记忆 / 任务待办(todo/doing) / 知识沉淀 / 外部参照;
  - 树只存「关键词 + 一句话摘要 + 文件/URL 链接(refs)」, 正文放 work/ 或项目目录;
  - 树位置只表达「主题归属」; 重要性(score)只决定排序与热榜, 不物理搬家;
  - 三区检索: 核心主枝(元数据→正文兜底) + 联想扩散(虫洞/共现两跳) + 冷枝(相关但冷 + 随机灵感);
  - 联想自动生长: add 时自动连跨枝近邻, close 时同轮共用节点自动共现连线; 整理交给 tidy.py。

常用命令:
  python tree.py view [--depth 3]
  python tree.py query "主题词,反面词,跨界词" [--core 5] [--cross 2] [--cold 2]
  python tree.py add --parent auto --title "标题" --kw "词1,词2" --summary "一句摘要" --ref "work/a.md"
  python tree.py update n-0001 --status done --add-ref "work/b.md"
  python tree.py show n-0001
  python tree.py --self-check
"""
import argparse
import contextlib
import datetime
import hashlib
import io
import json
import math
import os
import re
import shutil
import sys
import tempfile
import threading
import time

_THREAD_LOCK = threading.RLock()
_LOCK_DEPTH = {}

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.environ.get("MEMORY_ANYWHERE_ROOT") or os.environ.get("GEN5_ROOT") or HERE
VALID_LANGS = ("auto", "zh", "en")
DEFAULT_LANG = (os.environ.get("MEMORY_ANYWHERE_LANG") or "auto").strip().lower()
if DEFAULT_LANG not in VALID_LANGS:
    DEFAULT_LANG = "auto"

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_LATIN_RE = re.compile(r"[A-Za-z]")


def detect_text_lang(text):
    """根据文本内容检测语言：含中文字符返回 'zh'，含拉丁字母且无中文返回 'en'，否则 ''。"""
    if not text:
        return ""
    if _CJK_RE.search(text):
        return "zh"
    if _LATIN_RE.search(text):
        return "en"
    return ""


def locale_lang():
    for k in ("LC_ALL", "LC_MESSAGES", "LANG"):
        v = (os.environ.get(k) or "").strip().lower()
        if v:
            return "zh" if v.startswith("zh") else "en"
    try:
        import locale
        loc = (locale.getlocale()[0] or "").lower()
        if loc.startswith("zh") or "chinese" in loc:
            return "zh"
    except Exception:
        pass
    return "en"


def resolve_lang(lang=None, text="", data=None, fallback=""):
    """解析输出语言：显式 zh/en 优先；auto 跟随本次对话文本，次选会话回退/树内容/系统 locale。"""
    pref = (lang or DEFAULT_LANG or "auto").strip().lower()
    if pref in ("zh", "en"):
        return pref
    d = detect_text_lang(text)
    if d:
        return d
    if fallback in ("zh", "en"):
        return fallback
    if isinstance(data, dict):
        nodes = data.get("nodes") or {}
        root_id = data.get("root", "root")
        sample = " ".join(
            (n.get("title") or "") + " " + (n.get("summary") or "")
            for nid, n in list(nodes.items())[:12] if nid != root_id
        )
        d = detect_text_lang(sample)
        if d:
            return d
    return locale_lang()


def tr(lang, zh, en):
    return zh if lang == "zh" else en

VALID_STATUS = ("todo", "doing", "done", "note", "archived")
VALID_ORIGIN = ("self", "external", "human")
SUMMARY_SHORT_LIMIT = 25        # 摘要过短软提醒阈值(不拦截; 仅提示核查是否只写了目录标题)
SUMMARY_SOFT_LIMIT = 200        # 建议 40~140 字(140 字内召回零截断), 超过 200 字软提醒
SUMMARY_HARD_LIMIT = 300        # 全写入口统一硬限: 超出后全文外溢到 work/notes/<id>.md 并截断
KW_SOFT_LIMIT = 8               # 单节点关键词软上限(4~6 最佳, 超出 8 提醒用 --set-kw 精简)
DUP_WARN_JACCARD = 0.45         # add 时与现有节点词袋重合达此值即软预警
WIDE_BRANCH_LIMIT = 12          # 单个父节点直接子节点数达到即提示整理
TIDY_NEW_NODES = 30             # 距上次整理新增节点数达到即提示整理
CORE_MIN = 1.5                  # 进入核心区的最低匹配分(低于此为「弱相关」, 供冷枝打捞)
STRONG_HIT = 3.0                # 某角度最佳匹配低于此值 → 触发正文兜底
MANUAL_LINK_W = 3.0             # 手工虫洞的等效联想权重
ASSOC_CAP = 10.0
AUTO_ASSOC_K = 2                # add 时自动连接的跨枝近邻数
AUTO_ASSOC_W = 0.75             # 自动跨枝联想初始权重(低于真实共现 1.0 与手工虫洞 3.0)
BODY_EXTS = (".md", ".txt", ".py", ".gd", ".json", ".jsonl", ".yaml", ".yml", ".csv", ".cfg", ".ini")
BODY_MAX_BYTES = 512 * 1024
# 统一排序: final = relevance * prior(score) * novelty(prev-shown)
PROP_ALPHA = 0.35               # 联想图传播系数(2 跳内沿边权衰减回流相关度)
PROP_HOPS = 2                   # 相关度传播最大跳数
PRIOR_MAX = 0.3                 # 热度先验上限: prior ∈ [1, 1.3], 只做同分 tie-break, 不跨级压强匹配
NOVELTY_DISCOUNT = 0.55         # 接力棒上一轮展示节点的短期折扣(软降权, 非硬排除)
ANCESTOR_INHERIT = 0.5          # 树形上下文软继承: 子节点自身有命中时, 继承祖先命中的未覆盖角度
ANCESTOR_DECAY = 0.7            # 祖先继承每往上多一层衰减系数(父 0.5 / 祖父 0.35 / ...)
LEAF_SIBLING_DEPTH = 3          # 自动挂载: 最相近节点是此深度及以下的叶子时, 改挂为它的兄弟
MAX_PARENT_DEPTH = 3            # 自动挂载点的最大深度(root 子节点深度=1)
PARENT_HEAD_W = 0.6             # 自动挂载: 标题/关键词 2-gram 重合权重
PARENT_BODY_W = 0.1             # 自动挂载: 摘要 2-gram 重合权重(弱)
PARENT_HINT_BONUS = 3.0         # 自动挂载: 本步 -u 节点及其祖先加分(需有语义重叠才生效)
PARENT_MIN = 3.0                # 自动挂载最低分, 不足则挂 root 新开主题
PARENT_MARGIN = 0.6             # 自动挂载 top1/top2 跨主干最小置信差, 过近则宁可挂 root 防误挂


def now_iso():
    return datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def today_str():
    return datetime.date.today().isoformat()


def paths(root=None):
    r = os.path.abspath(os.path.expanduser(root or DEFAULT_ROOT))
    mem = os.path.join(r, "memory")
    return {
        "root": r,
        "mem": mem,
        "work": os.path.join(r, "work"),
        "tree": os.path.join(mem, "tree.json"),
        "md": os.path.join(mem, "TREE.md"),
        "events": os.path.join(mem, "events.jsonl"),
        "revisions": os.path.join(mem, "revisions"),
        "aliases": os.path.join(mem, "aliases.json"),
    }


def make_empty_tree():
    ts = today_str()
    return {
        "version": 1,
        "root_uid": os.urandom(8).hex(),
        "round": 0,
        "next_id": 1,
        "root": "root",
        "nodes": {
            "root": {
                "id": "root",
                "parent": None,
                "title": "Memory Tree Root",
                "keywords": ["root"],
                "summary": "所有对话、任务、知识与外部输入的统一记忆树入口",
                "refs": [],
                "links": [],
                "status": "note",
                "origin": "human",
                "pin": True,
                "score": 0,
                "seen": 0,
                "used": 0,
                "expires_when": "",
                "created": ts,
                "updated": ts,
                "last_used": "",
                "last_round": 0,
            }
        },
    }


def mk_temp_dir(prefix="memanywhere_"):
    """创建临时目录：Windows 用默认可继承权限，避免受限令牌沙箱（如 DSH）建子目录报 WinError 5。"""
    if os.name != "nt":
        return tempfile.mkdtemp(prefix=prefix)
    import secrets
    base = tempfile.gettempdir()
    for _ in range(32):
        d = os.path.join(base, prefix + secrets.token_hex(6))
        try:
            os.mkdir(d, 0o777)
            return d
        except FileExistsError:
            continue
    raise FileExistsError("无法创建唯一临时目录: %s" % base)


def _read_tree_file(p):
    with io.open(p["tree"], "r", encoding="utf-8") as f:
        return json.load(f)


def _with_root_uid(data, root_path):
    if not data.get("root_uid"):
        norm = os.path.normcase(os.path.abspath(root_path))
        data["root_uid"] = "legacy-" + hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]
    return data


def load_tree(root=None, readonly=False):
    p = paths(root)
    if readonly:
        # Read-only callers must not create memory/ or .lock as a side effect.
        if not os.path.isfile(p["tree"]):
            return make_empty_tree()
        lock_path = os.path.join(p["mem"], ".lock")
        if os.path.isfile(lock_path):
            try:
                with tree_lock(root):
                    return _with_root_uid(_read_tree_file(p), p["root"])
            except PermissionError:
                pass
        try:
            return _with_root_uid(_read_tree_file(p), p["root"])
        except FileNotFoundError:
            return make_empty_tree()
    with tree_lock(root):
        if not os.path.isfile(p["tree"]):
            data = make_empty_tree()
            save_tree(data, root=root)
            return data
        return _with_root_uid(_read_tree_file(p), p["root"])


@contextlib.contextmanager
def tree_lock(root=None, timeout=5.0):
    """跨平台可重入文件锁(msvcrt/fcntl)+线程锁，保护所有读写路径，防多会话/子代理并发冲突。"""
    p = paths(root)
    os.makedirs(p["mem"], exist_ok=True)
    lpath = os.path.join(p["mem"], ".lock")
    key = os.path.normcase(os.path.abspath(lpath))
    with _THREAD_LOCK:
        if _LOCK_DEPTH.get(key, 0) > 0:
            _LOCK_DEPTH[key] += 1
            try:
                yield
            finally:
                _LOCK_DEPTH[key] -= 1
            return
        f = io.open(lpath, "a+b")
        locked = False
        deadline = time.monotonic() + timeout
        try:
            while True:
                try:
                    if os.name == "nt":
                        import msvcrt
                        f.seek(0)
                        if f.tell() == 0 and os.path.getsize(lpath) == 0:
                            f.write(b"0")
                            f.flush()
                        f.seek(0)
                        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    locked = True
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("获取记忆树锁超时: %s" % lpath)
                    time.sleep(0.02)
            _LOCK_DEPTH[key] = 1
            yield
        finally:
            if locked:
                _LOCK_DEPTH[key] = 0
                try:
                    if os.name == "nt":
                        import msvcrt
                        f.seek(0)
                        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(f.fileno(), fcntl.LOCK_UN)
                except OSError:
                    pass
            f.close()


def _stderr_warn(msg):
    """Best-effort warning on stderr; derived-file failures must stay non-fatal."""
    try:
        sys.stderr.write(msg + "\n")
        sys.stderr.flush()
    except Exception:
        pass


def save_tree(data, root=None, rebuild_md=True):
    p = paths(root)
    _with_root_uid(data, p["root"])
    os.makedirs(p["mem"], exist_ok=True)
    tmp = "%s.tmp.%d.%d" % (p["tree"], os.getpid(), threading.get_ident())
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    try:
        for i in range(4):
            try:
                os.replace(tmp, p["tree"])
                break
            except PermissionError:
                if i == 3:
                    raise
                time.sleep(0.02)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    if rebuild_md:
        try:
            render_markdown(data, root=root)
        except OSError as e:
            _stderr_warn("⚠ TREE.md render failed (tree.json committed): %s" % e)


EVENT_ROTATE_BYTES = 512 * 1024  # events.jsonl 超过此大小滚动归档
EVENT_KEEP_ARCHIVES = 2          # 最多保留的归档份数（更旧的自动删除）


def rotate_events(root=None):
    """events.jsonl 超过阈值时滚动为 events-<时间戳>.jsonl，仅保留最近 EVENT_KEEP_ARCHIVES 份。

    Best-effort：并发场景下 os.replace 可能因文件被占用而失败，只告警不中断，
    下一次追加会重试；调用方通常已持有 tree_lock（可重入）。
    """
    p = paths(root)
    try:
        if not os.path.isfile(p["events"]) or os.path.getsize(p["events"]) < EVENT_ROTATE_BYTES:
            return None
        stamp = time.strftime("%Y%m%d-%H%M%S")
        dest = os.path.join(p["mem"], "events-%s.jsonl" % stamp)
        os.replace(p["events"], dest)
        olds = sorted(f for f in os.listdir(p["mem"])
                      if re.fullmatch(r"events-\d{8}-\d{6}\.jsonl", f))
        for f in olds[:-EVENT_KEEP_ARCHIVES] if len(olds) > EVENT_KEEP_ARCHIVES else []:
            try:
                os.remove(os.path.join(p["mem"], f))
            except OSError:
                pass
        return dest
    except OSError as e:
        _stderr_warn("⚠ events.jsonl rotate failed (non-fatal): %s" % e)
        return None


def log_event(ev, root=None):
    p = paths(root)
    try:
        os.makedirs(p["mem"], exist_ok=True)
        row = {"ts": now_iso()}
        row.update(ev)
        with io.open(p["events"], "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        rotate_events(root)
    except OSError as e:
        _stderr_warn("⚠ events.jsonl append failed: %s" % e)


def read_events(root=None, include_archives=False):
    """读取 events.jsonl(可选含轮转归档, 按时间序拼接); 损坏行跳过。"""
    p = paths(root)
    files = []
    if include_archives and os.path.isdir(p["mem"]):
        files += [os.path.join(p["mem"], f) for f in sorted(os.listdir(p["mem"]))
                  if re.fullmatch(r"events-\d{8}-\d{6}\.jsonl", f)]
    if os.path.isfile(p["events"]):
        files.append(p["events"])
    out = []
    for fp in files:
        try:
            with io.open(fp, "r", encoding="utf-8", errors="replace") as f:
                for ln in f:
                    ln = ln.strip()
                    if not ln:
                        continue
                    try:
                        out.append(json.loads(ln))
                    except ValueError:
                        continue
        except OSError:
            continue
    return out


def normalize_valid_until(raw):
    """Normalize an optional YYYY-MM-DD validity end date; return (value, error)."""
    s = (raw or "").strip()
    if not s:
        return "", ""
    try:
        d = datetime.date.fromisoformat(s[:10])
        return d.isoformat(), ""
    except ValueError:
        return "", s


def is_expired(node, today=None):
    vu = str((node or {}).get("valid_until") or "").strip()
    if not vu:
        return False
    return vu[:10] < (today or today_str())


_REV_FIELDS = (
    "id", "parent", "title", "keywords", "summary", "refs", "status", "origin",
    "pin", "expires_when", "valid_until", "created", "updated", "last_used", "score", "used",
)


def node_snapshot(node):
    """Return a JSON-serializable snapshot of fields worth keeping in revision history."""
    out = {}
    for k in _REV_FIELDS:
        if k not in node:
            continue
        v = node.get(k)
        if isinstance(v, list):
            v = list(v)
        elif isinstance(v, dict):
            v = dict(v)
        out[k] = v
    return out


def record_revision(root, nid, snapshot, reason, extra=None):
    """Append a pre-change snapshot to memory/revisions/<id>.jsonl (best effort)."""
    p = paths(root)
    try:
        os.makedirs(p["revisions"], exist_ok=True)
        row = {"ts": now_iso(), "id": nid, "reason": reason, "snapshot": snapshot}
        if extra:
            row["extra"] = extra
        with io.open(os.path.join(p["revisions"], nid + ".jsonl"), "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError as e:
        _stderr_warn("⚠ revision history write failed: %s" % e)


def read_revisions(root, nid, limit=5):
    p = paths(root)
    fp = os.path.join(p["revisions"], nid + ".jsonl")
    if not os.path.isfile(fp):
        return []
    out = []
    try:
        with io.open(fp, "r", encoding="utf-8", errors="replace") as f:
            for ln in f:
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    out.append(json.loads(ln))
                except ValueError:
                    continue
    except OSError:
        return []
    return out[-limit:] if limit else out


# ---------- 树结构辅助 ----------
def children_map(data):
    nodes = data.get("nodes", {})
    cmap = {nid: [] for nid in nodes}
    for nid, n in nodes.items():
        par = n.get("parent")
        if par is not None and par in cmap:
            cmap[par].append(nid)
    for pid in cmap:
        cmap[pid].sort(
            key=lambda x: (
                0 if nodes[x].get("pin") else 1,
                -int(nodes[x].get("score", 0)),
                x,
            )
        )
    return cmap


def ancestors(data, nid):
    """返回从当前节点到 root 的祖先链（不含自身，含 root）。"""
    nodes = data.get("nodes", {})
    chain = []
    seen = {nid}
    cur = (nodes.get(nid) or {}).get("parent")
    while cur and cur in nodes and cur not in seen:
        chain.append(cur)
        seen.add(cur)
        cur = nodes[cur].get("parent")
    return chain


def depth_of(data, nid):
    return len(ancestors(data, nid))


def top_branch(data, nid):
    """返回该节点所属的一级主干 id（root 下的直接子节点）。"""
    root_id = data.get("root", "root")
    if nid == root_id:
        return root_id
    chain = [nid] + ancestors(data, nid)
    if len(chain) >= 2 and chain[-1] == root_id:
        return chain[-2]
    return nid


def resolve_merged(nodes, nid, root_id="root"):
    """沿 merged_into 链条解析最终目标节点，防环；返回 (resolved_id, was_redirected)。"""
    cur = (nid or "").strip().lower()
    if not cur or cur == root_id or cur not in nodes:
        return cur, False
    seen = {cur}
    orig = cur
    while cur in nodes and nodes[cur].get("merged_into"):
        nxt = str(nodes[cur].get("merged_into") or "").strip().lower()
        if not nxt or nxt == root_id or nxt not in nodes or nxt in seen:
            break
        seen.add(nxt)
        cur = nxt
    return cur, (cur != orig)


def merged_into_cycle(nodes, nid, root_id="root"):
    """检测 merged_into 链是否存在环（用于合并前校验与健康检查）。"""
    cur = (nid or "").strip().lower()
    seen = set()
    while cur in nodes and nodes[cur].get("merged_into"):
        if cur in seen:
            return True
        seen.add(cur)
        nxt = str(nodes[cur].get("merged_into") or "").strip().lower()
        if not nxt or nxt == root_id or nxt not in nodes:
            return False
        cur = nxt
    return False


def promote_children(data, nid):
    """Before archiving a node, re-parent its active children to its own parent (or root)."""
    nodes = data.get("nodes", {})
    root_id = data.get("root", "root")
    n = nodes.get(nid) or {}
    parent = n.get("parent")
    if (not parent or parent == nid or parent not in nodes
            or nodes[parent].get("status") == "archived"):
        parent = root_id
    kids = [cid for cid, c in nodes.items()
            if c.get("parent") == nid and c.get("status") != "archived"]
    for cid in kids:
        nodes[cid]["parent"] = parent
    return kids, parent


def path_str(data, nid):
    nodes = data.get("nodes", {})
    chain = list(reversed(ancestors(data, nid))) + [nid]
    titles = [nodes[x]["title"] for x in chain if x in nodes and x != data.get("root", "root")]
    return " > ".join(titles) or "root"


def parse_list(raw):
    if not raw:
        return []
    parts = re.split(r"[,，、|;；]+", str(raw))
    out, seen = [], set()
    for x in parts:
        x = x.strip()
        if x and x not in seen:
            seen.add(x)
            out.append(x)
    return out


def parse_query(raw):
    """检索词解析: 兼容中英文逗号/顿号/分号/竖线与空白切分。"""
    s = re.sub(r"[\s，、；;|｜]+", ",", str(raw or "").strip())
    return parse_list(s)


def _split_identifier(tok):
    """拆分 camelCase / PascalCase / snake_case / kebab-case / 字母数字边界为小写子词。"""
    if not tok:
        return []
    segs = re.split(r"[_\-\.]+", tok)
    parts = []
    for seg in segs:
        if not seg:
            continue
        s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", seg)
        s = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", s)
        s = re.sub(r"([A-Za-z])(\d)", r"\1 \2", s)
        s = re.sub(r"(\d)([A-Za-z])", r"\1 \2", s)
        for p in s.split():
            lp = p.lower()
            if len(lp) >= 2 and lp not in _STOP_EN:
                parts.append(lp)
    return parts


def load_aliases(root):
    """加载可选的 memory/aliases.json 同义词/别名表; 不存在或非法时静默返回 {}。
    支持两种格式: {"RT表": ["R-T表", "热敏电阻表"]} 或 [["RT表", "R-T表", "热敏电阻表"]]。"""
    if not root:
        return {}
    p = paths(root)["aliases"]
    if not os.path.isfile(p):
        return {}
    try:
        with io.open(p, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except Exception:
        return {}
    groups = []
    if isinstance(raw, dict):
        for k, v in raw.items():
            if isinstance(v, list):
                grp = [str(k).strip()] + [str(x).strip() for x in v if str(x).strip()]
            elif isinstance(v, str) and v.strip():
                grp = [str(k).strip(), v.strip()]
            else:
                continue
            grp = [x for x in grp if x]
            if len(grp) >= 2:
                groups.append(grp)
    elif isinstance(raw, list):
        for item in raw:
            if isinstance(item, list):
                grp = [str(x).strip() for x in item if str(x).strip()]
                if len(grp) >= 2:
                    groups.append(grp)
    amap = {}
    for grp in groups:
        for term in grp:
            lk = term.lower()
            cur = amap.setdefault(lk, [])
            for other in grp:
                if other.lower() != lk and other not in cur:
                    cur.append(other)
    return amap


def expand_angles(angles, aliases, max_extra=8):
    """用别名表双向扩展查询角度（仅作用于查询侧，不污染节点关键词）。"""
    base = list(angles or [])
    if not base or not aliases:
        return base
    out = list(base)
    seen = {a.lower() for a in out}
    added = 0
    for ang in base:
        for syn in aliases.get(ang.lower(), ()):
            ls = syn.lower()
            if ls not in seen:
                seen.add(ls)
                out.append(syn)
                added += 1
                if added >= max_extra:
                    return out
    return out


_STOP_EN = {
    "the", "and", "for", "with", "from", "that", "this", "not", "use", "run", "all", "new", "fix", "add",
    "are", "was", "were", "been", "being", "have", "has", "had", "does", "did", "will", "would", "could",
    "should", "can", "may", "might", "must", "into", "onto", "over", "under", "about", "after", "before",
    "when", "where", "what", "which", "who", "how", "why", "only", "also", "just", "more", "most", "some",
    "such", "than", "then", "them", "they", "their", "there", "these", "those", "your", "our", "its", "out",
    "but", "via", "per", "set", "get", "see", "try", "make", "using", "used", "need", "needs",
}
_STOP_ZH = set("的了是在和与或把被")
_RE_ALNUM = re.compile(r"[a-z0-9_\-]{2,}")
_RE_IDENT_RAW = re.compile(r"[A-Za-z0-9][A-Za-z0-9_\-\.]{1,}")
_RE_CJK = re.compile(r"[\u4e00-\u9fff]")


def extract_keywords(title, summary="", max_k=6):
    """从标题与摘要自动提取 4~6 个核心关键词(供 step.py 免手动填 --kw); 超长标识符自动拆子词。"""
    text = "%s %s" % (title or "", summary or "")
    out, seen = [], set()

    def push(w):
        w = w.strip(" -_.")
        lw = w.lower()
        if not w or lw in seen or lw in _STOP_EN:
            return
        if len(w) < 2 or len(w) > 24:
            return
        seen.add(lw)
        out.append(w)

    # 1) 英文/数字技术词（如 Godot, class_name, --import, Python3.12）；超长标识符拆出有信息量的子词
    for m in re.findall(r"[A-Za-z][A-Za-z0-9_\-\.]{1,}", text):
        if len(m) <= 24:
            push(m)
        else:
            for sub in _split_identifier(m):
                if len(sub) >= 3:
                    push(sub)
        if len(out) >= max_k:
            return out[:max_k]
    # 2) 中文连续短语（仅按纯虚词切分，标题优先）
    for src in (title or "", summary or ""):
        for seg in re.findall(r"[\u4e00-\u9fff]{2,}", src):
            parts = [p for p in re.split(r"[%s]+" % "".join(_STOP_ZH), seg) if len(p) >= 2]
            for p in parts:
                push(p[:6])
                if len(out) >= max_k:
                    return out[:max_k]
    if not out and title:
        push(re.sub(r"\s+", "", title)[:12])
    return out[:max_k]


def tokenize(text):
    raw = text or ""
    low = raw.lower()
    toks = set(_RE_ALNUM.findall(low))
    # 保留原始大小写信息拆分 camelCase / PascalCase / snake_case / 字母数字复合标识符
    for ident in _RE_IDENT_RAW.findall(raw):
        if "_" in ident or "-" in ident or "." in ident or (any(c.isupper() for c in ident) and any(c.islower() for c in ident)) or (any(c.isalpha() for c in ident) and any(c.isdigit() for c in ident)):
            for sub in _split_identifier(ident):
                toks.add(sub)
    cjk = "".join(_RE_CJK.findall(low))
    for i in range(len(cjk) - 1):
        toks.add(cjk[i : i + 2])
    if len(cjk) == 1:
        toks.add(cjk)
    return toks


def wide_branches(data, wide_limit=WIDE_BRANCH_LIMIT):
    """返回过宽分支列表 [(父id, 活跃子节点数)]。"""
    nodes = data.get("nodes", {})
    cmap = children_map(data)
    wides = []
    for pid, kids in cmap.items():
        active_kids = [k for k in kids if nodes[k].get("status") != "archived"]
        if len(active_kids) >= wide_limit:
            wides.append((pid, len(active_kids)))
    wides.sort(key=lambda x: -x[1])
    return wides


def tidy_hint(data, lang="auto"):
    """满足整理条件时返回一行提示, 否则返回空串(只提示, 不拦截)。"""
    lg = resolve_lang(lang, data=data)
    new_since = int(data.get("next_id", 1)) - int(data.get("tidy_next_id", 1))
    wides = wide_branches(data)
    why = []
    if new_since >= TIDY_NEW_NODES:
        why.append(tr(lg, "距上次整理新增 %d 个节点" % new_since, "%d new nodes since last tidy" % new_since))
    if wides:
        why.append(tr(lg, "%d 个宽枝(如 `%s` 有 %d 子)" % (len(wides), wides[0][0], wides[0][1]),
                      "%d wide branch(es) (e.g. `%s` has %d children)" % (len(wides), wides[0][0], wides[0][1])))
    if not why:
        return ""
    if lg == "zh":
        return "建议整理: %s（另开会话跑 python step.py --tidy，日常忽略）" % "，".join(why)
    return "Tidy suggested: %s (run python step.py --tidy in a separate session; ignore during normal work)" % ", ".join(why)


# ---------- 联想图 ----------
def add_assoc(nodes, a, b, w, cap=ASSOC_CAP):
    """双向累加共现/近邻联想权重。"""
    if a == b or a not in nodes or b not in nodes:
        return
    for x, y in ((a, b), (b, a)):
        asc = nodes[x].setdefault("assoc", {})
        asc[y] = round(min(cap, float(asc.get(y, 0.0)) + w), 3)


def build_graph(data, include_archived=False):
    """邻接表 {id: {邻居id: 权重}}: 手工虫洞(双向, 固定权重) + 自动联想 assoc。"""
    nodes = data.get("nodes", {})
    root_id = data.get("root", "root")

    def ok(x):
        return x in nodes and x != root_id and (include_archived or nodes[x].get("status") != "archived")

    g = {nid: {} for nid in nodes if ok(nid)}
    for nid, n in nodes.items():
        if not ok(nid):
            continue
        for lk in n.get("links") or []:
            if ok(lk) and lk != nid:
                g[nid][lk] = max(g[nid].get(lk, 0.0), MANUAL_LINK_W)
                g[lk][nid] = max(g[lk].get(nid, 0.0), MANUAL_LINK_W)
        for other, w in (n.get("assoc") or {}).items():
            if ok(other) and other != nid:
                w = float(w)
                g[nid][other] = max(g[nid].get(other, 0.0), w)
                g[other][nid] = max(g[other].get(nid, 0.0), w)
    return g


def node_tokens(n):
    return tokenize((n.get("title") or "") + " " + " ".join(n.get("keywords") or []) + " " + (n.get("summary") or ""))


def _head_tokens(n):
    return tokenize((n.get("title") or "") + " " + " ".join(n.get("keywords") or []))


def auto_associate(data, nid, k=AUTO_ASSOC_K):
    """新节点自动连接其他主干上最相近的 k 个节点(基于标题/关键词+低频过滤，防正文泛词误连)。"""
    nodes = data["nodes"]
    root_id = data["root"]
    me = nodes[nid]
    my_br = top_branch(data, nid)
    my_kws = {x.lower() for x in (me.get("keywords") or []) if len(x.strip()) >= 2}
    my_ht = _head_tokens(me)
    anc = set(ancestors(data, nid))
    active = [o for oid, o in nodes.items() if oid != root_id and o.get("status") != "archived"]
    ht_map = {o["id"]: _head_tokens(o) for o in active}
    df = {}
    for ht in ht_map.values():
        for tok in ht:
            df[tok] = df.get(tok, 0) + 1
    max_df = max(6, int(len(active) * 0.30))

    cands = []
    for o in active:
        oid = o["id"]
        if oid == nid or oid in anc or top_branch(data, oid) == my_br:
            continue
        o_kws = {x.lower() for x in (o.get("keywords") or []) if len(x.strip()) >= 2}
        shared_kw = my_kws & o_kws
        o_ht = ht_map[oid]
        shared_ht = {t for t in (my_ht & o_ht) if df.get(t, 0) <= max_df}
        jacc = len(shared_ht) / float(len(my_ht | o_ht) or 1)
        if shared_kw:
            sc = len(shared_kw) * 3.0 + len(shared_ht) * 0.5
        elif len(shared_ht) >= 3 and jacc >= 0.12:
            sc = len(shared_ht) * 0.8 + jacc * 4.0
        else:
            continue
        if sc >= 3.0:
            cands.append((sc, oid))
    cands.sort(key=lambda x: (-x[0], x[1]))
    picked = [oid for _, oid in cands[:k]]
    for oid in picked:
        add_assoc(nodes, nid, oid, AUTO_ASSOC_W)
    return picked


# ---------- Markdown 树冠可视化 ----------
def render_markdown(data, root=None):
    p = paths(root)
    nodes = data.get("nodes", {})
    root_id = data.get("root", "root")
    cmap = children_map(data)
    lines = [
        "# Memory Anywhere 记忆树视图（自动生成，勿手改）",
        "",
        "> 轮次: %d | 节点数: %d | 排序: 越重要(热分越高)越靠前、越靠近根"
        % (int(data.get("round", 0)), max(0, len(nodes) - 1)),
        "",
    ]

    def emit(nid, indent):
        n = nodes[nid]
        if n.get("status") == "archived":
            for cid in cmap.get(nid, []):
                emit(cid, indent)
            return
        badges = []
        if n.get("pin"):
            badges.append("PIN")
        st = n.get("status", "note")
        if st in ("todo", "doing"):
            badges.append(st.upper())
        if n.get("origin") == "external":
            badges.append("EXT")
        elif n.get("origin") == "human":
            badges.append("HUMAN")
        btxt = ("[%s] " % "|".join(badges)) if badges else ""
        kws = ", ".join(n.get("keywords") or [])
        refs = " ".join("`%s`" % r for r in (n.get("refs") or [])[:3])
        links = (" ↔ " + ",".join(n.get("links") or [])) if n.get("links") else ""
        asc = sorted((n.get("assoc") or {}).items(), key=lambda kv: -float(kv[1]))[:3]
        if asc:
            links += " ~ " + ",".join("%s(%.1f)" % (k, float(v)) for k, v in asc)
        lines.append(
            "%s- %s**%s** (`%s`, 热:%d, 用:%d) %s%s"
            % ("  " * indent, btxt, n["title"], nid, int(n.get("score", 0)), int(n.get("used", 0)),
               ("〔%s〕" % kws) if kws else "", links)
        )
        if n.get("summary"):
            lines.append("%s  - 摘要: %s" % ("  " * indent, n["summary"]))
        if refs:
            lines.append("%s  - 链接: %s" % ("  " * indent, refs))
        for cid in cmap.get(nid, []):
            emit(cid, indent + 1)

    for cid in cmap.get(root_id, []):
        emit(cid, 0)
    if not cmap.get(root_id):
        lines.append("- （空树：完成首个任务后用 `python tree.py add ...` 挂载）")

    os.makedirs(p["mem"], exist_ok=True)
    with io.open(p["md"], "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


# ---------- 自动推荐挂载点 ----------
def suggest_parent(data, title, keywords, summary, hint_ids=()):
    """自动挂载点: 标题+关键词为主(带自适应 IDF 泛词降权)、摘要弱加权;
    本步 -u 节点及其祖先仅在存在真实语义重叠时加分(防跨主题盲目吸附);
    top1/top2 跨主干分数过近且置信度不足时回退 root 宁缺毋滥。"""
    nodes = data.get("nodes", {})
    root_id = data.get("root", "root")
    q_head = tokenize((title or "") + " " + " ".join(keywords or ()))
    q_all = q_head | tokenize(summary or "")
    kw_set = {k.lower() for k in (keywords or ())}
    near = set()
    for h in hint_ids or ():
        if h in nodes and h != root_id:
            near.add(h)
            near.update(ancestors(data, h))
    live = [(nid, n) for nid, n in nodes.items() if nid != root_id and n.get("status") != "archived"]
    if not live:
        return root_id
    # 自适应 IDF 降权: 库内高频泛词(如 sensor/CAN/故障/状态)自动降权, 减少跨模块误挂
    head_cache = {}
    kw_cache = {}
    df = {}
    for nid, n in live:
        nk = {k.lower() for k in (n.get("keywords") or [])}
        nh = tokenize((n.get("title") or "") + " " + " ".join(nk))
        kw_cache[nid] = nk
        head_cache[nid] = nh
        for t in nh | nk:
            df[t] = df.get(t, 0) + 1
    n_live = len(live)
    max_idf = math.log((n_live + 1.0) / 2.0) + 1.0

    def _idf_w(tok):
        if n_live < 6:
            return 1.0
        d = df.get(tok, 1)
        if d / float(n_live) >= 0.35:
            return 0.25
        return max(0.35, min(1.0, (math.log((n_live + 1.0) / (d + 1.0)) + 1.0) / max_idf))

    scored = []
    for nid, n in live:
        n_kws = kw_cache[nid]
        n_head = head_cache[nid]
        kw_sc = sum(3.0 * _idf_w(k) for k in (kw_set & n_kws))
        head_sc = sum(PARENT_HEAD_W * _idf_w(t) for t in (q_head & n_head))
        body_sc = len(q_all & tokenize(n.get("summary", ""))) * PARENT_BODY_W
        sem_sc = kw_sc + head_sc + body_sc
        sc = sem_sc
        # 仅当存在明确标题/关键词重叠(或较强语义重合)时才叠加 -u 邻接加分，杜绝零重叠盲目吸附
        if nid in near and (kw_sc > 0 or head_sc >= PARENT_HEAD_W or sem_sc >= 1.0):
            sc += min(PARENT_HINT_BONUS, sem_sc * 1.5 + 1.0)
        if sc > 0:
            scored.append((sc, sem_sc, nid))
    if not scored:
        return root_id
    scored.sort(key=lambda x: (-x[0], -x[1], x[2]))
    best_score, _best_sem, best_id = scored[0]
    if best_score < PARENT_MIN:
        return root_id
    # 置信差检查: 若存在不同主干的次优候选与最优分数过近且未达到高置信度, 回退 root
    if len(scored) >= 2 and best_score < PARENT_MIN * 1.5:
        best_br = top_branch(data, best_id)
        for sc2, _sem2, nid2 in scored[1:]:
            if top_branch(data, nid2) != best_br:
                if (best_score - sc2) < PARENT_MARGIN:
                    return root_id
                break
    # 防链表化: 最相近节点常是同会话上一条叶子, 直接挂它会一路串成 8 层深链(实测);
    # 深层叶子改挂为兄弟, 且自动挂载点不超过 MAX_PARENT_DEPTH, 更深结构留给 tidy group。
    has_kids = any(x.get("parent") == best_id and x.get("status") != "archived" for x in nodes.values())
    if not has_kids and depth_of(data, best_id) >= LEAF_SIBLING_DEPTH:
        best_id = nodes[best_id].get("parent") or root_id
    while best_id != root_id and depth_of(data, best_id) > MAX_PARENT_DEPTH:
        best_id = nodes[best_id].get("parent") or root_id
    return best_id


# ---------- 命令实现 ----------
def cmd_init(a):
    with tree_lock(a.root):
        p = paths(a.root)
        os.makedirs(p["work"], exist_ok=True)
        if os.path.isfile(p["tree"]):
            data = load_tree(a.root)
            lg = resolve_lang(getattr(a, "lang", None), data=data)
            render_markdown(data, a.root)
            print(tr(lg, "已存在记忆树: %s (节点 %d)", "Memory tree already exists: %s (nodes %d)") % (p["tree"], len(data["nodes"]) - 1))
            return 0
        data = make_empty_tree()
        lg = resolve_lang(getattr(a, "lang", None))
        save_tree(data, a.root)
        print(tr(lg, "初始化完成: %s", "Initialized: %s") % p["tree"])
        return 0


def cmd_view(a):
    data = load_tree(a.root, readonly=True)
    lg = resolve_lang(getattr(a, "lang", None), data=data)
    nodes = data["nodes"]
    root_id = data["root"]
    cmap = children_map(data)
    total = len(nodes) - 1
    out = [
        tr(lg, "# Memory Anywhere 树冠工作台 (轮次 %d | 节点 %d)",
           "# Memory Anywhere Canopy Dashboard (round %d | nodes %d)") % (int(data.get("round", 0)), total),
        "",
    ]

    # 活跃待办
    active_tasks = [
        n for nid, n in nodes.items()
        if nid != root_id and n.get("status") in ("doing", "todo")
    ]
    active_tasks.sort(key=lambda n: (0 if n["status"] == "doing" else 1, -int(n.get("score", 0)), n["id"]))
    if active_tasks:
        out.append(tr(lg, "## 当前待办 (%d)", "## Active TODOs (%d)") % len(active_tasks))
        for n in active_tasks[:8]:
            out.append(tr(lg, "- [%s] `%s` (热:%d) %s — %s", "- [%s] `%s` (score:%d) %s — %s") % (
                n["status"].upper(), n["id"], int(n.get("score", 0)), n["title"], n.get("summary", "")[:80]
            ))
        out.append("")

    # 树冠（按深度展开）
    out.append(tr(lg, "## 记忆树冠 (展开至 %d 层，高热优先)", "## Canopy (depth %d, hottest first)") % a.depth)
    if not cmap.get(root_id):
        out.append(tr(lg, "- (空树: 干完任务用 `python tree.py add --parent auto --title ... --kw ... --summary ... --ref ...`)",
                      "- (empty tree: commit lessons with `python step.py -n \"Title: takeaway\" -r \"path\"`)"))
    else:
        def walk(nid, d):
            if d > a.depth:
                return
            n = nodes[nid]
            if n.get("status") == "archived":
                for cid in cmap.get(nid, []):
                    walk(cid, d)
                return
            tag = "[EXT]" if n.get("origin") == "external" else ("[PIN]" if n.get("pin") else "")
            kids = [c for c in cmap.get(nid, []) if nodes[c].get("status") != "archived"]
            more = (tr(lg, " (+%d子)", " (+%d kids)") % len(kids)) if (d == a.depth and kids) else ""
            out.append(tr(lg, "%s- %s`%s` (热:%d) **%s** | %s%s", "%s- %s`%s` (score:%d) **%s** | %s%s") % (
                "  " * (d - 1), tag, nid, int(n.get("score", 0)), n["title"],
                (n.get("summary") or "")[:72], more
            ))
            if d < a.depth:
                for cid in kids:
                    walk(cid, d + 1)

        for cid in cmap.get(root_id, []):
            walk(cid, 1)

    # 热榜（重要性只排序不搬家）
    hot = [n for nid, n in nodes.items() if nid != root_id and n.get("status") != "archived" and int(n.get("score", 0)) > 0]
    hot.sort(key=lambda n: (-int(n.get("score", 0)), n["id"]))
    if hot:
        out.append("")
        out.append(tr(lg, "## 热榜 (最常被真实用上)", "## Hot List (most reused)"))
        for n in hot[:5]:
            out.append(tr(lg, "- `%s` (热:%d, 用:%d) %s", "- `%s` (score:%d, used:%d) %s") % (
                n["id"], int(n.get("score", 0)), int(n.get("used", 0)), path_str(data, n["id"])
            ))

    hint = tidy_hint(data, lang=lg)
    if hint:
        out.append("")
        out.append(hint)

    text = "\n".join(out)
    raw = text.encode("utf-8")
    if len(raw) > a.max_bytes:
        text = raw[: a.max_bytes].decode("utf-8", "ignore").rstrip() + tr(
            lg,
            "\n... (已按预算截断，可用 `tree.py query` 或 `tree.py show <id>` 精准展开)",
            "\n... (truncated to budget; use `step.py \"query\"` or `--show <id>` for details)",
        )
    print(text)
    return 0


def _has_angle(text, ang):
    """ASCII 查询角度按词边界匹配，避免 AI ⊂ Email / build ⊂ Rebuild；CJK 保持子串匹配。"""
    if not text or not ang:
        return False
    if _RE_CJK.search(ang):
        return ang in text
    return re.search(r"(?<![A-Za-z0-9_])" + re.escape(ang) + r"(?![A-Za-z0-9_])", text) is not None


def _count_angle(text, ang):
    if not text or not ang:
        return 0
    if _RE_CJK.search(ang):
        return text.count(ang)
    return len(re.findall(r"(?<![A-Za-z0-9_])" + re.escape(ang) + r"(?![A-Za-z0-9_])", text))


def _kw_match(ang, k):
    """关键词匹配: 完全相等最强; 子串仅在较短一方足够「有信息量」且英文满足词边界时成立(防 AI ⊂ AI味 / build ⊂ rebuild 误伤)。"""
    if ang == k:
        return 3.5
    short, long_ = (ang, k) if len(ang) <= len(k) else (k, ang)
    if short and short in long_:
        cjk = len(_RE_CJK.findall(short))
        if cjk >= 2:
            return 2.0
        if cjk == 0 and len(short) >= 4 and _has_angle(long_, short):
            return 2.0
    return 0.0


def _score_candidates(candidates, angles):
    """批量给候选节点按各角度打分: 预分词查询角度(支持 camelCase/snake_case 复合标识符)、每节点惰性缓存一次词袋。"""
    parsed = []
    for a in angles:
        raw_a = (a or "").strip()
        ang = raw_a.lower()
        ang_toks = tokenize(raw_a)
        sub_toks = set(_split_identifier(raw_a)) if (raw_a and not _RE_CJK.search(raw_a)) else set()
        is_compound = len(sub_toks) >= 2
        parsed.append((ang, ang_toks, sub_toks, is_compound))
    per = {}
    for n in candidates:
        title_raw = n.get("title") or ""
        title = title_raw.lower()
        kws_raw = list(n.get("keywords") or [])
        kws = [k.lower() for k in kws_raw]
        summ_raw = n.get("summary") or ""
        summ = summ_raw.lower()
        n_toks = None
        scores = []
        for ang, ang_toks, sub_toks, is_compound in parsed:
            if not ang:
                scores.append(0.0)
                continue
            s = 0.0
            if len(ang) >= 2 and _has_angle(title, ang):
                s += 4.0
            if kws:
                best_k = 0.0
                for k in kws:
                    m = _kw_match(ang, k)
                    if m > best_k:
                        best_k = m
                        if best_k >= 3.5:
                            break
                s += best_k
            if len(ang) >= 2 and _has_angle(summ, ang):
                s += 2.0
            if s == 0.0 and ang_toks:
                if n_toks is None:
                    n_toks = tokenize(title_raw + " " + " ".join(kws_raw) + " " + summ_raw)
                hit_toks = ang_toks & n_toks
                ov = len(hit_toks)
                # 1) 复合标识符(如 SnrCalClntTforEmCircFltSts / CDD_FH_SNR_CHILLER_REF_FLT / VBATT_Switch):
                #    子词命中 >=2 个或命中 >=1 个长度 >=5 的专有子词即可召回(按命中子词数计分)
                if is_compound:
                    sub_hits = sub_toks & n_toks
                    if len(sub_hits) >= 2 or any(len(t) >= 5 for t in sub_hits):
                        s += min(3.2, len(sub_hits) * 1.1)
                if s == 0.0:
                    # 2) 常规兜底门槛: 命中 token 须覆盖角度的大半; 英文须至少一个长 token(>=4),
                    #    纯中文因 bigram 长度固定为 2, 要求至少 2 个中文 bigram 命中(防单 2-gram 假命中)
                    has_strong_tok = (
                        any(len(t) >= 4 for t in hit_toks)
                        or (bool(_RE_CJK.search(ang)) and sum(1 for t in hit_toks if _RE_CJK.search(t)) >= 2)
                    )
                    if ov and ov * 2 >= len(ang_toks) and has_strong_tok:
                        s += min(1.8, ov * 0.6)
            scores.append(s)
        per[n["id"]] = scores
    return per


_RE_REF_LINE = re.compile(r":L?\d+(?:-L?\d+)?$")


def strip_ref_anchor(r):
    """去掉本地 ref 末尾可选的 #symbol 或 :120-150 锚点(保留盘符与 URL)。"""
    r = (r or "").strip()
    if not r or r.startswith(("http://", "https://")):
        return r
    r = re.sub(r"#[^/\\]+$", "", r)
    return _RE_REF_LINE.sub("", r)


def _local_ref_path(root, r):
    if r.startswith(("http://", "https://")):
        return ""
    for cand in (r, strip_ref_anchor(r)):
        if not cand:
            continue
        full = cand if os.path.isabs(cand) else os.path.join(paths(root)["root"], cand)
        if os.path.isfile(full) and full.lower().endswith(BODY_EXTS):
            try:
                if os.path.getsize(full) <= BODY_MAX_BYTES:
                    return full
            except OSError:
                pass
    return ""


_BODY_CACHE = {}   # {(path, mtime_ns, size): text} 进程内缓存, MCP 长驻进程受益; 上限防膨胀
_BODY_CACHE_MAX = 64


def _body_text(full):
    try:
        st = os.stat(full)
        key = (full, st.st_mtime_ns, st.st_size)
    except OSError:
        return ""
    if key in _BODY_CACHE:
        return _BODY_CACHE[key]
    try:
        with io.open(full, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return ""
    if len(_BODY_CACHE) >= _BODY_CACHE_MAX:
        _BODY_CACHE.clear()
    _BODY_CACHE[key] = text
    return text


def body_hits(root, cand_nodes, angles):
    """正文兜底: 扫描节点 refs 指向的本地文件, 只返回 {节点id: (分数, 命中角度)}, 永不返回正文。
    纯大写 ASCII 缩写(如 CAN/PWM)按原大小写匹配, 避免 CAN 撞上英文情态动词 can；其余角度不区分大小写。"""
    raw_angles = []
    for a in angles:
        s = a.strip()
        if len(s) >= 2 and all(x.lower() != s.lower() for x in raw_angles):
            raw_angles.append(s)
    if not raw_angles:
        return {}
    out = {}
    for n in cand_nodes:
        sc, hit = 0.0, []
        for r in n.get("refs") or []:
            full = _local_ref_path(root, r)
            if not full:
                continue
            text = _body_text(full)
            low_text = None
            for ang in raw_angles:
                if ang.isascii() and ang.isupper():
                    c = _count_angle(text, ang)
                else:
                    if low_text is None:
                        low_text = text.lower()
                    c = _count_angle(low_text, ang.lower())
                if c:
                    sc += min(3.0, 1.5 + 0.3 * c)
                    ang_low = ang.lower()
                    if ang_low not in hit:
                        hit.append(ang_low)
        if sc > 0:
            out[n["id"]] = (sc, hit)
    return out


def _propagate(data, ms_map, alpha=PROP_ALPHA, hops=PROP_HOPS):
    """沿联想图把相关度传播 1~2 跳: r = ms + Σ edgescale(w)·ms(源) 的回流。
    返回 ({nid: r}, {nid: 传播路径})。统一替代旧五因子扩散: 跨枝联想即高 r 的他枝节点。"""
    graph = build_graph(data)
    r = dict(ms_map)
    why = {}
    cur = {nid: v for nid, v in ms_map.items() if v > 0}
    came_from = {}
    for _hop in range(hops):
        nxt = {}
        for src in sorted(cur):
            if cur[src] <= 0:
                continue
            prev_src = came_from.get(src)
            nbs = graph.get(src, {})
            if not nbs:
                continue
            # Hub 度数阻尼(对齐 PPR): 1~2 条边的专精节点不打折, 高连接数 hub 平滑衰减防过度广播
            deg_damp = 1.0 / math.sqrt(max(1.0, len(nbs) / 2.0))
            for nb, w in nbs.items():
                if nb not in r or nb == prev_src:
                    continue
                delta = alpha * deg_damp * (w / (w + 2.0)) * cur[src]
                if nb not in nxt or delta > nxt[nb][0]:
                    nxt[nb] = (delta, "%s→%s" % (src, nb), src)
        if not nxt:
            break
        for nb, (delta, path, _src) in nxt.items():
            r[nb] = r.get(nb, 0.0) + delta
            if nb not in why:
                why[nb] = path
        cur = {nb: d for nb, (d, _p, _s) in nxt.items()}
        came_from = {nb: s for nb, (_d, _p, s) in nxt.items()}
    return r, why


def _angle_idf_weights(per, n_angles, n_docs):
    """多词查询轻量 BM25-IDF 权重: 稀缺术语权重 > 泛词, 归一化后钳位到 [0.7, 1.3]; 单词或极小树保持 1.0。
    归一化均值只统计有命中的角度(df>0), 完全未命中的角度不拖低其他角度权重。"""
    if n_angles < 2 or n_docs < 6:
        return [1.0] * n_angles
    raw, dfs = [], []
    for i in range(n_angles):
        df = sum(1 for v in per.values() if v[i] > 0.0)
        dfs.append(df)
        raw.append(math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5)))
    active = [raw[i] for i in range(n_angles) if dfs[i] > 0]
    if not active:
        return [1.0] * n_angles
    mean_r = sum(active) / float(len(active))
    if mean_r <= 1e-9:
        return [1.0] * n_angles
    return [max(0.7, min(1.3, raw[i] / mean_r)) if dfs[i] > 0 else 1.0 for i in range(n_angles)]


def _rank_rows(data, root, angles, demote_ids=()):
    """统一评分引擎内部实现: 返回 (rows, weak_angles, idf_w)。"""
    nodes = data.get("nodes", {})
    root_id = data.get("root", "root")
    candidates = [n for nid, n in nodes.items() if nid != root_id and n.get("status") != "archived"]
    if not candidates or not angles:
        return [], list(angles or []), []
    per = _score_candidates(candidates, angles)
    weak_angles = [ang for i, ang in enumerate(angles) if max(v[i] for v in per.values()) < STRONG_HIT]
    body = body_hits(root, candidates, weak_angles) if weak_angles else {}
    idf_w = _angle_idf_weights(per, len(angles), len(candidates))
    w_per = {nid: [sc * idf_w[i] for i, sc in enumerate(scores)] for nid, scores in per.items()}
    own_map = {}
    inh_map = {}
    raw_ms_map = {}
    n_angles = len(angles)
    for n in candidates:
        nid = n["id"]
        body_sc = body[nid][0] if nid in body else 0.0
        raw_meta = sum(per[nid])
        own_meta = sum(w_per[nid])
        own_ms = own_meta + body_sc
        own_map[nid] = own_ms
        raw_ms_map[nid] = raw_meta + body_sc
        meta_angles = {i for i, sc in enumerate(per[nid]) if sc > 0.0}
        body_angles_set = set()
        if nid in body:
            hit_lower = {str(a).lower() for a in body[nid][1]}
            body_angles_set = {i for i, ang in enumerate(angles) if ang.lower() in hit_lower}
        covered = meta_angles | body_angles_set
        inh = 0.0
        # 树形上下文软继承: 仅当子节点元数据自身达标且覆盖至少一半查询角度时,
        # 才继承祖先未覆盖角度; 继承取未覆盖角度均值并封顶 0.5×自身分,
        # 防止多角度查询下继承分随角度数线性放大、压过直接命中，也避免纯正文/弱兜底解锁继承。
        if meta_angles and raw_meta >= CORE_MIN and len(covered) * 2 >= n_angles:
            ancs = [a for a in ancestors(data, nid) if a in w_per]
            uncovered = [i for i in range(n_angles) if i not in covered]
            if ancs and uncovered:
                inh_sum = 0.0
                for i in uncovered:
                    best_a = 0.0
                    for dep, aid in enumerate(ancs):
                        av = w_per[aid][i]
                        if av > 0.0:
                            cand_v = ANCESTOR_INHERIT * (ANCESTOR_DECAY ** dep) * av
                            if cand_v > best_a:
                                best_a = cand_v
                    inh_sum += best_a
                inh = inh_sum / float(len(uncovered))
                inh = min(inh, ANCESTOR_INHERIT * own_ms)
        inh_map[nid] = inh
    # 仅直接匹配分参与联想图传播: 继承分只用于本节点自身排序, 不再沿图二次放大 hub
    rel_map, why = _propagate(data, own_map)
    demote = set(demote_ids or ())
    rows = []
    for n in candidates:
        nid = n["id"]
        inh = inh_map[nid]
        ms = own_map[nid] + inh
        raw_ms = raw_ms_map[nid]
        rel = rel_map.get(nid, 0.0) + inh
        if ms <= 0 and rel <= 0:
            continue
        prior = 1.0 + PRIOR_MAX * min(int(n.get("score", 0)), 20) / 20.0
        novelty = NOVELTY_DISCOUNT if nid in demote else 1.0
        tag = ""
        if nid in body:
            tag = "正文:%s" % "/".join(body[nid][1])
        if nid in why and raw_ms < CORE_MIN:
            tag = ("+" + why[nid]) if tag else why[nid]
        rows.append({
            "node": n, "ms": ms, "raw_ms": raw_ms, "inherit": inh, "per_angle": w_per[nid],
            "body": body[nid][0] if nid in body else 0.0,
            "body_angles": body[nid][1] if nid in body else [],
            "relevance": rel, "prior": prior, "novelty": novelty,
            "final": rel * prior * novelty, "tag": tag,
        })
    rows.sort(key=lambda x: (-x["final"], -x["ms"], x["node"]["id"]))
    return rows, weak_angles, idf_w


def rank_candidates(data, root, angles, demote_ids=()):
    """统一评分引擎: relevance(IDF匹配+祖先软继承+正文+度数阻尼传播) × prior(有界热度) × novelty(短期折扣)。
    若 root 下存在 memory/aliases.json 则先做双向同义词扩展。"""
    exp_angles = expand_angles(angles, load_aliases(root))
    rows, weak_angles, _idf = _rank_rows(data, root, exp_angles, demote_ids=demote_ids)
    return rows, weak_angles


def _select_core_rows(data, rows, n_core):
    """核心选位: raw_ms 达标(CORE_MIN 按未经 IDF 缩放的原始匹配判定)前 n_core,
    子胜父让位: 已有更末端后代入选则跳过其祖先; 返回 (core_rows, suppressed_ids)。
    被折叠祖先按核心最终集合统一计算, 不受选满 n_core 后提前 break 影响。"""
    core_rows = []
    picked_ancestors = set()
    for r in rows:
        if r["raw_ms"] < CORE_MIN:
            continue
        nid = r["node"]["id"]
        if nid in picked_ancestors:
            continue
        core_rows.append(r)
        picked_ancestors.update(ancestors(data, nid))
        if len(core_rows) >= n_core:
            break
    core_ids = {r["node"]["id"] for r in core_rows}
    eligible_ids = {r["node"]["id"] for r in rows if r["raw_ms"] >= CORE_MIN}
    suppressed = set()
    for r in core_rows:
        suppressed.update(a for a in ancestors(data, r["node"]["id"]) if a in eligible_ids)
    suppressed -= core_ids
    return core_rows, suppressed


def _pick_results(data, rows, n_core=3, n_extra=1):
    """从已排序 rows 选出核心 + 补充位, 返回 (results, weak_flag)。"""
    if not rows:
        return [], True
    core_rows, suppressed_ids = _select_core_rows(data, rows, n_core)
    picked = [("核心", r["node"], r["tag"]) for r in core_rows]
    picked_ids = {r["node"]["id"] for r in core_rows} | suppressed_ids
    if n_extra > 0:
        core_branches = {top_branch(data, r["node"]["id"]) for r in core_rows}
        # 补充位策略: 默认取 final 最高未入选者; 若存在不同主干且分数≥其 60%, 优先他枝。
        # 跨枝是多样性增益而非门票——强相关冷枝(7.5)不应让位给弱传播他枝(0.96)。
        rest = [r for r in rows if r["node"]["id"] not in picked_ids]
        extra = None
        if rest:
            best = rest[0]
            cross_best = None
            for r in rest:
                if core_rows and top_branch(data, r["node"]["id"]) not in core_branches:
                    cross_best = r
                    break
            extra = cross_best if (cross_best is not None and cross_best["final"] >= 0.6 * best["final"]) else best
        if extra is not None:
            en = extra["node"]
            cross = bool(core_branches) and top_branch(data, en["id"]) not in core_branches
            kind = "跨枝联想" if cross else ("联想" if extra["raw_ms"] < CORE_MIN else "冷枝")
            picked.append((kind, en, extra["tag"]))
    return picked[: n_core + max(0, n_extra)], (not core_rows)


def search_compact(data, root, angles, n_core=3, n_extra=1, demote_ids=()):
    """统一引擎检索(供 step.py 用): 核心 = 原始匹配达标的前 n_core(子胜父让位: 已有更末端后代入选则跳过其祖先);
    补充位 = 同一排序最高分未入选者, 若有分数接近(≥60%)的他枝节点则优先他枝保多样性。
    返回 (results, weak_flag), results = [(tag, node, detail)]。"""
    rows, _weak = rank_candidates(data, root, angles, demote_ids=demote_ids)
    return _pick_results(data, rows, n_core=n_core, n_extra=n_extra)


def explain_compact(data, root, angles, n_core=3, n_extra=1, demote_ids=()):
    """Explain recall scoring: per-angle scores, ancestor inheritance, IDF weights, body fallback,
    unified relevance/prior/novelty factors and final selection."""
    exp_angles = expand_angles(angles, load_aliases(root))
    ranked, weak_angles, idf_w = _rank_rows(data, root, exp_angles, demote_ids=demote_ids)
    rows = [{
        "id": r["node"]["id"],
        "title": r["node"].get("title", ""),
        "per_angle": r["per_angle"],
        "inherit": r["inherit"],
        "body": r["body"],
        "body_angles": r["body_angles"],
        "relevance": r["relevance"],
        "prior": r["prior"],
        "novelty": r["novelty"],
        "total": r["final"],
    } for r in ranked]
    results, weak = _pick_results(data, ranked, n_core=n_core, n_extra=n_extra)
    return {"angles": exp_angles, "weak_angles": weak_angles, "idf": idf_w,
            "rows": rows, "results": results, "weak": weak}


def cmd_explain(a):
    data = load_tree(a.root, readonly=True)
    angles = parse_query(a.q)
    lg = resolve_lang(getattr(a, "lang", None), text=a.q, data=data)
    if not angles:
        print(tr(lg, "✗ 需要查询词", "✗ Query required"))
        return 1
    ex = explain_compact(data, a.root, angles)
    print(tr(lg, "== 查询解释: %s ==", "== Query Explain: %s ==") % " / ".join(angles))
    print(tr(lg, "弱角度(触发正文兜底): %s", "Weak angles (body fallback): %s") % (
        ", ".join(ex["weak_angles"]) or "-"))
    if ex.get("idf"):
        print(tr(lg, "IDF角度权重: %s", "IDF weights: %s") % "/".join("%.2f" % x for x in ex["idf"]))
    for row in ex["rows"][:12]:
        inh_s = (" inh=%.2f" % row["inherit"]) if row.get("inherit", 0.0) > 0 else ""
        print(tr(lg,
                 "  - `%s` %s | total=%.2f | per_angle=%s%s | body=%.2f(%s) | rel=%.2f prior=%.2f nov=%.2f",
                 "  - `%s` %s | total=%.2f | per_angle=%s%s | body=%.2f(%s) | rel=%.2f prior=%.2f nov=%.2f") % (
            row["id"], row["title"][:30], row["total"],
            "/".join("%.1f" % x for x in row["per_angle"]), inh_s,
            row["body"], ",".join(row["body_angles"]) or "-",
            row["relevance"], row["prior"], row["novelty"]))
    print(tr(lg, "最终入选:", "Final selection:"))
    for kind, n, detail in ex["results"]:
        print("  - [%s] `%s` %s | %s" % (kind, n["id"], n.get("title", "")[:30], detail))
    return 0


def nearest_titles(data, angles, top_k=3):
    """空结果兜底: 按词袋重合取最接近的候选标题帮用户改词;
    零重合时按热度取最近活跃标题, 保证空结果永远有可行动的线索。"""
    nodes = data.get("nodes", {})
    root_id = data.get("root", "root")
    q_toks = set()
    for ang in angles or []:
        q_toks |= tokenize(ang.lower())
    rows = []
    for nid, n in nodes.items():
        if nid == root_id or n.get("status") == "archived":
            continue
        ov = len(q_toks & node_tokens(n)) if q_toks else 0
        rows.append((ov, int(n.get("score", 0)), nid, n.get("title") or ""))
    if not rows:
        return []
    if any(r[0] > 0 for r in rows):
        rows.sort(key=lambda x: (-x[0], -x[1], x[2]))
    else:
        rows.sort(key=lambda x: (-x[1], x[2]))
    return [(nid, title) for _, _, nid, title in rows[:top_k]]


def cmd_query(a):
    data = load_tree(a.root, readonly=True)
    lg = resolve_lang(getattr(a, "lang", None), text=getattr(a, "q", ""), data=data)
    nodes = data["nodes"]
    root_id = data["root"]
    brief = bool(getattr(a, "brief", False))
    n_core = a.core if getattr(a, "core", None) is not None else (3 if brief else 5)
    n_cross = a.cross if getattr(a, "cross", None) is not None else (1 if brief else 2)
    n_cold = a.cold if getattr(a, "cold", None) is not None else (1 if brief else 2)
    angles = parse_query(a.q)
    if not angles:
        print(tr(lg, '✗ 需要查询词，如: python tree.py query "主题词,反面词,跨界词"',
                 '✗ Query required, e.g. python tree.py query "topic,risk,cross_domain"'))
        return 1

    candidates = [n for nid, n in nodes.items() if nid != root_id and n.get("status") != "archived"]
    if not candidates:
        print(tr(lg, "(记忆树为空) 任务后若有可复用结论，用 `tree.py add` 挂树。",
                 "(empty tree) Add reusable takeaways after tasks with `step.py -n` or `tree.py add`."))
        return 0

    # 统一评分: relevance × prior × novelty(本命令无会话上下文, novelty=1)
    ranked, _weak = rank_candidates(data, a.root, angles)
    core_rows, suppressed_ids = _select_core_rows(data, ranked, n_core)
    core = [(r["final"], r["ms"], r["node"], r["tag"]) for r in core_rows]
    core_ids = {x[2]["id"] for x in core}
    core_branches = {top_branch(data, nid) for nid in core_ids}

    # 2. 联想区: 同一排序中核心之外的派生相关节点(跨枝优先, 标注传播路径)
    cross = []
    for r in ranked:
        if len(cross) >= n_cross:
            break
        nid = r["node"]["id"]
        if nid in core_ids or nid in suppressed_ids or r["raw_ms"] >= CORE_MIN:
            continue
        kind = "跨枝联想" if (core_branches and top_branch(data, nid) not in core_branches) else "联想"
        cross.append((r["final"], ("%s %s" % (kind, r["tag"])).strip(), r["node"]))
    used_ids = core_ids | suppressed_ids | {n["id"] for _, _, n in cross}

    # 3. 冷枝: 相关但冷(同一排序的弱匹配尾部) + 随机灵感(含已归档)
    rel_pool = [r for r in ranked if r["node"]["id"] not in used_ids and r["raw_ms"] < CORE_MIN]
    n_rel = n_cold - 1 if n_cold >= 2 else n_cold
    cold = [(r["node"], "相关但冷") for r in rel_pool[:n_rel]]
    taken = used_ids | {n["id"] for n, _ in cold}
    cur_round = int(data.get("round", 0))

    seed_h = hashlib.md5(("%d:%s" % (cur_round, a.q)).encode("utf-8")).hexdigest()
    rnd_pool = []
    for nid, n in nodes.items():
        if nid == root_id or nid in taken or n.get("merged_into"):
            continue
        seen = int(n.get("seen", 0))
        idle = max(0, cur_round - int(n.get("last_round", 0)))
        tie = int(hashlib.md5((seed_h + nid).encode("utf-8")).hexdigest()[:6], 16) / 16777216.0
        ucb = (1.0 / (1.0 + seen)) * (1.0 + 0.1 * idle) + (0.05 if top_branch(data, nid) not in core_branches else 0.0) + tie * 0.3
        rnd_pool.append((ucb, n))
    rnd_pool.sort(key=lambda x: -x[0])
    for _, n in rnd_pool[: max(0, n_cold - len(cold))]:
        cold.append((n, "已归档打捞" if n.get("status") == "archived" else "随机灵感"))

    # 输出
    def fmt(n, extra=""):
        refs = ", ".join(n.get("refs") or []) or tr(lg, "(无链接)", "(no refs)")
        ex = (" | " + extra) if extra else ""
        if is_expired(n):
            ex += tr(lg, " [已过期]", " [EXPIRED]")
        if brief:
            return tr(lg, "  - `%s` (热:%d) **%s**%s\n    %s | 链接: %s",
                      "  - `%s` (score:%d) **%s**%s\n    %s | refs: %s") % (
                n["id"], int(n.get("score", 0)), n["title"], ex, n.get("summary", ""), refs
            )
        return tr(lg, "  - `%s` (热:%d, 见:%d, 用:%d | %s) **%s**%s\n    摘要: %s\n    链接: %s",
                  "  - `%s` (score:%d, seen:%d, used:%d | %s) **%s**%s\n    Summary: %s\n    Refs: %s") % (
            n["id"], int(n.get("score", 0)), int(n.get("seen", 0)), int(n.get("used", 0)),
            path_str(data, n["id"]), n["title"], ex, n.get("summary", ""), refs
        )

    print(tr(lg, "== Memory Anywhere 三区查树: %s ==", "== Memory Anywhere 3-Zone Query: %s ==") % " / ".join(angles))
    print(tr(lg, "\n[1. 核心主枝 (%d)]", "\n[1. Core (%d)]") % len(core))
    if core:
        for _, ms, n, tag in core:
            t_disp = tag.replace("正文:", "body:") if (lg != "zh" and tag.startswith("正文:")) else tag
            if lg == "zh" and t_disp.startswith("正文:"):
                t_disp = "正文命中:" + t_disp[len("正文:"):]
            print(fmt(n, tr(lg, "匹配:%.1f%s", "match:%.1f%s") % (ms, (" " + t_disp) if t_disp else "")))
    else:
        print(tr(lg, "  (0 命中)", "  (0 hits)"))

    print(tr(lg, "\n[2. 联想扩散 (%d)]", "\n[2. Associations (%d)]") % len(cross))
    if cross:
        for _, w, n in cross:
            w_disp = w.replace("跨枝联想", "cross-branch").replace("联想", "assoc").replace("+共享词:", "+shared:") if lg != "zh" else w
            print(fmt(n, w_disp))
    else:
        print(tr(lg, "  (暂无联想)", "  (none)"))

    print(tr(lg, "\n[3. 冷枝打捞 (%d)]", "\n[3. Cold Salvage (%d)]") % len(cold))
    if cold:
        cold_map = {"相关但冷": "related/cold", "已归档打捞": "archived salvage", "随机灵感": "random spark"}
        for n, w in cold:
            print(fmt(n, cold_map.get(w, w) if lg != "zh" else w))
    else:
        print(tr(lg, "  (树中无其余冷枝)", "  (none)"))

    all_top = {top_branch(data, n["id"]) for n in candidates}
    print("")
    if len(angles) >= 2 and len(core_branches) <= 1 and len(all_top) >= 2:
        print(tr(lg,
                 "⚠ [发散提醒] %d 个查询角度全部落在单一主干，可参考上方联想/冷枝或换跨界词。",
                 "⚠ [Divergence] All %d query angles landed in one trunk; check associations/cold hits or try cross-domain terms.") % len(angles))

    shown = [n["id"] for _, _, n, _ in core] + [n["id"] for _, _, n in cross] + [n["id"] for n, _ in cold]
    try:
        if shown:
            with tree_lock(a.root):
                fresh = load_tree(a.root)
                for nid in shown:
                    if nid in fresh["nodes"]:
                        fresh["nodes"][nid]["seen"] = int(fresh["nodes"][nid].get("seen", 0)) + 1
                save_tree(fresh, a.root, rebuild_md=False)
                log_event({"op": "query", "angles": angles, "core": [n["id"] for _, _, n, _ in core], "shown": shown}, a.root)
        else:
            log_event({"op": "query", "angles": angles, "core": [], "shown": []}, a.root)
    except PermissionError:
        pass
    return 0


def spill_summary(root, nid, n, old, heading="旧摘要"):
    """把超长/旧摘要追加到 work/notes/<id>.md 并挂为 ref(正文兜底仍可搜到), 返回相对路径。"""
    rel = "work/notes/%s.md" % nid
    full = os.path.join(paths(root)["work"], "notes", nid + ".md")
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with io.open(full, "a", encoding="utf-8", newline="\n") as f:
        f.write("## %s %s %s\n\n%s\n\n" % (today_str(), n.get("title", ""), heading, old))
    refs = n.setdefault("refs", [])
    if rel not in refs:
        refs.append(rel)
    return rel


def enforce_summary_hard_limit(root, nid, n, heading="全文"):
    """摘要超过 SUMMARY_HARD_LIMIT 时将全文外溢到 work/notes/<id>.md 并截断，返回 (spilled, orig_len, rel)。"""
    text = n.get("summary") or ""
    orig_len = len(text)
    if orig_len <= SUMMARY_HARD_LIMIT:
        return False, orig_len, ""
    rel = spill_summary(root, nid, n, text, heading=heading)
    n["summary"] = text[: SUMMARY_HARD_LIMIT - 1].rstrip() + "…"
    return True, orig_len, rel


def cmd_add(a):
    with tree_lock(a.root):
        return _cmd_add_locked(a)


def _cmd_add_locked(a):
    data = load_tree(a.root)
    lg = resolve_lang(getattr(a, "lang", None), text="%s %s %s" % (a.title or "", a.summary or "", a.kw or ""), data=data)
    nodes = data["nodes"]
    root_id = data["root"]
    if a.status not in VALID_STATUS:
        print(tr(lg, "✗ --status 仅允许: %s", "✗ Invalid --status, allowed: %s") % "/".join(VALID_STATUS))
        return 1
    if a.origin not in VALID_ORIGIN:
        print(tr(lg, "✗ --origin 仅允许: %s", "✗ Invalid --origin, allowed: %s") % "/".join(VALID_ORIGIN))
        return 1

    kws = parse_list(a.kw)
    summary = (a.summary or "").strip()
    title = (a.title or "").strip()
    vu, vu_err = normalize_valid_until(getattr(a, "valid_until", ""))
    if vu_err:
        print(tr(lg, "✗ --valid-until 需为 YYYY-MM-DD: %s", "✗ --valid-until must be YYYY-MM-DD: %s") % vu_err)
        return 1
    if not title or not summary:
        print(tr(lg, "✗ --title 与 --summary 必填", "✗ --title and --summary are required"))
        return 1

    par = (a.parent or "auto").strip()
    if par == "auto":
        par = suggest_parent(data, title, kws, summary)
    if par not in nodes:
        print(tr(lg, "✗ 父节点不存在: %s", "✗ Parent node not found: %s") % par)
        return 1
    if par != root_id and nodes[par].get("status") == "archived":
        print(tr(lg, "✗ 父节点已归档，不能挂载: %s", "✗ Parent node is archived: %s") % par)
        return 1

    refs = [r.strip() for r in (a.ref or []) if r.strip()]
    links = [x.strip() for x in (a.link or []) if x.strip() and x.strip() in nodes]
    bad_links = [x.strip() for x in (a.link or []) if x.strip() and x.strip() not in nodes]

    nid = "n-%04d" % int(data.get("next_id", 1))
    data["next_id"] = int(data.get("next_id", 1)) + 1
    ts = today_str()
    node = {
        "id": nid,
        "parent": par,
        "title": title,
        "keywords": kws,
        "summary": summary,
        "refs": refs,
        "links": links,
        "assoc": {},
        "status": a.status,
        "origin": a.origin,
        "pin": bool(a.pin),
        "score": 3 if a.pin else 0,
        "seen": 0,
        "used": 0,
        "expires_when": (a.expires or "").strip(),
        "valid_until": vu,
        "created": ts,
        "updated": ts,
        "last_used": "",
        "last_round": int(data.get("round", 0)),
    }
    # 同主题重复软预警(只提示不拦截)
    sim_warn = None
    new_toks = node_tokens(node)
    if len(new_toks) >= 2:
        best_j, best_id = 0.0, ""
        for oid, on in nodes.items():
            if oid == root_id or on.get("status") == "archived":
                continue
            otoks = node_tokens(on)
            if len(otoks) < 2:
                continue
            jac = len(new_toks & otoks) / float(len(new_toks | otoks))
            if jac > best_j:
                best_j, best_id = jac, oid
        if best_j >= DUP_WARN_JACCARD and best_id:
            sim_warn = (best_id, nodes[best_id]["title"][:24], best_j)

    spilled, orig_sum_len, spill_rel = enforce_summary_hard_limit(a.root, nid, node)
    nodes[nid] = node
    auto_links = auto_associate(data, nid)
    save_tree(data, a.root, rebuild_md=True)
    log_event({"op": "add", "id": nid, "parent": par, "origin": a.origin, "status": a.status}, a.root)

    print(tr(lg, "✓ 已挂树: `%s` → 父:`%s` (%s)", "✓ Added `%s` -> parent:`%s` (%s)") % (nid, par, path_str(data, nid)))
    if auto_links:
        print(tr(lg, "  ~ 自动联想: %s", "  ~ Auto-linked: %s") % ", ".join("`%s`(%s)" % (x, nodes[x]["title"][:16]) for x in auto_links))
    if sim_warn:
        print(tr(lg,
                 "⚠ 疑似与现有节点 `%s`(%s) 高度相似(重合 %.2f)，同主题优先 `tree.py update` 或后续 `tidy.py merge`",
                 "⚠ High similarity with `%s`(%s) (overlap %.2f); prefer updating or `tidy.py merge`") % sim_warn)
    if len(kws) > KW_SOFT_LIMIT:
        print(tr(lg,
                 "⚠ 关键词偏多(%d个 > %d): 建议控制在 4~8 个核心词，避免泛匹配污染检索",
                 "⚠ Too many keywords (%d > %d): keep 4-8 core terms to avoid noisy recall") % (len(kws), KW_SOFT_LIMIT))
    if spilled:
        print(tr(lg,
                 "⚠ 摘要超 %d 字硬限(%d字): 全文已移入 %s，摘要已截断；建议用 `tree.py update %s --summary \"40~140字结论\"` 精简",
                 "⚠ Summary exceeded %d-char hard limit (%d chars): full text saved to %s and summary truncated; tighten via `tree.py update %s --summary \"40-140 char takeaway\"`") % (
            SUMMARY_HARD_LIMIT, orig_sum_len, spill_rel, nid))
    elif orig_sum_len > SUMMARY_SOFT_LIMIT:
        print(tr(lg,
                 "⚠ 摘要偏长(%d字 > %d): 建议 40~140 字(140 字内召回零截断)，正文请放文件用 --ref 指向",
                 "⚠ Summary long (%d chars > %d): aim for 40-140 chars (zero recall truncation); store full text in a file and link via --ref") % (orig_sum_len, SUMMARY_SOFT_LIMIT))
    elif 0 < orig_sum_len < SUMMARY_SHORT_LIMIT:
        print(tr(lg,
                 "⚠ 摘要偏短(%d字 < %d): 建议写明具体结论/根因/口径，避免仅留目录标题",
                 "⚠ Summary short (%d chars < %d): include the concrete takeaway/root cause/rule, not just a bare label") % (orig_sum_len, SUMMARY_SHORT_LIMIT))
    if a.status == "done" and not refs:
        print(tr(lg,
                 "⚠ 已完成节点未挂 --ref 链接（若有对应文件或URL，建议用 `tree.py update %s --add-ref ...` 补上）",
                 "⚠ Done node has no --ref (attach a file/URL via `tree.py update %s --add-ref ...`)") % nid)
    if bad_links:
        print(tr(lg, "⚠ 忽略不存在的虫洞链接: %s", "⚠ Ignored missing --link IDs: %s") % ", ".join(bad_links))
    if par == root_id and a.origin == "self" and not any(r.startswith(("http://", "https://")) for r in refs):
        print(tr(lg, "提示: 新开一级主干建议先查外部成熟方案 (adopt/extend/build)",
                 "Tip: before opening a new top-level trunk, check existing solutions (adopt/extend/build)"))
    return 0


def cmd_update(a):
    with tree_lock(a.root):
        return _cmd_update_locked(a)


def _cmd_update_locked(a):
    data = load_tree(a.root)
    lg = resolve_lang(getattr(a, "lang", None), text="%s %s %s" % (a.title or "", a.summary or "", a.add_kw or ""), data=data)
    nodes = data["nodes"]
    root_id = data["root"]
    target_id, redirected = resolve_merged(nodes, a.id, root_id)
    if target_id not in nodes or target_id == root_id:
        print(tr(lg, "✗ 节点不存在或不可改: %s", "✗ Node not found or immutable: %s") % a.id)
        return 1
    if redirected:
        print(tr(lg, "↳ `%s` 已并入 `%s`，自动更新至 `%s`", "↳ `%s` was merged into `%s`; updating `%s` instead") % (a.id, target_id, target_id))
    n = nodes[target_id]
    promoted_kids, promoted_parent = [], ""
    vu_provided = hasattr(a, "valid_until") and a.valid_until is not None
    vu_new = None
    if vu_provided:
        vu_new, vu_err = normalize_valid_until(a.valid_until)
        if vu_err:
            print(tr(lg, "✗ --valid-until 需为 YYYY-MM-DD: %s", "✗ --valid-until must be YYYY-MM-DD: %s") % vu_err)
            return 1
    will_change = bool(
        a.title or a.summary or a.status or a.origin
        or getattr(a, "set_kw", None) is not None or a.add_kw or a.add_ref or a.add_link
        or a.expires is not None or a.pin or a.unpin or vu_provided
    )
    if will_change:
        record_revision(a.root, target_id, node_snapshot(n), "tree_update")
    if a.title:
        n["title"] = a.title.strip()
    if a.summary:
        n["summary"] = a.summary.strip()
    if a.status:
        if a.status not in VALID_STATUS:
            print(tr(lg, "✗ --status 无效", "✗ Invalid --status"))
            return 1
        if a.status == "archived" and n.get("status") != "archived":
            promoted_kids, promoted_parent = promote_children(data, target_id)
        n["status"] = a.status
    if a.origin:
        if a.origin not in VALID_ORIGIN:
            print(tr(lg, "✗ --origin 无效", "✗ Invalid --origin"))
            return 1
        n["origin"] = a.origin
    if getattr(a, "set_kw", None) is not None:
        n["keywords"] = parse_list(a.set_kw)
    if a.add_kw:
        for k in parse_list(a.add_kw):
            if k not in n["keywords"]:
                n["keywords"].append(k)
    if a.add_ref:
        for r in a.add_ref:
            r = r.strip()
            if r and r not in n["refs"]:
                n["refs"].append(r)
    if a.add_link:
        for lk in a.add_link:
            lk = lk.strip()
            if lk in nodes and lk != target_id and lk not in n["links"]:
                n["links"].append(lk)
    if a.expires is not None:
        n["expires_when"] = a.expires.strip()
    if vu_provided:
        n["valid_until"] = vu_new
    if a.pin:
        n["pin"] = True
        n["score"] = max(3, int(n.get("score", 0)))
    if a.unpin:
        n["pin"] = False
    spilled, orig_sum_len, spill_rel = (False, len(n.get("summary", "")), "")
    if a.summary:
        spilled, orig_sum_len, spill_rel = enforce_summary_hard_limit(a.root, target_id, n)
    n["updated"] = today_str()
    n["last_round"] = int(data.get("round", 0))
    save_tree(data, a.root, rebuild_md=True)
    log_event({"op": "update", "id": target_id, "status": n["status"]}, a.root)
    print(tr(lg, "✓ 已更新 `%s`: %s [%s]", "✓ Updated `%s`: %s [%s]") % (target_id, n["title"], n["status"]))
    if promoted_kids:
        print(tr(lg, "  ↳ 已把 %d 个活跃子节点改挂到 `%s`", "  ↳ Promoted %d active child(ren) to `%s`") % (
            len(promoted_kids), promoted_parent))
    if len(n["keywords"]) > KW_SOFT_LIMIT:
        print(tr(lg,
                 "⚠ 关键词偏多(%d个 > %d): 建议用 `--set-kw` 精简为 4~8 个核心词，避免泛匹配污染检索",
                 "⚠ Too many keywords (%d > %d): trim to 4-8 core terms with `--set-kw`") % (len(n["keywords"]), KW_SOFT_LIMIT))
    if spilled:
        print(tr(lg,
                 "⚠ 摘要超 %d 字硬限(%d字): 全文已移入 %s，摘要已截断；建议用 `tree.py update %s --summary \"40~140字结论\"` 精简",
                 "⚠ Summary exceeded %d-char hard limit (%d chars): full text saved to %s and summary truncated; tighten via `tree.py update %s --summary \"40-140 char takeaway\"`") % (
            SUMMARY_HARD_LIMIT, orig_sum_len, spill_rel, target_id))
    elif orig_sum_len > SUMMARY_SOFT_LIMIT:
        print(tr(lg,
                 "⚠ 摘要偏长(%d字 > %d): 建议 40~140 字(140 字内召回零截断)，正文请放文件用 --add-ref 指向",
                 "⚠ Summary long (%d chars > %d): aim for 40-140 chars (zero recall truncation); store details in a file and link via --add-ref") % (orig_sum_len, SUMMARY_SOFT_LIMIT))
    elif a.summary and 0 < orig_sum_len < SUMMARY_SHORT_LIMIT:
        print(tr(lg,
                 "⚠ 摘要偏短(%d字 < %d): 建议写明具体结论/根因/口径，避免仅留目录标题",
                 "⚠ Summary short (%d chars < %d): include the concrete takeaway/root cause/rule, not just a bare label") % (orig_sum_len, SUMMARY_SHORT_LIMIT))
    return 0


def cmd_show(a):
    data = load_tree(a.root, readonly=True)
    nodes = data["nodes"]
    if a.id not in nodes:
        lg = resolve_lang(getattr(a, "lang", None), data=data)
        print(tr(lg, "✗ 节点不存在: %s", "✗ Node not found: %s") % a.id)
        return 1
    target_id, redirected = resolve_merged(nodes, a.id, data.get("root", "root"))
    if target_id not in nodes:
        lg = resolve_lang(getattr(a, "lang", None), data=data)
        print(tr(lg, "✗ 节点不存在: %s", "✗ Node not found: %s") % a.id)
        return 1
    n = nodes[target_id]
    lg = resolve_lang(getattr(a, "lang", None), text=(n.get("title") or "") + " " + (n.get("summary") or ""), data=data)
    if redirected:
        print(tr(lg, "↳ `%s` 已并入 `%s`，以下显示目标节点", "↳ `%s` was merged into `%s`; showing the target node") % (a.id, target_id))
    cmap = children_map(data)
    print(tr(lg, "ID: %s | 状态: %s | 来源: %s | 置顶: %s", "ID: %s | Status: %s | Origin: %s | Pin: %s") % (
        n["id"], n["status"], n["origin"], n.get("pin", False)))
    print(tr(lg, "路径: %s (深度 %d)", "Path: %s (depth %d)") % (path_str(data, target_id), depth_of(data, target_id)))
    print(tr(lg, "标题: %s", "Title: %s") % n["title"])
    print(tr(lg, "关键词: %s", "Keywords: %s") % (", ".join(n.get("keywords") or []) or "-"))
    print(tr(lg, "摘要: %s", "Summary: %s") % (n.get("summary") or "-"))
    print(tr(lg, "热度: score=%d | seen=%d | used=%d | last_used=%s",
             "Heat: score=%d | seen=%d | used=%d | last_used=%s") % (
        int(n.get("score", 0)), int(n.get("seen", 0)), int(n.get("used", 0)), n.get("last_used") or "-"
    ))
    print(tr(lg, "链接(refs): %s", "Refs: %s") % (", ".join(n.get("refs") or []) or "-"))
    print(tr(lg, "虫洞(links): %s", "Links: %s") % (", ".join(n.get("links") or []) or "-"))
    asc = sorted((n.get("assoc") or {}).items(), key=lambda kv: -float(kv[1]))
    print(tr(lg, "联想(assoc): %s", "Assoc: %s") % (", ".join("%s(%.2f)" % (k, float(v)) for k, v in asc[:8]) or "-"))
    if n.get("merged_into"):
        dst, _ = resolve_merged(nodes, n["id"], data.get("root", "root"))
        dst_title = (nodes.get(dst) or {}).get("title", "")
        print(tr(lg, "已合并入（链未解开）: %s (%s) → 请查看 `%s`",
                 "Merged into (unresolved chain): %s (%s) -> inspect `%s`") % (dst, dst_title[:24], dst))
    if n.get("expires_when"):
        print(tr(lg, "失效条件: %s", "Expires when: %s") % n["expires_when"])
    if n.get("valid_until"):
        print(tr(lg, "有效期至: %s%s", "Valid until: %s%s") % (
            n["valid_until"], tr(lg, " (已过期)", " (EXPIRED)") if is_expired(n) else ""))
    revs = read_revisions(a.root, target_id, limit=3)
    if revs:
        print(tr(lg, "历史(最近 %d 条):", "History (last %d):") % len(revs))
        for r in revs:
            snap = r.get("snapshot") or {}
            sm = (snap.get("summary") or "").replace("\n", " ")[:70]
            print("  - %s %s [%s] %s" % (
                (r.get("ts") or "")[:19], r.get("reason") or "", snap.get("id") or target_id, sm))
    kids = cmap.get(target_id, [])
    print(tr(lg, "子节点 (%d): %s", "Children (%d): %s") % (
        len(kids), ", ".join("%s(%s)" % (k, nodes[k]["title"][:18]) for k in kids) or "-"))
    return 0


# ---------- 自检 ----------
def self_check():
    import contextlib
    tmp = mk_temp_dir("memanywhere_tree_")
    ok = True
    fails = []

    def chk(cond, name):
        nonlocal ok
        if not cond:
            ok = False
            fails.append(name)

    def add(**kw):
        base = dict(root=tmp, link=[], status="done", origin="self", pin=False, expires="", ref=[])
        base.update(kw)
        with contextlib.redirect_stdout(io.StringIO()):
            return cmd_add(argparse.Namespace(**base))

    def q(text, core=None, cross=None, cold=None, brief=False):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cmd_query(argparse.Namespace(root=tmp, q=text, core=core, cross=cross, cold=cold, brief=brief))
        return buf.getvalue()

    try:
        with contextlib.redirect_stdout(io.StringIO()):
            cmd_init(argparse.Namespace(root=tmp))
        ghost = os.path.join(tmp, "ghost_root_not_created")
        load_tree(ghost, readonly=True)
        chk(not os.path.exists(os.path.join(ghost, "memory")), "只读读取不创建目录")
        os.makedirs(os.path.join(tmp, "work"), exist_ok=True)
        with io.open(os.path.join(tmp, "work", "drum.md"), "w", encoding="utf-8") as f:
            f.write("# 鼓\n底鼓与军鼓之间用侧链压缩让低频让位。\n")
        add(parent="root", title="游戏AI架构", kw="AI,状态机", summary="AI决策分层主干", ref=["work/ai.md"])      # n-0001
        add(parent="root", title="音频合成", kw="音效,8bit", summary="芯片音乐与反馈音效", ref=["work/sfx.md"])   # n-0002
        add(parent="auto", title="链式状态机复现", kw="状态机,AI", summary="同seed复现决策序列",
            ref=["https://example.com/fsm"], link=["n-0002"], origin="external")                              # n-0003
        add(parent="n-0002", title="噪声鼓包络", kw="噪声,节奏", summary="短包络切出打击感", ref=["work/drum.md"])  # n-0004
        data = load_tree(tmp)
        chk(data["nodes"]["n-0003"]["parent"] == "n-0001", "auto 挂载")
        chk(depth_of(data, "n-0003") == 2, "深度")
        chk(os.path.isfile(paths(tmp)["md"]), "TREE.md")

        # 三区: 核心 n-0003, 虫洞联想带出 n-0002, 冷枝存在
        out = q("状态机,风险,节奏")
        core_part = out.split("[2.")[0]
        cross_part = out.split("[2.")[1].split("[3.")[0]
        chk("n-0003" in core_part, "核心命中")
        chk("n-0002" in cross_part and "联想" in cross_part, "虫洞联想")
        chk("冷枝" in out, "冷枝区")

        # 子串误伤: 'AI味' 不应把只有关键词 AI 的节点拉进核心区
        out = q("AI味")
        chk("[1. 核心主枝 (0)]" in out, "子串误伤修复")
        # 短英文角度按词边界匹配: AI 不命中 Email，build 不命中 Rebuild（含关键词字段）
        d_fp = load_tree(tmp)
        d_fp["nodes"]["n-0099"] = dict(d_fp["nodes"]["root"], id="n-0099", parent="root",
                                       title="Email pipeline", keywords=["email", "rebuild"],
                                       summary="Rebuild email pipeline", pin=False)
        res_fp, _ = search_compact(d_fp, tmp, ["ai"])
        chk(all(n["id"] != "n-0099" for _, n, _ in res_fp), "短英文查询不误伤Email")
        res_fp2, _ = search_compact(d_fp, tmp, ["build"])
        chk(all(n["id"] != "n-0099" for _, n, _ in res_fp2), "短英文查询不误伤Rebuild")

        # 正文兜底: 关键词只在 refs 正文里 (含 #symbol 与 :line 锚点兼容)
        chk(strip_ref_anchor("D:/proj/a.c#my_func") == "D:/proj/a.c"
            and strip_ref_anchor("D:/proj/a.c:12-34") == "D:/proj/a.c"
            and strip_ref_anchor("work/drum.md#sidechain") == "work/drum.md", "ref锚点剥离")
        out = q("侧链压缩")
        chk("n-0004" in out.split("[2.")[0] and "正文命中" in out, "正文兜底")

        # add 自动跨枝联想: 新主干「节奏游戏判定」应自动连到 n-0004(共享关键词 节奏)
        add(parent="root", title="节奏游戏判定", kw="节奏,判定", summary="判定窗口与打击反馈")                    # n-0005
        data = load_tree(tmp)
        chk("n-0004" in (data["nodes"]["n-0005"].get("assoc") or {}), "add 自动联想")
        chk("n-0005" in (data["nodes"]["n-0004"].get("assoc") or {}), "联想双向")

        # 正文泛词不误连: 仅摘要撞多个常见虚词不应自动建跨枝边
        add(parent="root", title="车规验签规范", kw="车规,验签", summary="必须新增命令并复用默认结论")            # n-0006
        add(parent="root", title="个人写作风格", kw="写作,风格", summary="必须新增命令并复用默认结论")            # n-0007
        data = load_tree(tmp)
        chk("n-0006" not in (data["nodes"]["n-0007"].get("assoc") or {}), "正文泛词不误连")

        # 两跳扩散与弱噪声让位给相关冷枝
        out = q("判定窗口", core=1, cross=3)
        chk("n-0004" in out.split("[2.")[1].split("[3.")[0], "联想扩散一跳")
        d_sc = load_tree(tmp)
        # n-0006(核心) 与 n-0007(无关) 仅有一条衰减弱边 0.45；同时有一条高相关冷枝 n-0008
        d_sc["nodes"]["n-0008"] = dict(d_sc["nodes"]["n-0006"], id="n-0008", parent="n-0006",
                                       title="车规回滚策略", kw=["车规", "回滚"], summary="防回滚校验", score=0, assoc={})
        d_sc["nodes"]["n-0008"]["keywords"] = ["车规", "回滚"]
        add_assoc(d_sc["nodes"], "n-0006", "n-0007", 0.45)
        res_sc, _ = search_compact(d_sc, tmp, ["车规", "验签"], n_core=1, n_extra=1)
        chk(len(res_sc) == 2 and res_sc[1][1]["id"] == "n-0008", "弱噪声让位冷枝")
        # 2 跳可达: n-0003(核心) -> n-0001(父,被降权,无查询词) -> n-0009(2跳跨枝强边且相关)
        d_sc["nodes"]["n-0009"] = dict(d_sc["nodes"]["n-0005"], id="n-0009", parent="n-0005",
                                       title="状态机复现工具", keywords=["状态机", "复现"], summary="确定性回放", score=0, assoc={})
        d_sc["nodes"]["n-0003"]["links"] = []
        d_sc["nodes"]["n-0003"]["assoc"] = {"n-0001": 1.0}
        d_sc["nodes"]["n-0001"]["assoc"] = {"n-0003": 1.0, "n-0009": 3.0}
        d_sc["nodes"]["n-0009"]["assoc"] = {"n-0001": 3.0}
        res_2h, _ = search_compact(d_sc, tmp, ["链式状态机", "复现"], n_core=1, n_extra=1)
        chk(len(res_2h) == 2 and res_2h[1][1]["id"] == "n-0009", "2跳联想可达")
        # 2跳不向源节点回弹自激 + Hub度数阻尼
        r_nb, why_nb = _propagate(d_sc, {"n-0003": 4.0, "n-0001": 0.0, "n-0009": 0.0})
        chk(abs(r_nb["n-0003"] - 4.0) < 1e-9 and "n-0003" not in why_nb and r_nb["n-0009"] > 0, "2跳不回弹自激")
        # 树形祖先软继承 + 子胜父让位 + 纯父查询不误伤总览
        d_hier = make_empty_tree()
        d_hier["nodes"]["n-0010"] = dict(d_hier["nodes"]["root"], id="n-0010", parent="root",
                                         title="TMCU2.5 工程总览", keywords=["TMCU2.5", "工程"],
                                         summary="主控工程路径 D:/proj/tmcu25", pin=False, score=30, assoc={})
        d_hier["nodes"]["n-0011"] = dict(d_hier["nodes"]["root"], id="n-0011", parent="n-0010",
                                         title="CAN故障500ms保持", keywords=["CAN", "故障", "500ms"],
                                         summary="故障信号保持下限500ms防抖动", pin=False, score=0, assoc={})
        r_leaf, _ = search_compact(d_hier, tmp, ["TMCU2.5", "CAN"], n_core=3, n_extra=1)
        leaf_ids = [n["id"] for _, n, _ in r_leaf]
        chk(leaf_ids == ["n-0011"], "树形软继承冷叶胜高热父且父让位")
        r_par, _ = search_compact(d_hier, tmp, ["TMCU2.5"], n_core=3, n_extra=1)
        chk([n["id"] for _, n, _ in r_par] == ["n-0010"], "纯查父主题返回总览")
        # 继承标定: 覆盖不足一半不继承; 多角度继承取均值并封顶 0.5×自身分
        d_cal = make_empty_tree()
        d_cal["nodes"]["n-0020"] = dict(d_cal["nodes"]["root"], id="n-0020", parent="root",
                                        title="Parent Alpha Gamma Delta", keywords=["alpha", "gamma", "delta"],
                                        summary="", pin=False, score=0, assoc={})
        d_cal["nodes"]["n-0021"] = dict(d_cal["nodes"]["root"], id="n-0021", parent="n-0020",
                                        title="Leaf Beta", keywords=["beta"], summary="", pin=False, score=0, assoc={})
        d_cal["nodes"]["n-0022"] = dict(d_cal["nodes"]["root"], id="n-0022", parent="n-0020",
                                        title="Sibling Alpha Gamma", keywords=["alpha", "gamma"],
                                        summary="", pin=False, score=0, assoc={})
        r_cal, _ = rank_candidates(d_cal, tmp, ["alpha", "beta", "gamma", "delta"])
        byid_cal = {r["node"]["id"]: r for r in r_cal}
        chk(byid_cal["n-0021"]["inherit"] == 0.0, "覆盖不足一半不继承")
        chk(byid_cal["n-0022"]["final"] > byid_cal["n-0021"]["final"], "覆盖不足叶子不压过双角度命中")
        own22 = byid_cal["n-0022"]["ms"] - byid_cal["n-0022"]["inherit"]
        chk(byid_cal["n-0022"]["inherit"] <= 0.5 * own22 + 1e-9 and byid_cal["n-0022"]["inherit"] > 0,
            "继承取未覆盖均值且封顶0.5×自身分")
        # 纯正文命中不解锁继承
        with io.open(os.path.join(tmp, "work", "probe_body.txt"), "w", encoding="utf-8") as f:
            f.write("specialtoken appears in body")
        d_body = make_empty_tree()
        d_body["nodes"]["n-0030"] = dict(d_body["nodes"]["root"], id="n-0030", parent="root",
                                         title="Parent Alpha Beta Gamma", keywords=["alpha", "beta", "gamma"],
                                         summary="", pin=False, score=0, assoc={})
        d_body["nodes"]["n-0031"] = dict(d_body["nodes"]["root"], id="n-0031", parent="n-0030",
                                         title="Child body node", keywords=[], summary="no keywords here",
                                         refs=["work/probe_body.txt"], pin=False, score=0, assoc={})
        r_body, _ = rank_candidates(d_body, tmp, ["specialtoken", "alpha", "beta", "gamma"])
        byid_body = {r["node"]["id"]: r for r in r_body}
        chk(byid_body["n-0031"]["body"] > 0 and byid_body["n-0031"]["inherit"] == 0.0, "纯正文命中不解锁继承")
        # 祖先让位覆盖补充位(不被 n_core 提前 break 截断)
        d_sup = make_empty_tree()
        d_sup["nodes"]["n-0040"] = dict(d_sup["nodes"]["root"], id="n-0040", parent="root",
                                        title="X topic detail", keywords=["topic", "detail"], summary="",
                                        pin=False, score=0, assoc={})
        d_sup["nodes"]["n-0041"] = dict(d_sup["nodes"]["root"], id="n-0041", parent="root",
                                        title="Y topic detail", keywords=["topic", "detail"], summary="",
                                        pin=False, score=0, assoc={})
        d_sup["nodes"]["n-0042"] = dict(d_sup["nodes"]["root"], id="n-0042", parent="root",
                                        title="P topic", keywords=["topic"], summary="", pin=False, score=0, assoc={})
        d_sup["nodes"]["n-0043"] = dict(d_sup["nodes"]["root"], id="n-0043", parent="n-0042",
                                        title="C detail", keywords=["detail"], summary="", pin=False, score=0, assoc={})
        r_sup, _ = search_compact(d_sup, tmp, ["topic", "detail"], n_core=3, n_extra=1)
        chk([n["id"] for _, n, _ in r_sup] == ["n-0040", "n-0041", "n-0043"], "祖先让位覆盖补充位")
        # IDF 权重不影响核心门槛(raw_ms 判定), 未命中角度不拖低其他角度权重
        d_idf = make_empty_tree()
        d_idf["nodes"]["n-0050"] = dict(d_idf["nodes"]["root"], id="n-0050", parent="root",
                                        title="Common holder", keywords=["foo"], summary="mentions build here",
                                        pin=False, score=0, assoc={})
        for i in range(1, 6):
            d_idf["nodes"]["n-005%d" % i] = dict(d_idf["nodes"]["root"], id="n-005%d" % i, parent="root",
                                                 title="Unrelated %d" % i, keywords=["x%d" % i], summary="",
                                                 pin=False, score=0, assoc={})
        r_idf, _ = search_compact(d_idf, tmp, ["build", "zzzrare"], n_core=3, n_extra=1)
        chk(r_idf and r_idf[0][0] == "核心" and r_idf[0][1]["id"] == "n-0050", "IDF不把摘要直接命中踢出核心")
        idf_cands = [n for nid, n in d_idf["nodes"].items() if nid != d_idf["root"]]
        per_idf = _score_candidates(idf_cands, ["build", "zzzrare"])
        w_idf = _angle_idf_weights(per_idf, 2, len(idf_cands))
        chk(abs(w_idf[0] - 1.0) < 1e-9, "未命中角度不拉低其他IDF权重")
        # 正文大写缩写按大小写匹配, 不让 CAN 命中英文情态动词 can
        with io.open(os.path.join(tmp, "work", "can.txt"), "w", encoding="utf-8") as f:
            f.write("we can do it only; no acronym here")
        d_can_node = {"id": "n-0060", "refs": ["work/can.txt"]}
        chk(body_hits(tmp, [d_can_node], ["CAN"]) == {}, "正文大写缩写不误命中英文情态词")
        with io.open(os.path.join(tmp, "work", "can.txt"), "a", encoding="utf-8") as f:
            f.write("\nCAN bus fault")
        bh_can = body_hits(tmp, [d_can_node], ["CAN"])
        chk(abs(bh_can.get("n-0060", (0.0, []))[0] - 1.8) < 1e-9, "正文大写缩写按原大小写命中")

        # 整理提示: 人为把新增数推到阈值
        data2 = load_tree(tmp)
        data2["tidy_next_id"] = data2["next_id"] - TIDY_NEW_NODES
        chk(bool(tidy_hint(data2)), "整理提示")

        # v3: --brief 紧凑查树 + add 重复预警 + update --set-kw 与关键词膨胀提醒
        out_brief = q("状态机,节奏", brief=True)
        chk("链接:" in out_brief and "摘要:" not in out_brief, "brief 紧凑模式")
        buf_dup = io.StringIO()
        with contextlib.redirect_stdout(buf_dup):
            cmd_add(argparse.Namespace(
                root=tmp, parent="auto", title="链式状态机复现", kw="状态机,AI",
                summary="同seed复现决策序列", ref=[], link=[], status="done", origin="self", pin=False, expires=""
            ))
        chk("高度相似" in buf_dup.getvalue(), "add 相似预警")
        buf_kw = io.StringIO()
        with contextlib.redirect_stdout(buf_kw):
            cmd_update(argparse.Namespace(
                root=tmp, id="n-0001", title="", summary="", status="", origin="",
                set_kw=",".join("词%d" % i for i in range(KW_SOFT_LIMIT + 2)),
                add_kw="", add_ref=[], add_link=[], expires=None, pin=False, unpin=False
            ))
        chk("关键词偏多" in buf_kw.getvalue(), "kw 膨胀提醒")
        with contextlib.redirect_stdout(io.StringIO()):
            cmd_update(argparse.Namespace(
                root=tmp, id="n-0001", title="", summary="", status="", origin="",
                set_kw="AI,状态机", add_kw="", add_ref=[], add_link=[], expires=None, pin=False, unpin=False
            ))
        chk(load_tree(tmp)["nodes"]["n-0001"]["keywords"] == ["AI", "状态机"], "set-kw 精简")
        # add/update 300 字硬限外溢 + 偏短软提醒
        buf_hl = io.StringIO()
        with contextlib.redirect_stdout(buf_hl):
            cmd_add(argparse.Namespace(
                root=tmp, parent="auto", title="超长直写测试", kw="超长",
                summary="测" * 340, ref=[], link=[], status="done", origin="self", pin=False, expires=""
            ))
        d_hl = load_tree(tmp)
        nid_hl = [k for k, v in d_hl["nodes"].items() if v.get("title") == "超长直写测试"][0]
        chk(len(d_hl["nodes"][nid_hl]["summary"]) <= SUMMARY_HARD_LIMIT
            and ("work/notes/%s.md" % nid_hl) in d_hl["nodes"][nid_hl]["refs"]
            and "硬限" in buf_hl.getvalue(), "tree add 超300字硬限外溢")
        buf_hu = io.StringIO()
        with contextlib.redirect_stdout(buf_hu):
            cmd_update(argparse.Namespace(
                root=tmp, id=nid_hl, title="", summary="改" * 330, status="", origin="",
                set_kw=None, add_kw="", add_ref=[], add_link=[], expires=None, pin=False, unpin=False
            ))
        chk(len(load_tree(tmp)["nodes"][nid_hl]["summary"]) <= SUMMARY_HARD_LIMIT
            and "硬限" in buf_hu.getvalue(), "tree update 超300字硬限外溢")
        buf_sh = io.StringIO()
        with contextlib.redirect_stdout(buf_sh):
            cmd_update(argparse.Namespace(
                root=tmp, id=nid_hl, title="", summary="简短标题", status="", origin="",
                set_kw=None, add_kw="", add_ref=[], add_link=[], expires=None, pin=False, unpin=False
            ))
        chk("摘要偏短" in buf_sh.getvalue(), "tree update 偏短软提醒")

        print("[tree.py self-check]", "OK" if ok else "FAIL: " + ", ".join(fails))
        return 0 if ok else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--self-check" in argv:
        return self_check()
    ap = argparse.ArgumentParser(description="Memory Anywhere pointer-first memory tree core engine")
    ap.add_argument("--root", default=DEFAULT_ROOT, help="Data root dir (default: MEMORY_ANYWHERE_ROOT or script dir)")
    ap.add_argument("--lang", default=DEFAULT_LANG, choices=VALID_LANGS, help="Output language: auto (follow chat), zh, or en")
    sub = ap.add_subparsers(dest="cmd")

    sub.add_parser("init", help="初始化空记忆树")

    vw = sub.add_parser("view", help="查看树冠工作台")
    vw.add_argument("--depth", type=int, default=3)
    vw.add_argument("--max-bytes", dest="max_bytes", type=int, default=3500)

    qr = sub.add_parser("query", help="三区反路径依赖查树")
    qr.add_argument("q", help="单关键词或逗号分隔的多角度关键词")
    qr.add_argument("--brief", action="store_true", help="紧凑模式(默认 core=3/cross=1/cold=1，省 Token，适合切题重查)")
    qr.add_argument("--core", type=int, default=None)
    qr.add_argument("--cross", type=int, default=None)
    qr.add_argument("--cold", type=int, default=None)

    ad = sub.add_parser("add", help="新增总结节点并挂树")
    ad.add_argument("--parent", default="auto", help="父节点 id 或 auto")
    ad.add_argument("--title", required=True)
    ad.add_argument("--kw", default="", help="逗号分隔关键词")
    ad.add_argument("--summary", required=True, help="1-2句核心摘要")
    ad.add_argument("--ref", action="append", default=[], help="指向真实文件或 URL（可重复）")
    ad.add_argument("--link", action="append", default=[], help="跨枝虫洞节点 id（可重复）")
    ad.add_argument("--status", default="done", choices=VALID_STATUS)
    ad.add_argument("--origin", default="self", choices=VALID_ORIGIN)
    ad.add_argument("--pin", action="store_true")
    ad.add_argument("--expires", default="")
    ad.add_argument("--valid-until", dest="valid_until", default="", help="Optional YYYY-MM-DD valid-through date")

    up = sub.add_parser("update", help="更新已有节点")
    up.add_argument("id")
    up.add_argument("--title", default="")
    up.add_argument("--summary", default="")
    up.add_argument("--status", default="")
    up.add_argument("--origin", default="")
    up.add_argument("--set-kw", dest="set_kw", default=None, help="整组替换关键词(用于精简膨胀词表)")
    up.add_argument("--add-kw", dest="add_kw", default="")
    up.add_argument("--add-ref", dest="add_ref", action="append", default=[])
    up.add_argument("--add-link", dest="add_link", action="append", default=[])
    up.add_argument("--expires", default=None)
    up.add_argument("--valid-until", dest="valid_until", default=None, help="Optional YYYY-MM-DD valid-through date ('' clears)")
    up.add_argument("--pin", action="store_true")
    up.add_argument("--unpin", action="store_true")

    sh = sub.add_parser("show", help="查看单个节点详情")
    sh.add_argument("id")

    ex = sub.add_parser("explain", help="解释查询打分与最终选择")
    ex.add_argument("q")

    a = ap.parse_args(argv)
    table = {
        "init": cmd_init,
        "view": cmd_view,
        "query": cmd_query,
        "add": cmd_add,
        "update": cmd_update,
        "show": cmd_show,
        "explain": cmd_explain,
    }
    if not a.cmd:
        print(__doc__)
        return 2
    try:
        return table[a.cmd](a)
    except TimeoutError:
        lg = resolve_lang(getattr(a, "lang", None))
        print(tr(lg, "⚠ 记忆树忙，请稍后重试", "⚠ Memory tree busy, please retry shortly"))
        return 1


if __name__ == "__main__":
    sys.exit(main())
