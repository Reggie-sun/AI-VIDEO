"""Data-only staging for the local TrumanMap director. No model or tool names in input."""

from __future__ import annotations

import json
import math
from pathlib import Path
import re

from scripts.toonflow_session import require


def text(value, size=60):
    require(isinstance(value, str) and 0 < len(value.strip()) <= size and "\0" not in value,
            "排演文本为空或过长")
    return value.strip()


def number(value, low, high):
    require(type(value) in (int, float) and math.isfinite(value) and low <= value <= high,
            "排演时间或取景参数超出范围")
    return value


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "排演输入含重复字段")
        result[key] = value
    return result


def load_plan(path: Path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 100_000,
            "排演计划必须是本地小型 JSON 文件")
    return validate(json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique))


def from_text(source):
    script = text(source, 8000)
    matches = re.findall(r"^人物[：:]([^\n]+)$", script, re.M)
    require(len(matches) == 1, "单场剧本需一行人物名单")
    return validate({"script": script, "cast": [s.strip() for s in re.split("[、,，]", matches[0])]})


def validate(data):
    require(isinstance(data, dict) and {"script", "cast"} <= data.keys()
            <= {"script", "cast", "set", "directions", "format", "extend_last"}, "排演计划字段不完整或未支持")
    script = text(data["script"], 8000)
    require(script.startswith("第") and len(re.findall(r"^第[^\n]{1,10}场", script, re.M)) == 1,
            "每次排演只接受一个有场次标题的场景")
    cast = data["cast"]
    require(isinstance(cast, list) and 1 <= len(cast) <= 12, "演员数量应为 1 到 12")
    require(all(text(name, 40) == name and name in script for name in cast)
            and len(cast) == len(set(cast)), "演员缺失、重名或不在原文中")
    ratio = data.get("format", "16:9")
    require(ratio in ("16:9", "9:16"), "仅支持横屏或竖屏排演")
    location = text(data["set"]) if "set" in data else None
    if location:
        require(location in script.splitlines()[0], "布景与场次标题不符")
    directions = data.get("directions", [])
    require(isinstance(directions, list) and len(directions) <= 24, "动作提示超出范围")
    cues = set()
    for beat in directions:
        require(isinstance(beat, dict) and {"cue", "seconds", "blocking"} <= beat.keys()
                <= {"cue", "seconds", "who", "camera", "blocking"}, "动作单元字段不支持")
        cue = text(beat["cue"], 100)
        require(len(cue) >= 2 and script.count(cue) == 1 and cue not in cues and
                any(line.lstrip().startswith(("△", "▲")) and cue in line for line in script.splitlines()),
                "动作提示必须唯一匹配原剧本动作行")
        cues.add(cue)
        number(beat["seconds"], .4, 30)
        if "who" in beat:
            require(beat["who"] in cast, "镜头主体不在演员表")
        if "camera" in beat:
            text(beat["camera"], 24)
        actions = beat["blocking"]
        require(isinstance(actions, list) and 1 <= len(actions) <= 12, "缺少逐人动作")
        for item in actions:
            require(isinstance(item, dict) and {"who", "act"} <= item.keys()
                    <= {"who", "act", "to", "from", "until", "mark", "by"}, "走位字段不支持")
            require(item["who"] in cast, "动作角色不在演员表")
            text(item["act"], 32)
            if "to" in item:
                text(item["to"])
            require(number(item.get("from", 0), 0, 1) < number(item.get("until", 1), 0, 1),
                    "演员动作起止顺序无效")
            for key, bounds in (("mark", (120, 120, 360)), ("by", (24, 24))):
                if key in item:
                    values = item[key]
                    require(isinstance(values, list) and len(values) == len(bounds), "走位维度无效")
                    for value, limit in zip(values, bounds):
                        number(value, -limit, limit)
    result = dict(script=script, cast=cast, format=ratio, directions=directions, location=location)
    if "extend_last" in data:
        result["extend_last"] = number(data["extend_last"], 0, 5)
    return result


def compile_scene(plan):
    auto = dict(script=plan["script"], who=plan["cast"])
    if plan["directions"]:
        auto["directions"] = plan["directions"]
    return dict(auto=auto, format=plan["format"])


def check_stage(plan, stage, *, saved_sets=()):
    require(stage.get("format") == plan["format"] and type(stage.get("shotCount")) is int
            and 1 <= stage["shotCount"] <= 24 and len(stage["shots"]) == stage["shotCount"],
            "分镜数量或画幅不符合计划")
    number(stage["filmSeconds"], .3, 60)
    actors = [person["name"] for person in stage["people"]]
    require(all(actors.count(name) == 1 for name in plan["cast"]), "出场演员缺失或重复")
    sets = set(stage.get("sets", [])) | set(saved_sets)
    require(sets and (not plan["location"] or plan["location"] in sets),
            "剧本没有匹配到所需布景")
    for beat in plan["directions"]:
        for action in beat["blocking"]:
            actor = next(p for p in stage["people"] if p["name"] == action["who"])
            require(actor.get("doing") not in (None, "", "无"), "指定演员没有动作轨")


def check_film(stage, film):
    rows = film["shots"]
    require(film["format"] == stage["format"] and len(rows) == stage["shotCount"], "保存后镜头数或画幅变化")
    end = 0
    for index, row in enumerate(rows, 1):
        require(row["shot"] == index and abs(row["start"] - end) <= .02
                and row["end"] > row["start"], "分镜断裂、重叠或次序错误")
        end = row["end"]
    require(abs(end - stage["filmSeconds"]) <= .05 and abs(end - film["duration"]) <= .05,
            "预演总时长与镜头表不符")
    return rows
