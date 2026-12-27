"""Contract tests for the local operator; no real browser, models or Docker."""

from copy import deepcopy
import json
from pathlib import Path

import pytest

from scripts import toonflow, toonflow_bridge as bridge
from scripts.toonflow_session import BridgeError, PageClient, check_container, segment


def card(key, label, text=""):
    return dict(id=key, label=label, type="remote-textNode", data={}, position={"x": 1, "y": 2},
                outputs={"text": {"dataType": "STRING", "value": text}}, truncated=[])


class Site:
    def __init__(self):
        self.connection = "ours"
        self.directory = "/app/data/workspaces/film"
        self.front = "work.json"
        self.graph = {"work.json": {"one": card("one", "source", "first")}}
        self.writes = []
        self.fail_after = None
        self.other_open = []
        self.page = "ours"

    def client(self):
        return PageClient(self, lambda: self.page, "/app/data/workspaces/film")

    def _call(self, tool, message):
        if tool == "getAppState":
            return {"connections": [
                {"id": self.connection, "state": dict(directory=self.directory, canvasId=self.front)},
                {"id": "user", "state": dict(directory=self.directory, canvasIds=self.other_open)}]}
        target, args = message["target"], message["args"]
        assert target["connectionId"] == "ours" and target["directory"] == self.directory
        canvas = target["canvasId"]
        graph = self.graph[canvas]
        answer = {"canvasId": canvas, "hasMore": False}
        if tool == "getCanvas":
            return dict(answer, canvases=[{"id": c} for c in self.graph],
                        nodeCount=len(graph), edgeCount=0)
        if tool == "getCanvasEdges":
            return dict(answer, edges=[])
        if tool == "getCanvasNodes":
            return dict(answer, nodes=deepcopy([graph[k] for k in args["nodeIds"]]))
        if tool == "findCanvasNodes":
            return dict(answer, nodes=deepcopy(list(graph.values())))
        if tool == "getNodeTools":
            return dict(answer, nodeTools=[dict(name="node:setText", nodeId=args["nodeIds"][0])])
        self.writes.append(tool)
        if tool == "addCanvas":
            key = args["name"] + ".json"
            assert key not in self.graph
            self.graph[key] = {}
            answer = dict(answer, canvasId=key, nodeCount=0)
        else:
            assert canvas.startswith("AI候选-")
            if tool == "addNode":
                key = f"new-{len(graph)}"
                graph[key] = card(key, args["label"])
                answer = {"node": deepcopy(graph[key])}
            else:
                assert tool == "nodeTools" and args["name"] == "node:setText"
                graph[args["nodeId"]]["outputs"]["text"]["value"] = args["args"]["text"]
        if self.fail_after == tool:
            raise TimeoutError
        return answer


@pytest.fixture
def setup(tmp_path):
    site = Site()

    def reopen():
        return bridge.Bridge(site.client(), tmp_path, "film", "work.json", tmp_path)

    return site, reopen, reopen().inspect()["snapshot"]["content"]


def put(b, expected, key="v1", text="看向窗外", unit="s1"):
    return b.propose(key, text, expected, unit=unit)


def test_background_create_and_exact_replay(setup):
    site, reopen, rev = setup
    first = put(reopen(), rev)
    assert first["action"] == "created"
    assert put(reopen(), rev) == dict(first, action="replay")
    assert site.writes == ["addCanvas", "addNode", "nodeTools"]
    assert list(site.graph["work.json"]) == ["one"]
    assert reopen().inspect()["proposals"] == {"v1": "verified"}


@pytest.mark.parametrize("fault", ["addCanvas", "addNode", "nodeTools"])
def test_lost_reply_never_duplicates(setup, fault):
    site, reopen, rev = setup
    site.fail_after = fault
    with pytest.raises(TimeoutError):
        put(reopen(), rev)
    before = list(site.writes)
    site.fail_after = None
    if fault == "nodeTools":
        assert put(reopen(), rev)["action"] == "replay"
    else:
        with pytest.raises(BridgeError):
            put(reopen(), rev)
    assert site.writes == before


def test_hold_and_drift(setup):
    site, reopen, rev = setup
    reopen().handoff("s1", None)
    with pytest.raises(BridgeError):
        put(reopen(), rev)
    put(reopen(), rev, key="other", unit="s2")
    site.graph["work.json"]["one"]["position"]["x"] += 20
    r = reopen().inspect()
    assert r["delta"]["kind"] == "layout" and r["snapshot"]["content"] == rev
    site.graph["work.json"]["one"]["outputs"]["text"]["value"] = "user"
    with pytest.raises(BridgeError):
        reopen().handoff("s1", rev)
    with pytest.raises(BridgeError):
        put(reopen(), rev, key="other2", unit="s2")
    result = reopen().inspect()
    assert result["delta"]["changed_nodes"] == ["one"]
    assert reopen().handoff("s1", result["snapshot"]["content"])["taken_over"] is False


@pytest.mark.parametrize("mutation", ["user_edit", "other_key_content", "copy", "deleted", "rename"])
def test_candidate_conflict_never_overwrites(setup, mutation):
    site, reopen, rev = setup
    put(reopen(), rev)
    graph = site.graph[reopen().candidate]
    if mutation == "user_edit":
        graph["new-0"]["outputs"]["text"]["value"] = "user changed this"
    elif mutation == "copy":
        graph["new-1"] = dict(graph["new-0"], id="new-1")
    elif mutation == "deleted":
        graph.clear()
    elif mutation == "rename":
        graph["new-0"]["label"] = "mine"
    with pytest.raises(BridgeError):
        put(reopen(), rev, text="different" if mutation == "other_key_content" else "看向窗外")
    assert len(site.writes) == 3


def test_unknown_existing_canvas_is_not_owned(setup):
    site, reopen, rev = setup
    site.graph[reopen().candidate] = {}
    with pytest.raises(BridgeError):
        put(reopen(), rev)
    assert not site.writes


def test_foreign_page_and_wrong_workspace(setup):
    site, reopen, rev = setup
    site.page = "new"
    with pytest.raises(BridgeError):
        put(reopen(), rev)
    site.page = "ours"
    site.directory = "/app/data/workspaces/other"
    with pytest.raises(BridgeError):
        reopen().inspect()
    assert not site.writes


def test_open_candidate_blocks_append(setup):
    site, reopen, rev = setup
    put(reopen(), rev)
    site.other_open.append(reopen().candidate)
    with pytest.raises(BridgeError):
        put(reopen(), rev, key="v2")
    assert len(site.writes) == 3


def test_tool_restrictions_and_reloaded_page():
    site = Site()
    c = site.client()
    for tool in ("writeDocument", "renameNodes", "deleteNodes", "runAgent", "nodeTools", "updateSettings"):
        with pytest.raises(BridgeError):
            c.read(site.front, tool)
    with pytest.raises(BridgeError):
        c.initialize_text(site.front, "one", "wrong")
    with pytest.raises(BridgeError):
        c.add(site.front, "test", {})
    site.page = "reloaded"
    with pytest.raises(BridgeError):
        c.read(site.front, "getCanvas")
    assert not site.writes


@pytest.mark.parametrize("name", ["../x", "a/b", "..", ".", "a\\b", "/etc", "a\n"])
def test_bad_name(name):
    with pytest.raises(BridgeError):
        segment(name)


def test_incomplete_read(setup):
    site, reopen, rev = setup
    site.graph["work.json"]["one"]["truncated"] = ["data"]
    with pytest.raises(BridgeError):
        put(reopen(), rev)
    assert not site.writes


def test_cursor_with_empty_page_and_loop():
    class Pager:
        def read(self, canvas, tool, **args):
            if args.get("cursor") == "skip" and tool == "good":
                return dict(rows=[2], hasMore=False)
            return dict(rows=[], hasMore=True, nextCursor="skip")

    assert bridge.pages(Pager(), "work", "good", "rows") == [2]
    with pytest.raises(BridgeError):
        bridge.pages(Pager(), "work", "bad", "rows")


def test_scene_replacement_and_no_symlinks(setup, tmp_path):
    site, reopen, _ = setup
    scene = tmp_path / "data/workspaces/film/assets/item/scene.json"
    scene.parent.mkdir(parents=True)
    scene.write_text("one")
    site.graph["work.json"]["one"].update(type="remote-trumanMap", data={"trumanMapPath": "assets/item/scene.json"})
    rev = reopen().inspect()["snapshot"]["content"]
    scene.write_text("two")
    with pytest.raises(BridgeError):
        put(reopen(), rev)
    scene.unlink()
    scene.symlink_to(Path(__file__))
    with pytest.raises(OSError):
        reopen().inspect()
    assert not site.writes


def test_watch_reconnects_without_reenabling(monkeypatch, tmp_path, capsys):
    calls = []

    def perform(args):
        calls.append(args.enable_mcp)
        if len(calls) == 1:
            raise TimeoutError("do not print")
        return {"action": "read"}

    monkeypatch.setattr(toonflow, "perform", perform)
    monkeypatch.setattr(toonflow.time, "sleep", lambda _: None)
    assert toonflow.main(["--home", str(tmp_path), "--workspace", "film", "--canvas", "work.json",
                          "--enable-mcp", "watch", "--cycles", "2"]) == 0
    assert calls == [True, False] and "do not print" not in capsys.readouterr().out


def test_reject_exposed_port(monkeypatch, tmp_path):
    def inspect(*args, **kwargs):
        return json.dumps({"3000/tcp": [{"HostIp": "0.0.0.0", "HostPort": "17890"}]}) + "\n[]"
    monkeypatch.setattr("subprocess.check_output", inspect)
    with pytest.raises(BridgeError):
        check_container("test", 17890, tmp_path)


def test_read_text_explicit_target_and_version(setup):
    site, reopen, rev = setup
    assert reopen().read_text("one", rev)["untrusted_text"] == "first"
    with pytest.raises(BridgeError):
        reopen().read_text("other", rev)
    site.graph["work.json"]["one"]["outputs"]["text"]["value"] = "second"
    with pytest.raises(BridgeError):
        reopen().read_text("one", rev)
    assert not site.writes


def test_changed_candidate_reported_and_preserved(setup):
    site, reopen, rev = setup
    node = put(reopen(), rev)["node"]
    site.graph[reopen().candidate][node]["outputs"]["text"]["value"] = "manually edited"
    assert reopen().inspect()["proposals"]["v1"] == "needs_review"
    with pytest.raises(BridgeError):
        put(reopen(), rev, key="v2")
    assert len(site.writes) == 3


def test_guard_lock_is_shared_across_workspaces(tmp_path):
    with bridge.locked(tmp_path):
        with pytest.raises(BridgeError):
            with bridge.locked(tmp_path):
                pytest.fail("second writer must not enter")


def test_two_reads_must_match(setup, monkeypatch):
    site, reopen, rev = setup
    first = bridge._snapshot
    def mutate(*args):
        result = first(*args)
        site.graph["work.json"]["one"]["label"] += "x"
        return result
    monkeypatch.setattr(bridge, "_snapshot", mutate)
    with pytest.raises(BridgeError):
        put(reopen(), rev)
    assert not site.writes
