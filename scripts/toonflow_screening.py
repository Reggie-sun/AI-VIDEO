"""Independent editorial veto for Toonflow review copies. No provider or production writes.

The trusted host owns the roster and collects each named agent's answers separately.
Local JSON is not proof of identity, perception, or human acceptance.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re

from scripts.toonflow_bridge import digest, save
from scripts.toonflow_direction import unique
from scripts.toonflow_media import probe, run, source_file
from scripts.toonflow_session import BridgeError, require

SCHEMA = "toonflow-screening/2"
TOPICS = ("story", "performance", "continuity", "camera", "audio")
FIXES = ("recut", "sound", "pickup", "rewrite")
NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")


def read(path):
    require(not path.is_symlink() and path.is_file() and path.stat().st_size <= 2**20,
            "缺少有效审片记录")
    obj = json.loads(path.read_bytes(), object_pairs_hook=unique)
    require(type(obj) is dict, "审片记录格式无效")
    return obj


def note(value):
    return isinstance(value, str) and 0 < len(value.strip()) <= 2000


def _handoff(root, binding):
    """Use actual operator-marked media windows, never infer playback time from a draft."""
    require(type(binding) is dict and set(binding) == {"rehearsal_sha256", "video_sha256", "windows"}
            and all(isinstance(binding[k], str) and re.fullmatch("[a-f0-9]{64}", binding[k])
                    for k in ("rehearsal_sha256", "video_sha256"))
            and type(binding["windows"]) is dict, "缺少排演与成片绑定")
    path = root / "rehearsal.json"
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 8*1024**2,
            "缺少有效导演排演")
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == binding["rehearsal_sha256"], "导演排演已变化")
    report = json.loads(raw, object_pairs_hook=unique)
    require(report.get("scope") == "offline_drama_rehearsal" and report.get("design_gaps") == []
            and report.get("can_submit") is False, "排演仍缺必要证据")
    rows = report.get("action_review", {}).get("checks")
    require(type(rows) is list and 0 < len(rows) <= 100
            and len(rows) == len(binding["windows"])
            and {row["id"] for row in rows} == set(binding["windows"]), "动作时段与排演不对应")
    result = []
    for row in rows:
        span = binding["windows"][row["id"]]
        events = row["events"]
        require(row.get("missing") == [] and row["occurrence_id"] in report["shots"]
                and type(span) is list and len(span) == 2
                and type(events) is list and 2 <= len(events) <= 12
                and all(note(x) for x in events) and len(set(events)) == len(events),
                "动作证据、事件或镜号不完整")
        result.append(dict(id=row["id"], start_ms=span[0], end_ms=span[1], basis="motion",
                           question=row["question"], events=events, shot=row["occurrence_id"],
                           actors=row["actors"], must_see=row["must_see"]))
    return result


def brief(root):
    spec = read(root / "brief.json")
    require(set(spec) - {"checks", "action_plan"} == {"director", "editor", "reviewers", "goal"}
            and note(spec["goal"]) and type(spec["reviewers"]) is list
            and 1 <= len(spec["reviewers"]) <= 200, "缺少导演目标或审片名单")
    crew = [spec["director"], spec["editor"], *spec["reviewers"]]
    require(all(isinstance(x, str) and NAME.fullmatch(x) for x in crew)
            and len(set(crew)) == len(crew), "导演、剪辑和独立审片员须分开")
    checks = spec.get("checks", [])
    require(type(checks) is list and len(checks) <= 100, "导演检查项须为列表")
    actions = _handoff(root, spec["action_plan"]) if "action_plan" in spec else []
    seen = set()
    for i, row in enumerate(checks + actions):
        fields = {"id", "start_ms", "end_ms", "basis", "question"}
        if i >= len(checks):
            fields |= {"events", "shot", "actors", "must_see"}
        require(type(row) is dict and set(row) == fields
                and isinstance(row["id"], str) and NAME.fullmatch(row["id"]) and row["id"] not in seen
                and type(row["start_ms"]) is int and type(row["end_ms"]) is int
                and 0 <= row["start_ms"] < row["end_ms"] <= 120000
                and row["basis"] in ("frames", "audio", "motion") and note(row["question"]),
                "导演检查项缺少唯一编号、有效时段、证据类型或具体问题")
        seen.add(row["id"])
    if actions:
        spec["checks"] = checks + actions
    return spec


def visual_checks(times, frames, changes, duration):
    """Nominate spans by presentation time, never decide whether a fade or hold is intentional."""
    import numpy as np

    dark = np.array([np.mean(f <= 16) >= .98 for f in frames])
    windows = []

    def mark(mask, kind, min_us, question):
        edges = np.flatnonzero(np.diff(np.r_[False, mask, False])).tolist()
        for i, j in zip(edges[::2], edges[1::2]):
            stop = times[j] if j < len(times) else duration * 1000
            if stop - times[i] >= min_us:
                windows.append(dict(topic=f"{kind}-{i}", start_ms=times[i] // 1000,
                                    end_ms=min(duration, (stop+999)//1000),
                                    basis="motion", question=question))

    mark(dark, "black", 200000, "连续近黑画面是否打断动作或遮掉关键信息？")
    # A still run starts at the frame preceding its first low-difference pair.
    pairs = (np.asarray(changes[1:]) <= .2) & ~dark[:-1] & ~dark[1:]
    mark(np.r_[pairs, False], "hold", 500000, "画面近乎不动，核实是有意停顿还是冻结。")
    # Very short heads or tails can be remnants from a previous edit. Require
    # a locally dominant change to avoid treating ordinary motion as a cut.
    for i in range(1, len(times)):
        if min(times[i], duration * 1000 - times[i]) > 150000:
            continue
        adjacent = max(changes[i-1], changes[i+1] if i+1 < len(times) else 0)
        if changes[i] >= max(24, 2 * adjacent):
            windows.append(dict(topic=f"flash-{i}", start_ms=max(0, times[i]//1000 - 150),
                                end_ms=min(duration, times[i]//1000 + 150), basis="motion",
                                question="片头或片尾是否混入极短的其他镜头？"))
    return sorted(windows, key=lambda item: item["start_ms"])


def scan(path):
    """Index frames in presentation order. Differences nominate cuts, never prove an error."""
    import numpy as np

    v, _ = probe(path)
    count = int(v["nb_frames"])
    require(count <= 14400, "审看片帧数过多")
    args = ("-v", "error", "-protocol_whitelist", "file", "-i", path)
    stamps = json.loads(run("ffprobe", *args, "-select_streams", "v:0", "-show_frames",
                            "-show_entries", "frame=best_effort_timestamp_time", "-of", "json"))
    times = [round(float(row["best_effort_timestamp_time"])*1000000) for row in stamps["frames"]]
    raw = run("ffmpeg", "-nostdin", "-xerror", *args, "-map", "0:v:0", "-frames:v", str(count+1),
              "-vf", "scale=128:72:flags=area,format=gray", "-vsync", "0", "-f", "rawvideo", "-")
    require(len(raw) == count*128*72 and len(times) == count
            and all(x < y for x, y in zip(times, times[1:])), "帧时序或完整解码失败")
    frames = np.frombuffer(raw, dtype=np.uint8).reshape(count, -1)
    changes = [0.0] + [float(np.abs(b.astype(np.int16)-a).mean())
                       for a, b in zip(frames, frames[1:])]
    peaks = [i for i in range(1, count) if changes[i] >= 12
             and changes[i] > changes[i-1] and (i+1 == count or changes[i] >= changes[i+1])]
    duration = round(float(v["duration"])*1000)
    require(times[0] >= 0 and times[-1] < duration*1000, "画面时间戳超出时长")
    return times, peaks, duration, visual_checks(times, frames, changes, duration)


def request(path, sha, spec, timeline=None):
    source_file(path, sha)
    times, peaks, duration, windows = scan(path)
    source_file(path, sha)
    boundaries = {}
    if timeline is not None:
        from ai_video.production.junction_review import derive_junction_inventory
        require(timeline.total_frames == len(times), "时间线与审看片帧数不同")
        for j in derive_junction_inventory(timeline):
            require(0 < j.frame < len(times) and abs(times[j.frame]-j.time_ms*1000) <= 1000,
                    "时间线与实际切点错位")
            boundaries[j.frame] = j.junction_id
    cuts = [{"frame": i, "ms": round(times[i]/1000), "junction": boundaries.get(i)}
            for i in sorted(set(peaks) | set(boundaries))]
    if "action_plan" in spec:
        require(spec["action_plan"]["video_sha256"] == sha, "动作时段绑定了其他成片")
    for row in spec.get("checks", []):
        require(row["end_ms"] <= duration, "检查时段超出当前片长")
        windows.append(dict(topic="check-" + row["id"], start_ms=row["start_ms"],
                            end_ms=row["end_ms"], basis=row["basis"], question=row["question"]))
        if "events" in row:
            windows[-1].update({k: row[k] for k in ("events", "shot", "actors", "must_see")})
    return dict(schema=SCHEMA, sha256=sha, brief=spec, frames=len(times), checks=windows,
                duration_ms=duration, topics=list(TOPICS), cuts=cuts,
                timeline=timeline.composition_fingerprint if timeline is not None else None)


def verdict(req, reports):
    """A substantiated defect is actionable even when the reviewer only has samples."""
    roster = set(req["brief"]["reviewers"])
    require(set(reports) <= roster, "名单外审片员")
    repairs, missing = [], []
    full = False
    covered = set()
    windows = {item["topic"]: item for item in req["checks"]}
    required = set(TOPICS) | set(windows) | {"cut-" + str(x["frame"]) for x in req["cuts"]}
    for who in sorted(roster):
        if who not in reports:
            missing.append(dict(reviewer=who, reason="no_response"))
            continue
        r = reports[who]
        require(set(r) == {"request", "reviewer", "viewing", "observations"}
                and r["request"] == digest(req) and r["reviewer"] == who
                and r["viewing"] in ("full_av_1x", "frames", "audio", "partial", "unavailable")
                and type(r["observations"]) is list, "审片身份、版本或观看方式不符")
        full |= (r["viewing"] == "full_av_1x"
                 and {"story", "performance", "audio"} <= {
                     row.get("topic") for row in r["observations"]
                     if isinstance(row, dict) and row.get("verdict") == "pass"})
        if not r["observations"] or r["viewing"] == "unavailable":
            missing.append(dict(reviewer=who, reason="no_evidence"))
        for row in r["observations"]:
            require(type(row) is dict and isinstance(row.get("topic"), str), "观察记录字段不完整")
            fields = {"topic", "start_ms", "end_ms", "finding", "verdict", "action", "instruction"}
            events = windows.get(row["topic"], {}).get("events")
            if events and row.get("verdict") == "pass":
                fields.add("events_ms")
            require(row.keys() == fields, "观察记录字段或动作时间不完整")
            topic, start, end = row["topic"], row["start_ms"], row["end_ms"]
            require(topic in required and note(row["finding"]) and type(start) is int
                    and type(end) is int and 0 <= start < end <= req["duration_ms"]
                    and row["verdict"] in ("pass", "fail", "not_evaluated"), "需要有效时段与审片结论")
            if topic.startswith("cut-"):
                ms = next(c["ms"] for c in req["cuts"] if topic == f"cut-{c['frame']}")
                require(start < ms < end, "观察范围没有跨过指定切点")
            window = windows.get(topic)
            if window is not None:
                require(start <= window["start_ms"] and end >= window["end_ms"],
                        "观察没有覆盖完整的指定时段")
            if row["verdict"] == "fail":
                require(row["action"] in FIXES and note(row["instruction"]), "否决须给出可执行返修")
                repairs.append(dict(row, reviewer=who))
            else:
                require(row["action"] is None and row["instruction"] is None, "非否决项不可触发返修")
                if row["verdict"] == "pass":
                    if events:
                        stamps = row["events_ms"]
                        require(type(stamps) is dict and set(stamps) == set(events)
                                and all(type(t) is int and window["start_ms"] <= t < window["end_ms"]
                                        for t in stamps.values())
                                and all(stamps[x] < stamps[y] for x, y in zip(events, events[1:])),
                                "动作缺时刻、超出时段或顺序不符")
                    basis = window["basis"] if window else (
                        "audio" if topic == "audio" else
                        "motion" if topic in ("story", "performance") else "frames")
                    if r["viewing"] in ("full_av_1x", basis):
                        covered.add(topic)
                else:
                    missing.append(dict(reviewer=who, reason="not_evaluated", topic=topic))
    if not full:
        missing.append(dict(reason="full_av_1x_required"))
    if required - covered:
        missing.append(dict(reason="coverage", unchecked=sorted(required-covered)))
    return dict(request=digest(req), sha256=req["sha256"], answers=digest(reports),
                decision="REJECT" if repairs else "NOT_EVALUATED" if missing else "READY_FOR_REVIEW",
                repairs=repairs, missing=missing, final_acceptance="NOT_EVALUATED")


@contextmanager
def locked(root, sha):
    require(root.is_dir() and root.resolve() == root, "请使用本机独立审片目录的真实绝对路径")
    folder = root / sha
    folder.mkdir(mode=0o700, exist_ok=True)
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield folder
    finally:
        os.close(fd)


def screen(root, path, sha, timeline=None, *, publish=None):
    """Bind a stable brief per exact copy, with an irreversible veto in this workspace."""
    require(isinstance(sha, str) and re.fullmatch("[a-f0-9]{64}", sha), "候选摘要无效")
    with locked(root, sha) as folder:
        req = request(path, sha, brief(root), timeline)
        previous = folder / "request.json"
        if previous.exists() and read(previous).get("schema") == "toonflow-screening/1":
            old = read(previous)
            require(old.get("sha256") == sha, "旧版审片对象错误")
            if (folder / "rejected.json").exists():
                rejected = read(folder / "rejected.json")
                require(rejected.get("request") == digest(old) and rejected.get("decision") == "REJECT",
                        "旧版否决记录异常")
                require(publish is None, "旧版已否决，停止回传")
                return rejected
            folder = folder / "v2"
            require(not folder.is_symlink(), "审片升级目录无效")
            folder.mkdir(mode=0o700, exist_ok=True)
        target = folder / "request.json"
        if target.exists():
            require(read(target) == req, "审片任务、名单或时间线发生变化")
        else:
            save(target, req)
        answer_dir = folder / "answers"
        answer_dir.mkdir(mode=0o700, exist_ok=True)
        require(not answer_dir.is_symlink(), "审片答卷目录无效")
        veto = folder / "rejected.json"
        if veto.exists():
            result = read(veto)
            require(result["request"] == digest(req) and result["decision"] == "REJECT", "否决记录异常")
        else:
            reports = {p.stem: read(p) for p in answer_dir.glob("*.json")}
            result = verdict(req, reports)
            if result["decision"] == "REJECT":
                save(veto, result)
        save(folder / "decision.json", result)
        if publish is None:
            return result
        require(result["decision"] == "READY_FOR_REVIEW",
                "独立审片否决或证据不足，已停止回传，详见候选目录 decision.json")
        source_file(path, sha)
        require(brief(root) == req["brief"] and not veto.exists()
                and digest({p.stem: read(p) for p in answer_dir.glob("*.json")}) == result["answers"],
                "回传前独立审片证据已变化")
        return publish()


def verify_for_board(root, sha):
    """Reopen the producer's result in the separate browser process, including on resume."""
    require(isinstance(sha, str) and re.fullmatch("[a-f0-9]{64}", sha), "候选摘要无效")
    folder = root / sha
    require(folder.resolve() == folder and not (folder / "rejected.json").exists(), "候选已否决或路径异常")
    if read(folder / "request.json").get("schema") == "toonflow-screening/1":
        folder = folder / "v2"
    answers = folder / "answers"
    require(answers.resolve() == answers and not (folder / "rejected.json").exists(), "候选已否决或路径异常")
    req = read(folder / "request.json")
    require(req["schema"] == SCHEMA and req["sha256"] == sha
            and brief(root) == req["brief"], "独立审片对象变化")
    reports = {p.stem: read(p) for p in answers.glob("*.json")}
    result = verdict(req, reports)
    require(result["decision"] == "READY_FOR_REVIEW" and read(folder / "decision.json") == result,
            "独立审片没有完成或意见已变化")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screening", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--timeline", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        tl = None
        if args.timeline:
            from ai_video.production.models import ResolvedTimeline
            tl = ResolvedTimeline.model_validate_json(args.timeline.read_bytes())
        result = screen(args.screening, args.source, args.sha256, tl)
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result["decision"] == "READY_FOR_REVIEW" else 2
    except Exception as exc:
        print(json.dumps({"error": str(exc) if isinstance(exc, BridgeError) else type(exc).__name__}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
