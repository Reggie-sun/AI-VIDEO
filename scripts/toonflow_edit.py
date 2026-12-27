"""Resolve saved editor choices against a trusted, pinned local clip catalog."""

from __future__ import annotations

from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re

from scripts.toonflow_bridge import details, digest, save, snapshot, text_of
from scripts.toonflow_direction import unique
from scripts.toonflow_session import require


def load_catalog(path, expected):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 2**20,
            "需要本机审阅过的选片目录")
    blob = path.read_bytes()
    require(hashlib.sha256(blob).hexdigest() == expected, "选片目录已改变")
    catalog = json.loads(blob, object_pairs_hook=unique)
    require(isinstance(catalog, dict) and set(catalog) == {"fps", "title", "shots"}
            and type(catalog["fps"]) is int and 1 <= catalog["fps"] <= 60
            and isinstance(catalog["title"], str) and catalog["title"].strip()
            and isinstance(catalog["shots"], list) and 2 <= len(catalog["shots"]) <= 100,
            "选片目录格式无效")
    nodes, ids = set(), set()
    for row in catalog["shots"]:
        require(set(row) == {"unit", "node", "choices"}
                and re.fullmatch(r"[a-zA-Z0-9_-]{1,50}", row["unit"])
                and row["unit"] not in ids and row["node"] not in nodes
                and isinstance(row["node"], str) and 0 < len(row["node"]) <= 256
                and isinstance(row["choices"], dict) and 1 <= len(row["choices"]) <= 32,
                "工作节点必须与镜头一一对应")
        nodes.add(row["node"])
        ids.add(row["unit"])
        for label, clip in row["choices"].items():
            require(label == label.strip() and 0 < len(label) <= 160
                    and set(clip) == {"path", "sha256", "in", "out"}
                    and re.fullmatch("[a-f0-9]{64}", clip["sha256"]), "选片声明无效")
            for key in ("in", "out"):
                require(type(clip[key]) in (int, float), "入出点必须为秒数")
                frames = Fraction(str(clip[key])) * catalog["fps"]
                require(abs(frames - round(frames)) < .00001, "入出点须落在目标帧上")
            require(0 <= clip["in"] < clip["out"] <= 7200, "入出点无效")
    return catalog


def resolve(bridge, catalog, expected):
    current = snapshot(bridge.client, bridge.canvas, bridge.workspace)
    require(current["content"] == expected, "选片前工作画布已变化")
    clips, choices = [], {}
    for spec in catalog["shots"]:
        node_id, unit = spec["node"], spec["unit"]
        require(unit not in bridge.state.get("held", {}), "镜头正在接管中")
        require(node_id in current["nodes"], "已绑定的文字节点缺失")
        item, = details(bridge.client, bridge.canvas, [node_id])
        label = text_of(item)
        current_node = current["nodes"][node_id]
        require(current_node["content"] == digest([item["type"], item["label"], item["data"],
                                                item["outputs"], current_node["sources"]]),
                "选片时节点内容发生改变")
        require(label in spec["choices"], "用户选择尚未绑定本地素材，请核对后更新选片目录")
        clip = spec["choices"][label]
        path = Path(clip["path"])
        require(path.is_absolute() and path.resolve(strict=True) == path and path.is_file()
                and path.suffix == ".mp4", "只接受目录指定的本机 MP4")
        with path.open("rb") as stream:
            require(hashlib.file_digest(stream, "sha256").hexdigest() == clip["sha256"], "实际素材已更换")
        clips.append(dict(clip, id=unit, intent=label))
        choices[unit] = {"node": node_id, "content": current_node["content"], "clip": digest(clip)}
    after = snapshot(bridge.client, bridge.canvas, bridge.workspace)
    require(after["content"] == expected, "读取期间画布内容变化")
    return {"fps": catalog["fps"], "title": catalog["title"], "clips": clips}, choices


def verify_extension(previous, new):
    """Allow new takes, never redefine an existing option or reorder shots."""
    require(previous["fps"] == new["fps"] and previous["title"] == new["title"]
            and len(previous["shots"]) == len(new["shots"]), "原选片基本规格变化")
    for old, row in zip(previous["shots"], new["shots"], strict=True):
        require(row["unit"] == old["unit"] and row["node"] == old["node"]
                and all(row["choices"].get(label) == source for label, source in old["choices"].items()),
                "只能追加选项，禁止改变已有镜头、节点或标签含义")


def cut_list(bridge, args):
    catalog = load_catalog(args.catalog, args.catalog_sha256)
    require(re.fullmatch("[A-Za-z0-9_-]{1,50}", args.key), "选片版本无效")
    plan, choices = resolve(bridge, catalog, args.expect)
    versions = bridge.state.setdefault("cuts", {})
    parent = versions.get(args.parent)
    if args.parent is not None:
        require(args.parent != args.key and parent, "原版本缺失")
        if parent["catalog"] != args.catalog_sha256:
            require(args.previous_catalog is not None, "目录变动须提供旧目录")
            verify_extension(load_catalog(args.previous_catalog, parent["catalog"]), catalog)
        previous = Path(parent["folder"]) / "plan.json"
        require(previous.is_file() and not previous.is_symlink()
                and digest(json.loads(previous.read_text())) == parent["plan"], "旧选片已变化")
    changed = [k for k in choices if not parent or choices[k]["clip"] != parent["choices"][k]["clip"]]
    folder = bridge.path.parent / ("cut-" + digest([bridge.identity, args.key]))
    receipt = dict(base=args.expect, choices=choices, catalog=args.catalog_sha256, parent=args.parent,
                   plan=digest(plan), folder=str(folder), changed=changed)
    path = folder / "plan.json"
    action = "replay" if args.key in versions else "created"
    if action == "replay":
        require(versions[args.key] == receipt and path.is_file() and not path.is_symlink()
                and json.loads(path.read_text()) == plan, "同一编号已绑定另一份选片")
    else:
        folder.mkdir(mode=0o700)
        save(path, plan)
        versions[args.key] = receipt
        save(bridge.path, bridge.state)
    raw = path.read_bytes()
    require(digest(json.loads(raw, object_pairs_hook=unique)) == receipt["plan"], "保存的选片已变化")
    return dict(action=action, plan=str(path), plan_sha256=hashlib.sha256(raw).hexdigest(),
                changed=changed, unchanged=[k for k in choices if k not in changed],
                content=args.expect, key=args.key, activated=False)
