"""Independent editorial veto for Toonflow review copies. No provider or production writes.

The trusted host owns the roster and collects each named agent's answers separately.
Local JSON is not proof of identity, perception, or human acceptance.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re

from scripts.toonflow_bridge import digest, save
from scripts.toonflow_direction import unique
from scripts.toonflow_media import probe, run, source_file
from scripts.toonflow_session import BridgeError, require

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


def brief(root):
    spec = read(root / "brief.json")
    require(set(spec) == {"director", "editor", "reviewers", "goal"}
            and note(spec["goal"]) and type(spec["reviewers"]) is list
            and 1 <= len(spec["reviewers"]) <= 200, "缺少导演目标或审片名单")
    crew = [spec["director"], spec["editor"], *spec["reviewers"]]
    require(all(isinstance(x, str) and NAME.fullmatch(x) for x in crew)
            and len(set(crew)) == len(crew), "导演、剪辑和独立审片员须分开")
    return spec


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
    return times, peaks, round(float(v["duration"])*1000)


def request(path, sha, spec, timeline=None):
    source_file(path, sha)
    times, peaks, duration = scan(path)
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
    return dict(schema="toonflow-screening/1", sha256=sha, brief=spec, frames=len(times),
                duration_ms=duration, topics=list(TOPICS), cuts=cuts,
                timeline=timeline.composition_fingerprint if timeline is not None else None)


def verdict(req, reports):
    """A substantiated defect is actionable even when the reviewer only has samples."""
    roster = set(req["brief"]["reviewers"])
    require(set(reports) <= roster, "名单外审片员")
    repairs, missing = [], []
    full = False
    covered = set()
    required = set(TOPICS) | {"cut-" + str(x["frame"]) for x in req["cuts"]}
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
            require(type(row) is dict and row.keys() == {"topic", "start_ms", "end_ms",
                    "finding", "verdict", "action", "instruction"}, "观察记录字段不完整")
            topic, start, end = row["topic"], row["start_ms"], row["end_ms"]
            require(topic in required and note(row["finding"]) and type(start) is int
                    and type(end) is int and 0 <= start < end <= req["duration_ms"]
                    and row["verdict"] in ("pass", "fail", "not_evaluated"), "需要有效时段与审片结论")
            if topic.startswith("cut-"):
                ms = next(c["ms"] for c in req["cuts"] if topic == f"cut-{c['frame']}")
                require(start < ms < end, "观察范围没有跨过指定切点")
            if row["verdict"] == "fail":
                require(row["action"] in FIXES and note(row["instruction"]), "否决须给出可执行返修")
                repairs.append(dict(row, reviewer=who))
            else:
                require(row["action"] is None and row["instruction"] is None, "非否决项不可触发返修")
                if row["verdict"] == "pass":
                    if (r["viewing"] == "full_av_1x"
                            or (topic == "audio" and r["viewing"] == "audio")
                            or (topic not in ("audio", "story", "performance") and r["viewing"] == "frames")):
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
    answers = folder / "answers"
    require(answers.resolve() == answers and not (folder / "rejected.json").exists(), "候选已否决或路径异常")
    req = read(folder / "request.json")
    require(req["schema"] == "toonflow-screening/1" and req["sha256"] == sha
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
