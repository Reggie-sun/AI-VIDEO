"""Local Toonflow site launcher and a page-bound, restricted MCP client (Linux)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import select
import subprocess
import time
import uuid
from contextlib import ExitStack, contextmanager


class BridgeError(RuntimeError):
    """Safe for display. Never include raw provider, page, or transport responses."""


def require(ok, message):
    if not ok:
        raise BridgeError(message)


def segment(value):
    require(isinstance(value, str) and re.fullmatch(r"[\w\u4e00-\u9fff][\w .·（）()-]{0,110}", value)
            and value == value.strip() and not value.endswith("."), "需要单层工作区或画布名称")
    return value


def check_container(name, port, home):
    fmt = "{{json .NetworkSettings.Ports}}\n{{json .Mounts}}"
    # Read only the published sockets and mount destinations. Do not inspect environment.
    info = subprocess.check_output(
        ["docker", "inspect", "-f", fmt, name],
        stderr=subprocess.DEVNULL, timeout=8, text=True)
    ports, mounts = map(json.loads, info.splitlines())
    require({k: v for k, v in ports.items() if v} == {
                "3000/tcp": [{"HostIp": "127.0.0.1", "HostPort": str(port)}]},
            "Toonflow 必须只映射指定的本机端口")
    sources = {m["Destination"]: Path(m["Source"]) for m in mounts if m["Type"] == "bind"}
    require(sources.get("/app/data") == home / "data", "Docker 数据目录与指定实例不匹配")
    build = sources.get("/app/build")
    require(build and json.loads((build / "server/siteInfo.json").read_text())["version"] == "2.1.0",
            "仅验证过 Toonflow 2.1.0")


def launch(home, name, port, workspace, start):
    require(re.fullmatch(r"[a-zA-Z0-9][\w.-]{0,90}", name) and 1024 <= port <= 65535,
            "实例名称或端口无效")
    directory = home / "data/workspaces" / segment(workspace)
    require(directory.resolve() == directory and directory.is_dir(), "工作区不存在或包含符号链接")
    if start:
        # Explicitly selected local installation only. Never execute project files.
        launcher = home / "start.sh"
        require("workspaces" not in home.parts
                and launcher.is_file() and not launcher.is_symlink() and launcher.owner() == home.owner()
                and launcher.stat().st_uid == os.getuid() and not launcher.stat().st_mode & 0o022,
                "请指定当前用户拥有的本地启动脚本")
        subprocess.run([str(launcher)], check=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=60)
    check_container(name, port, home)


class Stdio:
    def __init__(self, container, runtime):
        self.proc = subprocess.Popen(
            ["docker", "exec", "-i", container, "/app/build/bun", "/app/build/mcp/stdio.js",
             "--runtime", "/app/data/" + runtime],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
        self.serial = 0
        self.pending = b""

    def close(self):
        self.proc.stdin.close()
        try:
            self.proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        finally:
            self.proc.stdout.close()

    def rpc(self, method, params, *, notification=False):
        message = dict(jsonrpc="2.0", method=method, params=params)
        self.serial += 1
        if not notification:
            message["id"] = self.serial
        wire = (json.dumps(message, ensure_ascii=False) + "\n").encode()
        while wire:
            size = self.proc.stdin.write(wire)
            require(size, "MCP 请求写入中断")
            wire = wire[size:]
        if notification:
            return
        # Long WebGL exports hand back a job ID after up to 100 seconds.
        tool = params.get("arguments", {}).get("args", {}).get("name")
        deadline = time.monotonic() + (125 if tool in {"node:editorExport", "node:editorWait"} else 30)
        while time.monotonic() < deadline:
            if b"\n" not in self.pending:
                ready = select.select([self.proc.stdout], [], [], max(0, deadline-time.monotonic()))[0]
                require(ready, "MCP 无响应，请重新定位会话")
                chunk = os.read(self.proc.stdout.fileno(), 65536)
                require(chunk and len(self.pending) < 4_194_304, "MCP 响应缺失或过大")
                self.pending += chunk
                continue
            line, self.pending = self.pending.split(b"\n", 1)
            data = json.loads(line)
            if "id" not in data:
                continue
            require(data["id"] == self.serial and "result" in data, "MCP 请求失败或响应不匹配")
            return data["result"]
        raise BridgeError("MCP 超时")

    def initialize(self):
        result = self.rpc("initialize", dict(protocolVersion="2025-11-25", capabilities={},
                          clientInfo={"name": "ai-video-toonflow", "version": "1"}))
        require(result["serverInfo"]["name"] == "toonflow", "不是预期的 Toonflow MCP 服务")
        self.rpc("notifications/initialized", {}, notification=True)

    def _call(self, name, arguments):
        result = self.rpc("tools/call", {"name": name, "arguments": arguments})
        require(not result.get("isError"), f"Toonflow 拒绝 {name} 或连接中断")
        value = result["structuredContent"]
        return value.get("details", value)


READ = frozenset(("getCanvas", "findCanvasNodes", "getCanvasNodes", "getCanvasEdges", "getNodeTools"))


class PageClient:
    """Only this client can address the isolated browser connection."""

    def __init__(self, rpc, page_id, directory):
        self.rpc, self.page_id, self.directory = rpc, page_id, directory
        self.connection = page_id()
        self.created = set()
        self.previs_nodes = set()
        self.review_boards = set()
        self.video_nodes = set()

    def state(self, *, opening=False, write_canvas=None):
        require(self.connection and self.connection == self.page_id(), "专用页面已断开或重载")
        clients = self.rpc._call("getAppState", {})["connections"]
        own = [c["state"] for c in clients if c["id"] == self.connection]
        require(len(own) == 1, "无法唯一定位专用页面")
        if not opening:
            require(own[0].get("directory") == self.directory, "工作区已切换")
        if write_canvas:
            for c in clients:
                other = c["state"]
                if c["id"] != self.connection and other.get("directory") == self.directory:
                    require(write_canvas not in other.get("canvasIds", [])
                            and other.get("canvasId") != write_canvas, "其他页面已打开候选画布，请先结束接管")
        require(self.page_id() == self.connection, "专用页面已重载")
        return own[0]

    def open(self):
        self.state(opening=True)
        self.rpc._call("openProject", {"target": {"connectionId": self.connection},
                                       "args": {"directory": self.directory}})

    def _send(self, canvas, tool, args, *, write=False):
        self.state(write_canvas=canvas if write else None)
        target = dict(connectionId=self.connection, directory=self.directory, canvasId=canvas)
        return self.rpc._call(tool, {"target": target, "args": args})

    def read(self, canvas, tool, **args):
        require(tool in READ and "canvasId" not in args, "工具不在只读清单中")
        result = self._send(canvas, tool, args)
        require(result.get("canvasId") == canvas, "读取到了其他画布")
        return result

    def create_canvas(self, name):
        require(re.fullmatch(r"AI候选-[a-f0-9]{16}", name), "候选画布名无效")
        current = self.state()["canvasId"]
        return self._send(current, "addCanvas", {"name": name})

    def add(self, canvas, label, position):
        require(re.fullmatch(r"AI候选-[a-f0-9]{16}\.json", canvas), "禁止写入工作画布")
        node = self._send(canvas, "addNode", dict(type="remote-textNode", position=position,
                                                  label=label), write=True)["node"]
        require(node["type"] == "remote-textNode" and node["label"] == label, "新增节点回执不一致")
        self.created.add((canvas, node["id"]))
        return node["id"]

    def new_previs(self, name, label):
        require(re.fullmatch(r"AI候选-排演-[a-f0-9]{16}", name), "无效的排演画布名称")
        canvas = name + ".json"
        created = self._send(self.state()["canvasId"], "addCanvas", {"name": name})
        require(created["canvasId"] == canvas and created["nodeCount"] == 0, "排演画布创建结果未知")
        node = self._send(canvas, "addNode", dict(type="remote-trumanMap", label=label,
                          position={"x": 300, "y": 170}), write=True)["node"]
        require(node["label"] == label and node["type"] == "remote-trumanMap", "排演节点不匹配")
        self.previs_nodes.add((canvas, node["id"]))
        return node["id"]

    def direct(self, canvas, node, operation, **args):
        require((canvas, node) in self.previs_nodes, "只能调度本次新建的排演")
        require(operation in {"editorState", "editorSetTemplate", "worldBegin", "worldRead", "stageShots",
                "worldRehearse", "stageRead", "worldSubmit", "worldApply", "editorOpen",
                "editorExport", "editorWait", "editorClose", "editorCameras"}, "未授权的排演工具")
        if operation == "editorCameras":
            require(set(args) == {"action", "shot", "end"} and args["action"] == "retimeShot",
                    "只允许延长末镜")
        if operation == "editorExport":
            require(args.get("to") == "files", "只允许导出到工作区")
        return self._send(canvas, "nodeTools", {"nodeId": node, "name": "node:" + operation,
                                               "args": args}, write=True)

    def new_review(self, canvas):
        require(re.fullmatch(r"AI候选-审片-[0-9a-f]{16}\.json", canvas), "审片画布标识无效")
        state = self.state()
        made = self._send(state["canvasId"], "addCanvas", {"name": canvas[:-5]})
        require(made["canvasId"] == canvas and made["nodeCount"] == 0, "审片画布创建结果未确认")
        self.review_boards.add(canvas)

    def add_review_node(self, canvas, label, x, *, video):
        require(canvas in self.review_boards, "无法修改已有审片画布")
        kind = "remote-videoNode" if video else "remote-textNode"
        node = self._send(canvas, "addNode", dict(type=kind, label=label,
                          position={"x": x, "y": 120}), write=True)["node"]
        require(node["label"] == label and node["type"] == kind
                and re.fullmatch(r"[0-9a-f-]{36}", node["id"]), "审片节点身份无效")
        (self.video_nodes if video else self.created).add((canvas, node["id"]))
        return node["id"]

    def initialize_video(self, canvas, node_id, sha256):
        require((canvas, node_id) in self.video_nodes and re.fullmatch(r"[0-9a-f]{64}", sha256),
                "只允许初始化已核对的审片素材")
        self.video_nodes.remove((canvas, node_id))
        path = f"assets/{node_id}/{sha256}.mp4"
        self._send(canvas, "nodeTools", {"nodeId": node_id, "name": "node:setVideo",
                   "args": {"path": path, "mimeType": "video/mp4"}}, write=True)

    def initialize_text(self, canvas, node_id, text):
        require((canvas, node_id) in self.created, "不能编辑既有节点")
        self.created.remove((canvas, node_id))
        self._send(canvas, "nodeTools", {"nodeId": node_id, "name": "node:setText",
                                         "args": {"text": text}}, write=True)


@contextmanager
def page_session(home, container, port, workspace, *, start=False, enable=False):
    from playwright.sync_api import sync_playwright

    launch(home, container, port, workspace, start)
    origin = f"http://127.0.0.1:{port}"
    directory = "/app/data/workspaces/" + workspace
    with ExitStack() as stack:
        playwright = stack.enter_context(sync_playwright())
        browser = playwright.chromium.launch(channel="chrome", headless=True,
                    args=["--enable-unsafe-swiftshader", "--use-angle=swiftshader"])
        stack.callback(browser.close)
        page = browser.new_page(locale="zh-CN")
        page.set_default_timeout(12000)
        own = []

        def observe(req):
            # Only the ephemeral page identifier, never headers or response bodies.
            if req.url == origin + "/api/mcp/control/state" and req.method == "POST":
                try:
                    value = str(uuid.UUID(req.post_data_json["connectionId"]))
                except (TypeError, ValueError, KeyError, AttributeError):
                    own.append(None)
                    return
                if not own or own[-1] != value:
                    own.append(value)

        page.on("request", observe)
        page.goto(origin, wait_until="domcontentloaded")
        page.get_by_text("稍后配置", exact=True).or_(page.locator('[title="设置"]')).first.wait_for()
        later = page.get_by_text("稍后配置", exact=True).filter(visible=True)
        if later.count():
            later.first.click()
        if enable:
            page.locator('[title="设置"]').first.click()
            page.locator('button[title="MCP"]').click()
            toggle = page.get_by_role("switch", name="开启 MCP")
            if not toggle.is_checked():
                toggle.locator("..").click()
            page.keyboard.press("Escape")
        for _ in range(100):
            page.wait_for_timeout(100)
            if own:
                break
        require(len(own) == 1, "没有唯一的 MCP 页面连接，首次使用请启用 MCP")
        files = [f for f in (home/"data").glob("mcpRuntime*.json")
                 if re.fullmatch(r"mcpRuntime[0-9]+\.json", f.name) and not f.is_symlink()]
        require(len(files) == 1, "本机 MCP 实例不唯一或不可用")
        rpc = Stdio(container, files[0].name)
        stack.callback(rpc.close)
        rpc.initialize()

        def page_id():
            page.wait_for_timeout(1)
            return own[0] if not page.is_closed() and len(own) == 1 else None

        client = PageClient(rpc, page_id, directory)
        # Registration may still be in flight when the first state POST is observed.
        for _ in range(40):
            if any(c["id"] == client.connection for c in rpc._call("getAppState", {})["connections"]):
                break
            page.wait_for_timeout(100)
        client.open()
        for _ in range(80):
            page.wait_for_timeout(100)
            state = client.state(opening=True)
            if state.get("directory") == directory and state.get("canvasId"):
                break
        client.state()
        yield client
