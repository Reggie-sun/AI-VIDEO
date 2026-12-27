"""Offline contracts for one-scene staging, append-only recovery and verified exports."""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import toonflow_direction as direction, toonflow_previs as previs
from scripts.toonflow_session import BridgeError, PageClient


EXAMPLES = Path(__file__).resolve().parents[1] / "docs/toonflow-examples"


def sample():
    return json.loads((EXAMPLES / "station.json").read_text())


@pytest.mark.parametrize("name", ["station", "inn"])
def test_compile_preserves_script_and_blocking(name):
    plan = direction.load_plan(EXAMPLES / f"{name}.json")
    result = direction.compile_scene(plan)
    assert result["auto"]["script"] == plan["script"]
    assert result["auto"]["who"] == plan["cast"]
    assert result["auto"]["directions"] == plan["directions"]
    assert direction.from_text(plan["script"])["cast"] == plan["cast"]


@pytest.mark.parametrize("change", [
    {"script": "hello"}, {"cast": []}, {"cast": ["无人"]}, {"cast": ["林潜", "林潜"]},
    {"set": "别处"}, {"format": "16:10"}, {"method": "editorAgentChat"},
    {"directions": [{"cue": "重复", "blocking": [], "seconds": 1}]},
])
def test_reject_bad_input(change):
    with pytest.raises(BridgeError):
        direction.validate(sample() | change)


@pytest.mark.parametrize("change", [
    {"from": .8, "until": .1}, {"who": "临时角色"}, {"act": " "},
    {"by": [1]}, {"mark": [0, 0, 400]}, {"from": float("nan")}, {"run": True},
])
def test_bad_action(change):
    d = sample()
    d["directions"][0]["blocking"][0].update(change)
    with pytest.raises(BridgeError):
        direction.validate(d)


def test_duplicate_keys_not_reinterpreted(tmp_path):
    p = tmp_path / "scene.json"
    p.write_text('{"cast": [], "cast": ["A"]}')
    with pytest.raises(BridgeError, match="重复"):
        direction.load_plan(p)


def test_reject_incomplete_actors_and_discontinuous_cuts():
    plan = direction.validate(sample())
    stage = dict(shotCount=2, format="16:9", shots=["a", "b"], filmSeconds=5,
                 sets=[plan["location"]], people=[{"name": a, "doing": "点头"} for a in plan["cast"]])
    direction.check_stage(plan, stage)
    stage["people"][0]["doing"] = "无"
    with pytest.raises(BridgeError):
        direction.check_stage(plan, stage)
    film = dict(format="16:9", duration=5, shots=[dict(start=0, end=2, shot=1), dict(start=2, end=5, shot=2)])
    assert len(direction.check_film(stage, film)) == 2
    film["shots"][1]["start"] = 2.4
    with pytest.raises(BridgeError):
        direction.check_film(stage, film)


def test_editor_timeout_continues_same_job():
    seen = []
    def direct(tool, **args):
        seen.append(tool)
        if tool == "editorExport":
            assert args["to"] == "files"
            return {"running": True, "jobId": "j1", "event": tool}
        assert args["jobId"] == "j1"
        return {"files": [1], "fileCount": 1, "to": "files"}
    assert previs.export(direct, lambda *a, **kw: None, 1280) == [1]
    assert seen == ["editorExport", "editorWait"]


def test_changed_job_stops():
    results = iter(dict(running=True, jobId=i, event="editorExport") for i in ["a", "b"])
    with pytest.raises(BridgeError, match="身份"):
        previs.export(lambda *a, **kw: next(results), lambda *a, **kw: None, 1280)


def test_only_new_trumanmap_and_no_agent_calls():
    c = PageClient(None, lambda: "id", "directory")
    with pytest.raises(BridgeError):
        c.direct("work", "old", "stageShots")
    c.previs_nodes.add(("candidate", "new"))
    for op in ("editorAgentChat", "editorObjects", "worldTool", "runAgent", "editorExport"):
        with pytest.raises(BridgeError):
            c.direct("candidate", "new", op, to="canvas")


def test_export_manifest_shape(monkeypatch, tmp_path):
    assert previs.media_name("第02镜-首帧.jpg") == "shot-02-first.jpg"
    assert previs.media_name("整场-分镜视频.mp4") == "scene.mp4"
    with pytest.raises(BridgeError):
        previs.media_name("../../other.mp4")
    film = dict(format="16:9", duration=4, shots=[dict(shot=1, start=0, end=4)])
    files = {k: {} for k in ("shot-01-first.jpg", "shot-01-last.jpg", "shot-01-clip.mp4", "scene.mp4")}
    monkeypatch.setattr(previs, "probe", lambda p: dict(width=1280, height=720, nb_frames=96,
                        codec_name="h264" if p.suffix == ".mp4" else "mjpeg", duration=4))
    previs.validate_exports(files, film, tmp_path, 1280)
    with pytest.raises(BridgeError):
        previs.validate_exports(files, film, tmp_path, 1920)
    del files["shot-01-last.jpg"]
    with pytest.raises(BridgeError):
        previs.validate_exports(files, film, tmp_path, 1280)


def test_scene_uses_native_group_label():
    assert previs.media_name("整场-指挥中心-分镜视频.mp4") == "scene.mp4"
    with pytest.raises(BridgeError):
        previs.media_name("整场-../../other-分镜视频.mp4")


def test_camera_comparison_preserves_unrelated_output_and_flags_drift():
    p = {"film": {"shots": [{"shot": 1}, {"shot": 2}]}, "files": {
        "scene.mp4": {"sha256": "a"}, "shot-01-first.jpg": {"sha256": "b"},
        "shot-02-clip.mp4": {"sha256": "c"}}}
    q = deepcopy(p)
    q["files"]["shot-02-clip.mp4"]["sha256"] = "new"
    r = previs.compare(p, q, 2)
    assert r["other_bytes_unchanged"] and r["target_changed"]
    q["files"]["shot-01-first.jpg"]["sha256"] = "unexpected"
    assert not previs.compare(p, q, 2)["other_bytes_unchanged"]
    q["film"]["shots"].pop()
    with pytest.raises(BridgeError):
        previs.compare(p, q, 2)


def runner(tmp_path, monkeypatch):
    bridge = SimpleNamespace(client=SimpleNamespace(), workspace=tmp_path, identity="i", state={},
                             path=tmp_path / "ledger.json", canvas="work.json")
    monkeypatch.setattr(previs, "snapshot", lambda *a: {"content": "current"})
    monkeypatch.setattr(previs, "inventory", lambda *a: [])
    return bridge


def test_source_change_takeover_and_unconfirmed_create(tmp_path, monkeypatch):
    bridge = runner(tmp_path, monkeypatch)
    calls = []
    def lost(*args):
        calls.append(args)
        raise TimeoutError()
    bridge.client.new_previs = lost
    bridge.state["held"] = {"s": True}
    with pytest.raises(BridgeError):
        previs.Rehearsal(bridge, "s", "v1", "current")
    bridge.state["held"].clear()
    with pytest.raises(BridgeError):
        previs.Rehearsal(bridge, "s", "v1", "stale").run({})
    assert not calls
    with pytest.raises(TimeoutError):
        previs.Rehearsal(bridge, "s", "v1", "current").run({})
    bridge.state = json.loads(bridge.path.read_text())
    with pytest.raises(BridgeError, match="禁止自动重试"):
        previs.Rehearsal(bridge, "s", "v1", "current").run({})
    assert len(calls) == 1


def test_refuse_media_from_another_node_and_symlinks(tmp_path, monkeypatch):
    b = runner(tmp_path, monkeypatch)
    rehearsal = previs.Rehearsal(b, "s", "v1", "current")
    rehearsal.record = {"node": "owned"}
    rehearsal.folder.mkdir()
    item = {"path": "assets/foreign/a.jpg", "mimeType": "image/jpeg"}
    with pytest.raises(BridgeError):
        rehearsal.copy(item, "test.jpg")
    alias = tmp_path / "assets/owned"
    alias.parent.mkdir()
    alias.symlink_to(tmp_path, target_is_directory=True)
    item["path"] = "assets/owned/a.jpg"
    with pytest.raises(OSError):
        rehearsal.copy(item, "test.jpg")


def test_bad_edit_does_not_start_a_new_scene(monkeypatch, tmp_path):
    bridge = runner(tmp_path, monkeypatch)
    rehearsal = previs.Rehearsal(bridge, "s", "v1", "current")
    with pytest.raises(BridgeError):
        rehearsal.run({}, shot=2, zoom=1.1)
    with pytest.raises(BridgeError):
        rehearsal.run({}, parent_key="v1", shot=1, zoom=1.25)
    assert not bridge.path.exists()


def test_template_groups_and_timeline_guard(monkeypatch, tmp_path):
    bridge = runner(tmp_path, monkeypatch)
    take = previs.Rehearsal(bridge, "s", "v1", "current")
    take.record = {}
    plan = direction.load_plan(EXAMPLES / "inn.json")
    stage = dict(shotCount=1, format="16:9", shots=["a"], filmSeconds=4,
                 people=[{"name": a, "doing": "挥手"} for a in plan["cast"]])
    direction.check_stage(plan, stage, saved_sets=["客栈大堂"])
    with pytest.raises(BridgeError):
        direction.check_stage(plan, stage, saved_sets=["咖啡馆"])
    film = dict(format="16:9", duration=6, shots=[dict(shot=1, camera="A", start=0, end=4)])
    with pytest.raises(BridgeError):
        take.complete_tail({}, stage, film)
    results = []
    def direct(op, **args):
        results.append((op, args))
        return {"film": dict(film, shots=[dict(film["shots"][0], end=6)])}
    monkeypatch.setattr(take, "direct", direct)
    assert take.complete_tail(plan, stage, film)["duration"] == 6
    assert results[0] == ("editorCameras", {"action": "retimeShot", "shot": 1, "end": 6})
    assert take.record["extended_seconds"] == 2


def test_native_reencode_keeps_original_bytes_in_reference_set(tmp_path):
    def make(name):
        root = tmp_path / name
        root.mkdir()
        files = {}
        for shot in [1, 2]:
            for suffix in ["first.jpg", "last.jpg", "clip.mp4"]:
                p = root / f"shot-{shot:02}-{suffix}"
                p.write_bytes((name + p.name).encode())
                files[p.name] = {"sha256": previs.file_hash(p)}
        return dict(key=name, files=files, samples=[dict(shot=1, focal=[40]), dict(shot=2, focal=[42])],
                    film={"shots": [1, 2]}), root
    parent, before = make("v1")
    next_take, after = make("v2")
    next_take["edit"] = {"shot": 2, "reframe": {"zoom": 1.16}}
    next_take["samples"][1]["focal"] = [49]
    refs = previs.retain_references(next_take, after, parent, before)
    for k, r in refs.items():
        assert r["reused"] is k.startswith("shot-01")
        assert (after / "references" / k).read_bytes() == ((before if r["reused"] else after) / k).read_bytes()
    assert not next_take["comparison"]["other_bytes_unchanged"]


def test_import_requires_manifest_and_registry_to_match(tmp_path, monkeypatch):
    from ai_video import canvas_video_assets
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"phase": "exported", "files": {"scene.mp4": {"sha256": "expected"}},
        "film": {"shots": [1]}, "references": {"shot-01-clip.mp4": {"sha256": "parent"}}}))
    args = dict(folder=tmp_path, manifest_sha256=previs.file_hash(manifest), packet={},
                asset_id="one", node_id="n", resource_id="r", usage_license="local",
                ffprobe_executable="/bin/ffprobe")
    def prepare(**kw):
        assert kw["selections"][0]["path"] == tmp_path / "references/shot-01-clip.mp4"
        return SimpleNamespace(assets=[SimpleNamespace(sha256="parent")]), ()
    monkeypatch.setattr(canvas_video_assets, "prepare_canvas_video_assets", prepare)
    previs.prepare_video_reference(**args, shot=1)
    with pytest.raises(BridgeError, match="未知分镜"):
        previs.prepare_video_reference(**args, shot=2)
    monkeypatch.setattr(canvas_video_assets, "prepare_canvas_video_assets",
                        lambda **kw: (SimpleNamespace(assets=[SimpleNamespace(sha256="other")]), ()))
    with pytest.raises(BridgeError, match="实测视频"):
        previs.prepare_video_reference(**args)
    manifest.write_text("changed")
    with pytest.raises(BridgeError, match="版本不匹配"):
        previs.prepare_video_reference(**args)


def test_replay_checks_scene_and_files_without_writing(monkeypatch, tmp_path):
    bridge = runner(tmp_path, monkeypatch)
    r = previs.Rehearsal(bridge, "s", "v1", "current")
    r.folder.mkdir()
    (r.folder / "scene.mp4").write_bytes(b"raw")
    row = dict(unit="s", key="v1", base="current", plan={}, size=1280, parent=None, edit=None,
               canvas=r.canvas, node="n", scene_sha256="match", observations={},
               files={"scene.mp4": {"path": "assets/n/a.mp4",
                                    "sha256": previs.file_hash(r.folder / "scene.mp4")}},
               stage={"shotCount": 1}, phase="exported")
    bridge.state["previs"]["v1"] = row
    (r.folder / "manifest.json").write_text(json.dumps(row))
    monkeypatch.setattr(r, "scene_hash", lambda: "match")
    monkeypatch.setattr(previs, "local_hash", lambda *a: row["files"]["scene.mp4"]["sha256"])
    assert r.run({})["action"] == "replay"
    with pytest.raises(BridgeError):
        r.run({"script": "other"})
    (r.folder / "scene.mp4").write_bytes(b"tampered")
    with pytest.raises(BridgeError):
        r.run({})
    monkeypatch.setattr(r, "scene_hash", lambda: "manual change")
    with pytest.raises(BridgeError, match="场景已被改动"):
        r.run({})


def test_text_node_and_local_script_use_same_path(tmp_path, monkeypatch):
    script = tmp_path / "script.txt"
    script.write_text(sample()["script"], encoding="utf-8")
    args = SimpleNamespace(node="text", plan=None, script=None, expect="current", unit="scene",
                           key="draft", long_edge=1280, parent=None, shot=None, zoom=None)
    bridge = runner(tmp_path, monkeypatch)
    bridge.read_text = lambda node, rev: {"untrusted_text": script.read_text()}
    monkeypatch.setattr(previs.Rehearsal, "run", lambda self, plan, *a: plan)
    first = previs.run_previs(bridge, args)
    args.script, args.node = script, None
    assert first == previs.run_previs(bridge, args)


def test_reject_unrelated_editor_commands_and_overbroad_retiming():
    c = PageClient(None, lambda: "id", "directory")
    c.previs_nodes.add(("new", "node"))
    for operation, inputs in [("editorCameras", {"action": "remove"}),
                              ("editorCameras", {"action": "retimeShot", "start": 5}),
                              ("editorAgentChat", {}), ("editorExport", {"to": "assets"})]:
        with pytest.raises(BridgeError):
            c.direct("new", "node", operation, **inputs)
