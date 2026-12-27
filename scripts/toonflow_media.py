"""Local evidence and sound repair for a review copy, never a Production activation."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile

from scripts.toonflow_bridge import save
from scripts.toonflow_session import BridgeError, require


def checksum(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def source_file(path, expected):
    require(path.is_file() and not path.is_symlink() and path.suffix.lower() == ".mp4",
            "需要本地 MP4 原件")
    require(checksum(path) == expected, "片源版本已变化")


def run(*args, timeout=120):
    return subprocess.check_output(args, stderr=subprocess.DEVNULL, timeout=timeout)


def probe(path):
    data = json.loads(run("ffprobe", "-v", "error", "-protocol_whitelist", "file",
                          "-show_entries", "stream=codec_type,codec_name,width,height,sample_rate,channels,"
                          "nb_frames,start_time,duration,time_base:format=duration", "-of", "json", path))
    videos = [s for s in data["streams"] if s["codec_type"] == "video"]
    sounds = [s for s in data["streams"] if s["codec_type"] == "audio"]
    require(len(videos) == 1 and len(sounds) == 1, "审看片需要单路画面和单路原声")
    v, a = videos[0], sounds[0]
    seconds = float(v["duration"])
    require(v["codec_name"] == "h264" and 0 < seconds <= 120 and int(v["nb_frames"]) > 0
            and 0 < v["width"] <= 4096 and 0 < v["height"] <= 4096
            and abs(seconds - float(a["duration"])) <= .15
            and abs(float(a["start_time"])) < .001 and abs(float(v["start_time"])) < .001
            and int(a["sample_rate"]) in (44100, 48000) and a["channels"] in (1, 2),
            "片源格式、时长或音画起点不支持")
    return v, a


def picture(path):
    # Include packet timestamps and duration. A new container can use a different timescale.
    packets = json.loads(run("ffprobe", "-v", "error", "-protocol_whitelist", "file",
                             "-select_streams", "v:0", "-show_packets", "-show_data_hash", "sha256",
                             "-show_entries", "packet=pts_time,dts_time,duration_time,data_hash",
                             "-of", "json", path))["packets"]
    require(packets and all("data_hash" in p and "pts_time" in p for p in packets), "没有帧摘要")
    return hashlib.sha256(json.dumps(packets, sort_keys=True).encode()).hexdigest()


def pcm(path, rate, channels):
    import numpy as np

    data = run("ffmpeg", "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file",
               "-i", path, "-map", "0:a:0", "-ac", str(channels), "-ar", str(rate), "-f", "f32le", "-")
    values = np.frombuffer(data, "<f4").reshape(-1, channels)
    require(len(values) and np.isfinite(values).all(), "音频不可用")
    return values


def impacts(samples, rate, start, end):
    """Detect isolated attacks by short-window high frequency energy and local prominence."""
    import numpy as np

    block = rate // 100
    delta = np.diff(samples, axis=0)
    count = len(delta) // block
    power = np.mean(delta[:count*block].reshape(count, -1).astype(float)**2, axis=1)
    db = 10 * np.log10(power + 1e-14)
    low, high = round(start*100), round(end*100)
    require(10 <= low < high <= count-10, "检测窗口超出音轨")
    hits = []
    for i in range(low, high):
        if db[i] < -48 or db[i] < max(db[i-3:i+4]):
            continue
        if db[i] - max(min(db[i-9:i]), min(db[i+1:i+10])) < 8:
            continue
        if hits and i - hits[-1] < 8:
            if db[i] > db[hits[-1]]:
                hits[-1] = i
        else:
            hits.append(i)
    return [{"time": i/100, "level_db": round(float(db[i]), 2)} for i in hits]


def analyze(path, expected, cue=None, *, before=.25, after=.58):
    """Invoke the project's read-only video-analysis MCP on the actual bytes."""
    import numpy as np

    source_file(path, expected)
    v, a = probe(path)
    rate = int(a["sample_rate"])
    samples = pcm(path, rate, a["channels"])
    peak = float(np.max(np.abs(samples)))
    require(.0001 < peak < 1.01, "音频静音或过载")
    repo = Path(__file__).resolve().parents[1]
    client = Path.home() / ".local/share/ai-video/video-analysis-mcp/bin/python"
    result = json.loads(subprocess.check_output(
        [client, "-B", "-m", "ai_video_mcp.analysis_client", path], cwd=repo, timeout=160,
        stderr=subprocess.DEVNULL, env={"PATH": os.defpath + ":" + str(Path.home() / "miniconda3/bin"),
                                         "PYTHONPATH": str(repo / "src"), "HOME": str(Path.home())}))
    require(not result.get("isError"), "视频分析服务未完成")
    report = result.get("structuredContent") or json.loads(result["content"][0]["text"])
    report = report.get("result", report)
    summary = report["analysis_summary"]
    require(report["video_path"] == str(path) and summary["has_audio"] is True
            and summary["frames_extracted"] > 0, "审片证据与片源不匹配")
    source_file(path, expected)
    evidence = dict(sha256=expected, video=v, audio=a, peak=peak, picture=picture(path),
                    tool="video-analysis.video_analyze", summary=summary,
                    semantic_review="NOT_EVALUATED", final_acceptance="NOT_EVALUATED")
    if cue is not None:
        require(math.isfinite(cue), "接触时间无效")
        hits = impacts(samples, rate, cue-before, cue+after)
        evidence.update(cue=cue, attacks=hits, one_attack_near_cue=(
            len(hits) == 1 and abs(hits[0]["time"]-cue) <= .05))
    return evidence


def patch(samples, rate, cue, room_start, foley, foley_cue, gain):
    """Replace only the cue window, crossfade matching room tone, and place one foley onset."""
    import numpy as np

    require(all(math.isfinite(x) for x in (cue, room_start, foley_cue, gain))
            and room_start >= 0 and .1 <= gain <= 1, "拟音参数无效")
    start, stop = round((cue-.25)*rate), round((cue+.58)*rate)
    n, bed = stop-start, round(room_start*rate)
    require(0 <= start < stop <= len(samples) and bed+n <= len(samples)
            and (bed+n <= start or bed >= stop), "环境声采样与修复范围冲突")
    window = samples[bed:bed+n].copy()
    require(not impacts(samples, rate, room_start, room_start+n/rate), "底声选区含明显敲击")
    old = samples[start:stop]
    width = round(rate*.06)
    edge = np.linspace(0, math.pi/2, width)[:, None]
    window[:width] = old[:width]*np.cos(edge)+window[:width]*np.sin(edge)
    window[-width:] = old[-width:]*np.sin(edge)+window[-width:]*np.cos(edge)
    at = round(foley_cue*rate)
    length = round(rate*.34)
    require(at >= 0 and at+length <= len(foley), "拟音选区越界")
    hit = foley[at:at+length].copy()
    fade = round(rate*.12)
    hit[-fade:] *= np.linspace(1, 0, fade)[:, None]
    offset = round(cue*rate) - start
    window[offset:offset+length] += hit*gain
    require(float(abs(window).max()) < .98, "局部修补会过载")
    result = samples.copy()
    result[start:stop] = window
    return result


def repair(path, original, out, *, room_start, foley, foley_sha256, foley_cue, gain, level_db=0):
    import numpy as np

    source_file(path, original["sha256"])
    require(not out.exists() and not out.is_symlink() and out.suffix == ".mp4", "保留旧版，请使用空输出位置")
    require(foley.is_file() and not foley.is_symlink() and foley.suffix.lower() == ".wav"
            and checksum(foley) == foley_sha256, "拟音文件不匹配")
    require(len(original["attacks"]) > 1, "仅处理已定位的重复撞击")
    a = original["audio"]
    rate, channels, cue = int(a["sample_rate"]), a["channels"], original["cue"]
    raw = pcm(path, rate, channels)
    sound = pcm(foley, rate, channels)
    changed = patch(raw, rate, cue, room_start, sound, foley_cue, gain)
    require(math.isfinite(level_db) and -12 <= level_db <= 12, "整体增益超出范围")
    changed *= 10**(level_db / 20)
    require(float(abs(changed).max()) < .95, "整体增益可能导致过载")
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        candidate = Path(temp) / "candidate.mp4"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file",
                        "-i", path, "-f", "f32le", "-ar", str(rate), "-ac", str(channels), "-i", "pipe:0",
                        "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "224k",
                        "-movflags", "+faststart", candidate], input=changed[:round(rate*float(a["duration"]))].tobytes(),
                       timeout=90, check=True, stderr=subprocess.DEVNULL)
        require(picture(candidate) == original["picture"], "画面或时间戳变化")
        repaired = pcm(candidate, rate, channels)
        n = min(len(raw), len(repaired))
        outside = np.abs(np.arange(n)/rate - (cue+.165)) > .48
        correlation = float(np.corrcoef(raw[:n][outside].ravel(), repaired[:n][outside].ravel())[0, 1])
        require(correlation > .98 and abs(len(repaired) - len(raw)) <= 1024,
                "修补区外音频发生明显变化")
        require(checksum(path) == original["sha256"] and checksum(foley) == foley_sha256, "输入变化")
        os.link(candidate, out)
    return dict(room_start=room_start, level_db=level_db, foley_sha256=foley_sha256, foley_cue=foley_cue,
                gain=gain, outside_correlation=correlation, window=[cue-.25, cue+.58])


def prepare(path, expected, folder, cue=None, correction=None):
    source_file(path, expected)
    folder.mkdir(mode=0o700, exist_ok=False)
    original = analyze(path, expected, cue)
    save(folder / "source.json", original)
    output = folder / "review.mp4"
    if correction and cue is None:
        raise BridgeError("修复必须定位接触点")
    if correction and not original["one_attack_near_cue"]:
        change = repair(path, original, output, **correction)
        result = analyze(output, checksum(output), cue)
        save(folder / "revision.json", dict(result=result, change=change))
        require(result["one_attack_near_cue"], "修订声画未通过单次撞击检测，不回传")
    else:
        import shutil
        with path.open("rb") as src, output.open("xb") as dest:
            shutil.copyfileobj(src, dest)
        source_file(output, expected)
        result, change = original, None
    packet = {"schema": "toonflow-review/1", "source": original, "change": change, "review": result}
    save(folder / "review.json", packet)
    return packet


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", type=Path, required=True)
    cli.add_argument("--sha256", required=True)
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--cue", type=float)
    cli.add_argument("--foley", type=Path)
    cli.add_argument("--foley-sha256")
    cli.add_argument("--foley-cue", type=float)
    cli.add_argument("--room-start", type=float)
    cli.add_argument("--gain", type=float, default=.3)
    cli.add_argument("--level-db", type=float, default=0)
    args = cli.parse_args()
    fields = args.foley, args.foley_sha256, args.foley_cue, args.room_start
    correction = None
    if any(x is not None for x in fields):
        require(all(x is not None for x in fields), "需要拟音文件、摘要、拟音时刻和环境声起点")
        correction = dict(foley=Path(os.path.abspath(args.foley)), foley_sha256=args.foley_sha256,
                          foley_cue=args.foley_cue, room_start=args.room_start, gain=args.gain, level_db=args.level_db)
    packet = prepare(Path(os.path.abspath(args.source)), args.sha256, Path(os.path.abspath(args.output)), args.cue, correction)
    print(json.dumps(dict(output=str(args.output), packet_sha256=checksum(args.output / "review.json"),
                          attacks=packet["review"].get("attacks")), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({"error": str(exc) if isinstance(exc, BridgeError) else type(exc).__name__},
                         ensure_ascii=False))
        raise SystemExit(1)
