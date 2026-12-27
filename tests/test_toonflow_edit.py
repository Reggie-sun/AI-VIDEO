"""Canvas text selects a frozen take label. It cannot supply commands or paths."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import toonflow_bridge as bridge, toonflow_edit as edit
from scripts.toonflow_session import BridgeError
from scripts.toonflow_render import frame, load_plan
from test_toonflow import Site, card


def source(path, content):
    path.write_bytes(content)
    return {"path": str(path), "sha256": sha256(content).hexdigest(), "in": 0, "out": 2}


def pin(path, catalog):
    data = json.dumps(catalog).encode()
    path.write_bytes(data)
    return sha256(data).hexdigest()


@pytest.fixture
def setup(tmp_path):
    site = Site()
    site.graph[site.front]["two"] = card("two", "source2", "second")
    cat = {"fps": 24, "title": "preview", "shots": [
        {"unit": "s1", "node": "one", "choices": {"first": source(tmp_path / "a.mp4", b"a")}},
        {"unit": "s2", "node": "two", "choices": {"second": source(tmp_path / "b.mp4", b"b"),
                                                "other": source(tmp_path / "c.mp4", b"c")}}]}
    b = bridge.Bridge(site.client(), tmp_path, "film", site.front, tmp_path)
    path = tmp_path / "catalog.json"
    args = SimpleNamespace(catalog=path, catalog_sha256=pin(path, cat), key="v1", parent=None,
                           previous_catalog=None, expect=b.inspect()["snapshot"]["content"])
    return site, b, args, cat


def test_saved_edit_handoff_and_replay(setup):
    site, b, args, _ = setup
    result = edit.cut_list(b, args)
    old = Path(result["plan"]).read_bytes()
    b.handoff("s2", None)
    node = site.graph[site.front]["two"]
    node["position"]["x"] += 23
    assert b.inspect()["delta"]["kind"] == "layout"
    node["outputs"]["text"]["value"] = "other"
    with pytest.raises(BridgeError, match="归还"):
        b.handoff("s2", args.expect)
    args.expect = b.inspect()["snapshot"]["content"]
    args.key, args.parent = "v2", "v1"
    with pytest.raises(BridgeError, match="接管"):
        edit.cut_list(b, args)
    b.handoff("s2", args.expect)
    revised = edit.cut_list(b, args)
    assert revised["changed"] == ["s2"] and revised["unchanged"] == ["s1"]
    assert edit.cut_list(b, args)["action"] == "replay"
    assert not b.inspect()["cuts"]["v1"]["current"]
    assert b.inspect()["cuts"]["v2"]["current"]
    assert Path(result["plan"]).read_bytes() == old
    assert not site.writes


def test_unknown_text_cannot_select_media_or_shell(setup):
    site, b, args, _ = setup
    site.graph[site.front]["two"]["outputs"]["text"]["value"] = "/tmp/alternate.mp4"
    args.expect = b.inspect()["snapshot"]["content"]
    with pytest.raises(BridgeError, match="尚未绑定"):
        edit.cut_list(b, args)
    assert not b.state.get("cuts")


def test_tampered_local_media(setup):
    site, b, args, cat = setup
    Path(cat["shots"][0]["choices"]["first"]["path"]).write_bytes(b"manual")
    with pytest.raises(BridgeError, match="素材"):
        edit.cut_list(b, args)


def test_append_only_catalog_and_parent_proof(setup, tmp_path):
    _, b, args, cat = setup
    first = edit.cut_list(b, args)
    args.key, args.parent = "v2", "v1"
    args.previous_catalog = args.catalog
    args.catalog = tmp_path / "more.json"
    newer = deepcopy(cat)
    newer["shots"][0]["choices"]["new"] = source(tmp_path / "d.mp4", b"d")
    args.catalog_sha256 = pin(args.catalog, newer)
    assert not edit.cut_list(b, args)["changed"]
    args.key = "v3"
    changed = deepcopy(newer)
    changed["shots"][0]["choices"]["first"]["out"] = 1
    args.catalog_sha256 = pin(args.catalog, changed)
    with pytest.raises(BridgeError, match="禁止改变"):
        edit.cut_list(b, args)
    args.catalog_sha256 = pin(args.catalog, newer)
    Path(first["plan"]).write_text("{}")
    with pytest.raises(BridgeError, match="旧选片"):
        edit.cut_list(b, args)


@pytest.mark.parametrize("field,value", [("in", -.5), ("out", 0), ("in", .11),
                                         ("in", True), ("command", "x"), ("sha256", "bogus")])
def test_malformed_catalog(setup, field, value):
    _, b, args, cat = setup
    cat["shots"][1]["choices"]["second"][field] = value
    args.catalog_sha256 = pin(args.catalog, cat)
    with pytest.raises(BridgeError):
        edit.cut_list(b, args)


def test_duplicate_binding_and_unpinned_catalog(setup):
    _, b, args, cat = setup
    cat["shots"][1]["node"] = "one"
    h = pin(args.catalog, cat)
    with pytest.raises(BridgeError, match="已改变"):
        edit.cut_list(b, args)
    args.catalog_sha256 = h
    with pytest.raises(BridgeError, match="一一对应"):
        edit.cut_list(b, args)


def test_fractional_edit_round_trip():
    assert frame(110 / 24, 24) == 110
    with pytest.raises(ValueError):
        frame(2.135, 24)


def test_renderer_checks_pinned_plan_before_use(setup, tmp_path):
    _, b, args, _ = setup
    result = edit.cut_list(b, args)
    plan = Path(result["plan"])
    expected = result["plan_sha256"]
    assert expected == sha256(plan.read_bytes()).hexdigest()
    assert load_plan(plan, expected)["clips"][0]["intent"] == "first"
    alias = tmp_path / "alias"
    alias.symlink_to(plan)
    with pytest.raises(ValueError, match="无效"):
        load_plan(alias, expected)
    plan.write_bytes(plan.read_bytes().replace(b"first", b"replaced"))
    with pytest.raises(ValueError, match="变化"):
        load_plan(plan, expected)
    with pytest.raises(BridgeError, match="同一编号"):
        edit.cut_list(b, args)
