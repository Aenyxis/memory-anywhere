#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Small deterministic retrieval regression benchmark for Memory Anywhere.

This is a synthetic smoke/regression check (no LLM, no network, no external
dependencies).  It is NOT a reproduction of the historical real-world numbers
in README.md; it protects the 3-core + 1-extra recall path from obvious
ranking regressions.
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import tree as T  # noqa: E402


def _node(data, nid, title, kws, summary, parent="root", assoc=None):
    data["nodes"][nid] = {
        "id": nid,
        "parent": parent,
        "title": title,
        "keywords": list(kws),
        "summary": summary,
        "refs": [],
        "links": [],
        "assoc": dict(assoc or {}),
        "status": "note",
        "origin": "self",
        "pin": False,
        "score": 0,
        "seen": 0,
        "used": 0,
        "expires_when": "",
        "valid_until": "",
        "created": T.today_str(),
        "updated": T.today_str(),
        "last_used": "",
        "last_round": 0,
    }


def make_fixture():
    data = T.make_empty_tree()
    data["round"] = 10
    data["next_id"] = 12
    _node(data, "n-0001", "Docker build cache", ["docker", "build", "cache"],
          "Prune stale layers before rebuilding images")
    _node(data, "n-0002", "Godot headless import", ["godot", "headless", "import"],
          "Run --import once before --check-only")
    _node(data, "n-0003", "Windows sandbox ACL", ["windows", "sandbox", "acl"],
          "Restricted token cannot create 0700 temp dirs")
    _node(data, "n-0004", "OAuth token expiry", ["oauth", "token", "expiry"],
          "Refresh tokens before API calls")
    _node(data, "n-0005", "MCP 2026-07-28 protocol", ["mcp", "protocol", "discover"],
          "Stateless requests use server/discover and _meta")
    _node(data, "n-0006", "Docker layer prune", ["docker", "layer", "prune"],
          "Clean build dir before codegen", parent="n-0001")
    _node(data, "n-0007", "Godot autoload import", ["godot", "autoload", "import"],
          "Autoloads are built before scenes", parent="n-0002")
    _node(data, "n-0008", "MCP instructions", ["mcp", "instructions", "protocol"],
          "Server instructions carry the compact memory policy", parent="n-0005")
    _node(data, "n-0009", "Email rebuild pipeline", ["email", "rebuild", "smtp"],
          "Rebuild email queue after SMTP failover")
    _node(data, "n-0010", "游戏AI行为树拆分", ["AI", "行为树", "决策"],
          "复杂Boss按阶段拆分AI行为树避免状态爆炸")
    _node(data, "n-0011", "车规CAN故障保持", ["CAN", "故障", "500ms"],
          "故障信号保持下限500ms防抖动误报")
    _node(data, "n-0012", "TMCU2.5 工程总览", ["TMCU2.5", "工程"],
          "主控工程路径与基础构建说明")
    _node(data, "n-0013", "执行器PWM诊断", ["执行器", "PWM", "开短路"],
          "两档风扇执行器PWM开短路诊断时序", parent="n-0012")
    T.add_assoc(data["nodes"], "n-0001", "n-0006", 1.0)
    T.add_assoc(data["nodes"], "n-0002", "n-0007", 1.0)
    T.add_assoc(data["nodes"], "n-0005", "n-0008", 1.0)
    return data


CASES = [
    ("docker cache", "n-0001"),
    ("godot headless", "n-0002"),
    ("windows acl", "n-0003"),
    ("oauth expiry", "n-0004"),
    ("mcp discover", "n-0005"),
    ("docker layer prune", "n-0006"),
    ("AI 行为树", "n-0010"),
    ("阶段拆分行为树", "n-0010"),
    ("CAN 500ms", "n-0011"),
    ("TMCU2.5 执行器", "n-0013"),
    ("TMCU2.5 工程", "n-0012"),
    ("TMCU2.5 工程 执行器 PWM", "n-0013"),
]

NEGATIVE_CASES = [
    ("ai", "n-0009"),
    ("build", "n-0009"),
    ("甲乙丙丁", "n-0010"),
]


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(description="Memory Anywhere retrieval regression benchmark")
    p.add_argument("--check", action="store_true", help="Exit non-zero if regression thresholds fail")
    p.add_argument("--loops", type=int, default=20)
    a = p.parse_args(argv)
    data = make_fixture()
    root = os.path.join(HERE, "_unused_root")
    core_hits = recall_hits = 0
    mrr = chars = 0.0
    t0 = time.perf_counter()
    for _ in range(max(1, a.loops)):
        for q, expected in CASES:
            results, _weak = T.search_compact(data, root, T.parse_query(q), n_core=3, n_extra=1)
            ids = [n["id"] for _, n, _ in results]
            core_ids = [n["id"] for kind, n, _ in results if kind == "核心"]
            if expected in core_ids:
                core_hits += 1
            if expected in ids:
                recall_hits += 1
                mrr += 1.0 / (ids.index(expected) + 1)
            else:
                mrr += 0.0
            chars += sum(len(n.get("title") or "") + len(n.get("summary") or "")
                         + len(",".join(n.get("refs") or [])) for _, n, _ in results)
    elapsed = time.perf_counter() - t0
    # 霸榜回归门: 高热弱匹配不得压过强匹配; 近分节点 prev 折扣须换位, 碾压强匹配不被误杀
    data["nodes"]["n-0001"]["score"] = 30
    _r_hot, _ = T.search_compact(data, root, T.parse_query("docker layer prune"), n_core=3, n_extra=1)
    _r_base, _ = T.search_compact(data, root, T.parse_query("docker cache"), n_core=3, n_extra=1)
    _r_prev, _ = T.search_compact(data, root, T.parse_query("docker cache"), n_core=3, n_extra=1,
                                  demote_ids=["n-0001", "n-0006"])
    core_first = [n["id"] for kind, n, _d in _r_hot if kind == "核心"]
    base_ids = [n["id"] for _k, n, _d in _r_base]
    prev_ids = [n["id"] for _k, n, _d in _r_prev]
    hot_ok = bool(core_first) and core_first[0] == "n-0006"
    strong_ok = bool(base_ids) and base_ids[0] == "n-0001" and prev_ids[:1] == ["n-0001"]
    _tie = T.make_empty_tree()
    for _nid, _t, _kws, _s in (("n-0001", "Alpha cache prune", ["alpha", "cache"], "prune stale"),
                                ("n-0002", "Alpha cache prune guide", ["alpha", "cache"], "prune stale guide"),
                                ("n-0003", "Beta cache warm", ["beta", "cache"], "warm cache")):
        _tie["nodes"][_nid] = dict(_tie["nodes"]["root"], id=_nid, parent="root", title=_t,
                                   keywords=list(_kws), summary=_s, pin=False, score=0, assoc={})
    _rb, _ = T.rank_candidates(_tie, root, ["alpha", "cache"])
    _rp, _ = T.rank_candidates(_tie, root, ["alpha", "cache"], demote_ids=["n-0001"])
    _rp2, _ = T.rank_candidates(_tie, root, ["alpha", "cache"], demote_ids=["n-0001", "n-0002"])
    tie_ok = (_rb[0]["node"]["id"] == "n-0001" and _rp[0]["node"]["id"] == "n-0002"
              and _rp2[0]["node"]["id"] == "n-0003")
    prev_ok = strong_ok and tie_ok
    if a.check and not (hot_ok and prev_ok):
        print("[bench] FAIL: hot-dominance=%s prev-rotation=%s (hot=%s prev=%s)"
              % (hot_ok, prev_ok, core_first, prev_ids))
        return 1
    neg_fp = 0
    for q, forbidden in NEGATIVE_CASES:
        results, _weak = T.search_compact(data, root, T.parse_query(q), n_core=3, n_extra=1)
        if any(n["id"] == forbidden for _, n, _ in results):
            neg_fp += 1
    n = len(CASES) * max(1, a.loops)
    core_rate = core_hits / float(n)
    recall_rate = recall_hits / float(n)
    avg_chars = chars / float(n)
    avg_mrr = mrr / float(n)
    print("[bench] cases=%d neg=%d loops=%d core_hit=%.1f%% recall=%.1f%% mrr=%.3f neg_fp=%d avg_chars=%.1f avg_ms=%.2f" % (
        len(CASES), len(NEGATIVE_CASES), a.loops, core_rate * 100, recall_rate * 100, avg_mrr, neg_fp, avg_chars,
        elapsed * 1000.0 / float(n)))
    if a.check:
        bad = []
        if core_rate < 1.0:
            bad.append("core_hit<100%")
        if recall_rate < 1.0:
            bad.append("recall<100%")
        if neg_fp > 0:
            bad.append("neg_fp=%d" % neg_fp)
        if avg_chars > 1500:
            bad.append("avg_chars>1500")
        if bad:
            print("[bench] FAIL: " + ", ".join(bad))
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
