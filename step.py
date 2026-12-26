#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""step.py —— Memory Anywhere 跨客户端统一入口（零 Hook 自举步进器：一步完成存档与检索，并签发无状态接力棒）。

零第三方依赖、零客户端 Hook、纯 Python 3 标准库，兼容所有带终端或 MCP 的 AI 客户端。
数据 100% 兼容旧版 memory/tree.json、TREE.md、events.jsonl。

唯一日常用法（4 个元素全可选，顺序随意）:
  python step.py "主题词,具体词"                              # 开场/切题: 只搜下一步
  python step.py "下个话题" -n "标题：1-2句结论" -r "路径" -u "旧id"  # 先记新坑再搜下一步
  python step.py "下个话题" -n "n-0004 更新后的结论"           # 先更新旧节点再搜下一步
  python step.py -n "标题：结论" -r "路径" -u "旧id"           # 省略查询词 = 仅写入落盘
  python step.py -u "旧id"                                    # 无新坑, 仅给用过的旧节点加分
  python step.py -n "标题：结论" -p n-0047                     # 手动指定挂载父节点; 配合 'n-xxxx' 更新则为挪位

低频维护开关:
  python step.py --view | --show n-0001 | --check | --tidy [--apply|undo|...] | --self-check
"""
import argparse
import datetime
import hashlib
import io
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import tree as T  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

SELF_GAIN = 3
ANCESTOR_GAIN = 1         # v7: 只回传给直接父节点(v6 回传全部祖先, 实测把一级主干全顶到封顶 30)
SCORE_CAP = 30            # 单节点热分软上限, 防高频父节点滚雪球霸榜
DECAY_STEP = 1
PIN_FLOOR = 3
CO_USE_MAX = 10
DECAY_COOLDOWN_HOURS = 6  # 每满 6h 记一次全局 -1 衰减；跨自然日至少记一次
MAX_DECAY_STEPS = 6       # 单次提交最多补跑的衰减步数，防止长期闲置后一次性把热分清零
BATON_EPOCH = 1704067200  # 2024-01-01T00:00:00Z, 用于压缩分钟级 36 进制时间戳
BATON_IDLE_MINS = 60      # 静默超时阈值（分钟）: 超时或跨自然日触发轻量刷新并重置 s1
BATON_REMIND_EVERY = 6    # 长对话周期性轻量校准间隔（每 6 步提醒一次边界，不催换窗）

_NODE_ID_RE = re.compile(r"^(n-\d{3,})(?:$|(?:\s+|[:：\-]\s*)(.*))$", re.I | re.S)
_APPEND_RE = re.compile(r"^(?:补充\s*[:：]?\s*|\+\s*)(.*)$", re.S)
_EXPLICIT_KW_RE = re.compile(r"\s*[\[【]([^\]】]{1,80})[\]】]\s*$")
_BATON_RE = re.compile(r"^s(\d+)\.([0-9a-z]+)(?:\.(\d+(?:-\d+){0,3}))?\.([0-9a-f]{4})$", re.I)
_B36_DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"
BATON_PREV_MAX = 4              # 接力棒携带的上轮展示节点数上限(统一排序的 novelty 折扣)


# ============================================================
# 0. 无状态接力棒（3 段自校验）与 merged_into 跟随
# ============================================================
def _b36_encode(num):
    n = max(0, int(num))
    if n == 0:
        return "0"
    out = []
    while n:
        n, rem = divmod(n, 36)
        out.append(_B36_DIGITS[rem])
    return "".join(reversed(out))


def _b36_decode(text):
    return int(text, 36)


def _baton_salt(data):
    root_id = data.get("root", "root")
    root_node = (data.get("nodes") or {}).get(root_id) or {}
    created = str(root_node.get("created") or "")
    tidy_ver = int(data.get("tidy_ver", 0))
    uid = str(data.get("root_uid") or "legacy")
    return "ma-baton-v3|%s|%s|%d" % (uid, created, tidy_ver)


def _baton_salt_v2(data):
    root_id = data.get("root", "root")
    root_node = (data.get("nodes") or {}).get(root_id) or {}
    created = str(root_node.get("created") or "")
    tidy_ver = int(data.get("tidy_ver", 0))
    uid = str(data.get("root_uid") or "legacy")
    return "ma-baton-v2|%s|%s|%d" % (uid, created, tidy_ver)


def _baton_sig(payload, salt):
    return hashlib.sha256((payload + "|" + salt).encode("utf-8")).hexdigest()[:4]


def _resolve_merged(nodes, nid, root_id="root"):
    return T.resolve_merged(nodes, nid, root_id)


def _encode_prev(prev_ids):
    """节点号列表 -> 紧凑数字段(如 1-4-12), 仅接受 n-<num> 形式, 超限截断。"""
    out = []
    for x in prev_ids or ():
        m = re.fullmatch(r"n-(\d+)", str(x).strip().lower())
        if m and int(m.group(1)) > 0:
            out.append(str(int(m.group(1))))
        if len(out) >= BATON_PREV_MAX:
            break
    return "-".join(out)


def _decode_prev(seg, nodes=None):
    if not seg:
        return []
    out = []
    for p in seg.split("-"):
        if p.isdigit() and int(p) > 0:
            num = int(p)
            nid = "n-%04d" % num
            if nodes and nid not in nodes:
                for cand in ("n-%03d" % num, "n-%d" % num):
                    if cand in nodes:
                        nid = cand
                        break
            out.append(nid)
    return out[:BATON_PREV_MAX]


def issue_baton(data, step_num, now_ts=None, prev_ids=()):
    step_i = max(1, int(step_num))
    ts = time.time() if now_ts is None else float(now_ts)
    mins = max(0, int((ts - BATON_EPOCH) // 60))
    payload = "s%d.%s" % (step_i, _b36_encode(mins))
    prev_seg = _encode_prev(prev_ids)
    if prev_seg:
        payload += "." + prev_seg
    return "%s.%s" % (payload, _baton_sig(payload, _baton_salt(data)))


def verify_baton(data, raw_baton, now_ts=None):
    raw = (raw_baton or "").strip().lower()
    if not raw:
        return {"state": "missing", "step": 0, "prev_ids": [], "age_mins": 0, "crossed_day": False}
    m = _BATON_RE.match(raw)
    if not m:
        return {"state": "invalid", "step": 0, "prev_ids": [], "age_mins": 0, "crossed_day": False}
    step_s, min_s, prev_seg, sig_s = m.groups()
    step_i = int(step_s)
    if step_i < 1:
        return {"state": "invalid", "step": 0, "prev_ids": [], "age_mins": 0, "crossed_day": False}
    # v3 棒(payload 含 prev 段)用 v3 盐验签; v2 旧棒回退 v2 盐(无折扣信息)
    payload = "s%s.%s" % (step_s, min_s) + (("." + prev_seg) if prev_seg else "")
    sig_ok = (_baton_sig(payload, _baton_salt(data)) == sig_s
              or (not prev_seg and _baton_sig(payload, _baton_salt_v2(data)) == sig_s))
    if not sig_ok:
        return {"state": "invalid", "step": 0, "prev_ids": [], "age_mins": 0, "crossed_day": False}
    try:
        tok_mins = _b36_decode(min_s)
    except ValueError:
        return {"state": "invalid", "step": 0, "prev_ids": [], "age_mins": 0, "crossed_day": False}
    ts = time.time() if now_ts is None else float(now_ts)
    cur_mins = max(0, int((ts - BATON_EPOCH) // 60))
    age_mins = cur_mins - tok_mins
    tok_ts = BATON_EPOCH + tok_mins * 60
    crossed_day = datetime.date.fromtimestamp(tok_ts) != datetime.date.fromtimestamp(ts)
    prev_ids = _decode_prev(prev_seg, nodes=data.get("nodes"))
    if age_mins < -5:
        return {"state": "invalid", "step": 0, "prev_ids": [], "age_mins": age_mins, "crossed_day": False}
    if age_mins >= BATON_IDLE_MINS or crossed_day:
        return {"state": "stale", "step": step_i, "prev_ids": prev_ids, "age_mins": age_mins, "crossed_day": crossed_day}
    return {"state": "ok", "step": step_i, "prev_ids": prev_ids, "age_mins": age_mins, "crossed_day": False}


# ============================================================
# 1. 计分与衰减引擎（内置）
# ============================================================
def _parse_ts(ts_str):
    if not ts_str:
        return 0.0
    try:
        return datetime.datetime.strptime(ts_str[:19], "%Y-%m-%dT%H:%M:%S").timestamp()
    except ValueError:
        return 0.0


def _decay_steps(data, now_ts=None):
    """Return how many global -1 decay steps are due (0 = skip), capped per commit."""
    last = data.get("last_decay_ts") or ""
    cur = datetime.datetime.now().timestamp() if now_ts is None else float(now_ts)
    if not last:
        return 1
    last_ts = _parse_ts(last)
    if not last_ts:
        return 1
    elapsed = cur - last_ts
    if elapsed <= 0:
        return 0
    steps = int(elapsed // (DECAY_COOLDOWN_HOURS * 3600))
    today = datetime.date.fromtimestamp(cur).isoformat()
    if last[:10] != today:
        steps = max(1, steps)
    return min(steps, MAX_DECAY_STEPS)


def _should_decay(data, now_ts=None):
    """Backward-compatible boolean wrapper; actual decay uses _decay_steps()."""
    return _decay_steps(data, now_ts=now_ts) > 0


def reinforce_chain(data, used_ids, self_gain=SELF_GAIN, ancestor_gain=ANCESTOR_GAIN, score_cap=SCORE_CAP):
    """用到的节点自身 +3(used+1)，直接父节点 +1（同轮去重，均封顶 score_cap）。"""
    nodes = data.get("nodes", {})
    root_id = data.get("root", "root")
    today = T.today_str()
    cur_round = int(data.get("round", 0)) + 1

    uniq = []
    for x in used_ids:
        x = (x or "").strip()
        if x and x != root_id and x in nodes and x not in uniq:
            uniq.append(x)

    touched, anc_boosted = {}, set()
    for nid in uniq:
        n = nodes[nid]
        old = int(n.get("score", 0))
        new_sc = min(score_cap, old + self_gain)
        n["score"] = new_sc
        n["used"] = int(n.get("used", 0)) + 1
        n["last_used"] = today
        n["last_round"] = cur_round
        if new_sc > old:
            touched[nid] = touched.get(nid, 0) + (new_sc - old)

        for anc in T.ancestors(data, nid)[:1]:
            if anc == root_id or anc in anc_boosted:
                continue
            anc_boosted.add(anc)
            an = nodes[anc]
            a_old = int(an.get("score", 0))
            a_new = min(score_cap, a_old + ancestor_gain)
            an["score"] = a_new
            an["last_used"] = today
            an["last_round"] = cur_round
            if a_new > a_old:
                touched[anc] = touched.get(anc, 0) + (a_new - a_old)
    return touched


def decay_all(data, step=DECAY_STEP, pin_floor=PIN_FLOOR, skip=None):
    nodes = data.get("nodes", {})
    root_id = data.get("root", "root")
    skip_set = set(skip or ())
    decayed = 0
    for nid, n in nodes.items():
        if nid == root_id or nid in skip_set:
            continue
        floor = pin_floor if n.get("pin") else 0
        old = int(n.get("score", 0))
        new_sc = max(floor, old - step)
        if new_sc != old:
            n["score"] = new_sc
            decayed += 1
    data["round"] = int(data.get("round", 0)) + 1
    return decayed


def co_use_link(data, ids, max_n=CO_USE_MAX):
    nodes = data.get("nodes", {})
    root_id = data.get("root", "root")
    grp = [x for x in ids if x in nodes and x != root_id][:max_n]
    if len(grp) < 2:
        return 0
    w = 1.0 / (len(grp) - 1)
    pairs = 0
    for i in range(len(grp)):
        for j in range(i + 1, len(grp)):
            T.add_assoc(nodes, grp[i], grp[j], w)
            pairs += 1
    return pairs


# ============================================================
# 2. 宽容笔记解析（防 AI 输错格式）
# ============================================================
def parse_note(raw):
    """解析 -n 文本:
    - 以 'n-0004 ...' 开头 → ('update', 'n-0004', '', body, explicit_kws)
    - 普通 '标题：结论 [词1,词2]' → ('add', '', title, summary, explicit_kws)
    - 无冒号自动截前 24 字当标题、全文当摘要，永不因格式小毛病报错。
    """
    text = (raw or "").strip()
    if not text:
        return ("none", "", "", "", [])

    explicit_kws = []
    m_kw = _EXPLICIT_KW_RE.search(text)
    if m_kw:
        explicit_kws = T.parse_list(m_kw.group(1))
        text = text[: m_kw.start()].strip()

    m_id = _NODE_ID_RE.match(text)
    if m_id:
        return ("update", m_id.group(1).lower(), "", (m_id.group(2) or "").strip(), explicit_kws)

    # 按首个中文冒号或英文冒号(排除 C:/ D:/ http:// 与 10:30 时间)拆标题与摘要
    sep_idx = -1
    for i, ch in enumerate(text):
        if ch == "：":
            sep_idx = i
            break
        if ch == ":" and i >= 2 and not (
            i + 1 < len(text) and (text[i + 1] in ("/", "\\") or (text[i - 1].isdigit() and text[i + 1].isdigit()))
        ):
            sep_idx = i
            break
    if 0 < sep_idx <= 48:
        title = text[:sep_idx].strip()
        summary = text[sep_idx + 1 :].strip() or title
    else:
        title = text[:24].strip() + ("…" if len(text) > 24 else "")
        summary = text
    return ("add", "", title, summary, explicit_kws)


def _parse_used(raw):
    if not raw:
        return []
    return [x.lower() for x in re.findall(r"n-\d{3,}", str(raw), re.I)]


# ============================================================
# 3. 核心步进操作（锁内原子结算 + 精简三区检索）
# ============================================================
def _spill_summary(root, nid, n, old, heading="旧摘要"):
    """把超长/旧摘要追加到 work/notes/<id>.md 并挂为 ref(正文兜底仍可搜到), 返回相对路径。"""
    rel = "work/notes/%s.md" % nid
    full = os.path.join(T.paths(root)["work"], "notes", nid + ".md")
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with io.open(full, "a", encoding="utf-8", newline="\n") as f:
        f.write("## %s %s %s\n\n%s\n\n" % (T.today_str(), n.get("title", ""), heading, old))
    if rel not in n["refs"]:
        n["refs"].append(rel)
    return rel


def _enforce_summary_hard_limit(root, lg, is_mcp, warns, nid, n):
    """摘要超过硬限时将全文外溢到 work/notes/<id>.md 并截断，确保落盘不超限。"""
    text = n.get("summary") or ""
    if len(text) <= T.SUMMARY_HARD_LIMIT:
        return False
    rel = _spill_summary(root, nid, n, text, heading="全文")
    n["summary"] = text[: T.SUMMARY_HARD_LIMIT - 1].rstrip() + "…"
    if is_mcp:
        warns.append(T.tr(
            lg,
            "⚠ 摘要超 %d 字硬限(%d字): 全文已移入 %s，摘要已截断；建议用 note=\"%s 1句结论\" 精简",
            "⚠ Summary exceeded %d-char hard limit (%d chars): full text saved to %s and summary truncated; consider tightening via note=\"%s 1-sentence takeaway\"",
        ) % (T.SUMMARY_HARD_LIMIT, len(text), rel, nid))
    else:
        warns.append(T.tr(
            lg,
            "⚠ 摘要超 %d 字硬限(%d字): 全文已移入 %s，摘要已截断；建议 -n \"%s 1句结论\" 精简",
            "⚠ Summary exceeded %d-char hard limit (%d chars): full text saved to %s and summary truncated; consider tightening with -n \"%s 1-sentence takeaway\"",
        ) % (T.SUMMARY_HARD_LIMIT, len(text), rel, nid))
    return True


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


def _normalize_refs(root_dir, refs):
    out = []
    for raw in refs or []:
        for r in _split_ref(raw, root_dir):
            if r and r not in out:
                out.append(r)
    return out


def _node_label(data, nid):
    n = data["nodes"].get(nid) or {}
    return "root" if nid == data.get("root", "root") else "%s %s" % (nid, (n.get("title") or "")[:16])


def _warn_broken_ref(root, lg, is_mcp, warns, nid, r):
    """本地 ref 在磁盘上不存在时告警（指针模式下坏链即正文丢失）；仅提示不拦截写入。"""
    r = (r or "").strip()
    if not r or r.startswith(("http://", "https://")):
        return
    root_dir = T.paths(root)["root"]
    if not _ref_exists(root_dir, r):
        warns.append(T.tr(lg, "⚠ `%s` 链接不存在: %s（已写入，建议核对路径）",
                          "⚠ `%s` broken ref: %s (saved; check the path)") % (nid, r))


def _commit_on_data(data, root, note_raw, refs, used_raw, force_decay=False, parent="", lang="zh", style="cli", now_ts=None, valid_until=None):
    """在锁内对已加载的 data 执行结算（不落盘，由 run_step 统一单次落盘）:
    返回 (did_commit, commit_line, warns, commit_event)。"""
    lg = lang if lang in ("zh", "en") else "zh"
    is_mcp = (style == "mcp")
    nodes = data["nodes"]
    root_id = data["root"]
    raw_parent = (parent or "").strip().lower()
    parent, par_redir = _resolve_merged(nodes, raw_parent, root_id)
    warns = []
    if par_redir:
        warns.append(T.tr(lg, "↳ 父节点 `%s` 已并入 `%s`，自动挂载到 `%s`",
                          "↳ Parent `%s` was merged into `%s`; attaching to `%s`") % (raw_parent, parent, parent))
    if parent and parent != root_id and (parent not in nodes or nodes[parent].get("status") == "archived"):
        if is_mcp:
            warns.append(T.tr(lg, "⚠ 忽略无效/已归档的父节点 parent=%s", "⚠ Ignored invalid/archived parent=%s") % raw_parent)
        else:
            warns.append(T.tr(lg, "⚠ 忽略无效/已归档的父节点 -p %s", "⚠ Ignored invalid/archived parent -p %s") % raw_parent)
        parent = ""
    root_dir = T.paths(root)["root"]
    clean_refs = _normalize_refs(root_dir, refs)
    used_arg = []
    bad_used = []
    arch_used = []
    for raw_u in _parse_used(used_raw):
        ru, _ = _resolve_merged(nodes, raw_u, root_id)
        if ru in nodes and ru != root_id:
            if nodes[ru].get("status") == "archived":
                if raw_u not in arch_used:
                    arch_used.append(raw_u)
            elif ru not in used_arg:
                used_arg.append(ru)
        elif raw_u not in bad_used:
            bad_used.append(raw_u)
    if bad_used:
        if is_mcp:
            warns.append(T.tr(lg, "⚠ 忽略不存在的旧节点 used=%s", "⚠ Ignored missing node(s) used=%s") % ",".join(bad_used))
        else:
            warns.append(T.tr(lg, "⚠ 忽略不存在的旧节点 -u %s", "⚠ Ignored missing node(s) -u %s") % ",".join(bad_used))
    if arch_used:
        if is_mcp:
            warns.append(T.tr(lg, "⚠ 忽略已归档的旧节点 used=%s", "⚠ Ignored archived node(s) used=%s") % ",".join(arch_used))
        else:
            warns.append(T.tr(lg, "⚠ 忽略已归档的旧节点 -u %s", "⚠ Ignored archived node(s) -u %s") % ",".join(arch_used))

    mode, target_id, title, summary, explicit_kws = parse_note(note_raw)
    vu_provided = valid_until is not None
    vu_new = ""
    if vu_provided:
        vu_new, vu_err = T.normalize_valid_until(valid_until)
        if vu_err:
            warns.append(T.tr(lg, "⚠ 忽略无效 valid_until=%s（需 YYYY-MM-DD）",
                              "⚠ Ignored invalid valid_until=%s (expected YYYY-MM-DD)") % vu_err)
            vu_provided = False
    if mode == "update" and target_id:
        orig_tid = target_id
        target_id, tid_redir = _resolve_merged(nodes, target_id, root_id)
        if tid_redir:
            warns.append(T.tr(lg, "↳ `%s` 已并入 `%s`，自动更新至 `%s`",
                              "↳ `%s` was merged into `%s`; updating `%s` instead") % (orig_tid, target_id, target_id))
    touched_id = ""
    action_msg = ""

    if mode == "update" and target_id in nodes and target_id != root_id:
        n = nodes[target_id]
        if n.get("status") == "archived":
            warns.append(T.tr(
                lg,
                "⚠ 节点 `%s` 已归档，已忽略更新（如需记录请新建节点）",
                "⚠ Node `%s` is archived; update ignored (create a new node instead)",
            ) % target_id)
        else:
            m_app = _APPEND_RE.match(summary) if summary else None
            append_extra = m_app.group(1).strip() if m_app else ""
            if m_app and not append_extra:
                warns.append(T.tr(
                    lg,
                    "⚠ 忽略空追加标记（摘要保持不变）",
                    "⚠ Ignored empty append marker (summary unchanged)",
                ))
                summary = ""
                m_app = None
            parent_move = bool(parent and parent != n.get("parent"))
            parent_cycle = parent_move and (parent == target_id or target_id in T.ancestors(data, parent))
            if parent_cycle:
                if is_mcp:
                    warns.append(T.tr(lg, "⚠ 忽略 parent=%s（会成环）", "⚠ Ignored parent=%s (would create cycle)") % parent)
                else:
                    warns.append(T.tr(lg, "⚠ 忽略 -p %s（会成环）", "⚠ Ignored -p %s (would create cycle)") % parent)
                parent_move = False
            will_change_summary = bool(summary and (not m_app or not n.get("summary") or append_extra not in n["summary"]))
            will_change = bool(will_change_summary or explicit_kws or clean_refs or parent_move or vu_provided)
            if will_change:
                T.record_revision(root, target_id, T.node_snapshot(n), "step_update")
                if summary:
                    if m_app:
                        if not n.get("summary"):
                            n["summary"] = append_extra
                        elif append_extra not in n["summary"]:
                            sep = "；" if lg == "zh" else "; "
                            merged = n["summary"].rstrip("；;。.") + sep + append_extra
                            if len(merged) > T.SUMMARY_HARD_LIMIT:
                                rel = _spill_summary(root, target_id, n, n["summary"])
                                n["summary"] = append_extra
                                if is_mcp:
                                    warns.append(T.tr(
                                        lg,
                                        "⚠ 追加后超 %d 字: 旧摘要已移入 %s，现摘要=本次补充；建议用 note=\"%s 综合结论\" 重写",
                                        "⚠ Append exceeded %d chars: prior summary moved to %s, summary=new note; consider rewriting via note=\"%s consolidated takeaway\"",
                                    ) % (T.SUMMARY_HARD_LIMIT, rel, target_id))
                                else:
                                    warns.append(T.tr(
                                        lg,
                                        "⚠ 追加后超 %d 字: 旧摘要已移入 %s，现摘要=本次补充；建议 -n \"%s 综合结论\" 重写",
                                        "⚠ Append exceeded %d chars: prior summary moved to %s, summary=new note; consider rewriting with -n \"%s consolidated takeaway\"",
                                    ) % (T.SUMMARY_HARD_LIMIT, rel, target_id))
                            else:
                                n["summary"] = merged
                    else:
                        n["summary"] = summary
                if explicit_kws:
                    old_kws = [k for k in n["keywords"] if k not in explicit_kws]
                    n["keywords"] = (explicit_kws + old_kws)[: T.KW_SOFT_LIMIT]
                for r in clean_refs:
                    if r not in n["refs"]:
                        n["refs"].append(r)
                        _warn_broken_ref(root, lg, is_mcp, warns, target_id, r)
                if vu_provided:
                    n["valid_until"] = vu_new
                n["updated"] = T.today_str()
                touched_id = target_id
                action_msg = T.tr(lg, "已更新 %s", "Updated %s") % target_id
                if parent_move:
                    n["parent"] = parent
                    action_msg += T.tr(lg, " 挪到 %s", " moved to %s") % _node_label(data, parent)
                if not _enforce_summary_hard_limit(root, lg, is_mcp, warns, target_id, n) and len(n.get("summary", "")) > T.SUMMARY_SOFT_LIMIT:
                    if is_mcp:
                        warns.append(T.tr(
                            lg,
                            "⚠ 摘要偏长(%d字>%d)，正文建议放文件用 refs 指向",
                            "⚠ Summary long (%d chars > %d); store full text in a file and link via refs",
                        ) % (len(n["summary"]), T.SUMMARY_SOFT_LIMIT))
                    else:
                        warns.append(T.tr(
                            lg,
                            "⚠ 摘要偏长(%d字>%d)，正文建议放文件用 -r 指向",
                            "⚠ Summary long (%d chars > %d); store full text in a file and link via -r",
                        ) % (len(n["summary"]), T.SUMMARY_SOFT_LIMIT))
    elif mode in ("add", "update"):
        # 若 update 指向了不存在的 id，宽容降级为新增，不丢内容（剥离追加标记避免污染标题）
        if mode == "update":
            m_app = _APPEND_RE.match(summary) if summary else None
            if m_app and m_app.group(1).strip():
                summary = m_app.group(1).strip()
            p_mode, _, p_title, p_sum, _ = parse_note(summary)
            if p_mode == "add" and p_title:
                title, summary = p_title, p_sum
            else:
                title = summary[:24].strip() or target_id
        kws = explicit_kws or T.extract_keywords(title, summary)
        par = parent or T.suggest_parent(data, title, kws, summary, hint_ids=used_arg)
        nid = "n-%04d" % int(data.get("next_id", 1))
        data["next_id"] = int(data.get("next_id", 1)) + 1
        ts = T.today_str()
        node = {
            "id": nid,
            "parent": par,
            "title": title,
            "keywords": kws,
            "summary": summary,
            "refs": clean_refs,
            "links": [],
            "assoc": {},
            "status": "done",
            "origin": "self",
            "pin": False,
            "score": 0,
            "seen": 0,
            "used": 0,
            "expires_when": "",
            "valid_until": vu_new if vu_provided else "",
            "created": ts,
            "updated": ts,
            "last_used": "",
            "last_round": int(data.get("round", 0)),
        }
        # 重复软预警（不拦截）
        new_toks = T.node_tokens(node)
        if len(new_toks) >= 2:
            best_j, best_id = 0.0, ""
            for oid, on in nodes.items():
                if oid == root_id or on.get("status") == "archived":
                    continue
                otoks = T.node_tokens(on)
                if len(otoks) < 2:
                    continue
                jac = len(new_toks & otoks) / float(len(new_toks | otoks))
                if jac > best_j:
                    best_j, best_id = jac, oid
            if best_j >= T.DUP_WARN_JACCARD and best_id:
                if is_mcp:
                    warns.append(T.tr(
                        lg,
                        "⚠ 与 `%s`(%s) 相似(%.0f%%)，同主题下次可直接 `note=\"%s 新结论\"`",
                        "⚠ Similar to `%s`(%s) (%.0f%%); next time update directly via `note=\"%s new takeaway\"`",
                    ) % (best_id, nodes[best_id]["title"][:18], best_j * 100, best_id))
                else:
                    warns.append(T.tr(
                        lg,
                        "⚠ 与 `%s`(%s) 相似(%.0f%%)，同主题下次可直接 `-n \"%s 新结论\"`",
                        "⚠ Similar to `%s`(%s) (%.0f%%); next time update directly via `-n \"%s new takeaway\"`",
                    ) % (best_id, nodes[best_id]["title"][:18], best_j * 100, best_id))
        for r in clean_refs:
            _warn_broken_ref(root, lg, is_mcp, warns, nid, r)
        nodes[nid] = node
        T.auto_associate(data, nid)
        touched_id = nid
        if parent:
            reparent_hint = ""
        elif is_mcp:
            reparent_hint = T.tr(lg, '; 改父用 note="%s", parent="<id>"', '; fix parent via note="%s", parent="<id>"') % nid
        else:
            reparent_hint = T.tr(lg, '; 改父用 -n "%s" -p <id>', '; fix parent via -n "%s" -p <id>') % nid
        action_msg = T.tr(lg, "已存 %s (父:%s%s)", "Saved %s (parent:%s%s)") % (nid, _node_label(data, par), reparent_hint)
        if not _enforce_summary_hard_limit(root, lg, is_mcp, warns, nid, node) and len(node.get("summary", "")) > T.SUMMARY_SOFT_LIMIT:
            if is_mcp:
                warns.append(T.tr(
                    lg,
                    "⚠ 摘要偏长(%d字>%d)，正文建议放文件用 refs 指向",
                    "⚠ Summary long (%d chars > %d); store full text in a file and link via refs",
                ) % (len(node["summary"]), T.SUMMARY_SOFT_LIMIT))
            else:
                warns.append(T.tr(
                    lg,
                    "⚠ 摘要偏长(%d字>%d)，正文建议放文件用 -r 指向",
                    "⚠ Summary long (%d chars > %d); store full text in a file and link via -r",
                ) % (len(node["summary"]), T.SUMMARY_SOFT_LIMIT))

    all_used = []
    for x in used_arg + ([touched_id] if touched_id else []):
        if x and x not in all_used:
            all_used.append(x)

    if not all_used and not touched_id:
        return False, None, warns, None

    gained = reinforce_chain(data, all_used)
    pairs = co_use_link(data, all_used)
    decay_steps = 1 if force_decay else _decay_steps(data, now_ts=now_ts)
    if decay_steps:
        skip = set(all_used) | set(gained.keys())
        for uid in all_used:
            ancs = T.ancestors(data, uid)
            if ancs and ancs[0] != root_id:
                skip.add(ancs[0])
        decayed = decay_all(data, step=decay_steps, skip=skip)
        data["last_decay_ts"] = (
            datetime.datetime.fromtimestamp(float(now_ts)).strftime("%Y-%m-%dT%H:%M:%S")
            if now_ts is not None else T.now_iso()
        )
    else:
        decayed = 0
        data["round"] = int(data.get("round", 0)) + 1

    ev = {
        "op": "step_commit",
        "round": data["round"],
        "touched": touched_id,
        "used": all_used,
        "gained": gained,
        "decayed": decayed,
        "decay_steps": decay_steps,
        "co_use_pairs": pairs,
    }

    commit_msg = action_msg or (T.tr(lg, "已加分 %s", "Boosted %s") % ",".join(all_used[:4]))
    return True, commit_msg, warns, ev


def _advance_baton(bv, has_commit=False):
    """统一推进接力棒步数与告警级别，消除心跳与主干分支重复。"""
    st = (bv or {}).get("state", "missing")
    if st == "ok":
        nxt = int(bv["step"]) + 1
        alert = "remind" if (BATON_REMIND_EVERY > 0 and nxt % BATON_REMIND_EVERY == 0) else ""
        return nxt, alert, list(bv.get("prev_ids") or ())
    if st == "stale":
        return 1, "stale", []
    if st == "invalid":
        return 1, "calibrate", []
    return 1, ("calibrate" if has_commit else ""), []


def _format_relay_footer(lg, style, alert_kind, next_step, new_baton, anchor_id, has_angles, has_results, has_commit):
    lines = []
    if alert_kind == "calibrate":
        lines.append(T.tr(
            lg,
            "校准: 接力重置（漏传/首次写入/树已整理）。",
            "Recalibrate: relay reset (missing/corrupted baton, direct first write, or tree tidied).",
        ))
        lines.append(T.tr(
            lg,
            '规则: 仅存跨项目可复用结论（1-2句+refs），不记进度；更新用 "n-xxxx +补充"，带回新 baton。',
            'Rules: store only cross-project reusable takeaways (1-2 sentences+refs), no progress; update via "n-xxxx +extra", pass back baton.',
        ))
    elif alert_kind == "stale":
        lines.append(T.tr(
            lg,
            "刷新: 间隔较长/跨日，计步重置 s1；先核对最新文件，仅存可复用结论+refs。",
            "Refresh: long gap/new day, reset to s1; verify latest files and store only reusable takeaways+refs.",
        ))
    elif alert_kind == "remind":
        lines.append(T.tr(
            lg,
            "周期提醒(s%d): 每过子阶段/5-8次工具插播心跳，答复前必跑 step；仅存可复用结论，不记进度。",
            "Reminder(s%d): heartbeat every sub-stage/5-8 tool calls and before reply; store only reusable takeaways, no progress.",
        ) % next_step)

    aid = anchor_id or "n-0001"
    if has_angles and has_results:
        if style == "mcp":
            lines.append(T.tr(
                lg,
                '下一步: 核对 %s 的 refs 推进；过子阶段/5-8步或答复前调 memory_step(note="%s +补充" 或新结论, used="%s", baton="%s") | 无结论仅传 used/baton',
                'Next: verify %s refs; on sub-stage/5-8 calls or before reply call memory_step(note="%s +extra" or takeaway, used="%s", baton="%s") | else used/baton',
            ) % (aid, aid, aid, new_baton))
        else:
            lines.append(T.tr(
                lg,
                '下一步: 核对 %s 的 refs 推进；过子阶段/5-8步或答复前跑 step.py -b %s -n "%s +补充" -u "%s" | 无结论仅传 -b/-u',
                'Next: verify %s refs; on sub-stage/5-8 calls or before reply run step.py -b %s -n "%s +extra" -u "%s" | else -b/-u',
            ) % (aid, new_baton, aid, aid))
    elif has_angles:
        if style == "mcp":
            lines.append(T.tr(
                lg,
                '下一步: 暂无记录，先查源码；过子阶段/5-8步或答复前调 memory_step(note="标题：结论", refs=["路径"], baton="%s") | 无结论仅传 baton',
                'Next: no memory, check source; on sub-stage/5-8 calls or before reply call memory_step(note="Title: takeaway", refs=["path"], baton="%s") | else baton',
            ) % new_baton)
        else:
            lines.append(T.tr(
                lg,
                '下一步: 暂无记录，先查源码；过子阶段/5-8步或答复前跑 step.py -b %s -n "标题：结论" -r "路径" | 无结论仅传 -b',
                'Next: no memory, check source; on sub-stage/5-8 calls or before reply run step.py -b %s -n "Title: takeaway" -r "path" | else -b',
            ) % new_baton)
    elif has_commit:
        if style == "mcp":
            lines.append(T.tr(
                lg,
                '下一步: 已存 %s；后续子阶段/5-8步或答复前调 memory_step(note="%s +..." 或 used/baton="%s") | 切题加 query',
                'Next: saved %s; next sub-stage/5-8 calls or before reply call memory_step(note="%s +..." or used/baton="%s") | add query on switch',
            ) % (aid, aid, new_baton))
        else:
            lines.append(T.tr(
                lg,
                '下一步: 已存 %s；后续子阶段/5-8步或答复前跑 step.py -b %s（-n "%s +..." 或 -u/-b）| 切题加 "话题"',
                'Next: saved %s; next sub-stage/5-8 calls or before reply run step.py -b %s (-n "%s +..." or -u/-b) | add "topic"',
            ) % (aid, new_baton, aid))
    else:
        if style == "mcp":
            lines.append(T.tr(
                lg,
                '下一步: 心跳(s%d)；过子阶段/5-8步或答复前带回 memory_step(baton="%s")（有结论写 note，切题加 query）',
                'Next: heartbeat(s%d); on sub-stage/5-8 calls or before reply call memory_step(baton="%s") (note/query as needed)',
            ) % (next_step, new_baton))
        else:
            lines.append(T.tr(
                lg,
                '下一步: 心跳(s%d)；过子阶段/5-8步或答复前带回 step.py -b %s（有结论写 -n，切题加 "话题"）',
                'Next: heartbeat(s%d); on sub-stage/5-8 calls or before reply run step.py -b %s (-n/topic as needed)',
            ) % (next_step, new_baton))
    return lines


def run_step(root, q="", note="", refs=None, used="", force_decay=False, parent="", lang="auto", fallback_lang="", baton="", style="cli", now_ts=None, valid_until=None):
    commit_line, warns, hint = None, [], ""
    clean_refs = [r.strip() for r in (refs or []) if r and r.strip()]
    has_note = bool((note or "").strip())
    has_commit = bool(has_note or _parse_used(used))
    angles = T.parse_query(q)
    chat_text = ((q or "") + " " + (note or "")).strip()
    lg = T.resolve_lang(lang, text=chat_text, fallback=fallback_lang)
    is_mcp = (style == "mcp")

    early_warns = []
    if clean_refs and not has_note:
        early_warns.append(T.tr(
            lg,
            "⚠ 忽略 refs（需配合 note 新增或更新节点才会挂接路径）" if is_mcp else "⚠ 忽略 -r（需配合 -n 新增或更新节点才会挂接路径）",
            "⚠ Ignored refs (requires note to attach refs to a new or updated node)" if is_mcp else "⚠ Ignored -r (requires -n to attach refs to a new or updated node)",
        ))
    if (parent or "").strip() and not has_note:
        early_warns.append(T.tr(
            lg,
            "⚠ 忽略 parent（需配合 note 新增或 'n-xxxx' 更新才会生效）" if is_mcp else "⚠ 忽略 -p（需配合 -n 新增或 'n-xxxx' 更新才会生效）",
            "⚠ Ignored parent (requires note to set or change a node's parent)" if is_mcp else "⚠ Ignored -p (requires -n to set or change a node's parent)",
        ))

    if not has_commit and not angles:
        # 无论空参、孤立 -r/-p 还是纯 baton 心跳，一律签发有效 baton 并反馈「下一步:」，绝不断链
        try:
            data = T.load_tree(root, readonly=True)
        except TimeoutError:
            print(T.tr(lg, "⚠ 记忆树忙，请稍后重试", "⚠ Memory tree busy, please retry shortly"))
            return 1
        lg = T.resolve_lang(lang, text=chat_text, data=data, fallback=fallback_lang)
        for ew in early_warns:
            print(ew)
        if (baton or "").strip():
            bv = verify_baton(data, baton, now_ts=now_ts)
            next_step, alert_kind, prev_keep = _advance_baton(bv, has_commit=False)
            new_baton = issue_baton(data, next_step, now_ts=now_ts, prev_ids=prev_keep)
            for ln in _format_relay_footer(lg, style, alert_kind, next_step, new_baton, "", False, False, False):
                print(ln)
            return 0
        if not early_warns:
            print(T.tr(lg, "Memory Anywhere 步进器 | 轮次:%d | 节点:%d",
                       "Memory Anywhere Stepper | round:%d | nodes:%d") % (int(data.get("round", 0)), len(data["nodes"]) - 1))
            print(T.tr(lg,
                       '用法: python step.py "查询词" [-n "标题：结论"] [-r "路径"] [-u "旧id"] [-b "接力棒"]',
                       'Usage: python step.py "query" [-n "Title: takeaway"] [-r "path"] [-u "used_id"] [-b "baton"]'))
            print(T.tr(lg,
                       '      省略查询词 = 仅写入; -n "n-0001 新结论" = 替换, -n "n-0001 补充：..." = 追加',
                       '       omit query = commit only; -n "n-0001 new" = replace, -n "n-0001 +extra" = append'))
        h = T.tidy_hint(data, lang=lg)
        if h:
            print(h)
        if os.path.abspath(root) == os.path.abspath(HERE) and len(data.get("nodes") or {}) <= 1:
            print(T.tr(lg,
                       "⚠ 默认根指向脚本目录且为空树：真实数据请用 --root 指定（如 --root /path/to/.memory-anywhere），避免把记忆写进仓库。",
                       "⚠ Default root is the script dir and the tree is empty: pass --root for real data (e.g. --root /path/to/.memory-anywhere) so memory is not written into the repo."))
        new_baton = issue_baton(data, 1, now_ts=now_ts)
        for ln in _format_relay_footer(lg, style, "", 1, new_baton, "", False, False, False):
            print(ln)
        return 0
    for ew in early_warns:
        print(ew)

    results = []
    readonly_fallback = False
    touched_id = ""
    data = None
    bv = None
    try:
        with T.tree_lock(root):
            data = T.load_tree(root)
            lg = T.resolve_lang(lang, text=chat_text, data=data, fallback=fallback_lang)
            bv = verify_baton(data, baton, now_ts=now_ts)
            did_commit, commit_ev = False, None
            if has_commit:
                did_commit, commit_line, warns, commit_ev = _commit_on_data(
                    data, root, note, clean_refs, used, force_decay=force_decay, parent=parent, lang=lg,
                    style=style, now_ts=now_ts, valid_until=valid_until
                )
                if commit_ev:
                    touched_id = commit_ev.get("touched") or ""
                    commit_ev["baton"] = bv["state"]
            shown = []
            if angles:
                _demote = list(bv.get("prev_ids") or ()) if bv and bv.get("state") == "ok" else []
                results, _ = T.search_compact(data, root, angles, n_core=3, n_extra=1, demote_ids=_demote)
                shown = [n["id"] for _, n, _ in results]
                for nid in shown:
                    data["nodes"][nid]["seen"] = int(data["nodes"][nid].get("seen", 0)) + 1
            if did_commit or shown:
                T.save_tree(data, root=root, rebuild_md=did_commit)
            if commit_ev:
                T.log_event(commit_ev, root=root)
            if angles:
                T.log_event({
                    "op": "query",
                    "angles": angles,
                    "core": [n["id"] for kind, n, _ in results if kind == "核心"],
                    "shown": shown,
                    "baton": bv["state"],
                }, root=root)
            hint = T.tidy_hint(data, lang=lg)
    except TimeoutError:
        print(T.tr(lg, "⚠ 记忆树忙，请稍后重试", "⚠ Memory tree busy, please retry shortly"))
        return 1
    except PermissionError:
        if has_commit:
            print(T.tr(
                lg,
                "✗ 数据目录不可写（可能处于受限沙箱）: %s — 写入请改用 MCP 工具 memory_step 或切换可写权限",
                "✗ Data dir not writable (sandboxed?): %s — use MCP tool memory_step or writable permissions",
            ) % T.paths(root)["root"])
            return 1
        data = T.load_tree(root, readonly=True)
        lg = T.resolve_lang(lang, text=chat_text, data=data, fallback=fallback_lang)
        bv = verify_baton(data, baton, now_ts=now_ts)
        _demote = list(bv.get("prev_ids") or ()) if bv and bv.get("state") == "ok" else []
        results, _ = T.search_compact(data, root, angles, n_core=3, n_extra=1, demote_ids=_demote)
        hint = T.tidy_hint(data, lang=lg)
        readonly_fallback = True

    # 接力棒校验与新棒签发（完全无状态、Fail-Open）
    if bv is None:
        bv = verify_baton(data, baton, now_ts=now_ts)
    next_step, alert_kind, _ = _advance_baton(bv, has_commit=has_commit)

    nodes = data.get("nodes") or {}
    root_id = data.get("root", "root")
    hint_id = ""
    if touched_id and touched_id in nodes:
        hint_id = touched_id
    elif results:
        core_hits = [n["id"] for kind, n, _ in results if kind == "核心"]
        hint_id = core_hits[0] if core_hits else results[0][1]["id"]
    else:
        for raw_u in _parse_used(used):
            ru, _ = _resolve_merged(nodes, raw_u, root_id)
            if ru in nodes and ru != root_id:
                hint_id = ru
                break
    _shown_ids = [n["id"] for _, n, _ in results]
    new_baton = issue_baton(data, next_step, now_ts=now_ts, prev_ids=_shown_ids)

    if commit_line:
        print(commit_line)
    for w in warns:
        print("  " + w)
    if angles:
        print(T.tr(lg, "检索: %s", "Recall: %s") % " / ".join(angles))
        if results:
            badge_zh = {"跨枝联想": "跨枝", "联想": "联想", "冷枝": "冷枝"}
            badge_en = {"跨枝联想": "Cross", "联想": "Assoc", "冷枝": "Cold"}
            shown_ids = {n["id"] for _, n, _ in results}
            for kind, n, detail in results:
                if kind == "核心":
                    badge = ""
                else:
                    badge = "%s " % (badge_zh.get(kind, kind) if lg == "zh" else badge_en.get(kind, kind))
                dt = (n.get("updated") or n.get("created") or "")[:10]
                dt_s = (" " + dt) if dt else ""
                par_id = n.get("parent") or ""
                par_s = ""
                if par_id and par_id != root_id and par_id in nodes and par_id not in shown_ids:
                    pt = (nodes[par_id].get("title") or "").strip()
                    if pt:
                        if len(pt) > 16:
                            pt = pt[:15].rstrip() + "…"
                        par_s = "[%s] " % pt
                ref_s = ", ".join((n.get("refs") or [])[:2]) or "-"
                _summ_raw = n.get("summary") or ""
                _trunc = T.tr(lg, "…[截断，用 memory_show/--show 看全文]", "…[truncated; use memory_show/--show]")
                summ = _summ_raw[:140] + (_trunc if len(_summ_raw) > 140 else "")
                exp_s = T.tr(lg, " [已过期]", " [EXPIRED]") if T.is_expired(n) else ""
                print("- %s%s%s %s%s: %s | %s%s" % (badge, n["id"], dt_s, par_s, n["title"], summ, ref_s, exp_s))
        else:
            print(T.tr(lg, "- (无相关记录)", "- (no matching memory)"))
            near = T.nearest_titles(data, angles)
            if near:
                print(T.tr(lg, "  最接近的标题（可改关键词再查）: %s",
                           "  Closest titles (try refining keywords): %s")
                      % ", ".join("`%s` %s" % (nid, title[:30]) for nid, title in near))
        if readonly_fallback:
            print(T.tr(lg,
                       "(只读模式：数据目录不可写，写操作请改用 MCP 工具 memory_step)",
                       "(Read-only mode: data dir not writable; use MCP tool memory_step for writes)"))

    # 无论何种输入/输出状态，一律反馈「下一步:」+ 有效 baton，绝不断链
    for ln in _format_relay_footer(
        lg, style, alert_kind, next_step, new_baton, hint_id,
        bool(angles), bool(results), bool(commit_line),
    ):
        print(ln)

    if hint:
        print(hint)
    return 0


# ============================================================
# 4. 只读体检
# ============================================================
def _collect_ref_health(data, root_dir):
    """统计活跃节点的 refs 健康度（总数、失效数、粘连多路径数、波及节点数）。"""
    nodes = data.get("nodes") or {}
    root_id = data.get("root", "root")
    total = broken = multi = 0
    broken_nodes = set()
    for nid, n in nodes.items():
        if nid == root_id or n.get("status") == "archived":
            continue
        for raw_r in n.get("refs") or []:
            parts = _split_ref(raw_r, root_dir)
            if len(parts) > 1:
                multi += 1
            for r in parts:
                total += 1
                if r.startswith(("http://", "https://")):
                    continue
                if not _ref_exists(root_dir, r):
                    broken += 1
                    broken_nodes.add(nid)
    return {"total": total, "broken": broken, "multi": multi, "broken_nodes": len(broken_nodes)}


def run_stats(root, lang="auto"):
    data = T.load_tree(root, readonly=True)
    evs = T.read_events(root, include_archives=True)
    lg = T.resolve_lang(lang, data=data)
    root_dir = T.paths(root)["root"]
    nodes = data.get("nodes") or {}
    root_id = data.get("root", "root")
    live = [n for nid, n in nodes.items() if nid != root_id and n.get("status") != "archived"]
    queries = [e for e in evs if e.get("op") == "query"]
    commits = [e for e in evs if e.get("op") == "step_commit"]
    batons, q_batons = {}, {}
    for e in commits:
        b = e.get("baton")
        if b:
            batons[b] = batons.get(b, 0) + 1
    for e in queries:
        b = e.get("baton")
        if b:
            q_batons[b] = q_batons.get(b, 0) + 1
    hits = sum(1 for e in queries if e.get("core"))
    zero_hits = len(queries) - hits
    shown = [len(e.get("shown") or []) for e in queries]
    shown_over_4 = sum(1 for x in shown if x > 4)
    avg_shown = (sum(shown) / float(len(shown))) if shown else 0.0
    used_counts, shown_counts = {}, {}
    for e in commits:
        for u in e.get("used") or []:
            used_counts[u] = used_counts.get(u, 0) + 1
    for e in queries:
        for s in e.get("shown") or []:
            shown_counts[s] = shown_counts.get(s, 0) + 1
    rh = _collect_ref_health(data, root_dir)
    ref_ok_rate = (100.0 * (rh["total"] - rh["broken"]) / rh["total"]) if rh["total"] else 100.0
    sum_over_200 = sum(1 for n in live if len(n.get("summary") or "") > T.SUMMARY_SOFT_LIMIT)
    sum_over_300 = sum(1 for n in live if len(n.get("summary") or "") > T.SUMMARY_HARD_LIMIT)
    kw_over = sum(1 for n in live if len(n.get("keywords") or []) > T.KW_SOFT_LIMIT)
    never_seen = sum(1 for n in live if int(n.get("seen", 0)) == 0)
    _arch = 0
    try:
        _arch = len([f for f in os.listdir(T.paths(root)["mem"])
                     if re.fullmatch(r"events-\d{8}-\d{6}\.jsonl", f)])
    except OSError:
        pass
    print(T.tr(lg, "# Memory Anywhere 统计 (轮次 %d | 活跃节点 %d / 总 %d | 事件 %d, 含归档 %d 份)",
               "# Memory Anywhere Stats (round %d | live %d / total %d | events %d, incl. %d archives)") % (
        int(data.get("round", 0)), len(live), len(nodes) - 1, len(evs), _arch))
    print(T.tr(lg, "- 查询: %d | 核心命中率 %.1f%% (零命中 %d) | 平均展示 %.2f 条 (超4条 %d)",
               "- Queries: %d | core hit %.1f%% (zero-hit %d) | avg shown %.2f (>4: %d)") % (
        len(queries), (100.0 * hits / len(queries)) if queries else 0.0, zero_hits, avg_shown, shown_over_4))
    print(T.tr(lg, "- 写入: %d | used 总次数 %d | 平均 used %.2f",
               "- Commits: %d | total used %d | avg used %.2f") % (
        len(commits), sum(len(e.get("used") or []) for e in commits),
        (sum(len(e.get("used") or []) for e in commits) / float(len(commits))) if commits else 0.0))
    print(T.tr(lg, "- 接力棒(写入): %s | (查询): %s",
               "- Baton (commit): %s | (query): %s") % (
        ", ".join("%s=%d" % (k, v) for k, v in sorted(batons.items())) or "-",
        ", ".join("%s=%d" % (k, v) for k, v in sorted(q_batons.items())) or "-"))
    print(T.tr(lg, "- 数据质量: refs 可解析 %.1f%% (%d/%d, 失效 %d, 粘连 %d) | 摘要>200:%d (>300:%d) | 关键词>%d:%d | 从未召回 %d (%.1f%%)",
               "- Data quality: refs valid %.1f%% (%d/%d, broken %d, multi %d) | summary>200:%d (>300:%d) | kw>%d:%d | unseen %d (%.1f%%)") % (
        ref_ok_rate, rh["total"] - rh["broken"], rh["total"], rh["broken"], rh["multi"],
        sum_over_200, sum_over_300, T.KW_SOFT_LIMIT, kw_over,
        never_seen, (100.0 * never_seen / len(live)) if live else 0.0))
    if used_counts:
        top_used = sorted(used_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
        print(T.tr(lg, "- 最常被 used: %s", "- Most used: %s") % (
            ", ".join("%s×%d" % (k, v) for k, v in top_used)))
    if shown_counts:
        top_shown = sorted(shown_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
        print(T.tr(lg, "- 最常被召回: %s", "- Most recalled: %s") % (
            ", ".join("%s×%d" % (k, v) for k, v in top_shown)))
    import tidy
    rep = tidy.analyze(data)
    since_tidy = max(0, int(data.get("next_id", 1)) - 1 - int(data.get("tidy_nodes", 0)))
    print(T.tr(lg, "- 结构: 距上次整理 +%d 节点 | 最大深度 %d | 过深链 %d 处(%d 节点) | 宽枝 %d | 挂错 %d | 重复 %d",
               "- Structure: +%d since tidy | max depth %d | deep %d (%d nodes) | wide %d | misplaced %d | dup %d") % (
        since_tidy, int(rep.get("max_depth", 0)), len(rep.get("deep") or []), int(rep.get("deep_total", 0)),
        len(rep.get("wide") or []), len(rep.get("misplaced") or []), len(rep.get("dup") or [])))
    return 0


def run_health_check(root, lang="auto", fallback_lang="", strict=False):
    data = T.load_tree(root, readonly=True)
    lg = T.resolve_lang(lang, data=data, fallback=fallback_lang)
    nodes = data.get("nodes", {})
    root_id = data.get("root", "root")
    root_dir = T.paths(root)["root"]
    red, warn = [], []
    if root_id not in nodes:
        red.append(T.tr(lg, "✗ 缺少根节点: %s", "✗ Missing root node: %s") % root_id)
    else:
        for nid, n in nodes.items():
            if nid == root_id:
                continue
            par = n.get("parent")
            if not par or par not in nodes:
                red.append(T.tr(lg, "✗ 孤儿节点 `%s`: 父 `%s` 不存在", "✗ Orphan node `%s`: parent `%s` missing") % (nid, par))
                continue
            if n.get("status") != "archived" and nodes[par].get("status") == "archived":
                red.append(T.tr(lg, "✗ 活跃节点 `%s` 挂在已归档父节点 `%s` 下", "✗ Active node `%s` hangs under archived parent `%s`") % (nid, par))
            seen, cur = {nid}, par
            while cur and cur in nodes:
                if cur in seen:
                    red.append(T.tr(lg, "✗ 环路: `%s`", "✗ Cycle detected: `%s`") % nid)
                    break
                seen.add(cur)
                cur = nodes[cur].get("parent")
            if n.get("merged_into"):
                mi = n["merged_into"]
                if mi not in nodes or mi == nid:
                    red.append(T.tr(lg, "✗ `%s` 的 merged_into 目标无效: %s", "✗ Invalid merged_into target for `%s`: %s") % (nid, mi))
                elif T.merged_into_cycle(nodes, nid, root_id):
                    red.append(T.tr(lg, "✗ merged_into 链存在环: `%s`", "✗ merged_into cycle detected: `%s`") % nid)
            if n.get("status") != "archived":
                if n.get("valid_until") and T.is_expired(n):
                    warn.append(T.tr(lg, "⚠ `%s` 已过期 (valid_until %s)", "⚠ `%s` expired (valid_until %s)") % (nid, n["valid_until"]))
                for raw_r in n.get("refs") or []:
                    for r in _split_ref(raw_r, root_dir):
                        if r.startswith(("http://", "https://")):
                            continue
                        if not _ref_exists(root_dir, r):
                            # 置顶/高热节点的坏链等于正文丢失，判红而不是仅告警
                            if n.get("pin") or int(n.get("seen", 0)) >= 10 or int(n.get("used", 0)) >= 5:
                                red.append(T.tr(lg, "✗ `%s` 链接不存在(置顶/高频节点): %s", "✗ `%s` broken ref (pinned/hot node): %s") % (nid, r))
                            else:
                                warn.append(T.tr(lg, "⚠ `%s` 链接不存在: %s", "⚠ `%s` broken ref: %s") % (nid, r))
    hint = T.tidy_hint(data, lang=lg)
    if hint:
        warn.append(hint)
    for m in red:
        print("  " + m)
    if not red:
        print(T.tr(lg, "✓ 记忆树体检通过 (轮次 %d | 节点 %d)", "✓ Memory tree healthy (round %d | nodes %d)") % (int(data.get("round", 0)), len(nodes) - 1))
    for m in warn:
        print("  " + m)
    print(T.tr(lg, "结论: %s", "Status: %s") % (T.tr(lg, "红", "RED") if red else T.tr(lg, "绿", "GREEN")))
    return 1 if (red or (strict and warn)) else 0


def run_archive(root, nid, lang="auto"):
    """一步归档/作废误记或过期节点(移出检索与 TREE.md，但保留在 tree.json 中可查)。"""
    nid = (nid or "").strip().lower()
    try:
        with T.tree_lock(root):
            data = T.load_tree(root)
            nodes = data["nodes"]
            n_hint = nodes.get(nid) or {}
            lg = T.resolve_lang(lang, text=(n_hint.get("title") or "") + " " + (n_hint.get("summary") or ""), data=data)
            if not nid or nid == data["root"] or nid not in nodes:
                print(T.tr(lg, "✗ 节点不存在或为根: %s", "✗ Node not found or is root: %s") % nid)
                return 1
            n = nodes[nid]
            T.record_revision(root, nid, T.node_snapshot(n), "archive")
            kids, new_parent = T.promote_children(data, nid)
            n["status"] = "archived"
            n["updated"] = T.today_str()
            T.save_tree(data, root=root, rebuild_md=True)
            T.log_event({"op": "archive", "id": nid, "promoted": kids}, root=root)
            print(T.tr(lg, "✓ 已归档作废 `%s` (%s)", "✓ Archived `%s` (%s)") % (nid, n.get("title", "")[:30]))
            if kids:
                print(T.tr(lg, "  ↳ 已把 %d 个活跃子节点提升挂到 `%s`", "  ↳ Promoted %d active child(ren) to `%s`") % (
                    len(kids), new_parent))
    except PermissionError:
        lg = T.resolve_lang(lang)
        print(T.tr(
            lg,
            "✗ 数据目录不可写（可能处于受限沙箱）: %s — 请切换可写权限后执行 --archive",
            "✗ Data dir not writable (sandboxed?): %s — switch to writable permissions to run --archive",
        ) % T.paths(root)["root"])
        return 1
    return 0


def _norm_path(p):
    p = os.path.abspath(p).replace("\\", "/")
    return (p[0].upper() + p[1:]) if (len(p) >= 2 and p[1] == ":" and p[0].isalpha()) else p


def print_config(root, lang="auto"):
    """打印开箱即用的 MCP 客户端配置片段（只输出到 stdout，不改动任何本机配置文件）。"""
    import json
    lang_opt = (lang or "auto").strip().lower()
    if lang_opt not in T.VALID_LANGS:
        lang_opt = "auto"
    mcp_path = _norm_path(os.path.join(HERE, "mcp_server.py"))
    data_dir = _norm_path(T.paths(root)["root"])
    base_args = ["-B", mcp_path, "--root", data_dir]
    if lang_opt in ("zh", "en"):
        base_args += ["--lang", lang_opt]
    generic = {
        "mcpServers": {
            "memory-anywhere": {
                "command": "python",
                "args": base_args,
            }
        }
    }
    zcode = {
        "mcp": {
            "servers": {
                "memory-anywhere": {
                    "type": "stdio",
                    "command": "python",
                    "args": base_args,
                }
            }
        }
    }
    cli_lang_suffix = (" --lang %s" % lang_opt) if lang_opt in ("zh", "en") else ""
    dsh_args = ", ".join("'%s'" % x for x in base_args)
    print("# Language: %s (default 'auto' follows chat language; pass --lang en|zh or set MEMORY_ANYWHERE_LANG to lock)\n" % lang_opt)
    print("# 1. Claude Code (user-scoped so cross-project memory works everywhere)")
    print('claude mcp add --scope user memory-anywhere -- python -B "%s" --root "%s"%s\n' % (mcp_path, data_dir, cli_lang_suffix))
    print("# 2. Claude Desktop / Cursor / Antigravity (Settings -> MCP) / Windsurf / Cline")
    print("#    For Antigravity plugin install (~/.gemini/config/plugins/memory-anywhere/), see integrations/antigravity-plugin/")
    print(json.dumps(generic, ensure_ascii=False, indent=2))
    print("\n# 3. ZCode (~/.zcode/cli/config.json)")
    print(json.dumps(zcode, ensure_ascii=False, indent=2))
    print("\n# 4. DeepSeek Harness (Settings -> MCP Manager, or config bundle cordis.patch.yml)")
    print("#    Do NOT edit profile cordis.yml directly; install a bundle with cordis.patch.yml:")
    print("- insert:")
    print("    - id: mcp-memory-anywhere")
    print("      name: '@deepseek-ai/dsh-mcp-client'")
    print("      config:")
    print("        serverName: memory-anywhere")
    print("        transport: stdio")
    print("        command: python")
    print("        args: [%s]" % dsh_args)
    print("        failOnStartupError: true")
    return 0


# ============================================================
# 5. 自检（含多线程并发锁写测试）
# ============================================================
def self_check():
    import contextlib
    import io as _io
    import shutil
    import threading

    tmp = T.mk_temp_dir("memanywhere_step_")
    fails = []

    def chk(c, name):
        if not c:
            fails.append(name)

    def run_cap(*args, **kw):
        buf = _io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = run_step(tmp, *args, **kw)
        return rc, buf.getvalue()

    try:
        T.save_tree(T.make_empty_tree(), root=tmp)

        # 1) 开场空树只搜
        rc, out = run_cap(q="Godot,报错")
        chk(rc == 0 and "检索:" in out and "已存" not in out and "下一步:" in out, "开场只搜")

        # 2) 记新坑 + 搜下一步（自动提取关键词 + 拆标题摘要）
        rc, out = run_cap(q="Godot,import", note="Godot无头报错：新建项目首次check-only前须先--import", refs=["D:/demo/project.godot"])
        chk(rc == 0 and "已存 n-0001" in out and "n-0001" in out.split("检索:")[1], "新增并检出")
        chk("链接不存在" in out, "写入预检告警坏链refs")
        d1 = T.load_tree(tmp)
        chk("Godot" in d1["nodes"]["n-0001"]["keywords"], "自动抽词")

        # 3) 以 n-xxxx 开头自动更新: 补充保留旧摘要, 普通更新替换旧摘要
        rc, out = run_cap(note="n-0001 补充：新增autoload后也需重跑--import", used="n-0001")
        chk(rc == 0 and "已更新 n-0001" in out and "检索:" not in out and "下一步:" in out, "更新并纯收尾含下一步提示")
        s_app = T.load_tree(tmp)["nodes"]["n-0001"]["summary"]
        chk("check-only" in s_app and "autoload" in s_app, "补充更新保留旧摘要")

        # 3a) 空追加标记不得覆盖旧摘要，且不写冗余修订历史、不白加分
        n1_before = T.load_tree(tmp)["nodes"]["n-0001"]
        before_empty = n1_before["summary"]
        before_used = int(n1_before["used"])
        before_revs = len(T.read_revisions(tmp, "n-0001", limit=0))
        for marker in ("补充", "补充：", "+", "+ "):
            rc_e, out_e = run_cap(note="n-0001 %s" % marker, lang="zh")
            n1_after = T.load_tree(tmp)["nodes"]["n-0001"]
            chk(rc_e == 0 and "空追加" in out_e and "已更新" not in out_e
                and n1_after["summary"] == before_empty
                and int(n1_after["used"]) == before_used
                and len(T.read_revisions(tmp, "n-0001", limit=0)) == before_revs,
                "空追加真无副作用:%r" % marker)

        # 3b) 标题边界: 节点号开头的标题不当成更新; 时间 10:30 不误拆; 仅 -r 提示
        chk(parse_note("n-0001与n-0002冲突：两者端口撞车")[0] == "add", "节点号标题不误判更新")
        t_mode, _, t_title, t_sum, _ = parse_note("10:30 崩溃：定时任务超时")
        chk(t_mode == "add" and t_title == "10:30 崩溃" and t_sum == "定时任务超时", "时间冒号不误拆")
        rc_r, out_r = run_cap(refs=["D:/only_ref.txt"], lang="zh")
        chk(rc_r == 0 and "忽略 -r" in out_r, "仅传-r提示")
        chk("无头报错" in T.extract_keywords("Godot无头报错") and bool(T.extract_keywords("后台下载不可用")), "中文抽词不切碎")

        # 3c) links 关联节点不被白加分
        d_lk = T.load_tree(tmp)
        d_lk["nodes"]["n-0009"] = dict(d_lk["nodes"]["n-0001"], id="n-0009", score=0, used=0, links=[])
        d_lk["nodes"]["n-0001"]["links"] = ["n-0009"]
        T.save_tree(d_lk, root=tmp, rebuild_md=False)
        run_cap(note="n-0001 覆盖后的最终结论")
        d_lk2 = T.load_tree(tmp)
        chk(d_lk2["nodes"]["n-0001"]["summary"] == "覆盖后的最终结论", "普通更新替换摘要")
        chk(d_lk2["nodes"]["n-0009"]["score"] == 0 and d_lk2["nodes"]["n-0009"]["used"] == 0, "links不白加分")
        del d_lk2["nodes"]["n-0009"]
        d_lk2["nodes"]["n-0001"]["links"] = []
        T.save_tree(d_lk2, root=tmp, rebuild_md=False)

        # 4) 无冒号宽容解析 + 6h 冷却期跳过衰减
        s1_before = T.load_tree(tmp)["nodes"]["n-0001"]["score"]
        rc, out = run_cap(q="音频", note="噪声鼓短包络能切出清脆打击感适合8bit音效反馈 [音频,节奏]")
        chk(rc == 0 and "已存 n-0002" in out and T.load_tree(tmp)["nodes"]["n-0001"]["score"] == s1_before, "无冒号宽容与冷却")
        chk(T.load_tree(tmp)["nodes"]["n-0002"]["keywords"] == ["音频", "节奏"], "显式括号词")

        # 5) 同轮祖先去重 + SCORE_CAP 封顶
        d_cap = T.load_tree(tmp)
        d_cap["nodes"]["n-0003"] = dict(d_cap["nodes"]["n-0001"], id="n-0003", parent="n-0001", score=0)
        d_cap["nodes"]["n-0004"] = dict(d_cap["nodes"]["n-0001"], id="n-0004", parent="n-0001", score=SCORE_CAP - 1)
        d_cap["nodes"]["n-0001"]["score"] = 0
        reinforce_chain(d_cap, ["n-0003", "n-0004"])
        chk(d_cap["nodes"]["n-0001"]["score"] == ANCESTOR_GAIN, "祖先同轮去重")
        chk(d_cap["nodes"]["n-0004"]["score"] == SCORE_CAP, "热分30封顶")

        # 5b) 空格句查询切词; 只回传直接父节点
        chk(T.parse_query("docker build  超时,缓存") == ["docker", "build", "超时", "缓存"], "空格切词")
        d_cap["nodes"]["n-0005"] = dict(d_cap["nodes"]["n-0001"], id="n-0005", parent="n-0003", score=0)
        d_cap["nodes"]["n-0001"]["score"] = 0
        s3 = d_cap["nodes"]["n-0003"]["score"]
        reinforce_chain(d_cap, ["n-0005"])
        chk(d_cap["nodes"]["n-0003"]["score"] == s3 + ANCESTOR_GAIN and d_cap["nodes"]["n-0001"]["score"] == 0, "只回传父节点")

        # 5c) 防链表化(深层叶子改挂兄弟) / -p 指定父 / -p 挪位与成环拦截 / 追加溢出
        d_ch = T.make_empty_tree()
        prev = "root"
        for i in range(1, 4):
            nid = "n-%04d" % (100 + i)
            d_ch["nodes"][nid] = dict(d_ch["nodes"]["root"], id=nid, parent=prev, title="构建缓存链%s号" % "一二三"[i - 1],
                                       keywords=["构建", "缓存"], summary="构建缓存失效排查", pin=False)
            prev = nid
        par = T.suggest_parent(d_ch, "构建缓存链三号后续", ["构建", "缓存"], "构建缓存失效排查")
        chk(par == "n-0102", "深层叶子改挂兄弟")
        rc, out = run_cap(note="手动挂载测试：指定父节点", parent="n-0002")
        nid_p = re.search(r"已存 (n-\d+)", out).group(1)
        chk(T.load_tree(tmp)["nodes"][nid_p]["parent"] == "n-0002", "-p 指定父")
        run_cap(note="%s 补充：挪位" % nid_p, parent="n-0001")
        chk(T.load_tree(tmp)["nodes"][nid_p]["parent"] == "n-0001", "-p 挪位")
        rc, out = run_cap(note="n-0001 补充：成环", parent=nid_p)
        chk("成环" in out and T.load_tree(tmp)["nodes"]["n-0001"]["parent"] == "root", "-p 成环拦截")
        long_add = "甲" * (T.SUMMARY_HARD_LIMIT - 5)
        run_cap(note="%s %s" % (nid_p, long_add))
        rc, out = run_cap(note="%s 补充：最新结论乙丙丁戊己庚辛壬癸子丑寅卯" % nid_p)
        n_sp = T.load_tree(tmp)["nodes"][nid_p]
        note_f = os.path.join(tmp, "work", "notes", nid_p + ".md")
        chk(n_sp["summary"].startswith("最新结论") and os.path.isfile(note_f) and "work/notes/%s.md" % nid_p in n_sp["refs"]
            and long_add in io.open(note_f, encoding="utf-8").read(), "追加溢出到 notes")

        # 5d) 检索带日期 + #symbol ref 体检不误报 + --archive 一步作废 + --print-config
        rc_d, out_d = run_cap(q="Godot")
        chk(T.today_str() in out_d, "检索带日期")
        ref_f = os.path.join(tmp, "work", "demo.py")
        os.makedirs(os.path.dirname(ref_f), exist_ok=True)
        with io.open(ref_f, "w", encoding="utf-8") as f:
            f.write("def my_fn():\n    pass\n")
        run_cap(note="n-0001 补充：带锚点ref", refs=["work/demo.py#my_fn", "work/demo.py:1-2"])
        buf_hc = _io.StringIO()
        with contextlib.redirect_stdout(buf_hc):
            run_health_check(tmp)
        chk("work/demo.py" not in buf_hc.getvalue(), "锚点ref体检通过")
        # P0 门禁: 携带坏链的 n-0001 已因多次 seen 成为高频节点 -> 体检判红; --strict 连常规警告也失败
        hc_v = buf_hc.getvalue()
        chk("链接不存在(置顶/高频节点)" in hc_v and "结论: 红" in hc_v, "高频节点坏链判红")
        buf_hcs = _io.StringIO()
        with contextlib.redirect_stdout(buf_hcs):
            chk(run_health_check(tmp, strict=True) == 1, "--strict警告失败")
        with contextlib.redirect_stdout(_io.StringIO()):
            chk(run_archive(tmp, nid_p) == 0, "archive返回0")
        chk(T.load_tree(tmp)["nodes"][nid_p]["status"] == "archived", "archive状态")
        buf_cfg = _io.StringIO()
        with contextlib.redirect_stdout(buf_cfg):
            chk(print_config(tmp) == 0, "print-config返回0")
        chk("memory-anywhere" in buf_cfg.getvalue() and "claude mcp add --scope user" in buf_cfg.getvalue()
            and "dsh-mcp-client" in buf_cfg.getvalue() and "cordis.patch.yml" in buf_cfg.getvalue(), "print-config输出")

        # 5e) 衰减轮跳过本轮新加/刚加分节点 (+3->3 而非 +3->2)
        d_dec = T.load_tree(tmp)
        old_n2_score = int(d_dec["nodes"]["n-0002"]["score"])
        chk(old_n2_score > 0, "衰减基线非零")
        rc_fd, out_fd = run_cap(note="衰减验证：新节点同轮不应被扣分", force_decay=True)
        nid_fd = re.search(r"已存 (n-\d+)", out_fd).group(1)
        d_dec2 = T.load_tree(tmp)
        chk(rc_fd == 0 and d_dec2["nodes"][nid_fd]["score"] == SELF_GAIN
            and d_dec2["nodes"]["n-0002"]["score"] == max(0, old_n2_score - DECAY_STEP), "新节点首轮不衰减")

        # 5f) 沙箱只读降级：lock 报 PermissionError 时只读体检/检索可用，写操作给出清晰提示
        orig_lock = T.tree_lock
        @contextlib.contextmanager
        def _deny_lock(*_a, **_kw):
            raise PermissionError("sandbox denied .lock")
            yield
        T.tree_lock = _deny_lock
        try:
            buf_ro = _io.StringIO()
            with contextlib.redirect_stdout(buf_ro):
                chk(run_health_check(tmp) >= 0, "只读降级体检不崩")
                chk(T.cmd_view(argparse.Namespace(root=tmp, depth=2, max_bytes=3200)) == 0, "只读降级view")
                chk(T.cmd_show(argparse.Namespace(root=tmp, id="n-0001")) == 0, "只读降级show")
            rc_ro_q, out_ro_q = run_cap(q="Godot 报错")
            chk(rc_ro_q == 0 and "n-0001" in out_ro_q and "只读模式" in out_ro_q, "只读降级检索")
            rc_ro_q_en, out_ro_q_en = run_cap(q="Godot")
            chk(rc_ro_q_en == 0 and "n-0001" in out_ro_q_en and "Read-only mode" in out_ro_q_en, "只读降级英文跟随")
            rc_ro_w, out_ro_w = run_cap(note="只读写入测试：应被优雅拦截")
            chk(rc_ro_w == 1 and "memory_step" in out_ro_w, "只读写入提示MCP")
        finally:
            T.tree_lock = orig_lock

        # 5g) 双语自动跟随与显式 --lang 锁定
        rc_en, out_en = run_cap(q="docker build", note="Docker cache: clean layer before rebuild")
        chk(rc_en == 0 and "Saved n-" in out_en and "Recall: docker / build" in out_en and "Next:" in out_en, "英文输入自动跟随en")
        rc_zh_f, out_zh_f = run_cap(q="docker build", lang="zh")
        chk(rc_zh_f == 0 and "检索: docker / build" in out_zh_f and "下一步:" in out_zh_f, "显式--lang zh锁定")
        rc_en_f, out_en_f = run_cap(q="Godot 报错", lang="en")
        chk(rc_en_f == 0 and "Recall: Godot / 报错" in out_en_f and "Next:" in out_en_f, "显式--lang en锁定")
        buf_cfg_en = _io.StringIO()
        with contextlib.redirect_stdout(buf_cfg_en):
            chk(print_config(tmp, lang="en") == 0, "print-config --lang en返回0")
        chk('"--lang"' in buf_cfg_en.getvalue() and "--lang en" in buf_cfg_en.getvalue(), "print-config透传lang")

        # 5h) 无状态接力棒: 冷启动 / 正常递增 / 漏棒校准 / 篡改校准 / 隔夜重置 / 高步数静默 / 子代理并发 / tidy_ver 失效 / merged_into 跟随
        def _grab_baton(txt):
            m = re.search(r"(s\d+\.[0-9a-z]+(?:\.\d+(?:-\d+){0,3})?\.[0-9a-f]{4})", txt)
            return m.group(1) if m else ""

        t0 = 1765700000.0
        rc_b1, out_b1 = run_cap(q="Godot 报错", now_ts=t0)
        b1 = _grab_baton(out_b1)
        chk(rc_b1 == 0 and b1.startswith("s1.") and "校准:" not in out_b1, "接力棒冷启动s1")

        # 正常接力 s1 -> s2，且子代理并发复用同一 b1 均正常不误报
        rc_b2, out_b2 = run_cap(q="Godot 报错", baton=b1, now_ts=t0 + 60)
        b2 = _grab_baton(out_b2)
        rc_b2_sub, out_b2_sub = run_cap(q="音频", baton=b1, now_ts=t0 + 60)
        chk(rc_b2 == 0 and b2.startswith("s2.") and "校准:" not in out_b2, "接力棒正常递增s2")
        chk(rc_b2_sub == 0 and _grab_baton(out_b2_sub).startswith("s2.") and "校准:" not in out_b2_sub, "子代理并发复用同一接力棒正常")

        # 漏棒写入触发校准 + 篡改校验码触发校准（含英文跟随）
        rc_miss, out_miss = run_cap(used="n-0001", lang="zh", now_ts=t0 + 120)
        chk(rc_miss == 0 and "校准:" in out_miss and _grab_baton(out_miss).startswith("s1."), "漏棒写入触发校准")
        bad_baton = b2[:-1] + ("0" if b2[-1] != "0" else "1")
        rc_bad, out_bad = run_cap(q="Godot 报错", baton=bad_baton, now_ts=t0 + 120)
        chk(rc_bad == 0 and "校准:" in out_bad and _grab_baton(out_bad).startswith("s1."), "篡改接力棒触发校准")
        rc_bad_en, out_bad_en = run_cap(q="Godot error", baton=bad_baton, now_ts=t0 + 120)
        chk(rc_bad_en == 0 and "Recalibrate:" in out_bad_en and _grab_baton(out_bad_en).startswith("s1."), "英文篡改触发校准")

        # 静默超时(>=60min) 与隔夜重置为 s1
        rc_stale, out_stale = run_cap(q="Godot 报错", baton=b2, now_ts=t0 + 3700)
        chk(rc_stale == 0 and "刷新:" in out_stale and _grab_baton(out_stale).startswith("s1."), "超时刷新重置s1")

        # 周期校准(s5 -> s6 触发 1 行周期提醒) 与高步数(s9 -> s10 静默递增，不弹换窗提醒)
        d_now = T.load_tree(tmp)
        b5 = issue_baton(d_now, 5, now_ts=t0)
        rc_rem, out_rem = run_cap(q="Godot 报错", baton=b5, now_ts=t0 + 60)
        chk(rc_rem == 0 and "周期提醒(s6):" in out_rem and _grab_baton(out_rem).startswith("s6."), "每6步触发周期校准")
        b9 = issue_baton(d_now, 9, now_ts=t0)
        rc_long, out_long = run_cap(q="Godot 报错", baton=b9, now_ts=t0 + 60)
        chk(rc_long == 0 and "换窗" not in out_long and "校准:" not in out_long and "周期提醒" not in out_long
            and _grab_baton(out_long).startswith("s10."), "长对话非周期步静默递增不催换窗")
        # 无效 used ID 告警且仍签发接力棒（不静默空输出）+ events.jsonl 记录 baton 状态
        rc_bu, out_bu = run_cap(used="n-9999", baton=b2, lang="zh", now_ts=t0 + 60)
        chk(rc_bu == 0 and "忽略不存在的旧节点" in out_bu and "下一步:" in out_bu and bool(_grab_baton(out_bu)), "无效used告警且签发接力棒")
        evs = T.read_events(tmp)
        chk(any(e.get("op") == "query" and e.get("baton") == "ok" for e in evs), "events记录baton状态")

        # P1) 空结果带近邻标题兜底 + 超长摘要截断标记
        rc_near, out_near = run_cap(q="".join(["zz", "zz", "qq", "qq"]) + " " + "nonex" + "istentterm", now_ts=t0 + 180)
        chk(rc_near == 0 and ("无相关记录" in out_near or "no matching memory" in out_near), "空结果提示")
        rc_long, out_long2 = run_cap(q="Godot", now_ts=t0 + 240)
        d_long = T.load_tree(tmp)
        d_long["nodes"]["n-0001"]["summary"] = "测" * 300
        T.save_tree(d_long, root=tmp, rebuild_md=False)
        rc_long2, out_long3 = run_cap(q="Godot", now_ts=t0 + 300)
        chk(rc_long2 == 0 and ("截断" in out_long3 or "truncated" in out_long3), "摘要截断标记")

        # tidy_ver 递增导致旧令牌自动失效并校准 + merged_into 自动跟随
        d_mg = T.load_tree(tmp)
        d_mg["nodes"]["n-0002"]["status"] = "archived"
        d_mg["nodes"]["n-0002"]["merged_into"] = "n-0001"
        d_mg["tidy_ver"] = int(d_mg.get("tidy_ver", 0)) + 1
        T.save_tree(d_mg, root=tmp, rebuild_md=False)
        rc_tv, out_tv = run_cap(q="Godot 报错", baton=b2, now_ts=t0 + 120)
        chk(rc_tv == 0 and "校准:" in out_tv and _grab_baton(out_tv).startswith("s1."), "tidy_ver变更使旧令牌失效")
        b_fresh = _grab_baton(out_tv)
        rc_mg, out_mg = run_cap(note="n-0002 补充：验证merged_into跟随", used="n-0002", baton=b_fresh, now_ts=t0 + 180)
        chk(rc_mg == 0 and "已更新 n-0001" in out_mg and "merged_into跟随" in T.load_tree(tmp)["nodes"]["n-0001"]["summary"]
            and "校准:" not in out_mg, "merged_into自动跟随")

        # 6) 并发锁压力测试: 6 个写线程 + 2 个连续读线程同时运行, 必须无异常、不撞号、不丢节点
        errs = []
        stop_read = threading.Event()

        def worker(idx):
            try:
                run_step(tmp, note="并发节点%d：测试文件锁并发写入编号不冲突" % idx)
            except Exception as e:
                errs.append(e)

        def reader():
            try:
                while not stop_read.is_set():
                    T.cmd_view(argparse.Namespace(root=tmp, depth=2, max_bytes=3200))
                    T.cmd_show(argparse.Namespace(root=tmp, id="n-0001"))
                    run_health_check(tmp)
            except Exception as e:
                errs.append(e)

        ws = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
        rs = [threading.Thread(target=reader) for _ in range(2)]
        with contextlib.redirect_stdout(_io.StringIO()):
            for t in rs:
                t.start()
            for t in ws:
                t.start()
            for t in ws:
                t.join()
            stop_read.set()
            for t in rs:
                t.join()
        d_conc = T.load_tree(tmp)
        chk(not errs and len(d_conc["nodes"]) == 1 + 5 + 6, "并发读写无异常无撞号")

        # 6b) TREE.md 派生写失败不影响已提交的主数据
        orig_render = T.render_markdown
        def _fail_render(*_a, **_kw):
            raise OSError("simulated read-only TREE.md")
        T.render_markdown = _fail_render
        ebuf_r = _io.StringIO()
        try:
            with contextlib.redirect_stderr(ebuf_r):
                rc_rf, out_rf = run_cap(note="渲染失败降级测试：主数据必须保留")
            m_rf = re.search(r"已存 (n-\d+)", out_rf)
            chk(rc_rf == 0 and bool(m_rf) and m_rf.group(1) in T.load_tree(tmp)["nodes"]
                and "TREE.md render failed" in ebuf_r.getvalue(), "TREE.md失败不失败主写入")
        finally:
            T.render_markdown = orig_render

        # 6c) events.jsonl 派生写失败不影响已提交的主数据
        evf = T.paths(tmp)["events"]
        if os.path.isfile(evf):
            os.remove(evf)
        os.makedirs(evf)
        ebuf_ev = _io.StringIO()
        try:
            with contextlib.redirect_stderr(ebuf_ev):
                rc_ev, out_ev = run_cap(note="事件日志失败降级测试：主数据必须保留")
            m_ev = re.search(r"已存 (n-\d+)", out_ev)
            chk(rc_ev == 0 and bool(m_ev) and m_ev.group(1) in T.load_tree(tmp)["nodes"]
                and "events.jsonl append failed" in ebuf_ev.getvalue(), "events失败不失败主写入")
        finally:
            if os.path.isdir(evf):
                os.rmdir(evf)

        # 6d) 健康检查必须发现 merged_into 环
        cyc_root = T.mk_temp_dir("memanywhere_cycle_")
        try:
            dc = T.make_empty_tree()
            dc["nodes"]["n-0001"] = dict(dc["nodes"]["root"], id="n-0001", parent="root",
                                          title="A", keywords=["A"], summary="A", pin=False)
            dc["nodes"]["n-0002"] = dict(dc["nodes"]["root"], id="n-0002", parent="root",
                                          title="B", keywords=["B"], summary="B", pin=False)
            dc["nodes"]["n-0001"].update(status="archived", merged_into="n-0002")
            dc["nodes"]["n-0002"].update(status="archived", merged_into="n-0001")
            dc["next_id"] = 3
            T.save_tree(dc, root=cyc_root)
            buf_cyc = _io.StringIO()
            with contextlib.redirect_stdout(buf_cyc):
                rc_cyc = run_health_check(cyc_root, lang="en")
            chk(rc_cyc == 1 and "merged_into cycle" in buf_cyc.getvalue(), "健康检查发现merged_into环")
        finally:
            shutil.rmtree(cyc_root, ignore_errors=True)

        # 6e) valid_until / 修订历史 / 按时间比例衰减
        p3 = T.mk_temp_dir("memanywhere_phase3_")
        try:
            T.save_tree(T.make_empty_tree(), root=p3)
            with contextlib.redirect_stdout(_io.StringIO()):
                rc_p3 = run_step(p3, note="失效测试：旧结论仅用于验证", valid_until="2000-01-01", lang="en")
            d3 = T.load_tree(p3)
            chk(rc_p3 == 0 and d3["nodes"]["n-0001"].get("valid_until") == "2000-01-01", "valid_until写入")
            b3q = _io.StringIO()
            with contextlib.redirect_stdout(b3q):
                run_step(p3, q="失效测试", lang="en")
            chk("[EXPIRED]" in b3q.getvalue(), "过期节点召回标注")
            with contextlib.redirect_stdout(_io.StringIO()):
                run_step(p3, note="n-0001 更新后的结论", valid_until="", lang="en")
            d3 = T.load_tree(p3)
            chk(d3["nodes"]["n-0001"]["summary"] == "更新后的结论"
                and d3["nodes"]["n-0001"].get("valid_until") == "", "valid_until清除并更新")
            revs = T.read_revisions(p3, "n-0001")
            chk(any("旧结论" in ((r.get("snapshot") or {}).get("summary") or "") for r in revs), "更新前摘要进入修订历史")
            b3s = _io.StringIO()
            with contextlib.redirect_stdout(b3s):
                T.cmd_show(argparse.Namespace(root=p3, id="n-0001", lang="en"))
            chk("History (last" in b3s.getvalue() and "旧结论" in b3s.getvalue(), "show显示修订历史")
            # 按时间比例衰减：上次衰减 13 小时前 → 本次补 2 步
            with contextlib.redirect_stdout(_io.StringIO()):
                run_step(p3, note="第二个节点：用于时间衰减测试", parent="root", lang="en")
            d3 = T.load_tree(p3)
            d3["nodes"]["n-0002"]["score"] = 10
            t_fixed = 1797000000.0
            d3["last_decay_ts"] = datetime.datetime.fromtimestamp(
                t_fixed - 13 * 3600).strftime("%Y-%m-%dT%H:%M:%S")
            T.save_tree(d3, root=p3, rebuild_md=False)
            with contextlib.redirect_stdout(_io.StringIO()):
                run_step(p3, note="第三个节点：触发按时间衰减", parent="root", now_ts=t_fixed, lang="en")
            chk(T.load_tree(p3)["nodes"]["n-0002"]["score"] == 8, "按时间比例衰减(13h→2步)")
            t_cross = datetime.datetime(2026, 12, 14, 0, 5, 0).timestamp()
            t_prev_day = datetime.datetime(2026, 12, 13, 23, 55, 0).timestamp()
            d_cross = {"last_decay_ts": datetime.datetime.fromtimestamp(t_prev_day).strftime("%Y-%m-%dT%H:%M:%S")}
            chk(_decay_steps(d_cross, now_ts=t_cross) == 1, "跨日至少1步衰减")
            d_long_idle = {"last_decay_ts": datetime.datetime.fromtimestamp(t_fixed - 20 * 86400).strftime("%Y-%m-%dT%H:%M:%S")}
            chk(_decay_steps(d_long_idle, now_ts=t_fixed) == MAX_DECAY_STEPS and MAX_DECAY_STEPS < SCORE_CAP, "长期闲置衰减封顶不一次清零")
        finally:
            shutil.rmtree(p3, ignore_errors=True)

        # 6f) 归档父节点时提升活跃子节点 + 健康检查发现坏挂载 + step 拒绝归档父节点
        ap_root = T.mk_temp_dir("memanywhere_archive_parent_")
        try:
            T.save_tree(T.make_empty_tree(), root=ap_root)
            with contextlib.redirect_stdout(_io.StringIO()):
                run_step(ap_root, note="父节点：待归档", parent="root", lang="zh")
            with contextlib.redirect_stdout(_io.StringIO()):
                run_step(ap_root, note="子节点：应被提升", parent="n-0001", lang="zh")
            buf_ar = _io.StringIO()
            with contextlib.redirect_stdout(buf_ar):
                rc_ar = run_archive(ap_root, "n-0001", lang="zh")
            da_arch = T.load_tree(ap_root)
            chk(rc_ar == 0 and da_arch["nodes"]["n-0002"]["parent"] == "root"
                and "提升" in buf_ar.getvalue()
                and any(r.get("reason") == "archive" for r in T.read_revisions(ap_root, "n-0001")), "归档父节点提升活跃子节点并记修订")
            buf_pa = _io.StringIO()
            with contextlib.redirect_stdout(buf_pa):
                run_step(ap_root, note="不应挂到归档父节点：新节点", parent="n-0001", lang="zh")
            chk(T.load_tree(ap_root)["nodes"]["n-0003"]["parent"] != "n-0001"
                and "忽略无效/已归档的父节点" in buf_pa.getvalue(), "step拒绝归档父节点")
            da_bad = T.load_tree(ap_root)
            da_bad["nodes"]["n-0004"] = dict(da_bad["nodes"]["root"], id="n-0004", parent="n-0001",
                                              title="坏挂载", keywords=["坏"], summary="应报红", pin=False)
            da_bad["next_id"] = 5
            T.save_tree(da_bad, root=ap_root, rebuild_md=False)
            buf_hc2 = _io.StringIO()
            with contextlib.redirect_stdout(buf_hc2):
                rc_hc2 = run_health_check(ap_root, lang="en")
            chk(rc_hc2 == 1 and "archived parent" in buf_hc2.getvalue(), "健康检查发现活跃节点挂归档父")
        finally:
            shutil.rmtree(ap_root, ignore_errors=True)

        # 6g) baton 盐绑定数据根唯一标识；不同 root 互不认
        ba_root = T.mk_temp_dir("memanywhere_baton_a_")
        bb_root = T.mk_temp_dir("memanywhere_baton_b_")
        try:
            T.save_tree(T.make_empty_tree(), root=ba_root)
            T.save_tree(T.make_empty_tree(), root=bb_root)
            bat_salt = issue_baton(T.load_tree(ba_root), 1, now_ts=t0 + 120)
            chk(verify_baton(T.load_tree(bb_root), bat_salt, now_ts=t0 + 180)["state"] == "invalid",
                "不同root的baton互不认")
            chk(verify_baton(T.load_tree(ba_root), bat_salt, now_ts=t0 + 180)["state"] == "ok",
                "同root的baton有效")
        finally:
            shutil.rmtree(ba_root, ignore_errors=True)
            shutil.rmtree(bb_root, ignore_errors=True)

        # 6h) 已封顶的直接父节点不因同轮衰减掉分
        cap_root = T.mk_temp_dir("memanywhere_cap_")
        try:
            dcapp = T.make_empty_tree()
            dcapp["nodes"]["n-0001"] = dict(dcapp["nodes"]["root"], id="n-0001", parent="root",
                                            title="父", keywords=["父"], summary="父", pin=False, score=SCORE_CAP)
            dcapp["nodes"]["n-0002"] = dict(dcapp["nodes"]["root"], id="n-0002", parent="n-0001",
                                            title="子", keywords=["子"], summary="子", pin=False, score=0)
            dcapp["next_id"] = 3
            T.save_tree(dcapp, root=cap_root)
            with contextlib.redirect_stdout(_io.StringIO()):
                run_step(cap_root, used="n-0002", force_decay=True, lang="zh")
            chk(T.load_tree(cap_root)["nodes"]["n-0001"]["score"] == SCORE_CAP, "封顶父节点不因同轮衰减掉分")
        finally:
            shutil.rmtree(cap_root, ignore_errors=True)

        # 6i) 进程级文件锁压力测试（4 个独立进程并发写）
        import subprocess
        proc_root = T.mk_temp_dir("memanywhere_procs_")
        try:
            T.save_tree(T.make_empty_tree(), root=proc_root)
            procs = []
            for i in range(4):
                procs.append(subprocess.Popen(
                    [sys.executable, "-B", os.path.abspath(__file__), "--root", proc_root,
                     "-n", "进程并发%d：测试跨进程锁" % i],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            codes = [p.wait(timeout=30) for p in procs]
            dp = T.load_tree(proc_root)
            chk(all(c == 0 for c in codes) and len(dp["nodes"]) == 5, "进程并发锁写不丢节点")
        finally:
            shutil.rmtree(proc_root, ignore_errors=True)

        # 6j) --stats 与 --explain-query
        buf_st = _io.StringIO()
        with contextlib.redirect_stdout(buf_st):
            rc_st = run_stats(tmp, lang="zh")
        chk(rc_st == 0 and "查询" in buf_st.getvalue() and "接力棒" in buf_st.getvalue(), "stats输出")
        buf_ex = _io.StringIO()
        with contextlib.redirect_stdout(buf_ex):
            rc_ex = T.cmd_explain(argparse.Namespace(root=tmp, q="Godot", lang="zh"))
        chk(rc_ex == 0 and "查询解释" in buf_ex.getvalue() and "最终入选" in buf_ex.getvalue(), "explain输出")

        # 7) 归档高频坏链不判红 + 英文超长截断标记本地化 + 体检绿
        d_fix = T.load_tree(tmp)
        keep = [r for r in (d_fix["nodes"]["n-0001"].get("refs") or [])
                if os.path.exists(r if os.path.isabs(r) else os.path.join(tmp, r))]
        d_fix["nodes"]["n-0001"]["refs"] = keep
        d_fix["nodes"]["n-0001"]["summary"] = "L" * 160
        T.save_tree(d_fix, root=tmp, rebuild_md=False)
        rc_en, out_en = run_cap(q="Godot", lang="en")
        chk(rc_en == 0 and "truncated" in out_en and "截断" not in out_en, "英文截断标记不混中文")
        # 挂一个高频坏链叶子并归档，确认严格体检仍为绿
        d_fix = T.load_tree(tmp)
        d_fix["nodes"]["n-0999"] = dict(d_fix["nodes"]["n-0001"], id="n-0999", parent="root",
                                        title="ArchivedLeaf", status="archived", seen=20,
                                        refs=["work/archived_dead_ref.md"])
        T.save_tree(d_fix, root=tmp, rebuild_md=False)
        with contextlib.redirect_stdout(_io.StringIO()):
            chk(run_health_check(tmp, strict=True) == 0, "已归档高频坏链不判红")
        d_fix["nodes"].pop("n-0999", None)
        T.save_tree(d_fix, root=tmp, rebuild_md=False)
        # 8) 新增/覆盖300字硬限外溢 + 多路径ref拆分 + 归档节点拒绝加分/更新 + 降级新增去追加标记
        f_a = os.path.join(tmp, "work", "ref_a.c")
        f_b = os.path.join(tmp, "work", "ref_b.c")
        os.makedirs(os.path.dirname(f_a), exist_ok=True)
        for fp in (f_a, f_b):
            with io.open(fp, "w", encoding="utf-8") as f:
                f.write("int ok = 1;\n")
        rc_hl, out_hl = run_cap(note="超长新增测试：" + ("长" * 350), refs=[f_a + "," + f_b, f_a + ";" + f_b], lang="zh")
        d_hl = T.load_tree(tmp)
        nid_hl = [k for k, v in d_hl["nodes"].items() if v.get("title") == "超长新增测试"][0]
        n_hl = d_hl["nodes"][nid_hl]
        note_hl = os.path.join(tmp, "work", "notes", nid_hl + ".md")
        chk(rc_hl == 0 and len(n_hl["summary"]) <= T.SUMMARY_HARD_LIMIT and os.path.isfile(note_hl)
            and ("work/notes/%s.md" % nid_hl) in n_hl["refs"] and "硬限" in out_hl, "新增超300字硬限外溢")
        chk(f_a in n_hl["refs"] and f_b in n_hl["refs"] and all(("," not in r and ";" not in r) for r in n_hl["refs"]), "多路径ref拆分去重")
        rc_hu, out_hu = run_cap(note="%s %s" % (nid_hl, "改" * 340), lang="zh")
        n_hu = T.load_tree(tmp)["nodes"][nid_hl]
        chk(rc_hu == 0 and len(n_hu["summary"]) <= T.SUMMARY_HARD_LIMIT and "硬限" in out_hu, "覆盖更新超300字硬限外溢")
        # 归档节点拒绝 -u 加分与 -n 更新
        with contextlib.redirect_stdout(_io.StringIO()):
            run_archive(tmp, nid_hl, lang="zh")
        n_arch0 = T.load_tree(tmp)["nodes"][nid_hl]
        sc0, us0, sum0 = n_arch0["score"], n_arch0["used"], n_arch0["summary"]
        rc_au, out_au = run_cap(used=nid_hl, lang="zh")
        rc_an, out_an = run_cap(note="%s 试图改写已归档" % nid_hl, lang="zh")
        n_arch1 = T.load_tree(tmp)["nodes"][nid_hl]
        chk(rc_au == 0 and "已归档" in out_au and rc_an == 0 and "已归档" in out_an
            and n_arch1["score"] == sc0 and n_arch1["used"] == us0 and n_arch1["summary"] == sum0, "归档节点拒绝加分与改写")
        # 降级新增剥离追加标记
        rc_fb, _ = run_cap(note="n-9999 补充：降级测试", lang="zh")
        n_fb = [v for v in T.load_tree(tmp)["nodes"].values() if v.get("summary") == "降级测试"]
        chk(rc_fb == 0 and len(n_fb) == 1 and n_fb[0]["title"] == "降级测试", "降级新增剥离追加标记")
        # 9) 自动父节点防零重叠 -u 盲目误挂 + --repair-refs (拆分/重映射/清理) + --doctor
        d_ap = T.load_tree(tmp)
        unrelated_u = [k for k, v in d_ap["nodes"].items() if k != "root" and v.get("status") != "archived"][0]
        par_unrel = T.suggest_parent(
            d_ap, "长对话步进漏跑复盘", ["step", "漏跑", "复盘"],
            "与上轮硬件故障完全无关的提示词流程改进", hint_ids=[unrelated_u],
        )
        chk(par_unrel == "root", "零语义重叠时 -u 不盲目误挂")
        # 构造坏 ref 与粘连 ref，验证 --repair-refs --remap --apply
        f_new = os.path.join(tmp, "work", "new_dir", "ok.c")
        os.makedirs(os.path.dirname(f_new), exist_ok=True)
        with io.open(f_new, "w", encoding="utf-8") as f:
            f.write("int remapped = 1;\n")
        old_fake = os.path.join(tmp, "work", "old_dir", "ok.c")
        dead_fake = os.path.join(tmp, "work", "gone", "dead.c")
        d_rr = T.load_tree(tmp)
        d_rr["nodes"][unrelated_u]["refs"] = [f_a + ";" + f_b, old_fake, dead_fake]
        T.save_tree(d_rr, root=tmp, rebuild_md=False)
        buf_rr = _io.StringIO()
        import tidy as _tidy_mod
        with contextlib.redirect_stdout(buf_rr):
            rc_rr = _tidy_mod.repair_refs(
                tmp,
                remaps=[os.path.join(tmp, "work", "old_dir") + "=" + os.path.join(tmp, "work", "new_dir")],
                drop_broken=True, apply_fix=True, lang="zh",
            )
        repaired_refs = T.load_tree(tmp)["nodes"][unrelated_u]["refs"]
        chk(rc_rr == 0 and f_a in repaired_refs and f_b in repaired_refs
            and f_new.replace("\\", "/") in [r.replace("\\", "/") for r in repaired_refs]
            and dead_fake not in repaired_refs, "tidy repair-refs 拆分+重映射+清理生效")
        buf_st = _io.StringIO()
        with contextlib.redirect_stdout(buf_st):
            rc_st = run_stats(tmp, lang="zh")
        chk(rc_st == 0 and "数据质量:" in buf_st.getvalue() and "结构:" in buf_st.getvalue(), "--stats 聚合质量与结构摘要正常")
        # 10) 纯 baton 心跳保活 + 任意输入（空参/孤立-r/孤立-p）必返「下一步:」与有效 baton
        rc_ka0, out_ka0 = run_cap(q="构建", lang="zh")
        b_ka0 = _grab_baton(out_ka0)
        r_before = T.load_tree(tmp)["round"]
        rc_ka1, out_ka1 = run_cap(baton=b_ka0, lang="zh")
        b_ka1 = _grab_baton(out_ka1)
        chk(rc_ka0 == 0 and rc_ka1 == 0 and b_ka1.startswith("s2.") and "下一步:" in out_ka1 and "心跳" in out_ka1
            and T.load_tree(tmp)["round"] == r_before, "纯 baton 心跳零写盘且步数递增")
        rc_empty, out_empty = run_cap(lang="zh")
        rc_only_r, out_only_r = run_cap(refs=["work/a.md"], lang="zh")
        rc_only_p, out_only_p = run_cap(parent="root", lang="zh")
        chk(rc_empty == 0 and "下一步:" in out_empty and bool(_grab_baton(out_empty))
            and rc_only_r == 0 and "下一步:" in out_only_r and bool(_grab_baton(out_only_r))
            and rc_only_p == 0 and "下一步:" in out_only_p and bool(_grab_baton(out_only_p)),
            "空参/孤立-r/孤立-p 一律返回下一步与 baton")
        with contextlib.redirect_stdout(_io.StringIO()):
            chk(run_health_check(tmp) == 0, "体检通过")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("[step.py self-check]", "OK" if not fails else "FAIL: " + ", ".join(fails))
    return 0 if not fails else 1


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    # 透传 --tidy 子命令给 tidy.py（如 step.py --tidy --apply / --tidy undo）
    if "--tidy" in argv:
        import tidy
        idx = argv.index("--tidy")
        rest = argv[:idx] + argv[idx + 1 :]
        return tidy.main(rest)

    ap = argparse.ArgumentParser(description="Memory Anywhere self-bootstrapping stepper (commit previous + recall next)")
    ap.add_argument("q", nargs="?", default="", help="Next topic query (omit to commit only)")
    ap.add_argument("--query", dest="query_alias", default=None,
                    help="Alias of positional query (parity with MCP memory_step query=)")
    ap.add_argument("-n", "--note", default="", help="Note: 'Title: takeaway' to add, 'n-0001 new' to update")
    ap.add_argument("-r", "--ref", action="append", default=[], help="Absolute file path, work/ relative path, or URL")
    ap.add_argument("-u", "--used", default="", help="Used node IDs from prior step (comma-separated)")
    ap.add_argument("-p", "--parent", default="", help="Explicit parent node ID (with -n; reparents on update)")
    ap.add_argument("-b", "--baton", default="", help="Stateless relay baton from previous step (omit on fresh window)")
    ap.add_argument("--valid-until", dest="valid_until", default=None, help="Optional YYYY-MM-DD validity end date ('' clears on update)")
    ap.add_argument("--root", default=T.DEFAULT_ROOT, help="Memory tree data root directory")
    ap.add_argument("--lang", default=T.DEFAULT_LANG, choices=T.VALID_LANGS, help="Output language: auto (follow chat), zh, or en")
    ap.add_argument("--force-decay", action="store_true", help="Force one global decay ignoring 6h cooldown")
    ap.add_argument("--view", action="store_true", help="Show canopy dashboard")
    ap.add_argument("--show", default="", help="Show details of a single node ID")
    ap.add_argument("--check", action="store_true", help="Run read-only integrity check")
    ap.add_argument("--strict", action="store_true", help="With --check: warnings (broken refs, tidy hints) also fail with exit code 1")
    ap.add_argument("--archive", default="", help="Archive/deprecate a node ID in one step")
    ap.add_argument("--print-config", action="store_true", help="Print ready-to-paste MCP client configs")
    ap.add_argument("--stats", action="store_true", help="Show recall/baton/quality/structure statistics")
    ap.add_argument("--repair-refs", dest="repair_refs", action="store_true", help="Alias for `tidy.py repair-refs`")
    ap.add_argument("--remap", action="append", default=[], help="With --repair-refs: OLD_PREFIX=NEW_PREFIX")
    ap.add_argument("--drop-broken", dest="drop_broken", action="store_true", help="With --repair-refs --apply: remove dead refs")
    ap.add_argument("--apply", action="store_true", help="With --repair-refs: backup and apply changes")
    ap.add_argument("--explain-query", dest="explain_query", default="", help="Explain scoring for a query")
    ap.add_argument("--self-check", action="store_true", help="Run self-check suite (incl. concurrent lock test)")
    a = ap.parse_args(argv)

    if a.self_check:
        return self_check()
    if a.print_config:
        return print_config(a.root, lang=a.lang)
    if a.stats:
        return run_stats(a.root, lang=a.lang)
    if a.repair_refs:
        import tidy
        return tidy.repair_refs(a.root, remaps=a.remap, drop_broken=a.drop_broken, apply_fix=a.apply, lang=a.lang)
    if a.explain_query:
        return T.cmd_explain(argparse.Namespace(root=a.root, q=a.explain_query, lang=a.lang))
    try:
        if a.view:
            return T.cmd_view(argparse.Namespace(root=a.root, depth=3, max_bytes=3200, lang=a.lang))
        if a.show:
            return T.cmd_show(argparse.Namespace(root=a.root, id=a.show, lang=a.lang))
        if a.check:
            return run_health_check(a.root, lang=a.lang, strict=a.strict)
        if a.archive:
            return run_archive(a.root, a.archive, lang=a.lang)
    except TimeoutError:
        lg = T.resolve_lang(a.lang)
        print(T.tr(lg, "⚠ 记忆树忙，请稍后重试", "⚠ Memory tree busy, please retry shortly"))
        return 1
    return run_step(a.root, q=(a.q or a.query_alias or ""), note=a.note, refs=a.ref, used=a.used,
                    force_decay=a.force_decay, parent=a.parent, lang=a.lang, baton=a.baton,
                    valid_until=a.valid_until)


if __name__ == "__main__":
    sys.exit(main())
