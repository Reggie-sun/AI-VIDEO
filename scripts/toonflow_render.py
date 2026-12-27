#!/usr/bin/env python3
"""Local only, unactivated review with an installed AI-VIDEO environment.

Run with the repository venv, -IB and a trusted operator tool configuration.
The edit list contains media references only and cannot select executable paths.
"""

from pathlib import Path
from fractions import Fraction
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

from ai_video.production import models as m
from ai_video.production.hashing import seal_artifact, canonical_sha256
from ai_video.production.registry import registry_semantic_sha256
from ai_video.production.project import load_production_project
from ai_video.production.authoring_input import (
    authoring_input_reference,
    authoring_input_payload,
)
from ai_video.production.state_commit import (
    ProductionStateCommitter,
    PreparedArtifact,
    _canonical_yaml_bytes,
)
from ai_video.production.composition import resolve_composition
from ai_video.production.paths import canonical_video_asset_path
from ai_video.production.video_retime import VideoTimeMap, VideoTimePoint
from ai_video.production import hyperframes as hf


VERSION = "0.7.103"
TOOLS = {
    "repository",
    "browser",
    "ffmpeg",
    "ffprobe",
    "node",
    "unshare",
    "bash",
    "ip",
    "mount",
}


def tool_paths(config):
    check(isinstance(config, dict) and set(config) == TOOLS, "工具配置字段不正确")
    paths = {key: Path(value) for key, value in config.items()}
    for name, path in paths.items():
        check(
            path.is_absolute() and path.resolve(strict=True) == path,
            f"{name} 需要绝对真实路径",
        )
        if name != "repository":
            check(path.is_file() and os.access(path, os.X_OK), f"{name} 不可执行")
    check(
        Path(m.__file__).resolve().is_relative_to(paths["repository"] / "src"),
        "须使用配置仓库对应的 Python 环境",
    )
    check(
        paths["ffmpeg"].name == "ffmpeg"
        and paths["ffprobe"] == paths["ffmpeg"].with_name("ffprobe")
        and paths["node"].name == "node",
        "需要标准名称的 Node、FFmpeg 与 FFprobe",
    )
    return paths


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save(path, obj):
    with path.open("x") as file:
        json.dump(obj, file, ensure_ascii=False, indent=2)


def run(*cmd):
    return subprocess.check_output(cmd, stdin=subprocess.DEVNULL, timeout=180)


def probe(path, FP):
    streams = json.loads(
        run(
            FP,
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-show_entries",
            "stream=width,height,codec_name,codec_type,avg_frame_rate,nb_frames,start_time,duration,channels,sample_rate",
            "-of",
            "json",
            path,
        )
    )["streams"]
    (v,) = [s for s in streams if s["codec_type"] == "video"]
    (a,) = [s for s in streams if s["codec_type"] == "audio"]
    check(
        len(streams) == 2
        and v["codec_name"] == "h264"
        and a["codec_name"] == "aac"
        and all(float(s["start_time"]) == 0 for s in streams),
        "需要单 H.264 + AAC 零起点原片",
    )
    return dict(video=v, audio=a)


def aac(path, FF):
    return (
        run(
            FF,
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-i",
            path,
            "-map",
            "0:a:0",
            "-c:a",
            "copy",
            "-f",
            "hash",
            "-hash",
            "sha256",
            "-",
        )
        .decode()
        .strip()
    )


def frame(t, fps):
    exact = Fraction(str(t)) * fps
    check(exact >= 0 and abs(exact - round(exact)) < 0.00001, "入出点须对齐目标帧率")
    return round(exact)


def cached_inputs(version, root):
    if not version:
        return {}
    folder = root / version
    check(
        re.fullmatch(r"[\w-]{1,60}", version) and folder.resolve() == folder,
        "需要本地版本名",
    )
    from ai_video.production.authoring_input import reopen_authoring_input

    project = load_production_project(folder / "project/project.yaml")
    check(project.manifest.active_render_state is None, "仅复用隔离审看工程")
    inputs = reopen_authoring_input(project.root, project.project.source_provenance[0])
    check(
        inputs["scope"] == "local-unactivated-review"
        and inputs == json.loads((folder / "imports.json").read_text()),
        "缓存来源不符",
    )
    by_sha = {
        a.sha256: project.asset_paths[a.asset_id] for a in project.registry.assets
    }
    return {
        entry["sha256"]: (entry, by_sha[entry["imported_sha256"]])
        for entry in inputs["imports"]
    }


def conform(clip, fps, folder, index, cache, tools):
    FF, FP = tools["ffmpeg"], tools["ffprobe"]
    src = Path(clip["path"])
    check(
        src.is_absolute()
        and src.is_file()
        and src.resolve() == src
        and src.suffix == ".mp4",
        "需要本地绝对 MP4 路径",
    )
    old = digest(src.read_bytes())
    check(old == clip.get("sha256"), "原片摘要变化")
    original = probe(src, FP)
    target = folder / f"source-{index}.mp4"
    # Full-duration frame rate conversion only. No cuts or concatenation outside the resolver.
    args = [
        "-map",
        "0:v:0",
        "-map",
        "0:a:0",
        "-vf",
        f"fps={fps}",
        "-c:v",
        "libx264",
        "-threads",
        "6",
        "-preset",
        "veryfast",
        "-crf",
        "13",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "copy",
        "-map_metadata",
        "-1",
    ]
    reuse = old in cache and cache[old][0]["full_length_conform"] == args
    if reuse:
        entry, target = cache[old]
        check(
            entry["probe"] == original
            and digest(target.read_bytes()) == entry["imported_sha256"],
            "缓存内容不符",
        )
    else:
        run(
            FF,
            "-nostdin",
            "-v",
            "error",
            "-n",
            "-protocol_whitelist",
            "file",
            "-i",
            src,
            *args,
            target,
        )
    print(clip["id"], "复用已核验副本" if reuse else "已新建副本", flush=True)
    measured = probe(target, FP)
    audio_hash = aac(src, FF)
    check(
        audio_hash == aac(target, FF) and digest(src.read_bytes()) == old,
        "原片或音频变化",
    )
    v = measured["video"]
    check(
        Fraction(v["avg_frame_rate"]) == fps
        and float(v["duration"]) >= float(clip["out"]) - 1e-6
        and float(measured["audio"]["duration"]) >= float(clip["out"]) - 1e-6,
        "原片不足以覆盖裁切区间",
    )
    data = target.read_bytes()
    sha = digest(data)
    evidence = dict(
        source=str(src),
        sha256=old,
        probe=original,
        full_length_conform=args,
        imported_sha256=sha,
        imported_probe=measured,
        unchanged_aac=audio_hash,
    )
    receipt = canonical_sha256(evidence)
    meta = m.VideoAssetMetadata(
        container_name="mp4",
        codec_name=v["codec_name"],
        width=v["width"],
        height=v["height"],
        fps_numerator=fps,
        fps_denominator=1,
        duration_milliseconds=round(float(v["duration"]) * 1000),
        frame_count=int(v["nb_frames"]),
        probe_receipt_id=canonical_sha256(measured),
        request_receipt_fingerprint=canonical_sha256(clip),
        resolved_generation_hash=sha,
        provenance_receipt_id=receipt,
    )
    asset = m.AssetRecord(
        asset_id="media-" + sha[:24],
        asset_type="video",
        artifact_path=canonical_video_asset_path(sha),
        sha256=sha,
        size_bytes=len(data),
        mime_type="video/mp4",
        duration_seconds=float(v["duration"]),
        width=v["width"],
        height=v["height"],
        source_kind="imported",
        tool=m.ToolIdentity(
            name="ffmpeg-cfr-import", version=run(FF, "-version").decode().split()[2]
        ),
        input_fingerprint=old,
        creation_receipt_id=receipt,
        usage_license="local-project-review-only",
        video_metadata=meta,
    )
    if reuse:
        check(
            sha == entry["imported_sha256"] and measured == entry["imported_probe"],
            "复用副本已变化",
        )
    else:
        target.unlink()
    return asset, data, evidence


def prepare(plan, folder, tools, reuse=None):
    check(
        set(plan) == {"fps", "title", "clips"}
        and isinstance(plan["title"], str)
        and plan["title"].strip(),
        "选片单字段不正确",
    )
    check(
        all(
            set(c) <= {"id", "intent", "path", "sha256", "in", "out"}
            for c in plan["clips"]
        ),
        "不支持的镜头参数",
    )
    fps = plan["fps"]
    clips = plan["clips"]
    ids = tuple(c["id"] for c in clips)
    check(
        type(fps) is int
        and 1 <= fps <= 60
        and len(ids) >= 2
        and len(set(ids)) == len(ids)
        and all(re.fullmatch("[a-zA-Z0-9_-]{1,50}", s) for s in ids),
        "需要至少两个独立镜号和有效帧率",
    )
    windows = [(frame(c["in"], fps), frame(c["out"], fps)) for c in clips]
    check(all(b > a for a, b in windows), "出点必须晚于入点")
    cache = cached_inputs(reuse, folder.parent)
    items = [conform(c, fps, folder, i, cache, tools) for i, c in enumerate(clips)]
    inputs = dict(
        scope="local-unactivated-review", edit=plan, imports=[item[2] for item in items]
    )
    save(folder / "imports.json", inputs)
    evidence = authoring_input_reference(inputs)
    assets = {a.asset_id: a for a, _, _ in items}
    blobs = {a.artifact_path: raw for a, raw, _ in items}
    blobs[Path(evidence.reference)] = authoring_input_payload(inputs)

    def sealed(cls, key, **kwargs):
        return seal_artifact(
            cls(
                artifact_id="review-" + key,
                revision=1,
                content_hash="0" * 64,
                creation_receipt_id=evidence.content_hash,
                source_provenance=(evidence,),
                **kwargs,
            )
        )

    def ref(obj):
        path = Path("creative") / (obj.artifact_id + ".yaml")
        blobs[path] = _canonical_yaml_bytes(obj)
        return m.ArtifactReference(
            artifact_id=obj.artifact_id,
            revision=obj.revision,
            content_hash=obj.content_hash,
            path=path,
        )

    title = plan["title"]
    scene = sealed(
        m.Scene, "scene", scene_id="local", location=title, time="原片", mood="原片"
    )
    shots = []
    layers = []
    for s, c, (start, end), (asset, _, _) in zip(ids, clips, windows, items):
        n = end - start
        shots.append(
            sealed(
                m.Shot,
                "shot-" + s,
                shot_id=s,
                scene_id="local",
                storyboard_beat_id=s,
                intent=c.get("intent", Path(c["path"]).stem),
                visual_strategy="existing_video",
                duration_policy=m.DurationPolicy(
                    mode="fixed", seconds=(n - 0.0000001) / fps
                ),
                required_asset_roles=(
                    m.AssetRoleRequirement(
                        role="video",
                        asset_ids=(asset.asset_id,),
                        allowed_asset_types=("video",),
                    ),
                ),
            )
        )
        mapping = VideoTimeMap(
            contract_version="video-time-map/2",
            audio_policy="retime_preserve_pitch",
            points=tuple(
                VideoTimePoint(source_frame=f, output_frame=f) for f in (0, n)
            ),
        )
        layers.append(
            m.CompositionLayerSpec(
                layer_id="layer-" + s,
                asset_role="video",
                asset_id=asset.asset_id,
                shot_id=s,
                trim_start_frame=start,
                trim_duration_frames=n,
                source_audio_policy="KEEP",
                source_time_map=mapping,
                transform=m.FixedTransform(video_fit="cover"),
            )
        )
    brief = sealed(
        m.ProductionBrief,
        "brief",
        title=title,
        objective="多镜原声衔接审看",
        audience="本地审看",
        format="MP4",
        language="zh",
    )
    story = sealed(
        m.Story,
        "story",
        language="zh",
        logline=title,
        synopsis=" → ".join(s.intent for s in shots),
        beats=tuple(m.StoryBeat(beat_id=s.shot_id, summary=s.intent) for s in shots),
    )
    board = sealed(
        m.Storyboard,
        "board",
        beats=tuple(
            m.StoryboardBeat(
                beat_id=s.shot_id,
                scene_id="local",
                shot_ids=(s.shot_id,),
                narrative_intent=s.intent,
            )
            for s in shots
        ),
    )
    smallest = min(assets.values(), key=lambda a: a.width)
    check(
        all(
            abs((a.width / a.height) / (smallest.width / smallest.height) - 1) < 0.005
            for a in assets.values()
        ),
        "不同画幅请先确认构图",
    )
    profile = m.DeliveryProfile(width=smallest.width, height=smallest.height, fps=fps)
    project = sealed(
        m.ProductionProject,
        "project",
        project_id="review-" + evidence.content_hash[:20],
        title=title,
        renderer_policy=m.RendererPolicy(),
        default_language="zh",
        delivery_profile=profile,
        artifacts=m.ProjectArtifactRefs(
            brief=ref(brief),
            story=ref(story),
            storyboard=ref(board),
            characters=(),
            scenes=(ref(scene),),
            shots=tuple(map(ref, shots)),
        ),
    )
    reg = m.AssetRegistrySnapshot(
        schema_version="2.2",
        revision_id="0" * 64,
        content_hash="0" * 64,
        assets=tuple(assets.values()),
    )
    rh = registry_semantic_sha256(reg)
    reg = reg.model_copy(update=dict(revision_id=rh, content_hash=rh))
    root = folder / "project"
    root.mkdir(mode=0o700)
    ProductionStateCommitter(root).bootstrap_initial_state(
        attempt_id="import-review",
        project=project,
        registry=reg,
        artifacts=tuple(PreparedArtifact(k, b, digest(b)) for k, b in blobs.items()),
    )
    p = load_production_project(root / "project.yaml")
    spec = sealed(
        m.CompositionSpec,
        "composition",
        schema_version="2.4",
        composition_id="review",
        shot_ids=ids,
        delivery_profile=profile,
        layers=tuple(layers),
        transitions=tuple(
            m.TransitionSpec(
                from_shot_id=a, to_shot_id=b, kind="cut", duration_frames=0
            )
            for a, b in zip(ids, ids[1:])
        ),
    )
    timeline = resolve_composition(p, spec, renderer_version=VERSION)
    check(len(timeline.audio_spans) == len(ids), "必须逐镜保留原声")
    save(folder / "composition.json", spec.model_dump(mode="json"))
    save(folder / "resolved-timeline.json", timeline.model_dump(mode="json"))
    return p, timeline


def render(folder, p, timeline, tools):
    ip, FF, FP = tools["ip"], tools["ffmpeg"], tools["ffprobe"]
    repo, browser = tools["repository"], tools["browser"]
    runner = hf._NetworkIsolatedHyperFramesRunner(
        project_root=repo,
        binary=repo / "node_modules/.bin/hyperframes",
        browser_path=browser,
        ip_path=ip,
        unshare_path=tools["unshare"],
        bash_path=tools["bash"],
    )
    adapter = hf.HyperFramesAdapter(
        runner=runner,
        expected_version=VERSION,
        browser_path=browser,
        ip_path=ip,
        native_audio_ffmpeg_path=FF,
        native_audio_ffprobe_path=FP,
        decoded_audio=lambda fd, r, c: hf.decoded_audio_sha256_fd_with_executable(
            fd, r, c, FF
        ),
        probe=lambda fd: hf.probe_clip_fd_with_executable(fd, FP),
    )
    selection = m.RendererSelectionReceipt(
        receipt_id="local-review",
        attempt_id="local-review",
        requested_kind="hyperframes",
        selected_kinds=("hyperframes",),
        renderer_version=VERSION,
        timeline_fingerprint=timeline.composition_fingerprint,
        current_project=p.manifest.active_project,
        current_registry=p.manifest.active_registry,
    )
    save(folder / "renderer-selection.json", selection.model_dump(mode="json"))
    stage = folder / "stage"
    stage.mkdir(mode=0o700)
    before = (p.root / "state/manifest.json").read_bytes()
    result = adapter.render(
        hf.HyperFramesRenderAttempt(
            attempt_id=selection.attempt_id,
            selection=selection,
            timeline=timeline,
            asset_sources=p.asset_paths,
            allowed_asset_root=p.root,
            staging_root=stage / "source",
            allowed_staging_parent=stage,
            output_path=stage / "output/render.mp4",
            verification_snapshot_path=stage / "verified.mp4",
        )
    )
    check(
        before == (p.root / "state/manifest.json").read_bytes()
        and p.manifest.active_render_state is None,
        "审看不能改动项目状态",
    )
    check(
        all(c.exit_code == 0 and c.error_count == 0 for c in result.checks),
        "HyperFrames 检查未通过",
    )
    out = result.output
    path = folder / (folder.name + ".mp4")
    with path.open("xb") as f:
        f.write(out.verified_bytes)
    check(digest(path.read_bytes()) == out.output_sha256, "输出摘要不符")
    report = dict(
        output=str(path),
        sha256=out.output_sha256,
        size_bytes=out.output_size_bytes,
        measured=out.measured.model_dump(mode="json"),
        checks=[c.model_dump(mode="json") for c in result.checks],
        decoded_frames=out.decoded_frame_fingerprint,
        decoded_audio=out.decoded_audio_fingerprint,
        timeline_frames=timeline.total_frames,
        timeline_fingerprint=timeline.composition_fingerprint,
        timeline_usage_scope=timeline.usage_scope,
        renderer="hyperframes",
        renderer_version=VERSION,
        native_audio=[
            a.model_dump(mode="json") for a in result.materialized.audio_bindings
        ],
        review_only=True,
        activated=False,
        human_review="NOT_EVALUATED",
        paid_generation_calls=0,
    )
    save(folder / "render-receipt.json", report)
    print(path, out.output_sha256, flush=True)


def load_plan(path, expected):
    check(not path.is_symlink() and path.is_file() and path.stat().st_size <= 2**20, "选片单无效")
    raw = path.read_bytes()
    check(digest(raw) == expected, "选片单已变化")
    return json.loads(raw)


def main():
    parser = argparse.ArgumentParser(
        description="从本地原片剪出未激活的 HyperFrames 审看版"
    )
    parser.add_argument("plan", type=Path, help="选片 JSON")
    parser.add_argument("--plan-sha256", required=True, help="cut-list 返回的选片单摘要")
    parser.add_argument("name", help="新建本地版本名")
    parser.add_argument("--reuse", help="复用某版本已核验的全长副本")
    parser.add_argument(
        "--config", type=Path, required=True, help="受信任的本机工具配置，独立于选片单"
    )
    parser.add_argument(
        "--output-dir", type=Path, default=Path.cwd(), help="新版本的父目录"
    )
    args = parser.parse_args()
    config = json.loads(args.config.read_text())
    tools = tool_paths(config)
    plan = load_plan(args.plan, args.plan_sha256)
    name = args.name
    check(re.fullmatch(r"[\w-]{1,60}", name), "需要全新目录名")
    folder = args.output_dir.resolve() / name
    folder.mkdir(mode=0o700, parents=True)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        _, timeline = prepare(plan, folder, tools, args.reuse)
        print("已解析", timeline.total_frames, "帧，开始本地渲染", flush=True)
        # Chromium needs a short socket path. This alias is visible only inside
        # the disposable private mount namespace. All bytes remain in this run.
        script = Path(__file__).resolve()
        used = [folder, script, Path(sys.executable), *tools.values()]
        alias = next(
            (
                d
                for d in ("/tmp", "/mnt", "/opt")
                if Path(d).is_dir() and not any(path.is_relative_to(d) for path in used)
            ),
            None,
        )
        check(alias is not None, "找不到可用的短临时路径")
        subprocess.run(
            [
                tools["unshare"],
                "--user",
                "--map-root-user",
                "--mount",
                "--propagation",
                "private",
                tools["bash"],
                "-ceu",
                ' "$1" --bind "$2" "$3"; shift 3; exec "$@"',
                "review",
                tools["mount"],
                tmp,
                alias,
                sys.executable,
                "-IB",
                "-c",
                'import runpy,sys; runpy.run_path(sys.argv[1])["render_prepared"](*sys.argv[2:])',
                script,
                folder,
                json.dumps(config),
            ],
            cwd=folder,
            check=True,
            env={
                "PATH": os.pathsep.join(
                    [str(tools["ffmpeg"].parent), str(tools["node"].parent), os.defpath]
                ),
                "TMPDIR": alias,
                "LANG": "C.UTF-8",
            },
        )


def render_prepared(directory, config):
    tools = tool_paths(json.loads(config))
    folder = Path(directory)
    p = load_production_project(folder / "project/project.yaml")
    spec = m.CompositionSpec.model_validate_json(
        (folder / "composition.json").read_bytes()
    )
    timeline = resolve_composition(p, spec, renderer_version=VERSION)
    check(
        timeline
        == m.ResolvedTimeline.model_validate_json(
            (folder / "resolved-timeline.json").read_bytes()
        ),
        "时间线有变化",
    )
    try:
        render(folder, p, timeline, tools)
    except Exception as exc:
        print(str(exc), getattr(exc, "technical_detail", None), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(
            type(exc).__name__,
            str(exc),
            getattr(exc, "technical_detail", None),
            file=sys.stderr,
        )
        sys.exit(1)
