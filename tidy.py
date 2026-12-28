#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tidy.py —— Memory Anywhere 记忆树「整理任务」专用工具（不在日常任务里跑）。

何时跑: `step.py` / `--view` 出现「建议整理:」时, 找空档另开一个会话(或夜间定时)。
原则: 树位置只按「主题」整理, 不按热度搬家; 每次落盘前自动备份, 可 `undo` 整体回滚。

用法:
  python tidy.py                         # 只读: 输出整理报告(归档/弱联想/重复/挂错/宽枝/摘要过时/失效条件)
  python tidy.py --apply                 # 备份 → 执行安全动作(归档沉寂叶子 + 弱联想衰减修剪) → 标记已整理
  python tidy.py move  n-0012 --to n-0003                          # 整棵子树按主题挪位
  python tidy.py group n-0001 --title "AI行为" --kw "AI,行为" --summary "..." --ids n-0021,n-0022
  python tidy.py merge n-0010 n-0042     # 把 n-0042 合并进 n-0010(refs/关键词/联想/计分并入, 子节点改挂)
  python tidy.py undo                    # 回滚到最近一次备份
  python tidy.py --self-check
"""
import argparse
import datetime
import glob
import io
import json
import math
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import tree as T  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ARCHIVE_IDLE_ROUNDS = 30     # 叶子节点连续多少轮未被用到且零使用 → 归档候选
ARCHIVE_IDLE_DAYS = 30       # 或按日期长期未用（长期无 step 时 round 不增长）
ASSOC_DECAY = 0.7            # 每次整理, 自动联想权重 ×0.7
ASSOC_DROP = 0.3             # 低于此值的自动联想被修剪
DUP_JACCARD = 0.6            # 词面重合度达到即列为重复候选
MISPLACED_MIN_NB = 3         # 至少有几个联想邻居才判断是否挂错
MISPLACED_SHARE = 0.6        # 邻居中多大比例落在另一主干即判挂错
STALE_NEW_KIDS = 5           # 父节点摘要更新后新增多少子节点 → 摘要过时
KEEP_BACKUPS = 10


# ---------- 备份 / 回滚 ----------
def backup_dir(root):
    return os.path.join(T.paths(root)["mem"], "backup")


def backup(root):
    src = T.paths(root)["tree"]
    if not os.path.isfile(src):
        return ""
    d = backup_dir(root)
    os.makedirs(d, exist_ok=True)
    dst = os.path.join(d, "tree-%s.json" % datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    shutil.copy2(src, dst)
    olds = sorted(glob.glob(os.path.join(d, "tree-*.json")))
    for p in olds[:-KEEP_BACKUPS]:
        try:
            os.remove(p)
        except OSError:
            pass
    return dst


def bump_tidy_ver(data):
    data["tidy_ver"] = int(data.get("tidy_ver", 0)) + 1


def cmd_undo(root, lang="auto"):
    olds = sorted(glob.glob(os.path.join(backup_dir(root), "tree-*.json")))
    if not olds:
        lg = T.resolve_lang(lang)
        print(T.tr(lg, "✗ 没有可回滚的备份", "✗ No backup available to undo"))
        return 1
    prev_ver = 0
    if os.path.isfile(T.paths(root)["tree"]):
        try:
            prev_ver = int(T.load_tree(root, readonly=True).get("tidy_ver", 0))
        except Exception:
            prev_ver = 0
    last = olds[-1]
    try:
        with io.open(last, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        lg = T.resolve_lang(lang)
        print(T.tr(lg, "✗ 备份无法读取: %s", "✗ Backup cannot be read: %s") % e)
        return 1
    data["tidy_ver"] = max(prev_ver, int(data.get("tidy_ver", 0))) + 1
    lg = T.resolve_lang(lang, data=data)
    T.save_tree(data, root=root)
    try:
        os.remove(last)
    except OSError:
        pass
    T.log_event({"op": "tidy_undo", "from": os.path.basename(last)}, root=root)
    print(T.tr(lg, "✓ 已回滚到 %s", "✓ Restored backup %s") % os.path.basename(last))
    return 0


# ---------- 结构操作 ----------
def subtree_ids(data, nid, cmap=None):
    cmap = T.children_map(data) if cmap is None else cmap
    out, stack, seen = [], [nid], set()
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.add(cur)
        out.append(cur)
        stack.extend(cmap.get(cur, []))
    return out


def move_subtree(data, nid, new_parent, lang="auto"):
    lg = T.resolve_lang(lang, data=data)
    nodes = data["nodes"]
    if nid == data["root"] or nid not in nodes:
        return False, T.tr(lg, "节点不存在或为根: %s", "Node not found or is root: %s") % nid
    if new_parent not in nodes:
        return False, T.tr(lg, "目标父节点不存在: %s", "Target parent not found: %s") % new_parent
    if new_parent != data["root"] and nodes[new_parent].get("status") == "archived":
        return False, T.tr(lg, "目标父节点已归档: %s", "Target parent is archived: %s") % new_parent
    if new_parent in set(subtree_ids(data, nid)):
        return False, T.tr(lg, "禁止成环: `%s` 不能挂到自己的子孙 `%s` 下",
                           "Cycle blocked: cannot move `%s` under its descendant `%s`") % (nid, new_parent)
    old = nodes[nid].get("parent")
    nodes[nid]["parent"] = new_parent
    nodes[nid]["updated"] = T.today_str()
    return True, T.tr(lg, "`%s` 整棵子树: `%s` → `%s` (%s)",
                      "Moved subtree `%s`: `%s` -> `%s` (%s)") % (nid, old, new_parent, T.path_str(data, nid))


def new_node(data, parent, title, kws, summary):
    nid = "n-%04d" % int(data.get("next_id", 1))
    data["next_id"] = int(data.get("next_id", 1)) + 1
    ts = T.today_str()
    data["nodes"][nid] = {
        "id": nid, "parent": parent, "title": title, "keywords": kws, "summary": summary,
        "refs": [], "links": [], "assoc": {}, "status": "note", "origin": "self", "pin": False,
        "dup_ext": False, "score": 0, "seen": 0, "used": 0, "expires_when": "",
        "created": ts, "updated": ts, "last_used": "", "last_round": int(data.get("round", 0)),
    }
    return nid


def _idle_days(node):
    raw = node.get("last_used") or node.get("updated") or node.get("created") or ""
    try:
        d = datetime.date.fromisoformat(str(raw)[:10])
        return max(0, (datetime.date.today() - d).days)
    except ValueError:
        return 0


def merge_nodes(data, keep, drop, lang="auto", root=None):
    lg = T.resolve_lang(lang, data=data)
    nodes = data["nodes"]
    if keep == drop or keep not in nodes or drop not in nodes or data["root"] in (keep, drop):
        return False, T.tr(lg, "合并参数无效", "Invalid merge arguments")
    k, d = nodes[keep], nodes[drop]
    if k.get("status") == "archived" or d.get("status") == "archived":
        return False, T.tr(lg, "不能合并已归档节点: keep=%s drop=%s",
                           "Cannot merge archived node(s): keep=%s drop=%s") % (keep, drop)
    if k.get("merged_into") or d.get("merged_into"):
        return False, T.tr(lg, "节点已带 merged_into，请先解析最终目标: keep=%s drop=%s",
                           "Node already has merged_into; resolve the final target first: keep=%s drop=%s") % (keep, drop)
    if T.merged_into_cycle(nodes, keep) or T.merged_into_cycle(nodes, drop):
        return False, T.tr(lg, "merged_into 链存在环，拒绝合并", "merged_into chain has a cycle; merge refused")
    if keep in set(subtree_ids(data, drop)):
        return False, T.tr(lg, "`%s` 是 `%s` 的子孙, 请反过来合并",
                           "`%s` is a descendant of `%s`; reverse merge order") % (keep, drop)
    if root:
        T.record_revision(root, keep, T.node_snapshot(k), "merge_keep", extra={"merged": drop})
        T.record_revision(root, keep, T.node_snapshot(d), "merge_drop:%s" % drop)
    for field in ("keywords", "refs"):
        for x in d.get(field) or []:
            if x not in k[field]:
                k[field].append(x)
    for x in d.get("links") or []:
        if x not in (keep, drop) and x not in k["links"]:
            k["links"].append(x)
    # 迁移联想边：按「双向同一权重」合并 drop 的邻居，避免重复累加导致不对称。
    keep_assoc = k.setdefault("assoc", {})
    weights = {}
    for other, w in (d.get("assoc") or {}).items():
        if other in (keep, drop) or other not in nodes:
            continue
        weights[other] = max(weights.get(other, 0.0), float(w))
    for cid, c in nodes.items():
        if cid in (keep, drop):
            continue
        w = (c.get("assoc") or {}).get(drop)
        if w is not None:
            weights[cid] = max(weights.get(cid, 0.0), float(w))
    for cid, c in nodes.items():
        asc = c.get("assoc")
        if isinstance(asc, dict) and drop in asc:
            asc.pop(drop, None)
    keep_assoc.pop(drop, None)
    for other, w in weights.items():
        if other not in nodes:
            continue
        other_assoc = nodes[other].setdefault("assoc", {})
        base = max(float(keep_assoc.get(other, 0.0)), float(other_assoc.get(keep, 0.0)))
        val = round(min(T.ASSOC_CAP, base + float(w)), 3)
        keep_assoc[other] = val
        other_assoc[keep] = val
    k["score"] = max(int(k.get("score", 0)), int(d.get("score", 0))) + min(int(k.get("score", 0)), int(d.get("score", 0))) // 2
    k["used"] = int(k.get("used", 0)) + int(d.get("used", 0))
    k["seen"] = int(k.get("seen", 0)) + int(d.get("seen", 0))
    k["pin"] = bool(k.get("pin") or d.get("pin"))
    k["updated"] = T.today_str()
    for cid, c in nodes.items():
        if c.get("parent") == drop:
            c["parent"] = keep
        if drop in (c.get("links") or []):
            c["links"] = [keep if x == drop else x for x in c["links"] if x != cid]
            c["links"] = list(dict.fromkeys(x for x in c["links"] if x != cid))
    d["status"] = "archived"
    d["merged_into"] = keep
    d["assoc"] = {}
    d["links"] = []
    return True, T.tr(lg, "`%s` 已并入 `%s`(%s)", "Merged `%s` into `%s`(%s)") % (drop, keep, k["title"])


# ---------- 体检分析 ----------
def analyze(data):
    nodes = data["nodes"]
    root_id = data["root"]
    cmap = T.children_map(data)
    cur_round = int(data.get("round", 0))
    live = {nid: n for nid, n in nodes.items() if nid != root_id and n.get("status") != "archived"}
    rep = {}

    # 1. 归档候选: 沉寂叶子
    rep["archive"] = []
    for nid, n in live.items():
        kids = [c for c in cmap.get(nid, []) if nodes[c].get("status") != "archived"]
        idle = cur_round - int(n.get("last_round", 0))
        idle_days = _idle_days(n)
        if (not kids and not n.get("pin") and n.get("status") in ("done", "note")
                and int(n.get("score", 0)) == 0 and int(n.get("used", 0)) == 0
                and (idle >= ARCHIVE_IDLE_ROUNDS or idle_days >= ARCHIVE_IDLE_DAYS)):
            rep["archive"].append((nid, idle, idle_days))

    # 2. 弱联想修剪预估
    weak = 0
    for n in nodes.values():
        for _, w in (n.get("assoc") or {}).items():
            if float(w) * ASSOC_DECAY < ASSOC_DROP:
                weak += 1
    rep["weak_assoc"] = weak // 2

    # 3. 重复候选(精确前缀过滤倒排索引: 数学等价于全对 Jaccard >= DUP_JACCARD, 避免大树 O(N^2))
    toks = {nid: T.node_tokens(n) for nid, n in live.items()}
    df = {}
    for s in toks.values():
        for w in s:
            df[w] = df.get(w, 0) + 1
    inv = {}
    prefixes = {}
    for nid, s in toks.items():
        if not s:
            continue
        ordered = sorted(s, key=lambda w: (df[w], w))
        plen = len(ordered) - math.ceil(DUP_JACCARD * len(ordered)) + 1
        pref = ordered[: max(1, plen)]
        prefixes[nid] = pref
        for w in pref:
            inv.setdefault(w, []).append(nid)
    rep["dup"] = []
    for nid, pref in prefixes.items():
        a = toks[nid]
        la = len(a)
        cands = set()
        for w in pref:
            cands.update(inv[w])
        min_b = la * DUP_JACCARD
        max_b = la / DUP_JACCARD
        for other in cands:
            if other <= nid:
                continue
            b = toks[other]
            lb = len(b)
            if lb < min_b or lb > max_b:
                continue
            inter = len(a & b)
            if inter * (1.0 + DUP_JACCARD) >= DUP_JACCARD * (la + lb):
                rep["dup"].append((nid, other, inter / float(la + lb - inter)))
    # 补漏：标题完全相同（忽略大小写与首尾空白）的活跃节点必列为重复候选
    seen_pairs = {(min(a, b), max(a, b)) for a, b, _ in rep["dup"]}
    by_title = {}
    for nid, n in live.items():
        tk = (n.get("title") or "").strip().lower()
        if len(tk) >= 2:
            by_title.setdefault(tk, []).append(nid)
    for grp in by_title.values():
        if len(grp) < 2:
            continue
        grp.sort()
        for i in range(len(grp)):
            for j in range(i + 1, len(grp)):
                pair = (grp[i], grp[j])
                if pair not in seen_pairs:
                    seen_pairs.add(pair)
                    rep["dup"].append((pair[0], pair[1], 1.0))
    rep["dup"].sort(key=lambda x: (-x[2], x[0], x[1]))

    # 4. 挂错候选: 联想邻居多数在另一主干
    g = T.build_graph(data)
    rep["misplaced"] = []
    for nid in live:
        if live[nid].get("parent") == root_id:
            continue
        # 与父节点共享关键词/标题词 = 父子语义成立, 联想邻居多半是同名不同物或元节点(实测 6 条误报)
        par = nodes.get(live[nid].get("parent")) or {}
        my_kws = {x.lower() for x in (live[nid].get("keywords") or [])}
        if my_kws & {x.lower() for x in (par.get("keywords") or [])}:
            continue
        if len(T.tokenize(live[nid].get("title", "")) & T.tokenize(par.get("title", ""))) >= 2:
            continue
        nbs = [x for x, w in g.get(nid, {}).items() if w >= 0.5]
        if len(nbs) < MISPLACED_MIN_NB:
            continue
        mine = T.top_branch(data, nid)
        cnt = {}
        for x in nbs:
            br = T.top_branch(data, x)
            cnt[br] = cnt.get(br, 0) + 1
        br, c = max(cnt.items(), key=lambda kv: kv[1])
        if br != mine and c / float(len(nbs)) >= MISPLACED_SHARE:
            pc = {}
            for x in nbs:
                if T.top_branch(data, x) == br:
                    p = nodes[x].get("parent")
                    pc[p] = pc.get(p, 0) + 1
            target = max(pc.items(), key=lambda kv: kv[1])[0]
            if target in set(subtree_ids(data, nid, cmap=cmap)):
                target = br
            rep["misplaced"].append((nid, mine, br, target, c, len(nbs)))

    # 5. 宽枝聚类建议
    rep["wide"] = []
    for pid, cnt in T.wide_branches(data):
        kids = [c for c in cmap.get(pid, []) if nodes[c].get("status") != "archived"]
        parent_kws = {x.lower() for x in (nodes[pid].get("keywords") or [])}
        freq = {}
        for c in kids:
            for k in {x.lower() for x in (nodes[c].get("keywords") or [])} - parent_kws:
                freq.setdefault(k, []).append(c)
        groups, assigned = [], set()
        for k, members in sorted(freq.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            m = [x for x in members if x not in assigned]
            if 3 <= len(m) <= max(3, len(kids) // 2):
                groups.append((k, m))
                assigned |= set(m)
            if len(groups) >= 5:
                break
        rep["wide"].append((pid, cnt, groups, len(kids) - len(assigned)))

    # 6. 摘要过时的父节点
    rep["stale"] = []
    for pid, kids in cmap.items():
        if pid == root_id or pid not in live:
            continue
        upd = nodes[pid].get("updated", "")
        newer = [c for c in kids if nodes[c].get("created", "") > upd and nodes[c].get("status") != "archived"]
        if len(newer) >= STALE_NEW_KIDS:
            rep["stale"].append((pid, len(newer)))

    # 7. 关键词膨胀(超出软上限, 容易泛匹配)
    rep["kw_bloat"] = sorted(
        [(nid, len(n.get("keywords") or [])) for nid, n in live.items() if len(n.get("keywords") or []) > T.KW_SOFT_LIMIT],
        key=lambda x: (-x[1], x[0]),
    )

    # 8. 带失效条件的节点(需 AI 判断是否已失效)
    rep["expires"] = [(nid, n["expires_when"]) for nid, n in live.items() if n.get("expires_when")]
    rep["expired"] = sorted(
        [(nid, n.get("valid_until") or "") for nid, n in live.items() if T.is_expired(n)],
        key=lambda x: (x[1], x[0]),
    )

    # 9. 过深链(口径统一: depth_of(root)=0, root 子节点=1, 超过 lim=MAX_PARENT_DEPTH+1 即 depth>=5)
    lim = T.MAX_PARENT_DEPTH + 1
    rep["deep"] = []
    deep_total = 0
    max_depth = 0
    for nid in sorted(live):
        anc = T.ancestors(data, nid)
        d = len(anc)
        if d > max_depth:
            max_depth = d
        if d > lim:
            deep_total += 1
        if d == lim + 1:
            rep["deep"].append((nid, len(subtree_ids(data, nid, cmap=cmap)), anc[-2]))
    rep["deep"].sort(key=lambda x: (-x[1], x[0]))
    rep["deep_total"] = deep_total
    rep["max_depth"] = max_depth

    # 10. 摘要质量(超软/硬限 + 过短待核，仅报告不自动改写)
    rep["sum_over"] = sorted(
        [(nid, len(n.get("summary") or "")) for nid, n in live.items() if len(n.get("summary") or "") > T.SUMMARY_SOFT_LIMIT],
        key=lambda x: (-x[1], x[0]),
    )
    rep["sum_hard_count"] = sum(1 for _, slen in rep["sum_over"] if slen > T.SUMMARY_HARD_LIMIT)
    rep["sum_short"] = sorted(
        [(nid, len(n.get("summary") or "")) for nid, n in live.items() if len(n.get("summary") or "") < T.SUMMARY_SHORT_LIMIT],
        key=lambda x: (x[1], x[0]),
    )
    return rep


def print_report(data, rep, lang="auto"):
    lg = T.resolve_lang(lang, data=data)
    nodes = data["nodes"]

    def t(nid):
        return nodes[nid]["title"][:24]

    print(T.tr(lg,
               "# Memory Anywhere 整理报告 (轮次 %d | 节点 %d | 距上次整理新增 %d)",
               "# Memory Anywhere Tidy Report (round %d | nodes %d | +%d since last tidy)") % (
        int(data.get("round", 0)), len(nodes) - 1, int(data.get("next_id", 1)) - int(data.get("tidy_next_id", 1))))
    print(T.tr(lg, "\n## A. 脚本可自动执行（`--apply`）", "\n## A. Safe Automatic Actions (`--apply`)"))
    print(T.tr(lg,
               "- 归档沉寂叶子: %d 个（≥%d 轮或 ≥%d 天未用且零使用；归档后仍可被冷枝打捞）",
               "- Archive dormant leaves: %d (>=%d idle rounds or >=%d days, 0 uses; still reachable via cold salvage)") % (
        len(rep["archive"]), ARCHIVE_IDLE_ROUNDS, ARCHIVE_IDLE_DAYS))
    for nid, idle, idle_days in rep["archive"][:8]:
        print(T.tr(lg, "  - `%s` %s (闲置 %d 轮 / %d 天)", "  - `%s` %s (idle %d rounds / %d days)") % (
            nid, t(nid), idle, idle_days))
    print(T.tr(lg,
               "- 自动联想衰减 ×%.1f，修剪约 %d 条弱联想（手工虫洞不受影响）",
               "- Decay auto-associations x%.1f and prune ~%d weak edge(s) (manual links preserved)") % (ASSOC_DECAY, rep["weak_assoc"]))

    print(T.tr(lg, "\n## B. 需要 AI 判断（逐条确认后用对应命令执行）", "\n## B. Needs Review (confirm and run commands below)"))
    print(T.tr(lg, "### 重复候选 (%d)", "### Potential Duplicates (%d)") % len(rep["dup"]))
    for a, b, j in rep["dup"][:8]:
        print(T.tr(lg,
                   "- `%s` %s ≈ `%s` %s (重合 %.2f) → `python tidy.py merge %s %s`",
                   "- `%s` %s ~= `%s` %s (overlap %.2f) -> `python tidy.py merge %s %s`") % (a, t(a), b, t(b), j, a, b))
    print(T.tr(lg, "### 挂错候选 (%d)", "### Potential Misplacements (%d)") % len(rep["misplaced"]))
    for nid, mine, br, target, c, tot in rep["misplaced"][:8]:
        print(T.tr(lg,
                   "- `%s` %s: %d/%d 个联想邻居在主干 `%s`(%s) → `python tidy.py move %s --to %s`",
                   "- `%s` %s: %d/%d assoc neighbors live under `%s`(%s) -> `python tidy.py move %s --to %s`") % (
            nid, t(nid), c, tot, br, t(br), nid, target))
    print(T.tr(lg, "### 宽枝 (%d)", "### Wide Branches (%d)") % len(rep["wide"]))
    for pid, cnt, groups, rest in rep["wide"]:
        print(T.tr(lg,
                   "- `%s` %s 有 %d 个子节点；按关键词可分 %d 组(剩 %d 个未归组):",
                   "- `%s` %s has %d children; %d keyword group(s) (%d ungrouped):") % (pid, t(pid), cnt, len(groups), rest))
        for k, m in groups:
            print(T.tr(lg,
                       "  - 「%s」%d 个 → `python tidy.py group %s --title \"<起名>\" --kw \"%s\" --summary \"<一句话>\" --ids %s`",
                       "  - \"%s\" (%d) -> `python tidy.py group %s --title \"<name>\" --kw \"%s\" --summary \"<1-line>\" --ids %s`") % (
                k, len(m), pid, k, ",".join(m)))
    print(T.tr(lg, "### 摘要过时的父节点 (%d)", "### Stale Parent Summaries (%d)") % len(rep["stale"]))
    for pid, k in rep["stale"][:8]:
        print(T.tr(lg,
                   "- `%s` %s: 摘要更新后又长出 %d 个子节点 → `python tree.py update %s --summary \"...\"`",
                   "- `%s` %s: +%d new children since summary update -> `python tree.py update %s --summary \"...\"`") % (pid, t(pid), k, pid))
    print(T.tr(lg, "### 关键词膨胀 (%d)", "### Keyword Bloat (%d)") % len(rep.get("kw_bloat") or []))
    for nid, cnt in (rep.get("kw_bloat") or [])[:8]:
        print(T.tr(lg,
                   "- `%s` %s: %d 个关键词(> %d) → `python tree.py update %s --set-kw \"精简4~8词\"`",
                   "- `%s` %s: %d keywords (> %d) -> `python tree.py update %s --set-kw \"4-8 core terms\"`") % (nid, t(nid), cnt, T.KW_SOFT_LIMIT, nid))
    print(T.tr(lg, "### 失效条件待核 (%d)", "### Expiration Checks (%d)") % len(rep["expires"]))
    for nid, cond in rep["expires"][:8]:
        print(T.tr(lg,
                   "- `%s` %s: 「%s」→ 已失效则 `python tree.py update %s --status archived`",
                   "- `%s` %s: \"%s\" -> if expired, `python tree.py update %s --status archived`") % (nid, t(nid), cond[:40], nid))
    print(T.tr(lg, "### 已过期节点 (%d)", "### Expired Nodes (%d)") % len(rep.get("expired") or []))
    for nid, vu in (rep.get("expired") or [])[:8]:
        print(T.tr(lg, "- `%s` %s: valid_until=%s（已过期，建议复核或归档）",
                   "- `%s` %s: valid_until=%s (expired; review or archive)") % (nid, t(nid), vu))
    print(T.tr(
        lg,
        "### 过深链 (%d 处待上挪，共 %d 个节点深度 > %d，root 子节点=1，最大深度 %d)",
        "### Deep Chains (%d roots to lift, %d nodes with depth > %d, root child=1, max depth %d)",
    ) % (len(rep.get("deep") or []), int(rep.get("deep_total", 0)), T.MAX_PARENT_DEPTH + 1, int(rep.get("max_depth", 0))))
    for nid, size, to in (rep.get("deep") or [])[:8]:
        print(T.tr(lg,
                   "- `%s` %s(子树 %d) → 按主题上挪 `python tidy.py move %s --to %s`(%s) 或 group 归拢",
                   "- `%s` %s (subtree %d) -> lift with `python tidy.py move %s --to %s`(%s) or group") % (
            nid, t(nid), size, nid, to, t(to)))
    print(T.tr(
        lg,
        "### 摘要过长 (%d，其中 >%d 硬限 %d)",
        "### Overlong Summaries (%d, >%d hard limit: %d)",
    ) % (len(rep.get("sum_over") or []), T.SUMMARY_HARD_LIMIT, int(rep.get("sum_hard_count", 0))))
    for nid, slen in (rep.get("sum_over") or [])[:10]:
        flag = T.tr(lg, " [超硬限]", " [HARD]") if slen > T.SUMMARY_HARD_LIMIT else ""
        print(T.tr(lg,
                   "- `%s` %s: %d 字%s → `python tree.py update %s --summary \"40~140字核心结论\"`",
                   "- `%s` %s: %d chars%s -> `python tree.py update %s --summary \"40-140 char takeaway\"`") % (
            nid, t(nid), slen, flag, nid))
    print(T.tr(
        lg,
        "### 摘要偏短待核 (%d，<%d 字；高密度短句可保留，仅目录标题请补结论)",
        "### Short Summaries to Review (%d, < %d chars; keep dense facts, expand bare labels)",
    ) % (len(rep.get("sum_short") or []), T.SUMMARY_SHORT_LIMIT))
    for nid, slen in (rep.get("sum_short") or [])[:8]:
        print(T.tr(lg,
                   "- `%s` %s: %d 字 → `python tree.py update %s --summary \"补齐根因/口径/修复\"`",
                   "- `%s` %s: %d chars -> `python tree.py update %s --summary \"add concrete takeaway\"`") % (
            nid, t(nid), slen, nid))
    print(T.tr(lg,
               "\n完成 B 类后跑 `python tidy.py --apply` 收尾（会备份并标记已整理）；改坏了 `python tidy.py undo`。",
               "\nAfter Section B, finish with `python tidy.py --apply` (creates backup); rollback with `python tidy.py undo`."))


def _ref_exists(root_dir, r):
    cands = [c for c in (r, T.strip_ref_anchor(r)) if c]
    return any(os.path.exists(c if os.path.isabs(c) else os.path.join(root_dir, c)) for c in cands)


def _split_ref(r, root_dir):
    """拆分误拼接的多路径 ref（如 a.c;b.c 或 a.c,b.c）；URL 或磁盘上原样存在的路径不拆。"""
    r = (r or "").strip()
    if not r or r.startswith(("http://", "https://")) or (";" not in r and "," not in r):
        return [r] if r else []
    if _ref_exists(root_dir, r):
        return [r]
    parts = []
    for semi in r.split(";"):
        semi = semi.strip()
        if not semi:
            continue
        if "," in semi and not _ref_exists(root_dir, semi):
            segs = [s.strip() for s in semi.split(",") if s.strip()]
            if len(segs) >= 2 and all(re.search(r"[/\\]|\.[A-Za-z0-9]{1,8}(?:[#:]\S*)?$", s) for s in segs):
                parts.extend(segs)
                continue
        parts.append(semi)
    return parts or [r]


def _apply_remap(ref_str, remaps):
    norm_r = ref_str.replace("\\", "/")
    low_r = norm_r.lower() if os.name == "nt" else norm_r
    for old_p, new_p in remaps:
        norm_o = old_p.replace("\\", "/").rstrip("/")
        norm_n = new_p.replace("\\", "/").rstrip("/")
        low_o = norm_o.lower() if os.name == "nt" else norm_o
        if low_r == low_o or low_r.startswith(low_o + "/"):
            return norm_n + norm_r[len(norm_o):], True
    return ref_str, False


def repair_refs(root, remaps=None, drop_broken=False, apply_fix=False, lang="auto"):
    """扫描并修复存量粘连多路径 ref 与失效本地路径（默认只读，--apply 备份后落盘，可 undo 回滚）。"""
    parsed = [(a.strip(), b.strip()) for x in (remaps or []) if "=" in x for a, b in [x.split("=", 1)] if a.strip() and b.strip()]

    def _plan(data, root_dir):
        nodes, root_id = data.get("nodes") or {}, data.get("root", "root")
        actions, prefixes = [], {}
        split_c = remap_c = broken_c = drop_c = 0
        for nid in sorted(nodes):
            n = nodes[nid]
            if nid == root_id or n.get("status") == "archived" or not n.get("refs"):
                continue
            orig, new_refs, changed = list(n["refs"]), [], False
            for raw_r in orig:
                parts = _split_ref(raw_r, root_dir)
                if len(parts) > 1:
                    split_c += 1
                    changed = True
                for r in parts:
                    if not r:
                        continue
                    if r.startswith(("http://", "https://")):
                        if r not in new_refs:
                            new_refs.append(r)
                        continue
                    cur = r
                    if not _ref_exists(root_dir, cur) and parsed:
                        cand, ok = _apply_remap(cur, parsed)
                        if ok and _ref_exists(root_dir, cand):
                            cur, remap_c, changed = cand, remap_c + 1, True
                    if _ref_exists(root_dir, cur):
                        if cur not in new_refs:
                            new_refs.append(cur)
                    else:
                        broken_c += 1
                        key = "/".join(cur.replace("\\", "/").split("/")[:3]) or cur
                        prefixes[key] = prefixes.get(key, 0) + 1
                        if drop_broken:
                            drop_c += 1
                            changed = True
                        elif cur not in new_refs:
                            new_refs.append(cur)
            if changed and new_refs != orig:
                actions.append((nid, orig, new_refs))
        return {"actions": actions, "split": split_c, "remap": remap_c, "broken": broken_c, "drop": drop_c, "prefixes": prefixes}

    root_dir = T.paths(root)["root"]
    if not apply_fix:
        data = T.load_tree(root, readonly=True)
        lg = T.resolve_lang(lang, data=data)
        p = _plan(data, root_dir)
        print(T.tr(lg, "# Refs 修复预演（只读）", "# Refs Repair Dry-Run (read-only)"))
        print(T.tr(lg, "- 粘连可拆:%d | 重映射恢复:%d | 仍失效:%d | 涉及节点:%d",
                   "- Multi-path:%d | Remapped:%d | Still broken:%d | Nodes:%d") % (
            p["split"], p["remap"], p["broken"], len(p["actions"])))
        if p["prefixes"]:
            top_p = sorted(p["prefixes"].items(), key=lambda kv: (-kv[1], kv[0]))[:5]
            print(T.tr(lg, "- 失效前缀 Top5: %s", "- Broken prefixes: %s") % ", ".join("%s (%d)" % kv for kv in top_p))
        for nid, orig, new_r in p["actions"][:10]:
            print("  - `%s`: %d -> %d refs" % (nid, len(orig), len(new_r)))
        if p["actions"] or p["broken"]:
            print(T.tr(lg, "执行: 加 `--apply`（自动备份可 undo）；清失效加 `--drop-broken`；迁移加 `--remap 旧=新`",
                       "Apply: add `--apply` (auto-backup, undoable); `--drop-broken` removes dead refs; `--remap OLD=NEW`"))
        return 0

    with T.tree_lock(root):
        data = T.load_tree(root)
        lg = T.resolve_lang(lang, data=data)
        p = _plan(data, root_dir)
        if not p["actions"]:
            print(T.tr(lg, "✓ 无需修改（仍失效 %d 条，清理加 --drop-broken）", "✓ No changes (%d broken; use --drop-broken)") % p["broken"])
            return 0
        bdir = backup(root)
        for nid, _orig, new_r in p["actions"]:
            T.record_revision(root, nid, T.node_snapshot(data["nodes"][nid]), "repair_refs")
            data["nodes"][nid]["refs"] = new_r
            data["nodes"][nid]["updated"] = T.today_str()
        T.save_tree(data, root=root)
        T.log_event({"op": "repair_refs", "nodes": len(p["actions"]), "split": p["split"], "remap": p["remap"], "dropped": p["drop"]}, root=root)
    print(T.tr(lg, "✓ 已修复 %d 节点 refs（拆 %d | 重映射 %d | 清理 %d；备份: %s）",
               "✓ Repaired %d node(s) (split %d | remapped %d | dropped %d; backup: %s)") % (
        len(p["actions"]), p["split"], p["remap"], p["drop"], bdir))
    return 0


def apply_safe(data, rep):
    nodes = data["nodes"]
    for nid, *_ in rep["archive"]:
        nodes[nid]["status"] = "archived"
        nodes[nid]["updated"] = T.today_str()
    pruned = 0
    for n in nodes.values():
        asc = n.get("assoc") or {}
        for k in list(asc):
            w = float(asc[k]) * ASSOC_DECAY
            if w < ASSOC_DROP:
                del asc[k]
                pruned += 1
            else:
                asc[k] = round(w, 3)
    data["tidy_next_id"] = int(data.get("next_id", 1))
    data["tidy_round"] = int(data.get("round", 0))
    data["tidy_date"] = T.today_str()
    bump_tidy_ver(data)
    return len(rep["archive"]), pruned // 2


# ---------- 自检 ----------
def self_check():
    import contextlib
    tmp = T.mk_temp_dir("memanywhere_tidy_")
    ok, fails = True, []

    def chk(c, name):
        nonlocal ok
        if not c:
            ok = False
            fails.append(name)

    try:
        data = T.make_empty_tree()
        br_a = new_node(data, "root", "战斗设计", ["战斗"], "战斗主干")           # n-0001
        br_b = new_node(data, "root", "音频", ["音频"], "音频主干")               # n-0002
        kids = []
        for i in range(T.WIDE_BRANCH_LIMIT):
            kw = ["AI", "战斗"] if i < 4 else (["手感", "战斗"] if i < 8 else ["杂项%d" % i])
            kids.append(new_node(data, br_a, "战斗子项%d" % i, kw, "子项%d说明" % i))
        dup1 = new_node(data, br_b, "噪声鼓包络切打击感", ["噪声", "鼓"], "短包络切出打击感")
        dup2 = new_node(data, br_b, "噪声鼓包络切出打击感", ["噪声", "鼓"], "短包络切出打击感")
        dup3 = new_node(data, br_b, "同题异文重复测试", ["甲词", "乙词"], "第一份完全不同的摘要描述内容")
        dup4 = new_node(data, br_b, "同题异文重复测试", ["丙词", "丁词"], "第二份截然迥异的总结文本记录")
        # 挂错: 音频下的节点, 联想邻居全在战斗主干
        wrong = new_node(data, br_b, "受击停顿", ["顿帧"], "命中瞬间停顿")
        for x in kids[:3]:
            T.add_assoc(data["nodes"], wrong, x, 2.0)
        T.add_assoc(data["nodes"], kids[5], kids[6], 0.25)   # 弱联想, 应被修剪
        bloat = new_node(data, br_b, "膨胀词测试", ["词%d" % i for i in range(T.KW_SOFT_LIMIT + 3)], "测试关键词膨胀")
        # 同名延续: 与父共享关键词, 即使联想邻居都在别的主干也不判挂错
        cont = new_node(data, dup1, "噪声鼓延续", ["噪声"], "延续")
        for x in kids[:3]:
            T.add_assoc(data["nodes"], cont, x, 2.0)
        # 过深链
        prev = br_b
        chain = []
        for i in range(T.MAX_PARENT_DEPTH + 2):
            prev = new_node(data, prev, "链%d" % i, ["链"], "链")
            chain.append(prev)
        data["round"] = 40                                   # 所有节点闲置 40 轮
        T.save_tree(data, root=tmp)
        chk(bool(T.tidy_hint(data)), "整理提示(宽枝)")

        rep = analyze(data)
        chk(any({a, b} == {dup1, dup2} for a, b, _ in rep["dup"]), "重复识别")
        chk(any({a, b} == {dup3, dup4} for a, b, _ in rep["dup"]), "同标题异摘要重复识别")
        chk(any(m[0] == wrong and m[2] == br_a for m in rep["misplaced"]), "挂错识别")
        chk(all(m[0] != cont for m in rep["misplaced"]), "同名延续不误报挂错")
        chk([d[0] for d in rep["deep"]] == [chain[-2]] and rep["deep"][0][2] == br_b, "过深链识别")
        chk(rep["wide"] and len(rep["wide"][0][2]) >= 2, "宽枝聚类")
        chk(any(nid == bloat for nid, _ in rep.get("kw_bloat") or []), "关键词膨胀识别")
        chk(all(nid not in (br_a, br_b) for nid, *_ in rep["archive"]), "不归档父节点")
        with contextlib.redirect_stdout(io.StringIO()):
            print_report(data, rep)

        # group: 把 AI 组归拢到中间节点
        backup(tmp)
        mid = new_node(data, br_a, "战斗AI", ["AI"], "战斗中的AI决策")
        for x in kids[:4]:
            move_subtree(data, x, mid)
        chk(all(data["nodes"][x]["parent"] == mid for x in kids[:4]), "group 归拢")
        # 成环拦截
        okc, _ = move_subtree(data, br_a, mid)
        chk(not okc, "成环拦截")
        # merge
        okm, _ = merge_nodes(data, dup1, dup2)
        chk(okm and data["nodes"][dup2].get("merged_into") == dup1, "merge")
        okr, _ = merge_nodes(data, dup2, dup1)
        chk(not okr and data["nodes"][dup2].get("merged_into") == dup1, "反向merge拒绝已归档节点")
        # apply: 弱联想被剪, 提示清零(新增数)
        n_arch, pruned = apply_safe(data, analyze(data))
        chk(kids[6] not in (data["nodes"][kids[5]].get("assoc") or {}), "弱联想修剪")
        chk(abs(data["nodes"][wrong]["assoc"][kids[0]] - 1.4) < 1e-6, "联想衰减")
        chk(n_arch > 0, "沉寂叶子归档")
        ver_before_undo = int(data.get("tidy_ver", 0))
        chk(ver_before_undo >= 1, "apply_safe 递增 tidy_ver")
        T.save_tree(data, root=tmp)
        # undo 只有在保存成功后才删除备份
        bdir = backup_dir(tmp)
        backups_before = sorted(glob.glob(os.path.join(bdir, "tree-*.json")))
        orig_save = T.save_tree
        def _fail_save(*_a, **_kw):
            raise OSError("simulated undo save failure")
        T.save_tree = _fail_save
        try:
            failed_undo = False
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    cmd_undo(tmp)
            except OSError:
                failed_undo = True
            chk(failed_undo and sorted(glob.glob(os.path.join(bdir, "tree-*.json"))) == backups_before,
                "undo保存失败保留备份")
        finally:
            T.save_tree = orig_save
        # undo 回到 group 之前
        with contextlib.redirect_stdout(io.StringIO()):
            cmd_undo(tmp)
        d2 = T.load_tree(tmp)
        chk(mid not in d2["nodes"] and d2["nodes"][kids[0]]["parent"] == br_a, "undo 回滚")
        chk(int(d2.get("tidy_ver", 0)) == ver_before_undo + 1, "undo 递增 tidy_ver")

        # merge 联想权重双向对称 + show 跟随 merged_into
        wa = new_node(d2, br_a, "权重A", ["权重"], "A")
        wb = new_node(d2, br_a, "权重B", ["权重"], "B")
        wc = new_node(d2, br_b, "权重C", ["权重"], "C")
        T.add_assoc(d2["nodes"], wb, wc, 2.0)
        ok_w, _ = merge_nodes(d2, wa, wb, root=tmp)
        chk(ok_w and abs(d2["nodes"][wa].get("assoc", {}).get(wc, 0) - 2.0) < 1e-6
            and abs(d2["nodes"][wc].get("assoc", {}).get(wa, 0) - 2.0) < 1e-6, "merge联想权重对称")
        chk(len(T.read_revisions(tmp, wa)) >= 2, "merge保留修订历史")
        T.save_tree(d2, root=tmp)
        buf_show = io.StringIO()
        with contextlib.redirect_stdout(buf_show):
            T.cmd_show(argparse.Namespace(root=tmp, id=wb, lang="en"))
        chk("showing the target node" in buf_show.getvalue()
            and ("ID: %s" % wa) in buf_show.getvalue(), "show跟随merged_into")

        # 摘要质量检测(过长/过短) + repair-refs 逗号多路径拆分(覆盖 import re 回归)
        over_id = new_node(d2, br_a, "超长摘要节点", ["超长"], "超" * (T.SUMMARY_HARD_LIMIT + 20))
        short_id = new_node(d2, br_a, "偏短摘要节点", ["偏短"], "仅目录")
        f1 = os.path.join(tmp, "work", "rr_a.c")
        f2 = os.path.join(tmp, "work", "rr_b.c")
        os.makedirs(os.path.dirname(f1), exist_ok=True)
        for fp in (f1, f2):
            with io.open(fp, "w", encoding="utf-8") as f:
                f.write("/* ok */\n")
        d2["nodes"][short_id]["refs"] = [f1 + "," + f2]
        T.save_tree(d2, root=tmp)
        rep2 = analyze(d2)
        chk(any(nid == over_id for nid, _ in rep2.get("sum_over") or [])
            and rep2.get("sum_hard_count", 0) >= 1, "tidy 摘要过长识别")
        chk(any(nid == short_id for nid, _ in rep2.get("sum_short") or []), "tidy 摘要偏短识别")
        with contextlib.redirect_stdout(io.StringIO()):
            rc_rr = repair_refs(tmp, apply_fix=True, lang="zh")
        d3 = T.load_tree(tmp)
        chk(rc_rr == 0 and f1 in d3["nodes"][short_id]["refs"] and f2 in d3["nodes"][short_id]["refs"],
            "repair-refs 逗号拆分")

        print("[tidy.py self-check]", "OK" if ok else "FAIL: " + ", ".join(fails))
        return 0 if ok else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------- CLI ----------
def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--self-check" in argv:
        return self_check()
    ap = argparse.ArgumentParser(description="Memory Anywhere maintenance tool")
    ap.add_argument("--root", default=T.DEFAULT_ROOT)
    ap.add_argument("--lang", default=T.DEFAULT_LANG, choices=T.VALID_LANGS, help="Output language: auto (follow chat), zh, or en")
    ap.add_argument("--apply", action="store_true", help="Backup and apply safe cleanup")
    sub = ap.add_subparsers(dest="cmd")
    mv = sub.add_parser("move", help="Move subtree to a new parent")
    mv.add_argument("id")
    mv.add_argument("--to", required=True)
    gp = sub.add_parser("group", help="Create intermediate node and group children")
    gp.add_argument("parent")
    gp.add_argument("--title", required=True)
    gp.add_argument("--kw", default="")
    gp.add_argument("--summary", required=True)
    gp.add_argument("--ids", required=True)
    mg = sub.add_parser("merge", help="Merge drop node into keep node")
    mg.add_argument("keep")
    mg.add_argument("drop")
    sub.add_parser("undo", help="Rollback to latest backup")
    rr = sub.add_parser("repair-refs", help="Split multi-path refs and repair/drop broken local refs")
    rr.add_argument("--remap", action="append", default=[], help="OLD_PREFIX=NEW_PREFIX path remap (repeatable)")
    rr.add_argument("--drop-broken", dest="drop_broken", action="store_true", help="Remove still-missing local refs")
    rr.add_argument("--apply", dest="rr_apply", action="store_true", help="Backup and apply ref repairs")
    a = ap.parse_args(argv)
    root = a.root
    lang = a.lang

    try:
        if a.cmd == "undo":
            with T.tree_lock(root):
                return cmd_undo(root, lang=lang)
        if a.cmd == "repair-refs":
            return repair_refs(root, remaps=a.remap, drop_broken=a.drop_broken, apply_fix=(a.rr_apply or a.apply), lang=lang)

        if a.cmd in ("move", "group", "merge") or a.apply:
            with T.tree_lock(root):
                data = T.load_tree(root)
                lg = T.resolve_lang(lang, text=(getattr(a, "title", "") or "") + " " + (getattr(a, "summary", "") or ""), data=data)
                if a.cmd == "move":
                    backup(root)
                    ok, msg = move_subtree(data, a.id, a.to, lang=lg)
                    if ok:
                        bump_tidy_ver(data)
                        T.save_tree(data, root=root)
                        T.log_event({"op": "tidy_move", "id": a.id, "to": a.to}, root=root)
                    print(("✓ " if ok else "✗ ") + msg)
                    return 0 if ok else 1
                if a.cmd == "group":
                    if a.parent not in data["nodes"]:
                        print(T.tr(lg, "✗ 父节点不存在: %s", "✗ Parent node not found: %s") % a.parent)
                        return 1
                    if a.parent != data["root"] and data["nodes"][a.parent].get("status") == "archived":
                        print(T.tr(lg, "✗ 父节点已归档: %s", "✗ Parent node is archived: %s") % a.parent)
                        return 1
                    ids = T.parse_list(a.ids)
                    bad = [x for x in ids if x not in data["nodes"]]
                    if bad:
                        print(T.tr(lg, "✗ 节点不存在: %s", "✗ Node(s) not found: %s") % ",".join(bad))
                        return 1
                    backup(root)
                    mid = new_node(data, a.parent, a.title.strip(), T.parse_list(a.kw), a.summary.strip())
                    spilled, orig_sum_len, spill_rel = T.enforce_summary_hard_limit(root, mid, data["nodes"][mid])
                    msgs = []
                    for x in ids:
                        ok, msg = move_subtree(data, x, mid, lang=lg)
                        msgs.append(("  ✓ " if ok else "  ✗ ") + msg)
                    bump_tidy_ver(data)
                    T.save_tree(data, root=root)
                    T.log_event({"op": "tidy_group", "id": mid, "parent": a.parent, "members": ids}, root=root)
                    print(T.tr(lg, "✓ 新建中间节点 `%s` %s，归拢 %d 个:", "✓ Created group node `%s` %s, moved %d:") % (mid, a.title, len(ids)))
                    print("\n".join(msgs))
                    if spilled:
                        print(T.tr(lg,
                                   "⚠ 摘要超 %d 字硬限(%d字): 全文已移入 %s，摘要已截断",
                                   "⚠ Summary exceeded %d-char hard limit (%d chars): full text saved to %s and truncated") % (
                            T.SUMMARY_HARD_LIMIT, orig_sum_len, spill_rel))
                    elif orig_sum_len > T.SUMMARY_SOFT_LIMIT:
                        print(T.tr(lg,
                                   "⚠ 摘要偏长(%d字 > %d): 建议 40~140 字",
                                   "⚠ Summary long (%d chars > %d): aim for 40-140 chars") % (orig_sum_len, T.SUMMARY_SOFT_LIMIT))
                    elif 0 < orig_sum_len < T.SUMMARY_SHORT_LIMIT:
                        print(T.tr(lg,
                                   "⚠ 摘要偏短(%d字 < %d): 建议补齐具体结论",
                                   "⚠ Summary short (%d chars < %d): consider adding a concrete takeaway") % (orig_sum_len, T.SUMMARY_SHORT_LIMIT))
                    return 0
                if a.cmd == "merge":
                    backup(root)
                    ok, msg = merge_nodes(data, a.keep, a.drop, lang=lg, root=root)
                    if ok:
                        bump_tidy_ver(data)
                        T.save_tree(data, root=root)
                        T.log_event({"op": "tidy_merge", "keep": a.keep, "drop": a.drop}, root=root)
                    print(("✓ " if ok else "✗ ") + msg)
                    return 0 if ok else 1
                rep = analyze(data)
                bk = backup(root)
                n_arch, pruned = apply_safe(data, rep)
                T.save_tree(data, root=root)
                T.log_event({"op": "tidy_apply", "archived": n_arch, "pruned_assoc": pruned}, root=root)
                print(T.tr(lg,
                           "✓ 整理收尾完成: 归档 %d 个沉寂叶子, 修剪 %d 条弱联想; 已标记整理点 (备份: %s)",
                           "✓ Tidy applied: archived %d dormant leaf/leaves, pruned %d weak edge(s) (backup: %s)") % (
                    n_arch, pruned, os.path.basename(bk) if bk else "-"))
                left = T.tidy_hint(data, lang=lg)
                if left:
                    print(T.tr(lg, "  仍有待处理: ", "  Remaining: ") + left)
                return 0

        data = T.load_tree(root, readonly=True)
        rep = analyze(data)
        print_report(data, rep, lang=lang)
        return 0
    except TimeoutError:
        lg = T.resolve_lang(lang)
        print(T.tr(lg, "⚠ 记忆树忙，请稍后重试", "⚠ Memory tree busy, please retry shortly"))
        return 1
    except PermissionError:
        lg = T.resolve_lang(lang)
        print(T.tr(lg,
                   "✗ 数据目录不可写（可能处于受限沙箱）: %s — 写入操作请切换可写权限",
                   "✗ Data dir not writable (sandboxed?): %s — switch to writable permissions for write actions") % T.paths(root)["root"])
        return 1


if __name__ == "__main__":
    sys.exit(main())
