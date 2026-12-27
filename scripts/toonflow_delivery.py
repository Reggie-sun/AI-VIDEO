"""Return media evidence to a new review-only canvas. Never adopt a clip."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import time

from scripts.toonflow_bridge import candidates, details, digest, inventory, local_hash, pages, snapshot, text_of
from scripts.toonflow_media import picture, source_file
from scripts.toonflow_session import BridgeError, require, segment


def review_inputs(folder, packet_hash, source):
    manifest = folder / "review.json"
    require(not manifest.is_symlink() and manifest.stat().st_size <= 1024 * 1024, "审片记录无效")
    raw = manifest.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == packet_hash, "审片记录版本变化")
    packet = json.loads(raw)
    require(packet["schema"] == "toonflow-review/1", "审片格式不支持")
    first, last = packet["source"], packet["review"]
    paths = {"source": source, "review": folder / "review.mp4"}
    for name, path in paths.items():
        entry = packet[name]
        require(entry["tool"] == "video-analysis.video_analyze" and
                entry["final_acceptance"] == "NOT_EVALUATED", "缺少原件检查或混入验收声明")
        require(path.stat().st_size <= 100 * 1024**2, "视频节点单文件不能超过 100 MiB")
        source_file(path, entry["sha256"])
        require(picture(path) == entry["picture"], "画面版本不符")
    if packet["change"] is None:
        require(first == last, "无修订时必须使用原片")
        paths.pop("source")
    else:
        require(first["picture"] == last["picture"] and last.get("one_attack_near_cue") is True
                and first["cue"] == last["cue"] and first["sha256"] != last["sha256"],
                "修订缺少画面一致性或触点复核")
    return packet, paths


def card(packet, unit):
    video = packet["review"]["video"]
    lines = [f"# {unit} · 待审看", f"{video['width']} × {video['height']} · {float(video['duration']):.2f} 秒"]
    if packet["change"]:
        for key, label in (("source", "原片"), ("review", "修订")):
            times = "、".join(f"{v['time']:.2f}" for v in packet[key]["attacks"])
            lines.append(f"**{label}**　窗口内冲击峰 {times} 秒")
        lo, hi = packet["change"]["window"]
        lines.extend([f"局部拟音 {lo:.2f}–{hi:.2f} 秒，整体增益 {packet['change']['level_db']:+g} dB。",
                      "画面压缩数据与时间戳一致。"])
    lines.append("请原速听看。技术检查不代表创作验收。")
    return "\n\n".join(lines)


def verify_nodes(bridge, record):
    client, canvas = bridge.client, record["canvas"]
    ids = [node["id"] for node in record["nodes"]]
    require(len(ids) == len(set(ids)) == record["count"]
            and [node["kind"] for node in record["nodes"]] in (
                ["source", "review", "note"], ["review", "note"]) and
            {n["id"] for n in candidates(client, canvas)} == set(ids), "审片节点集合变化")
    rows = {n["id"]: n for n in details(client, canvas, ids)}
    for entry in record["nodes"]:
        row = rows[entry["id"]]
        require(row["label"] == entry["label"], "用户已修改审片节点")
        if entry["kind"] == "note":
            require(digest(text_of(row)) == entry["hash"], "审片说明变化")
        else:
            output = row["outputs"]["video"]["value"]
            path = f"assets/{entry['id']}/{entry['hash']}.mp4"
            require(row["type"] == "remote-videoNode" and output["url"] == path
                    and output["mimeType"] == "video/mp4"
                    and local_hash(bridge.workspace, path) == entry["hash"], "视频回读与原件不同")


def wait_empty(client, canvas, node, video):
    tool = "node:setVideo" if video else "node:setText"
    for _ in range(35):
        result = pages(client, canvas, "getNodeTools", "nodeTools", nodeIds=[node], names=[tool])
        if any(t["nodeId"] == node and t["name"] == tool for t in result):
            item, = details(client, canvas, [node])
            value = item["outputs"].get("video", {}).get("value") if video else text_of(item)
            require(value in (None, ""), "审片节点已有内容")
            return
        time.sleep(.12)
    raise BridgeError("审片节点未就绪")


def stage_media(workspace, node_id, source, expected):
    """Copy exclusively into an owned node's local asset directory. No canvas JSON writes."""
    require(re.fullmatch(r"[a-f0-9-]{36}", node_id) and re.fullmatch(r"[0-9a-f]{64}", expected),
            "本机素材目标无效")
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY
    fd = os.open(workspace, flags)
    name = expected + ".mp4"
    try:
        for part in ("assets", node_id):
            try:
                os.mkdir(part, mode=0o700, dir_fd=fd)
            except FileExistsError:
                pass
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        payload = source.read_bytes()
        require(0 < len(payload) <= 100 * 1024**2 and hashlib.sha256(payload).hexdigest() == expected,
                "源文件变化")
        try:
            out = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
        except FileExistsError:
            pass  # Reconcile only by reading the existing bytes below.
        else:
            with os.fdopen(out, "wb") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.fsync(fd)
    finally:
        os.close(fd)
    require(local_hash(workspace, f"assets/{node_id}/{name}") == expected, "本地回传文件不匹配")


def reconcile(bridge, entry):
    """No inference from label alone. An unacknowledged add always stops."""
    client, canvas = bridge.client, entry["canvas"]
    require(entry["phase"] == "initializing" and entry["nodes"], "未确认新增结果，停止重放")
    require(canvas.startswith("AI候选-审片-"), "审看片画布不匹配")
    client.state(write_canvas=canvas)
    previous = entry["nodes"]
    require({r['id'] for r in candidates(client, canvas)} == {r['id'] for r in previous},
            "画布节点已变化")
    for item in previous:
        obj, = details(client, canvas, [item["id"]])
        require(obj["label"] == item["label"], "节点名称变化")
        if item["kind"] == "note":
            require(digest(text_of(obj)) == item["hash"], "文档已修改或未确认")
        else:
            require(obj["type"] == "remote-videoNode", "节点已替换")
            video = obj["outputs"].get("video", {}).get("value")
            if not video:
                require(item is previous[-1] and video in (None, ""), "已写节点被清空")
                return len(previous)-1
            path = f"assets/{item['id']}/{item['hash']}.mp4"
            require(video["url"] == path and local_hash(bridge.workspace, path) == item["hash"],
                    "素材已变化")
    return len(previous)


def review_board(bridge, args):
    unit, key = segment(args.unit), segment(args.key)
    require(re.fullmatch("[A-Za-z0-9_-]{1,52}", key) and len(unit) <= 52, "审片标识无效")
    require(unit not in bridge.state.get("held", {}), "请先归还接管单元")
    def check():
        require(snapshot(bridge.client, bridge.canvas, bridge.workspace)["content"] == args.expect,
                "工作画布版本不一致")

    check()
    packet, paths = review_inputs(Path(os.path.abspath(args.folder)), args.packet_sha256, args.source)
    from scripts.toonflow_screening import verify_for_board
    verify_for_board(args.screening, packet["review"]["sha256"])
    note = card(packet, unit)
    client = bridge.client
    identity = digest([bridge.identity, key, unit, args.expect, args.packet_sha256])
    canvas = f"AI候选-审片-{identity[:16]}.json"
    ledger = bridge.state.setdefault("reviews", {})
    first = 0
    resuming = key in ledger
    if resuming:
        entry = ledger[key]
        require(entry["identity"] == identity and entry["canvas"] == canvas, "该审片编号已绑定其他版本")
        if entry["phase"] == "verified" or len(entry["nodes"]) == entry["count"]:
            verify_nodes(bridge, entry)
            check()
            bridge._stage(entry, "verified")
            return {"action": "replay", "canvas": canvas}
        require(args.resume, "回传中断，核对后才可显式恢复")
        first = reconcile(bridge, entry)
        client.review_boards.add(canvas)
    else:
        require(not args.resume, "无对应的回传记录")
        require(canvas not in inventory(client, bridge.canvas), "目标画布已存在，停止追加")
        entry = ledger[key] = dict(identity=identity, canvas=canvas, unit=unit, packet=args.packet_sha256,
                                   base=args.expect, nodes=[], count=len(paths)+1)
        bridge._stage(entry, "creating")
        client.new_review(canvas)
    for i, kind in enumerate([*paths, "note"]):
        if i < first:
            continue
        video = kind != "note"
        title = {"source": "原片", "review": "修订版" if packet["change"] else "审看片", "note": "审片说明"}[kind]
        label = f"{unit} · {title}"
        check()
        existing = i < len(entry["nodes"])
        if existing:
            old = entry["nodes"][i]
            require(video and old["kind"] == kind and old["label"] == label
                    and old["hash"] == packet[kind]["sha256"], "中断节点不匹配")
            nid = old["id"]
            client.video_nodes.add((canvas, nid))
        else:
            bridge._stage(entry, "adding", next_kind=kind)
            nid = client.add_review_node(canvas, label, 80+i*650, video=video)
        h = packet[kind]["sha256"] if video else digest(note)
        if not existing:
            entry["nodes"].append(dict(id=nid, label=label, kind=kind, hash=h))
        bridge._stage(entry, "initializing")
        wait_empty(client, canvas, nid, video)
        if video:
            stage_media(bridge.workspace, nid, paths[kind], h)
            wait_empty(client, canvas, nid, True)
            client.initialize_video(canvas, nid, h)
        else:
            client.initialize_text(canvas, nid, note)
    verify_nodes(bridge, entry)
    check()
    bridge._stage(entry, "verified")
    return {"action": "recovered" if resuming else "created", "canvas": canvas, "nodes": entry["count"]}
