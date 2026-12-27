"""Append-only local 3D rehearsals. Only the newly-created candidate can be staged."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

from scripts.toonflow_bridge import details, digest, inventory, local_hash, pages, save, snapshot
from scripts.toonflow_direction import check_film, check_stage, compile_scene, from_text, load_plan, number
from scripts.toonflow_session import BridgeError, require, segment


def file_hash(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def probe(path):
    result = subprocess.run(["ffprobe", "-v", "error", "-protocol_whitelist", "file",
                             "-show_entries", "stream=codec_type,codec_name,width,height,duration,nb_frames",
                             "-of", "json", str(path)], timeout=30, check=True, capture_output=True)
    streams = json.loads(result.stdout)["streams"]
    require(len(streams) == 1 and streams[0]["codec_type"] == "video", "预演必须是单路无声画面")
    return streams[0]


def media_name(label):
    match = re.fullmatch(r"(整场(?:-[^\W_]{1,20})?|第([0-9]{1,3})镜)-(首帧|尾帧|分镜视频)\.(jpg|mp4)", label)
    require(match, "导出标签不符合预期")
    index = match[2]
    kind = {"首帧": "first.jpg", "尾帧": "last.jpg", "分镜视频": "clip.mp4"}[match[3]]
    require(kind.endswith("." + match[4]) and (index or kind == "clip.mp4"), "导出文件类型不匹配")
    return f"shot-{int(index):02}-{kind}" if index else "scene.mp4"


def validate_exports(files, film, folder, size):
    durations = {"scene.mp4": film["duration"]}
    required = set(durations)
    for row in film["shots"]:
        prefix = f"shot-{row['shot']:02}-"
        required.update(prefix + item for item in ("first.jpg", "last.jpg", "clip.mp4"))
        durations[prefix+"clip.mp4"] = row["end"] - row["start"]
    require(set(files) == required, "逐镜首尾帧或视频不完整")
    for name, item in files.items():
        meta = probe(folder / name)
        width, height = meta["width"], meta["height"]
        require(max(width, height) == size and min(width, height) == size * 9 // 16
                and (width > height) == (film["format"] == "16:9"),
                "导出尺寸或画幅不符")
        if name in durations:
            require(meta["codec_name"] == "h264" and int(meta["nb_frames"]) > 0
                    and abs(float(meta["duration"]) - durations[name]) < .1, "分镜编码或时长异常")
        else:
            require(meta["codec_name"] == "mjpeg", "预演静帧不是 JPEG")
        item["probe"] = meta


def export(direct, checkpoint, size):
    result = direct("editorExport", items=["first", "last", "clip", "sceneClip"],
                    to="files", longEdge=size)
    job = result.get("jobId")
    for _ in range(8):
        if result.get("running") is not True:
            break
        require(job and result.get("jobId") == job and result.get("event") == "editorExport",
                "导出任务身份变化")
        checkpoint("waiting", job=job)
        result = direct("editorWait", jobId=job, seconds=90)
    require(not result.get("running") and result.get("to") == "files"
            and result["fileCount"] == len(result["files"]), "排演导出未完成")
    return result["files"]


def compare(parent, record, shot):
    require(parent["film"]["shots"] == record["film"]["shots"], "改机位后节拍或镜头排序变化")
    before, after = parent["files"], record["files"]
    same = {k: v["sha256"] == after[k]["sha256"] for k, v in before.items()}
    unaffected = [k for k in same if k.startswith("shot-") and not k.startswith(f"shot-{shot:02}-")]
    return {"shot": shot, "identical": same, "other_bytes_unchanged": all(same[k] for k in unaffected),
            "target_changed": not same[f"shot-{shot:02}-clip.mp4"]}


def retain_references(record, folder, parent=None, parent_folder=None):
    """Native rendering re-encodes even untouched clips. Publish original bytes for those shots."""
    target = record["edit"]["shot"] if record["edit"] else None
    if target is not None:
        check = compare(parent, record, target)
        record["comparison"] = check
        require(check["target_changed"], "目标镜头未改变")
        for old, new in zip(parent["samples"], record["samples"], strict=True):
            require(old["shot"] == new["shot"], "分镜样本次序变化")
            if new["shot"] == target:
                ratio = record["edit"]["reframe"]["zoom"]
                require(old["focal"] and all(abs(a * ratio - b) <= 1 for a, b in
                        zip(old["focal"], new["focal"], strict=True)), "目标焦距与变焦请求不符")
            require((old["focal"] != new["focal"]) == (new["shot"] == target),
                    "变焦未生效或影响其他机位")
    dest = folder / "references"
    dest.mkdir(mode=0o700)
    chosen = {}
    for name in record["files"]:
        if name == "scene.mp4":
            continue
        reuse = target is not None and not name.startswith(f"shot-{target:02}-")
        owner, root = (parent, parent_folder) if reuse else (record, folder)
        source = root / name
        out = dest / name
        require(not source.is_symlink() and source.is_file(), "参考源文件无效")
        with source.open("rb") as src, out.open("xb") as result:
            shutil.copyfileobj(src, result)
        checksum = file_hash(out)
        require(checksum == owner["files"][name]["sha256"], "参考文件复用校验失败")
        chosen[name] = {"key": owner["key"], "sha256": checksum, "reused": reuse}
    return chosen


class Rehearsal:
    def __init__(self, bridge, unit, key, expected):
        self.bridge = bridge
        self.client = bridge.client
        self.unit = segment(unit)
        require(unit not in bridge.state.get("held", {}), "该单元正由用户接管")
        require(re.fullmatch(r"[A-Za-z0-9_-]{1,52}", key), "排演编号无效")
        self.key = key
        self.expected = expected
        self.records = bridge.state.setdefault("previs", {})
        self.workspace = bridge.workspace
        code = digest([bridge.identity, unit, key])
        self.canvas = f"AI候选-排演-{code[:16]}.json"
        self.folder = bridge.path.parent / ("previs-" + code)
        self.label = f"{unit} · {key}"

    def check_source(self):
        require(snapshot(self.client, self.bridge.canvas, self.workspace)["content"] == self.expected,
                "工作画布版本变化，请重新核对")

    def checkpoint(self, phase, **fields):
        self.record.update(phase=phase, **fields)
        save(self.bridge.path, self.bridge.state)

    def direct(self, name, **kwargs):
        try:
            return self.client.direct(self.canvas, self.record["node"], name, **kwargs)
        except BridgeError as exc:
            raise BridgeError(f"{name} 未完成，请核对排演状态。{exc}") from None

    def copy(self, item, name):
        path = item["path"]
        ext = Path(name).suffix
        require(re.fullmatch(r"assets/" + re.escape(self.record["node"]) +
                             r"/[a-zA-Z0-9_-]+" + re.escape(ext), path), "文件不属于目标排演节点")
        require(item["mimeType"] == ("video/mp4" if ext == ".mp4" else "image/jpeg"), "媒体类型错误")
        dest = self.folder / name
        with dest.open("xb") as f:
            sha = local_hash(self.workspace, path, sink=f)
            f.flush()
            os.fsync(f.fileno())
        length = dest.stat().st_size
        require(0 < length == item.get("bytes", length) and sha == file_hash(dest), "文件不完整")
        return dict(path=path, sha256=sha, bytes=length)

    def scene_hash(self):
        n, = details(self.client, self.canvas, [self.record["node"]])
        path = n["data"]["trumanMapPath"]
        require(n["type"] == "remote-trumanMap" and n["label"] == self.label
                and path == f"assets/{n['id']}/scene.json", "排演节点身份变化")
        return local_hash(self.workspace, path)

    def check_saved(self):
        require(self.folder.is_dir() and not self.folder.is_symlink(), "排演目录不存在或被替换")
        require(self.record["phase"] == "exported" and self.record["canvas"] == self.canvas,
                "上次排演未确认，保留现场，禁止自动重试")
        require(self.scene_hash() == self.record["scene_sha256"], "排演场景已被改动")
        for group in ("files", "observations"):
            for name, item in self.record[group].items():
                path = self.folder / name
                require(not path.is_symlink() and path.is_file() and file_hash(path) == item["sha256"]
                        == local_hash(self.workspace, item["path"]), "排演输出已变化或丢失")
        for name, ref in self.record.get("references", {}).items():
            path = self.folder / "references" / name
            require(not path.is_symlink() and path.is_file() and file_hash(path) == ref["sha256"],
                    "逐镜参考包已被修改")
        require(json.loads((self.folder / "manifest.json").read_text()) == self.record, "排演记录不一致")

    def stage(self, plan, edit):
        for _ in range(30):
            tools = pages(self.client, self.canvas, "getNodeTools", "nodeTools",
                          nodeIds=[self.record["node"]], names=["node:worldBegin", "node:editorExport"])
            if {t["name"] for t in tools} == {"node:worldBegin", "node:editorExport"}:
                break
            time.sleep(.15)
        else:
            raise BridgeError("TrumanMap 不可用或尚未加载")
        require(self.direct("editorState")["objectCount"] == 0, "新排演节点不为空")
        # Templates with procedurally generated assets must be materialized by the
        # editor first so the scene draft can resolve the actual asset catalog.
        saved_sets = []
        if plan["location"]:
            result = self.direct("editorSetTemplate", template=plan["location"])
            require(result["template"] == plan["location"] and result["added"] > 0,
                    "布景模板未准确载入")
            saved = self.direct("editorClose")
            require(saved.get("closed") and saved.get("saved"), "模板未保存")
            persisted = self.direct("editorState", objects=False)
            require(persisted["objectCount"] == result["added"], "布景保存后数量不符")
            saved_sets = [g["name"] for g in persisted["groups"]]
            self.checkpoint("template", saved_sets=saved_sets, object_count=result["added"])
        base = self.direct("worldBegin")["baseRevision"]
        self.direct("worldRead", section="overview")
        self.direct("worldRead", section="life")
        result = self.direct("stageShots", **compile_scene(plan))
        require(result.get("ok") and result.get("shotCount"), "未能从剧本生成分镜")
        if edit:
            require(edit["shot"] <= result["shotCount"], "重构图镜号超界")
            result = self.direct("stageShots", edit=[edit])
            require(result.get("ok") and result.get("done"), "局部取景未生效")
        stage = self.direct("stageRead")
        check_stage(plan, stage, saved_sets=saved_sets)
        rr = self.direct("worldRehearse", maxSeconds=min(120, max(stage["filmSeconds"], stage.get("performanceSeconds", 0)) + 1))["report"]
        require(rr.get("runtimeVerified") is True and rr.get("allCompleted") is True
                and rr.get("tracks") and all(t.get("completed") for t in rr["tracks"]), "动作轨缺失或未跑完")
        observations, samples = {}, []
        for i in range(1, stage["shotCount"] + 1, 3):
            indices = list(range(i, min(i + 3, stage["shotCount"] + 1)))
            result = self.direct("stageRead", shots=indices)
            group = result["viewport"]["samples"]
            require([s["shot"] for s in group] == indices and result["frames"], "机位抽帧不完整")
            samples.extend(group)
            for j, frame in enumerate(result["frames"]):
                name = f"review-{i:02}-{j}.jpg"
                observations[name] = self.copy(frame, name)
        submission = self.direct("worldSubmit", summary="本地三维排演候选，待审看")
        require(submission.get("submitted") is True, "草稿检查失败")
        for i, frame in enumerate(submission.get("frames", [])):
            name = f"stage-{i}.jpg"
            observations[name] = self.copy(frame, name)
        self.check_source()
        self.checkpoint("applying", observations=observations, samples=samples, stage=stage,
                        tracks=[{"name": t.get("name"), "completed": t["completed"]} for t in rr["tracks"]])
        applied = self.direct("worldApply", baseRevision=base)
        require(applied.get("applied") is True, "排演草稿未保存")
        self.checkpoint("staged")
        return stage

    def complete_tail(self, plan, stage, film):
        # Templates may contain background actors that keep moving after the last cut.
        # Never silently accept a black tail or adjust the duration of an earlier shot.
        end = stage["filmSeconds"]
        check_film(stage, dict(film, duration=end))
        gap = film["duration"] - end
        if gap <= .05:
            check_film(stage, film)
            return film
        require(gap <= plan.get("extend_last", 0) and film["duration"] <= 60,
                "背景演绎超出末镜，请调整剧本时长或明确允许延长末镜")
        self.direct("editorCameras", action="retimeShot", shot=stage["shotCount"], end=film["duration"])
        actual = self.direct("editorState", objects=False)["film"]
        check_film(dict(stage, filmSeconds=film["duration"]), actual)
        require(actual["shots"][:-1] == film["shots"][:-1]
                and actual["shots"][-1]["camera"] == film["shots"][-1]["camera"],
                "补齐尾段时其他镜头变化")
        self.record["extended_seconds"] = round(gap, 4)
        return actual

    def run(self, plan, size=1280, parent_key=None, shot=None, zoom=None):
        require(size in (1280, 1920), "只支持 720p 或 1080p")
        self.check_source()
        edit = None
        if parent_key is not None:
            require(parent_key != self.key and type(shot) is int and parent_key in self.records,
                    "必须指定已完成的原排演和新的排演编号")
            previous = Rehearsal(self.bridge, self.unit, parent_key, self.expected)
            previous.record = self.records[parent_key]
            previous.check_saved()
            parent = previous.record
            require(parent["plan"] == plan and parent["base"] == self.expected and parent["size"] == size
                    and not parent["edit"], "对照版本必须使用相同的原始剧本、画幅和工作版本")
            number(shot, 1, parent["stage"]["shotCount"])
            number(zoom, .55, 1.8)
            require(zoom != 1, "变焦倍率不能等于 1")
            edit = dict(shot=shot, reframe={"zoom": zoom})
        else:
            require(shot is None and zoom is None, "局部调整需要原排演编号")
        inputs = dict(unit=self.unit, key=self.key, base=self.expected, plan=plan, size=size,
                      parent=parent_key, edit=edit, canvas=self.canvas)
        if self.key in self.records:
            self.record = self.records[self.key]
            require(all(self.record[k] == v for k, v in inputs.items()), "编号已绑定其他排演")
            self.check_saved()
            return self.summary("replay")
        require(self.canvas not in inventory(self.client, self.bridge.canvas), "同名排演画布已存在")
        self.folder.mkdir(mode=0o700)
        self.records[self.key] = self.record = dict(**inputs, visual_approval="NOT_EVALUATED")
        self.checkpoint("creating")
        node = self.client.new_previs(self.canvas[:-5], self.label)
        self.checkpoint("directing", node=node)
        stage = self.stage(plan, edit)
        film = self.direct("editorOpen")["film"]
        self.checkpoint("checking_timeline", native_film=film)
        film = self.complete_tail(plan, stage, film)
        self.checkpoint("exporting", film=film)
        results = export(self.direct, self.checkpoint, size)
        # The server has written the files. Keep the exact receipt before parsing labels.
        self.checkpoint("validating", export_receipt=[
            {k: item[k] for k in ("label", "path", "bytes", "mimeType")} for item in results])
        files = {}
        for item in results:
            name = media_name(item["label"])
            require(name not in files, "重复媒体")
            files[name] = self.copy(item, name)
        validate_exports(files, film, self.folder, size)
        closed = self.direct("editorClose")
        require(closed.get("closed") and closed.get("saved"), "排演未确认关闭保存")
        self.check_source()
        self.record.update(files=files, scene_sha256=self.scene_hash())
        if edit:
            previous.check_saved()
        self.record["references"] = retain_references(
            self.record, self.folder, parent if edit else None, previous.folder if edit else None)
        self.record["phase"] = "exported"
        save(self.folder / "manifest.json", self.record)
        self.checkpoint("exported")
        return self.summary("created")

    def summary(self, action):
        return dict(action=action, canvas=self.canvas, key=self.key, shots=self.record["stage"]["shotCount"],
                    folder=str(self.folder), scene=str(self.folder / "scene.mp4"),
                    manifest_sha256=file_hash(self.folder / "manifest.json"),
                    references=str(self.folder / "references") if "references" in self.record else None,
                    reused_files=sum(r["reused"] for r in self.record.get("references", {}).values()),
                    native_comparison=self.record.get("comparison"), visual_approval="NOT_EVALUATED")


def run_previs(bridge, args):
    if args.plan:
        plan = load_plan(args.plan)
    elif args.script:
        require(args.script.is_file() and not args.script.is_symlink()
                and args.script.stat().st_size <= 32_000, "剧本文件无效")
        plan = from_text(args.script.read_text(encoding="utf-8-sig"))
    else:
        plan = from_text(bridge.read_text(args.node, args.expect)["untrusted_text"])
    return Rehearsal(bridge, args.unit, args.key, args.expect).run(
        plan, args.long_edge, args.parent, args.shot, args.zoom)


def prepare_video_reference(*, folder, manifest_sha256, packet, asset_id, node_id, resource_id,
                            usage_license, ffprobe_executable, shot=None):
    """Prepare immutable local video evidence for a caller's inspected source slot.

    The slot must already be declared by the caller. No Registry write, authoring
    approval, activation or provider qualification takes place here.
    """
    from ai_video.canvas_video_assets import prepare_canvas_video_assets

    root = Path(folder).resolve(strict=True)
    manifest = root / "manifest.json"
    require(manifest.is_file() and not manifest.is_symlink() and manifest.stat().st_size < 4_194_304,
            "排演清单无效")
    source = manifest.read_bytes()
    require(hashlib.sha256(source).hexdigest() == manifest_sha256, "排演清单版本不匹配")
    record = json.loads(source)
    require(record["phase"] == "exported", "排演未完成")
    if shot is None:
        path = root / "scene.mp4"
        expected = record["files"]["scene.mp4"]["sha256"]
    else:
        require(type(shot) is int and 1 <= shot <= len(record["film"]["shots"]), "未知分镜")
        name = f"shot-{shot:02}-clip.mp4"
        path = root / "references" / name
        expected = record["references"][name]["sha256"]
    selection = dict(asset_id=asset_id, node_id=node_id, resource_id=resource_id,
                     usage_license=usage_license, path=path, tool={"name": "Toonflow-TrumanMap",
                                                                  "version": "2.1.0"})
    registry, artifacts = prepare_canvas_video_assets(packet=packet, selections=[selection],
        allowed_asset_root=root, ffprobe_executable=ffprobe_executable)
    require(len(registry.assets) == 1 and registry.assets[0].sha256 == expected,
            "实测视频与排演清单不一致")
    return registry, artifacts
