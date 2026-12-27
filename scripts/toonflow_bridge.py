"""Read stable Toonflow projections and append versioned, non-production text proposals."""

from __future__ import annotations

from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import time
import uuid

from scripts.toonflow_session import BridgeError, require, segment


def digest(value):
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False).encode()
    return hashlib.sha256(data).hexdigest()


def pages(client, canvas, method, key, **args):
    rows, cursors = [], set()
    for _ in range(1000):
        reply = client.read(canvas, method, **args)
        items = reply[key]
        require(isinstance(items, list), "画布返回了无效列表")
        rows.extend(items)
        if reply["hasMore"] is False:
            return rows
        cursor = reply.get("nextCursor")
        require(isinstance(cursor, str) and cursor and cursor not in cursors, "画布分页不完整")
        cursors.add(cursor)
        args["cursor"] = cursor
    raise BridgeError("画布超过分页上限")


def inventory(client, canvas):
    result = pages(client, canvas, "getCanvas", "canvases", include=["canvases"])
    ids = [item["id"] for item in result]
    require(len(set(ids)) == len(ids) and canvas in ids, "工作画布缺失或重复")
    return sorted(ids)


def details(client, canvas, ids):
    fields = ["type", "label", "position", "data", "outputs"]
    entries = pages(client, canvas, "getCanvasNodes", "nodes", nodeIds=ids, fields=fields)
    require(len(entries) == len(ids) and {n["id"] for n in entries} == set(ids)
            and all(n.get("truncated") == [] for n in entries), "节点详情不完整或已截断")
    return entries


def local_hash(root, relative, *, sink=None):
    """Hash referenced, saved bytes without following links outside the workspace."""
    parts = Path(relative).parts
    require(len(parts) >= 2 and parts[0] == "assets" and ".." not in parts, "无效的本地素材路径")
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for idx, part in enumerate(parts):
            flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
            child = os.open(part, flags | (os.O_DIRECTORY if idx < len(parts)-1 else 0), dir_fd=fd)
            os.close(fd)
            fd = child
        old = os.fstat(fd)
        require(stat.S_ISREG(old.st_mode) and old.st_size <= 512 * 1024**2, "引用文件类型或大小不支持")
        h = hashlib.sha256()
        while chunk := os.read(fd, 2**20):
            h.update(chunk)
            if sink is not None:
                sink.write(chunk)
        new = os.fstat(fd)
        require((old.st_size, old.st_mtime_ns) == (new.st_size, new.st_mtime_ns), "读取期间素材已变动")
        return h.hexdigest()
    finally:
        os.close(fd)


def _snapshot(client, canvas, workspace):
    overview = client.read(canvas, "getCanvas")
    rows = pages(client, canvas, "findCanvasNodes", "nodes", limit=100)
    ids = sorted(r["id"] for r in rows)
    edges = pages(client, canvas, "getCanvasEdges", "edges", limit=100)
    require(len(ids) == len(set(ids)) == overview["nodeCount"]
            and len(edges) == len({e["id"] for e in edges}) == overview["edgeCount"],
            "画布对象计数不匹配")
    nodes, positions = {}, {}
    for offset in range(0, len(ids), 12):
        for n in details(client, canvas, ids[offset:offset+12]):
            data = n["data"]
            sources = {}
            if n["type"] == "remote-trumanMap" and data.get("trumanMapPath"):
                sources["scene"] = local_hash(workspace, data["trumanMapPath"])
            if n["type"] == "remote-textNode" and data.get("textPath"):
                sources["text"] = local_hash(workspace, data["textPath"])
                require(sources["text"] == hashlib.sha256(text_of(n).encode()).hexdigest(),
                        "已保存文本与页面不同，请重新加载")
            # Hash local media references in output values. Never fetch remote URLs.
            for port, output in n["outputs"].items():
                value = output.get("value") if isinstance(output, dict) else None
                url = value.get("url") if isinstance(value, dict) else None
                if isinstance(url, str) and url.startswith("assets/"):
                    sources[port] = local_hash(workspace, url)
            nodes[n["id"]] = dict(type=n["type"], label=n["label"],
                                   content=digest([n["type"], n["label"], data, n["outputs"], sources]),
                                   sources=sources)
            positions[n["id"]] = n["position"]
    graph = digest(sorted(edges, key=lambda e: e["id"]))
    return dict(canvas=canvas, nodes=nodes, edge_count=len(edges), edges=graph,
                content=digest([client.directory, canvas, nodes, graph]), layout=digest(positions))


def snapshot(client, canvas, workspace):
    segment(canvas)
    require(canvas.endswith(".json") and not canvas.startswith("AI候选-"), "请选择工作画布 JSON")
    first = _snapshot(client, canvas, workspace)
    second = _snapshot(client, canvas, workspace)
    require(first == second, "读取期间画布变化，停止写入")
    return second


def changes(old, new):
    if old is None:
        return {"kind": "initial"}
    changed = sorted(k for k in old["nodes"].keys() | new["nodes"].keys()
                     if old["nodes"].get(k) != new["nodes"].get(k))
    kind = "content" if new["content"] != old["content"] else (
        "layout" if old["layout"] != new["layout"] else "unchanged")
    return dict(kind=kind, changed_nodes=changed, edges_changed=old["edges"] != new["edges"])


def save(path, value):
    tmp = path.with_name(uuid.uuid4().hex + ".tmp")
    with tmp.open("x", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, allow_nan=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


@contextmanager
def locked(home):
    directory = home / ".ai-video"
    directory.mkdir(mode=0o700, exist_ok=True)
    require(not directory.is_symlink() and directory.stat().st_uid == os.getuid()
            and directory.stat().st_mode & 0o077 == 0, "本地连接记录目录权限无效")
    lock = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise BridgeError("该实例正在处理其他请求") from None
        yield directory
    finally:
        os.close(lock)


def text_of(n):
    require(n["type"] == "remote-textNode", "候选类型变化")
    output = n["outputs"]["text"]
    require(output["dataType"] == "STRING" and isinstance(output["value"], str), "候选正文无法读取")
    return output["value"]


def candidates(client, canvas):
    items = pages(client, canvas, "findCanvasNodes", "nodes", limit=100)
    meta = client.read(canvas, "getCanvas")
    require(len(items) == len({r["id"] for r in items}) == meta["nodeCount"], "候选清单不完整")
    return items


class Bridge:
    def __init__(self, client, home, workspace, canvas, directory):
        self.client = client
        self.workspace = home / "data/workspaces" / segment(workspace)
        self.canvas = segment(canvas)
        self.identity = digest([client.directory, canvas])
        self.path = directory / (self.identity + ".json")
        self.state = json.loads(self.path.read_text()) if self.path.exists() else {"entries": {}}
        self.candidate = "AI候选-" + self.identity[:16] + ".json"

    def inspect(self):
        recent = snapshot(self.client, self.canvas, self.workspace)
        delta = changes(self.state.get("last"), recent)
        statuses = {}
        for key, record in self.state["entries"].items():
            statuses[key] = record["phase"]
            if record["phase"] == "verified":
                try:
                    self._verify(record)
                except BridgeError:
                    statuses[key] = "needs_review"
        self.state["last"] = recent
        save(self.path, self.state)
        return dict(snapshot=recent, delta=delta, candidate=self.candidate,
                    held=sorted(self.state.get("held", {})),
                    proposals=statuses,
                    cuts={key: {"current": item["base"] == recent["content"],
                                "changed": item["changed"]}
                          for key, item in self.state.get("cuts", {}).items()},
                    reviews={k: v["phase"] for k, v in self.state.get("reviews", {}).items()},
                    rehearsals={key: record["phase"]
                                for key, record in self.state.get("previs", {}).items()})

    def read_text(self, node, expected):
        current = snapshot(self.client, self.canvas, self.workspace)
        require(current["content"] == expected and node in current["nodes"], "工作版本或节点不匹配")
        obj, = details(self.client, self.canvas, [node])
        text = text_of(obj)
        sources = current["nodes"][node]["sources"]
        require(digest([obj["type"], obj["label"], obj["data"], obj["outputs"], sources])
                == current["nodes"][node]["content"], "读取时正文发生变化")
        return {"node": node, "untrusted_text": text, "base": expected}

    def _stage(self, entry, phase, **extra):
        entry.update(phase=phase, **extra)
        save(self.path, self.state)

    def _verify(self, entry):
        items = candidates(self.client, self.candidate)
        matches = [n for n in items if n["label"] == entry["label"]]
        require(len(matches) == 1 and matches[0]["id"] == entry.get("node"),
                "候选已变化或回执缺失，请人工核对，未重复创建")
        n, = details(self.client, self.candidate, [entry["node"]])
        require(n["label"] == entry["label"] and digest(text_of(n)) == entry["text_hash"],
                "候选正文已被修改或未完整写入，保留现场")
        return entry["node"]

    def handoff(self, unit, expected):
        segment(unit)
        held = self.state.setdefault("held", {})
        if expected is None:
            # Pause even if the next source inspection would fail.
            held[unit] = True
        else:
            require(unit in held, "没有对应的接管记录")
            current = snapshot(self.client, self.canvas, self.workspace)
            require(current["content"] == expected, "归还前工作画布已变化，请重新核对")
            del held[unit]
        save(self.path, self.state)
        return dict(unit=unit, taken_over=unit in held)

    def propose(self, key, text, expected, *, unit):
        segment(unit)
        require(unit not in self.state.get("held", {}), "该单元正由用户接管")
        require(re.fullmatch(r"[a-zA-Z0-9_-]{1,52}", key) and 0 < len(text.strip())
                and len(text.encode()) <= 3000, "候选标识或正文无效")
        require(snapshot(self.client, self.canvas, self.workspace)["content"] == expected,
                "工作画布已变化，需重新读取后再提出候选")
        available = inventory(self.client, self.canvas)
        entries = self.state["entries"]
        if key in entries:
            entry = entries[key]
            require(entry.get("unit") == unit and entry["base"] == expected and entry["text_hash"] == digest(text),
                    "同一候选标识不能绑定不同内容或版本")
            node = self._verify(entry)
            self._stage(entry, "verified")
            return dict(action="replay", node=node, canvas=self.candidate)
        require(all(e["phase"] == "verified" for e in entries.values()),
                "存在未确认的候选写入，停止追加")
        label = f"{unit} · {key} · {digest([key, expected, text])[:12]}"
        if self.candidate not in available:
            require(not self.state.get("canvas_intent"), "原候选画布缺失，禁止重建")
            self.state["canvas_intent"] = self.candidate
            save(self.path, self.state)
            created = self.client.create_canvas(self.candidate[:-5])
            require(created["canvasId"] == self.candidate and created["nodeCount"] == 0,
                    "新增画布不符合预期")
            self.state["created"] = self.candidate
            save(self.path, self.state)
        require(self.state.get("created") == self.candidate, "未确认的同名画布，禁止写入")
        items = candidates(self.client, self.candidate)
        require({n["id"] for n in items} == {e["node"] for e in entries.values()},
                "候选画布节点清单已变化，停止追加")
        for record in entries.values():
            self._verify(record)
        require(snapshot(self.client, self.canvas, self.workspace)["content"] == expected,
                "追加前工作画布变化")
        entry = entries[key] = dict(base=expected, label=label, text_hash=digest(text), unit=unit)
        self._stage(entry, "creating")
        pos = {"x": 80 + len(items) % 3 * 490, "y": 60 + len(items) // 3 * 420}
        node = self.client.add(self.candidate, label, pos)
        self._stage(entry, "initializing", node=node)
        for _ in range(25):
            tools = pages(self.client, self.candidate, "getNodeTools", "nodeTools",
                          nodeIds=[node], names=["node:setText"])
            if any(t["nodeId"] == node and t["name"] == "node:setText" for t in tools):
                break
            time.sleep(.1)
        else:
            raise BridgeError("新节点未就绪，保留待核对状态")
        obj, = details(self.client, self.candidate, [node])
        require(obj["label"] == label and text_of(obj) == "", "新节点已被修改")
        self.client.initialize_text(self.candidate, node, text)
        self._verify(entry)
        require(snapshot(self.client, self.canvas, self.workspace)["content"] == expected,
                "写入期间源画布已修改，候选保留待核对")
        self._stage(entry, "verified")
        return dict(action="created", node=node, canvas=self.candidate)
