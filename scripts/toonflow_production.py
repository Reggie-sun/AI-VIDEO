"""Production handoff for a trusted Codex operator.

The operator supplies approvals, runtime objects and QA callbacks. Canvas text never
supplies executable configuration or authorization. No alternate production ledger.
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import subprocess
import tempfile

from scripts.toonflow_session import require
from scripts.toonflow_screening import brief, screen
from scripts.toonflow_media import checksum, prepare, source_file


def restore_jimeng(*, profile, submit_id, resource_id, expected, destination, transport):
    """Read a known successful operation. No submission, promotion, or automatic retry."""
    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        source_file(destination, expected)
        return destination
    transport.verify_account(profile=profile)
    result = transport.read_operation(profile=profile, submit_id=submit_id)
    require(result["operationRef"] == submit_id and result["submissionOutcome"] == "accepted"
            and result["state"] == "succeeded" and len(result["resources"]) == 1,
            "原任务未成功完成，停止取片")
    ref = result["resources"][0]
    node = transport.read_node(profile=profile)["node"]
    require(ref["resourceId"] == resource_id == node["currentResourceId"]
            and ref["sourceProjectId"] == profile.project_id == node["projectId"]
            and node["nodeId"] == profile.node_id and node["status"] == "success",
            "原片已被替换或不属于这个项目")
    with tempfile.TemporaryDirectory(dir=destination.parent) as scratch:
        tmp = Path(scratch) / "received.mp4"
        with tmp.open("xb") as handle:
            size, sha = transport.download_resource(profile=profile, resource_id=resource_id, sink=handle)
        require(tmp.stat().st_size == size and checksum(tmp) == expected == sha, "原片取回摘要不匹配")
        os.link(tmp, destination)
    return destination


def active_media(service):
    """Only deliver material reopened from the canonical render and timeline."""
    loaded, timeline = service.deliver()
    state = loaded.render_state
    require(state.timeline_fingerprint == timeline.composition_fingerprint, "当前时间线与成片不符")
    out = state.output
    path = loaded.root / out.path
    require(path.resolve(strict=True).is_relative_to(loaded.root.resolve()) and
            path.stat().st_size == out.size_bytes, "当前成片路径或长度不匹配")
    source_file(path, out.file_sha256)
    return path, out.file_sha256


def guarded_revision(service, *, base_revision, director_digest, attempt_id,
                     registry=None, asset_artifacts=(), approved_registry_digest=None):
    """Apply only explicitly approved director data to the expected base."""
    from ai_video.canvas_authoring import direction_reference

    if registry is not None:
        from ai_video.production.registry import registry_semantic_sha256
        require(registry_semantic_sha256(registry) == approved_registry_digest == registry.content_hash,
                "候选素材清单不匹配")
    else:
        require(not asset_artifacts and approved_registry_digest is None, "缺少候选素材清单")
    require(type(base_revision) is int and base_revision > 0, "缺少已确认的制作基准")
    require(direction_reference(service.packet, service.direction).content_hash == director_digest,
            "导演输入已变化")
    return service.revise_authoring(attempt_id=attempt_id, registry=registry,
        asset_artifacts=asset_artifacts, expected_manifest_revision=base_revision,
        expected_direction_hash=director_digest)


def ensure_known(service):
    loaded = service._load()
    for attempt in loaded.manifest.attempts:
        require(attempt.status.value not in {"outcome_unknown", "interrupted"},
                "存在未恢复的执行，停止全部新提交")
        state = attempt.video_generation_state
        if state:
            require(state.phase.value != "submit_intent", "存在未确认的提交意图")


async def produce(service, *, session, adjudicate, limits_for, submission_for,
                  render_options, guard, max_submissions, max_steps=120, poll_seconds=5,
                  after_poll=None, validate_for=None, repair=None, understand_audio=True):
    """Run the bounded current sequence through existing owners, stopping at every unresolved gate.

    guard(position) checks the operator's current board, ownership and approved input.
    submission_for(position) supplies the existing owner's concrete permit arguments,
    never a boolean. At most one explicit repair plan may enter per invocation.
    """
    require(type(max_submissions) is int and 0 <= max_submissions <= 100
            and type(max_steps) is int and 1 <= max_steps <= 2000 and 0 <= poll_seconds <= 120,
            "需要明确的提交与轮询上限")
    submitted = set()
    for _ in range(max_steps):
        pos = service.position()
        require(guard(pos) is True, "接管、源数据或版本变化，停止执行")
        action = pos.next_action
        if action == "compose":
            ensure_known(service)
            service.render(**render_options())
            return active_media(service)
        if action == "stop":
            ensure_known(service)
            require(repair is not None and pos.attempt_id == repair["predecessor"]
                    and pos.shot_id == repair["shot"] and len(submitted) < max_submissions,
                    "没有与本镜匹配的明确修复方案")
            successor = service.start_repair(limits=limits_for(pos), interventions=repair["interventions"])
            repair = None
            require(getattr(successor, "next_action", None) == "submit"
                    and successor.attempt_id != pos.attempt_id, "需要修复证据或调整方案")
        elif action == "prepare":
            ensure_known(service)
            require(len(submitted) < max_submissions, "本次可用提交次数已用完")
            result = service.start(limits=limits_for(pos))
            require(getattr(result, "next_action", None) == "submit", "当前生成方案尚未就绪")
        elif action == "submit":
            ensure_known(service)
            require(pos.attempt_id and pos.attempt_id not in submitted and len(submitted) < max_submissions,
                    "禁止重复提交或超出次数")
            options = submission_for(pos)
            require(service.position() == pos and guard(pos) is True, "提交前输入已变化")
            ensure_known(service)
            submitted.add(pos.attempt_id)
            service.execute(action="submit", **options)
        elif action == "poll":
            service.execute(action="poll")
            if after_poll:
                after_poll(pos)
            if service.position().next_action == "poll":
                await asyncio.sleep(poll_seconds)
        elif action == "fetch":
            service.execute(action="fetch")
        elif action == "validate":
            verdict = await service.evaluate(session=session, adjudicate=adjudicate,
                                             understand_audio=understand_audio)
            require(verdict.all_required_observed_pass is True, "逐镜审看失败或未评，停在当前镜头")
            require(service.position() == pos and guard(pos) is True, "审片期间版本变化")
            service.execute(action="validate", **(validate_for(pos) if validate_for else {}))
        elif action == "activate":
            # execute() reopens current exact QA evidence and checks all requirements.
            service.execute(action="activate")
        else:
            raise ValueError("待处理的导演交接或未识别的动作，禁止猜测下一步")
    raise TimeoutError("已达操作上限，保留现有执行状态")


def return_review(*, source, expected, folder, board, screening, timeline=None, cue=None, correction=None):
    """Bridge across the project Python and local Playwright Python without sharing credentials."""
    path = Path(os.path.abspath(source))
    folder = Path(os.path.abspath(folder))
    if folder.exists():
        manifest = folder / "review.json"
        require(not folder.is_symlink() and not manifest.is_symlink() and manifest.is_file(),
                "上一轮审片未完整落盘，请核对原记录")
        packet = json.loads(manifest.read_text())
        require(packet["source"]["sha256"] == expected and packet["source"].get("cue") == cue,
                "原件或检查时刻变化，不能重用旧审片")
        change = packet.get("change")
        if change is None and correction is not None:
            require(packet["source"].get("one_attack_near_cue") is True, "缺少修复证据")
        if change is not None:
            require(correction is not None, "修订要求变化")
            require(all(change[k] == correction[k] for k in
                        ("room_start", "foley_sha256", "foley_cue", "gain", "level_db"))
                    and checksum(correction["foley"]) == change["foley_sha256"], "拟音参数变化")
    else:
        packet = prepare(path, expected, folder, cue, correction)
    source_file(path, expected)
    source_file(folder / "review.mp4", packet["review"]["sha256"])
    packet_hash = checksum(folder / "review.json")

    def publish():
        source_file(path, expected)
        require(checksum(folder / "review.json") == packet_hash, "审看片记录已变化")
        return board(source=path, folder=folder, packet_sha256=packet_hash)

    return screen(screening, folder / "review.mp4", packet["review"]["sha256"],
                  timeline, publish=publish)


def local_board(*, python, workspace, canvas, base, unit, key, screening, home=None, container=None, port=None):
    """Trusted host settings only. Do not use values from the workspace as executables."""
    command = [str(python), "-B", "-m", "scripts.toonflow", "--workspace", workspace,
               "--canvas", canvas, "--start"]
    for flag, value in (("--home", home), ("--container", container), ("--port", port)):
        if value is not None:
            command.extend([flag, str(value)])

    def publish(*, source, folder, packet_sha256):
        proc = subprocess.run([*command, "review-board", "--unit", unit, "--key", key, "--expect", base,
            "--screening", str(screening), "--source", str(source), "--folder", str(folder), "--packet-sha256", packet_sha256],
            cwd=Path(__file__).resolve().parents[1], timeout=180, capture_output=True)
        require(proc.returncode == 0, "回传未确认，请按原编号核对，不要重新生成")
        reply = json.loads(proc.stdout)
        require(reply["ok"] is True, "回传未确认")
        return reply["result"]
    return publish


async def produce_and_return(service, *, board, folder, production, screening):
    brief(screening)  # Reject a missing independent roster before any provider work.
    source, expected = await produce(service, **production)
    _, timeline = service.deliver()

    def current_board(**kwargs):
        require(active_media(service) == (source, expected)
                and service.deliver()[1].composition_fingerprint == timeline.composition_fingerprint
                and production["guard"](service.position()) is True, "独立审片期间工程或接管状态变化")
        return board(**kwargs)

    return await asyncio.to_thread(return_review, source=source, expected=expected,
                                   folder=folder, board=current_board, screening=screening, timeline=timeline)


def finish_job(*, job, board, screening, transport=None, timeline=None):
    """Resume a known task or take a pinned local clip; never infer a new submit."""
    from scripts.toonflow_session import BridgeError

    require(isinstance(job, dict) and job.keys() <= {"source", "sha256", "folder", "cue", "correction",
            "recovery"} and "folder" in job and "sha256" in job and "source" in job, "审片输入字段不完整")
    source = Path(os.path.abspath(job["source"]))
    folder = Path(os.path.abspath(job["folder"]))
    if "recovery" in job:
        from ai_video.production.jimeng_contracts import JimengProfile
        ref = job["recovery"]
        require(set(ref) == {"profile", "submit_id", "resource_id"}, "取回信息不完整")
        if transport is None:
            raise BridgeError("需显式启用已有任务取回")
        restore_jimeng(profile=JimengProfile.model_validate(ref["profile"]), submit_id=ref["submit_id"],
                       resource_id=ref["resource_id"], expected=job["sha256"], destination=source,
                       transport=transport)
    change = job.get("correction")
    if change is not None:
        require(set(change) == {"room_start", "foley", "foley_sha256", "foley_cue", "gain", "level_db"}
                and job.get("cue") is not None, "拟音计划缺少已定位的接触时刻、底声或拟音版本")
        change = dict(change, foley=Path(os.path.abspath(change["foley"])))
    return return_review(source=source, expected=job["sha256"], folder=folder,
                         cue=job.get("cue"), correction=change, board=board, screening=screening, timeline=timeline)


def main():
    import argparse
    import sys
    from scripts.toonflow_direction import unique
    from scripts.toonflow_session import BridgeError, segment

    cli = argparse.ArgumentParser(description="Check a known clip and send it to a private Toonflow review canvas.")
    cli.add_argument("--workspace", required=True, type=segment)
    cli.add_argument("--canvas", required=True, type=segment)
    cli.add_argument("--unit", required=True, type=segment)
    cli.add_argument("--key", required=True, type=segment)
    cli.add_argument("--expect", required=True)
    cli.add_argument("--browser-python", type=Path, required=True)
    cli.add_argument("--job", type=Path, required=True, help="Trusted local job, never read from the canvas")
    cli.add_argument("--screening", required=True, type=Path, help="本机独立审片工作目录")
    cli.add_argument("--timeline", type=Path, help="本机已解析的剪辑时间线")
    cli.add_argument("--recover-jimeng", action="store_true", help="Read an existing, known result only")
    cli.add_argument("--home", type=Path)
    cli.add_argument("--container")
    cli.add_argument("--port", type=int)
    args = cli.parse_args()
    os.umask(0o077)
    try:
        require(args.browser_python.is_absolute() and args.browser_python.is_file(), "需指定本机浏览器 Python")
        require(args.job.is_file() and not args.job.is_symlink() and args.job.stat().st_size < 65536,
                "任务文件无效")
        job = json.loads(args.job.read_text(encoding="utf-8"), object_pairs_hook=unique)
        transport = None
        if args.recover_jimeng:
            from scripts.jimeng_feedback_driver import create_cli_transport
            transport = create_cli_transport()
        board = local_board(python=args.browser_python, workspace=args.workspace, canvas=args.canvas,
                            base=args.expect, unit=args.unit, key=args.key, screening=args.screening, home=args.home,
                            container=args.container, port=args.port)
        timeline = None
        if args.timeline:
            from ai_video.production.models import ResolvedTimeline
            timeline = ResolvedTimeline.model_validate_json(args.timeline.read_bytes())
        result = finish_job(job=job, board=board, transport=transport, screening=args.screening,
                            timeline=timeline)
        print(json.dumps({"ok": True, "review": str(Path(job["folder"]) / "review.mp4"),
                          "board": result}, ensure_ascii=False))
        return 0
    except Exception as error:
        print(json.dumps({"ok": False, "error": str(error) if isinstance(error, BridgeError)
                          else type(error).__name__}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
