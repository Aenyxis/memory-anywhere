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
    data["next_id"] = 25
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
    # 实测盲区回归节点: 信号名(camelCase/snake_case/ALL_CAPS)、NTC/RT表、分压比、唤醒休眠、hex写入
    _node(data, "n-0014", "Chiller 出口冷媒温度故障信号", ["chiller", "refrig", "flt", "temp"],
          "CDD_FH_SNR_CHILLER_REF_FLT 对应出口冷媒温度传感器故障状态", parent="n-0012")
    _node(data, "n-0015", "电加热器冷却液温度故障上报", ["heater", "clnt", "temp", "flt"],
          "sensor_can_get_heater_temp_flt_sts 读取电加热回路冷却液故障位", parent="n-0012")
    _node(data, "n-0016", "PTC12 与 VBATT 开关唤醒休眠时序", ["PTC12", "VBATT_Switch", "唤醒", "休眠"],
          "休眠前必须关闭 VBATT_Switch 并确认 PTC12 负载电流归零", parent="n-0012")
    _node(data, "n-0017", "TMCU2.1 VCC2 5V 分压比校准", ["TMCU2.1", "VCC2", "分压比", "5V"],
          "硬件分压 ratio=1.455 导致 5V 采样偏高，需在标定表修正", parent="n-0012")
    _node(data, "n-0018", "热敏电阻 RT表 与 Vref 基准采样", ["RT表", "NTC", "Vref", "采样"],
          "NTC 换算改用实测 Vref 基准电压避免 5V 漂移误差", parent="n-0012")
    _node(data, "n-0019", "write_did 奇数长度 hex 字符串转字节", ["write_did", "hex", "字节", "奇数长度"],
          "UDS write_did 传入奇数长度 hex 字符串时需左补零再转换", parent="n-0012")
    _node(data, "n-0020", "hex_output_name 空值语义", ["hex_output_name", "空值", "构建"],
          "配置项 hex_output_name 为空字符串时回退默认工程名输出", parent="n-0012")
    _node(data, "n-0021", "485 Modbus 液冷机组远程升级协议", ["485", "Modbus", "液冷机组", "远程升级"],
          "RS485 远程升级分包超时需重试三次并校验 CRC16")
    _node(data, "n-0022", "BSW8 链接报找不到 Os_Link.ld", ["BSW8", "Os_Link.ld", "linker", "EB"],
          "EB tresos 生成路径未同步导致 build_fcide_1M 链接缺失 Os_Link.ld", parent="n-0012")
    _node(data, "n-0023", "EXV SPI 预驱通信全无排查", ["EXV", "SPI", "预驱"],
          "EXV 预驱芯片使能脚拉低导致 SPI 读回全 0xFF", parent="n-0012")
    _node(data, "n-0024", "电池进水口温度传感器标定", ["BATT_COOL_IN", "温度", "传感器"],
          "电池进水口温度通道接在 ADC_CH7 需核对原理图上拉电阻", parent="n-0012")
    T.add_assoc(data["nodes"], "n-0001", "n-0006", 1.0)
    T.add_assoc(data["nodes"], "n-0002", "n-0007", 1.0)
    T.add_assoc(data["nodes"], "n-0005", "n-0008", 1.0)
    T.add_assoc(data["nodes"], "n-0014", "n-0015", 1.0)
    return data


CASES = [
    ("docker cache", "n-0001"),
    ("godot headless", "n-0002"),
    ("windows acl", "n-0003"),
    ("oauth expiry", "n-0004"),
    ("mcp discover", "n-0005"),
    ("docker layer prune", "n-0006"),
    ("godot autoload", "n-0007"),
    ("mcp instructions", "n-0008"),
    ("email smtp failover", "n-0009"),
    ("AI 行为树", "n-0010"),
    ("阶段拆分行为树", "n-0010"),
    ("CAN 500ms", "n-0011"),
    ("CAN 故障 保持", "n-0011"),
    ("TMCU2.5 执行器", "n-0013"),
    ("TMCU2.5 工程", "n-0012"),
    ("TMCU2.5 工程 执行器 PWM", "n-0013"),
    ("执行器 PWM 开短路", "n-0013"),
    # 复合标识符 / 实测零命中回归
    ("CDD_FH_SNR_CHILLER_REF_FLT", "n-0014"),
    ("SnrCalChillerOutRefrigTFltSts", "n-0014"),
    ("chiller refrig flt", "n-0014"),
    ("sensor_can_get_heater_temp_flt_sts", "n-0015"),
    ("SnrCalClntTforEmCircFltSts", "n-0015"),
    ("heater temp flt", "n-0015"),
    ("PTC12 VBATT_Switch 唤醒休眠", "n-0016"),
    ("VBATT_Switch 休眠", "n-0016"),
    ("PTC12 唤醒", "n-0016"),
    ("TMCU2.1 VCC2 分压比 5V ratio 1.455", "n-0017"),
    ("VCC2 分压比", "n-0017"),
    ("RT表 NTC Vref", "n-0018"),
    ("NTC 实测 Vref 基准", "n-0018"),
    ("hex 字符串 奇数长度 write_did", "n-0019"),
    ("write_did 奇数长度", "n-0019"),
    ("hex_output_name 空值语义", "n-0020"),
    ("485 Modbus 液冷机组 远程升级", "n-0021"),
    ("RS485 CRC16 升级", "n-0021"),
    ("BSW8 linker Os_Link.ld EB", "n-0022"),
    ("build_fcide_1M Os_Link.ld", "n-0022"),
    ("EXV SPI 预驱", "n-0023"),
    ("BATT_COOL_IN 原理图", "n-0024"),
    # 中文标点混合切分
    ("PTC12、VBATT_Switch；唤醒", "n-0016"),
    ("TMCU2.1，VCC2，分压比", "n-0017"),
]

NEGATIVE_CASES = [
    ("ai", "n-0009"),
    ("build", "n-0009"),
    ("甲乙丙丁", "n-0010"),
    ("完全无关的量子力学公式", "n-0014"),
    ("xyz_nonexistent_signal_999", "n-0015"),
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
    over_four = 0
    mrr = chars = 0.0
    t0 = time.perf_counter()
    for _ in range(max(1, a.loops)):
        for q, expected in CASES:
            results, _weak = T.search_compact(data, root, T.parse_query(q), n_core=3, n_extra=1)
            if len(results) > 4:
                over_four += 1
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
    # 别名扩展回归: 临时 aliases.json 双向召回 "R-T表" -> "RT表" (n-0018), "电池进水口" -> "BATT_COOL_IN" (n-0024)
    import tempfile, shutil, json as _json
    alias_tmp = tempfile.mkdtemp(prefix="ma_bench_alias_")
    try:
        os.makedirs(os.path.join(alias_tmp, "memory"), exist_ok=True)
        with open(os.path.join(alias_tmp, "memory", "aliases.json"), "w", encoding="utf-8") as _af:
            _json.dump({"RT表": ["R-T表", "热敏电阻表"], "BATT_COOL_IN": ["电池进水口"]}, _af, ensure_ascii=False)
        _r_al1, _ = T.search_compact(data, alias_tmp, T.parse_query("R-T表"), n_core=3, n_extra=1)
        _r_al2, _ = T.search_compact(data, alias_tmp, T.parse_query("电池进水口"), n_core=3, n_extra=1)
        alias_ok = (any(n["id"] == "n-0018" for _, n, _ in _r_al1)
                    and any(n["id"] == "n-0024" for _, n, _ in _r_al2))
    finally:
        shutil.rmtree(alias_tmp, ignore_errors=True)
    # 自动父节点防误挂回归: 无关话题携带 -u 不得被盲目吸附到旧硬件节点
    _ap_unrel = T.suggest_parent(
        data, "长对话步进漏跑复盘", ["step", "漏跑", "复盘"],
        "提示词纪律与接力棒复盘", hint_ids=["n-0023"],
    )
    _ap_rel = T.suggest_parent(
        data, "EXV SPI 预驱上电时序", ["EXV", "SPI", "上电"],
        "EXV 预驱 SPI 初始化延时要求", hint_ids=["n-0023"],
    )
    autoparent_ok = (_ap_unrel == "root" and _ap_rel == "n-0023")
    if a.check and not (alias_ok and autoparent_ok and over_four == 0):
        print("[bench] FAIL: alias_ok=%s autoparent_ok=%s (unrel=%s rel=%s) over_four=%d"
              % (alias_ok, autoparent_ok, _ap_unrel, _ap_rel, over_four))
        return 1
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
