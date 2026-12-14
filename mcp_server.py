#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Memory Anywhere MCP Server（零第三方依赖 · 纯标准库 stdio JSON-RPC 2.0）

让所有支持 MCP 的 AI 客户端（Claude Desktop / Antigravity / Cursor / Codex /
Gemini CLI / Windsurf / Cline / ZCode 等）无需 shell 权限也能共用同一棵指针记忆树。

用法:
  python mcp_server.py                        # 默认读写脚本所在目录的 memory/tree.json
  python mcp_server.py --root ~/.memory-tree  # 指定记忆树根目录（也支持环境变量 MEMORY_ANYWHERE_ROOT / GEN5_ROOT）
  python mcp_server.py --self-check           # 端到端 stdio 协议自检
"""

import argparse
import contextlib
import io
import json
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import step as S
import tree as T

SERVER_INFO = {"name": "memory-anywhere", "version": "1.1.0"}
DEFAULT_PROTOCOL = "2024-11-05"


def build_tools(lang="auto"):
    lg = T.resolve_lang(lang)
    return [
        {
            "name": "memory_step",
            "description": T.tr(
                lg,
                "跨客户端指针记忆步进器（一步完成存档与检索）。开场/切题传 query；得出跨项目可复用结论（非进度/流水账）传 note/refs/used 存档（n-xxxx +... 追加，n-xxxx 新结论替换）；后续原样带回 baton。",
                "Cross-client pointer memory stepper (commit and recall in one call). Pass query to start/switch topics; pass note/refs/used for reusable takeaways (no progress/logs; 'n-xxxx +...' appends, 'n-xxxx new' replaces); pass back baton verbatim.",
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": T.tr(lg, "检索关键词，逗号或空格分隔（如 'Godot,报错,打包'）；省略表示仅写入",
                                            "Recall keywords, comma or space separated (e.g. 'docker build cache'); omit to commit only"),
                    },
                    "note": {
                        "type": "string",
                        "description": T.tr(lg, "新增 '标题：1-2句结论 [词1,词2]'，或更新 'n-xxxx 新结论' / 'n-xxxx 补充：...'",
                                            "Add 'Title: 1-2 sentence takeaway [kw1,kw2]' or update 'n-xxxx new' / 'n-xxxx +extra'"),
                    },
                    "refs": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": T.tr(lg, "关联的本地文件路径或 URL（配合 note 挂接指针）",
                                            "Related local file paths or URLs attached with note"),
                    },
                    "used": {
                        "type": "string",
                        "description": T.tr(lg, "本轮真正帮助了决策的旧节点 ID，逗号分隔（如 'n-0001,n-0004'）",
                                            "Comma-separated node IDs that actually helped this step (e.g. 'n-0001,n-0004')"),
                    },
                    "parent": {
                        "type": "string",
                        "description": T.tr(lg, "可选：手动指定挂载父节点 ID（配合 note；更新旧节点时即挪位），不传则自动挂载",
                                            "Optional explicit parent node ID (with note; reparents when updating)"),
                    },
                    "baton": {
                        "type": "string",
                        "description": T.tr(lg, "可选：原样传回上次返回的 baton（如 's1.1k9f.a4c2'）；新窗口首次检索省略",
                                            "Optional: pass back the exact baton from the previous reply (e.g. 's1.1k9f.a4c2'); omit on fresh start"),
                    },
                },
            },
            "annotations": {
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": False,
            },
        },
        {
            "name": "memory_show",
            "description": T.tr(
                lg,
                "查看单个记忆节点的完整详情（摘要、关键词、全部 refs 指针路径、联想边与热分）。",
                "Show full details of a single memory node (summary, keywords, all refs, associations, and heat).",
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "description": T.tr(lg, "节点 ID，如 'n-0001'", "Node ID, e.g. 'n-0001'")},
                },
                "required": ["id"],
            },
            "annotations": {
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        },
        {
            "name": "memory_view",
            "description": T.tr(
                lg,
                "查看记忆树全局树冠工作台（mode='view'）或运行只读完整性体检（mode='check'）。",
                "View the memory tree canopy dashboard (mode='view') or run a read-only integrity check (mode='check').",
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "mode": {
                        "type": "string",
                        "enum": ["view", "check"],
                        "description": T.tr(lg, "'view' 显示树冠与热榜（默认），'check' 运行只读体检",
                                            "'view' shows canopy & hot list (default); 'check' runs read-only health check"),
                    },
                    "depth": {
                        "type": "integer",
                        "description": T.tr(lg, "mode='view' 时的展开深度（默认 2）", "Expansion depth for mode='view' (default 2)"),
                    },
                },
            },
            "annotations": {
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        },
    ]


TOOLS = build_tools(T.DEFAULT_LANG)


def _normalize_refs(val):
    if not val:
        return []
    if isinstance(val, str):
        return [val]
    if isinstance(val, list):
        return [str(x) for x in val if x is not None]
    return [str(val)]


def _normalize_used(val):
    if not val:
        return ""
    if isinstance(val, list):
        return ",".join(str(x).strip() for x in val if x is not None)
    return str(val)


def _call_tool(name, args, default_root, lang="auto", session=None):
    sess = session if isinstance(session, dict) else {}
    fb = sess.get("lang") or ""
    lg_err = T.resolve_lang(lang, fallback=fb)
    if not isinstance(args, dict):
        return T.tr(lg_err, "参数必须为 JSON 对象", "Arguments must be a JSON object"), True
    root = default_root
    buf = io.StringIO()
    rc = 0
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            if name == "memory_step":
                q_s = str(args.get("query") or "")
                n_s = str(args.get("note") or "")
                det = T.detect_text_lang((q_s + " " + n_s).strip())
                if det:
                    sess["lang"] = det
                    fb = det
                rc = S.run_step(
                    root,
                    q=q_s,
                    note=n_s,
                    refs=_normalize_refs(args.get("refs")),
                    used=_normalize_used(args.get("used")),
                    parent=str(args.get("parent") or ""),
                    lang=lang,
                    fallback_lang=fb,
                    baton=str(args.get("baton") or ""),
                    style="mcp",
                )
            elif name == "memory_show":
                nid = str(args.get("id") or "").strip()
                if not nid:
                    return T.tr(lg_err, "缺少必填参数: id", "Missing required parameter: id"), True
                eff = lang if lang in ("zh", "en") else (fb or lang)
                rc = T.cmd_show(argparse.Namespace(root=root, id=nid, lang=eff))
            elif name == "memory_view":
                mode = str(args.get("mode") or "view").strip().lower()
                eff = lang if lang in ("zh", "en") else (fb or lang)
                if mode == "view":
                    depth = max(1, min(6, int(args.get("depth") or 2)))
                    rc = T.cmd_view(argparse.Namespace(root=root, depth=depth, max_bytes=3600, lang=eff))
                elif mode == "check":
                    rc = S.run_health_check(root, lang=lang, fallback_lang=fb)
                else:
                    return T.tr(lg_err, "不支持的 mode: %s（仅支持 view / check）", "Unsupported mode: %s (expected view or check)") % mode, True
            else:
                return T.tr(lg_err, "未知工具: %s", "Unknown tool: %s") % name, True
    except Exception as e:
        return T.tr(lg_err, "执行失败: %s", "Execution failed: %s") % e, True

    out = buf.getvalue().strip()
    return out or T.tr(lg_err, "(无输出)", "(no output)"), (rc != 0)


def _read_message(stream):
    """兼容标准 MCP NDJSON（每行一条 JSON）与旧版 Content-Length 帧。"""
    while True:
        line = stream.readline()
        if not line:
            return None, None
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.lower().startswith(b"content-length:"):
            try:
                length = int(stripped.split(b":", 1)[1].strip())
            except ValueError:
                return "", "lsp"
            while True:
                hdr = stream.readline()
                if not hdr or hdr in (b"\r\n", b"\n"):
                    break
            body = stream.read(length)
            return body.decode("utf-8", "replace"), "lsp"
        return stripped.decode("utf-8", "replace"), "jsonl"


def _write_message(stream, obj, mode):
    payload = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if mode == "lsp":
        stream.write(("Content-Length: %d\r\n\r\n" % len(payload)).encode("ascii") + payload)
    else:
        stream.write(payload + b"\n")
    stream.flush()


def _error_resp(req_id, code, message):
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _handle_request(msg, default_root, lang="auto", session=None):
    if not isinstance(msg, dict):
        return _error_resp(None, -32600, "Invalid Request")
    # Notifications (no id) must not receive a response
    if "id" not in msg:
        return None
    req_id = msg.get("id")
    method = msg.get("method")
    params = msg.get("params") or {}

    if method == "initialize":
        proto = params.get("protocolVersion") or DEFAULT_PROTOCOL
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": proto,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": build_tools(lang)}}
    if method == "tools/call":
        name = params.get("name") or ""
        arguments = params.get("arguments") or {}
        text, is_err = _call_tool(name, arguments, default_root, lang=lang, session=session)
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {"content": [{"type": "text", "text": text}], "isError": is_err},
        }
    return _error_resp(req_id, -32601, "Method not found: %s" % method)


def serve(default_root, lang="auto"):
    in_stream = sys.stdin.buffer
    out_stream = sys.stdout.buffer
    session = {"lang": ""}
    while True:
        raw, mode = _read_message(in_stream)
        if raw is None:
            break
        try:
            msg = json.loads(raw)
        except Exception as e:
            _write_message(out_stream, _error_resp(None, -32700, "Parse error: %s" % e), mode)
            continue
        resp = _handle_request(msg, default_root, lang=lang, session=session)
        if resp is not None:
            _write_message(out_stream, resp, mode)
    return 0


def self_check():
    import shutil
    import subprocess

    tmp = T.mk_temp_dir("memanywhere_mcp_")
    try:
        def chk(cond, msg):
            if not cond:
                raise AssertionError(msg)

        # 1. 标准 NDJSON 端到端协议测试
        proc = subprocess.Popen(
            [sys.executable, "-B", os.path.abspath(__file__), "--root", tmp],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        def rpc(obj):
            proc.stdin.write((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
            proc.stdin.flush()
            if "id" not in obj:
                return None
            line = proc.stdout.readline()
            chk(bool(line), "server closed before response for %s" % obj.get("method"))
            return json.loads(line.decode("utf-8"))

        r = rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})
        chk(r["result"]["protocolVersion"] == "2025-03-26", "initialize protocol mismatch")
        chk(r["result"]["serverInfo"]["name"] == "memory-anywhere"
            and r["result"]["serverInfo"]["version"] == SERVER_INFO["version"], "serverInfo mismatch")

        rpc({"jsonrpc": "2.0", "method": "notifications/initialized"})

        r = rpc({"jsonrpc": "2.0", "id": 2, "method": "ping"})
        chk(r["result"] == {}, "ping failed")

        r = rpc({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
        names = [t["name"] for t in r["result"]["tools"]]
        chk(names == ["memory_step", "memory_show", "memory_view"], "tools/list mismatch: %s" % names)
        chk(all("root" not in t["inputSchema"]["properties"] for t in r["result"]["tools"]), "root param must not be exposed")
        by_name = {t["name"]: t for t in r["result"]["tools"]}
        chk(by_name["memory_show"]["annotations"]["readOnlyHint"] is True
            and by_name["memory_view"]["annotations"]["readOnlyHint"] is True
            and by_name["memory_step"]["annotations"]["destructiveHint"] is False, "tool annotations mismatch")

        # 尝试在工具参数中注入 root（必须被忽略）以及宿主注入字段 toolSummary（不得触发报错）
        evil_dir = os.path.join(tmp, "evil_root")
        r = rpc({
            "jsonrpc": "2.0", "id": 4, "method": "tools/call",
            "params": {
                "name": "memory_step",
                "arguments": {
                    "note": "MCP协议铁律：stdio输出严禁print污染stdout",
                    "refs": ["mcp_server.py"],
                    "query": "MCP,stdout",
                    "root": evil_dir,
                    "toolSummary": "Host-injected eager summary",
                },
            },
        })
        txt = r["result"]["content"][0]["text"]
        chk(not r["result"]["isError"], "memory_step add failed: %s" % txt)
        chk("已存 n-0001" in txt and "memory_step(" in txt and 'parent="<id>"' in txt, "unexpected step output: %s" % txt)
        chk(not os.path.exists(evil_dir), "injected root parameter must be ignored")

        # memory_step 追加更新 + used 加分
        r = rpc({
            "jsonrpc": "2.0", "id": 5, "method": "tools/call",
            "params": {
                "name": "memory_step",
                "arguments": {"note": "n-0001 补充：Windows须用UTF-8二进制流", "used": "n-0001"},
            },
        })
        txt = r["result"]["content"][0]["text"]
        chk(not r["result"]["isError"] and "已更新 n-0001" in txt and "下一步:" in txt and "memory_step(" in txt
            and "校准:" in txt and 'baton="s1.' in txt and "换新窗口" not in txt,
            "append update failed: %s" % txt)
        # 仅传 refs 不传 note 时应使用 MCP 参数名提示
        r_ref = rpc({"jsonrpc": "2.0", "id": 501, "method": "tools/call",
                     "params": {"name": "memory_step", "arguments": {"refs": ["a.py"]}}})
        chk(not r_ref["result"]["isError"] and "忽略 refs" in r_ref["result"]["content"][0]["text"],
            "mcp refs warning style failed: %s" % r_ref["result"]["content"][0]["text"])
        import re as _re
        m_bat = _re.search(r'baton="(s1\.[^"]+)"', txt)
        chk(bool(m_bat), "missing baton in mcp output: %s" % txt)
        b_mcp = m_bat.group(1)

        # memory_step 带合法 baton 正常递增为 s2（无规则校准）
        r = rpc({
            "jsonrpc": "2.0", "id": 50, "method": "tools/call",
            "params": {
                "name": "memory_step",
                "arguments": {"query": "stdio", "baton": b_mcp},
            },
        })
        txt_b2 = r["result"]["content"][0]["text"]
        chk(not r["result"]["isError"] and "校准:" not in txt_b2 and 'baton="s2.' in txt_b2,
            "valid baton relay failed: %s" % txt_b2)

        # memory_step parent 指定挂载点
        r = rpc({
            "jsonrpc": "2.0", "id": 51, "method": "tools/call",
            "params": {
                "name": "memory_step",
                "arguments": {"note": "MCP子节点：验证parent参数生效", "parent": "n-0001"},
            },
        })
        txt = r["result"]["content"][0]["text"]
        chk(not r["result"]["isError"] and "已存 n-0002" in txt and "父:n-0001" in txt, "parent add failed: %s" % txt)

        # memory_show 验证追加与 refs
        r = rpc({"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "memory_show", "arguments": {"id": "n-0001"}}})
        txt = r["result"]["content"][0]["text"]
        chk("print污染stdout" in txt and "UTF-8二进制流" in txt and "mcp_server.py" in txt, "memory_show mismatch: %s" % txt)

        # memory_view (view + check)
        r = rpc({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "memory_view", "arguments": {"mode": "view"}}})
        chk(not r["result"]["isError"] and "树冠工作台" in r["result"]["content"][0]["text"], "memory_view failed")
        r = rpc({"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "memory_view", "arguments": {"mode": "check"}}})
        chk(not r["result"]["isError"] and "结论: 绿" in r["result"]["content"][0]["text"], "memory_view check failed")

        # 自动跟随英文对话 + 会话记忆保持英文到 memory_view
        r = rpc({
            "jsonrpc": "2.0", "id": 81, "method": "tools/call",
            "params": {"name": "memory_step", "arguments": {"query": "docker cache", "note": "Docker build: prune stale layers"}},
        })
        txt_en = r["result"]["content"][0]["text"]
        chk(not r["result"]["isError"] and "Saved n-" in txt_en and "Recall:" in txt_en and "Next:" in txt_en and "memory_step(" in txt_en, "auto en failed: %s" % txt_en)
        r = rpc({"jsonrpc": "2.0", "id": 82, "method": "tools/call", "params": {"name": "memory_view", "arguments": {"mode": "check"}}})
        chk(not r["result"]["isError"] and "Status: GREEN" in r["result"]["content"][0]["text"], "session en follow failed")

        # 未知工具应返回 isError=True 而不崩溃
        r = rpc({"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "no_such_tool", "arguments": {}}})
        chk(r["result"]["isError"] is True, "unknown tool should set isError")

        proc.stdin.close()
        rc = proc.wait(timeout=5)
        err_out = proc.stderr.read().decode("utf-8", "replace")
        chk(rc == 0, "server exited %d: %s" % (rc, err_out))

        # 2. Content-Length 帧兼容性 + 显式 --lang en 工具描述测试
        proc2 = subprocess.Popen(
            [sys.executable, "-B", os.path.abspath(__file__), "--root", tmp, "--lang", "en"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        req1 = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}).encode("utf-8")
        req2 = json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}).encode("utf-8")
        proc2.stdin.write(("Content-Length: %d\r\n\r\n" % len(req1)).encode("ascii") + req1)
        proc2.stdin.write(("Content-Length: %d\r\n\r\n" % len(req2)).encode("ascii") + req2)
        proc2.stdin.flush()
        proc2.stdin.close()
        raw_out = proc2.stdout.read().decode("utf-8")
        chk(raw_out.startswith("Content-Length:") and '"result":{}' in raw_out and "Cross-client pointer memory stepper" in raw_out,
            "LSP framing / --lang en failed: %s" % raw_out)
        chk(proc2.wait(timeout=5) == 0, "proc2 exit != 0")

        print("[mcp_server.py self-check] OK")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    p = argparse.ArgumentParser(prog="mcp_server.py", description="Memory Anywhere zero-dependency stdio MCP server")
    p.add_argument("--root", default=os.environ.get("MEMORY_ANYWHERE_ROOT") or os.environ.get("GEN5_ROOT") or SCRIPT_DIR, help="Memory tree data root directory")
    p.add_argument("--lang", default=T.DEFAULT_LANG, choices=T.VALID_LANGS, help="Output language: auto (follow chat), zh, or en")
    p.add_argument("--self-check", action="store_true", help="Run end-to-end stdio MCP self-check")
    a = p.parse_args()
    if a.self_check:
        return self_check()
    return serve(os.path.abspath(a.root), lang=a.lang)


if __name__ == "__main__":
    sys.exit(main())
