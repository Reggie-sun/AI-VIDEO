"""Codex operator for Toonflow 2.1.0. No Production, provider or generation calls."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import time

from scripts.toonflow_bridge import Bridge, locked
from scripts.toonflow_session import BridgeError, page_session, require, segment


def arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=Path.home() / "Applications/Toonflow-2.1.0",
                        help="Trusted local site installation with data/ and start.sh")
    parser.add_argument("--container", default="toonflow-local-210")
    parser.add_argument("--port", type=int, default=17890)
    parser.add_argument("--workspace", required=True, type=segment)
    parser.add_argument("--canvas", required=True, type=segment, help="Exact work canvas, e.g. 画布1.json")
    parser.add_argument("--start", action="store_true", help="Run the trusted installation launcher if needed")
    parser.add_argument("--enable-mcp", action="store_true", help="Enable MCP in this local instance (persists)")
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("inspect", help="Read the current saved canvas twice")
    read = actions.add_parser("read-text", help="Read one explicitly selected text output")
    read.add_argument("--expect", required=True)
    read.add_argument("--node", required=True)
    previs = actions.add_parser("previs", help="Stage one script on a new TrumanMap candidate canvas")
    source = previs.add_mutually_exclusive_group(required=True)
    source.add_argument("--plan", type=Path)
    source.add_argument("--script", type=Path, help="One UTF-8 scene with a cast line")
    source.add_argument("--node", help="Work canvas script text node")
    for flag in ("--unit", "--key", "--expect"):
        previs.add_argument(flag, required=True)
    previs.add_argument("--long-edge", type=int, choices=(1280, 1920), default=1280)
    previs.add_argument("--parent", help="Previous rehearsal key for a single camera change")
    previs.add_argument("--shot", type=int)
    previs.add_argument("--zoom", type=float)
    publish = actions.add_parser("review-board", help="Append a verified MP4 review to its own canvas")
    for flag in ("--unit", "--key", "--expect", "--packet-sha256"):
        publish.add_argument(flag, required=True)
    publish.add_argument("--screening", type=Path, required=True)
    publish.add_argument("--folder", type=Path, required=True)
    publish.add_argument("--source", type=Path, required=True)
    publish.add_argument("--resume", action="store_true", help="Reconcile a confirmed partial local review board")
    cut = actions.add_parser("cut-list", help="Resolve saved text choices to a pinned local edit list")
    cut.add_argument("--catalog", type=Path, required=True)
    cut.add_argument("--catalog-sha256", required=True)
    cut.add_argument("--key", required=True)
    cut.add_argument("--parent")
    cut.add_argument("--previous-catalog", type=Path)
    cut.add_argument("--expect", required=True)
    watch = actions.add_parser("watch", help="Refresh a dedicated page periodically. No automatic writes.")
    watch.add_argument("--interval", type=int, default=30)
    watch.add_argument("--cycles", type=int, default=0, help="0 for continuous observation")
    for name in ("propose", "takeover", "return"):
        action = actions.add_parser(name)
        action.add_argument("--unit", required=True, help="Stable shot or unit key")
        if name != "takeover":
            action.add_argument("--expect", required=True, help="Content digest from inspect")
        if name == "propose":
            action.add_argument("--key", required=True, help="Unique proposal revision ID")
            action.add_argument("--text", default=None, help="Plain text. Defaults to standard input.")
    args = parser.parse_args(argv)
    args.home = args.home.expanduser().resolve(strict=True)
    require(args.canvas.endswith(".json") and not args.canvas.startswith("AI候选-"), "请选择工作画布")
    if args.action == "propose" and args.text is None:
        args.text = sys.stdin.read(3001)
    if args.action == "watch":
        require(args.interval >= 5 and args.cycles >= 0, "监看间隔至少 5 秒")
    return args


def perform(args):
    # Re-bootstrap from a clean page on every observation. A background canvas may
    # otherwise keep a stale object graph after the user saves from another page.
    with locked(args.home) as directory:
        with page_session(args.home, args.container, args.port, args.workspace,
                          start=args.start, enable=args.enable_mcp) as client:
            bridge = Bridge(client, args.home, args.workspace, args.canvas, directory)
            if args.action in ("inspect", "watch"):
                return bridge.inspect()
            if args.action == "review-board":
                from scripts.toonflow_delivery import review_board
                return review_board(bridge, args)
            if args.action == "cut-list":
                from scripts.toonflow_edit import cut_list
                return cut_list(bridge, args)
            if args.action == "previs":
                from scripts.toonflow_previs import run_previs
                return run_previs(bridge, args)
            if args.action == "read-text":
                return bridge.read_text(args.node, args.expect)
            if args.action in ("takeover", "return"):
                return bridge.handoff(args.unit, getattr(args, "expect", None))
            return bridge.propose(args.key, args.text, args.expect, unit=args.unit)


def emit(value):
    print(json.dumps(value, ensure_ascii=False, allow_nan=False), flush=True)


def main(argv=None):
    os.umask(0o077)
    try:
        args = arguments(argv)
    except (BridgeError, OSError):
        emit({"error": "请核对安装目录、工作区与画布名称"})
        return 2
    watching = args.action == "watch"
    count = 0
    while True:
        try:
            emit({"ok": True, "result": perform(args)})
            outcome = 0
        except Exception as exc:
            # Keep remote text, page internals, paths, and MCP diagnostics private.
            reason = str(exc) if isinstance(exc, BridgeError) else type(exc).__name__
            emit({"ok": False, "error": reason, "action": args.action,
                  "hint": "请检查本机服务、MCP、工作区和候选记录，未自动重发写请求"})
            outcome = 1
        count += 1
        if not watching or (args.cycles and count >= args.cycles):
            return outcome
        # A manually disabled service must not be re-enabled by a reconnect loop.
        args.enable_mcp = False
        time.sleep(args.interval)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)
