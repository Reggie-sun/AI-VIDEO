#!/usr/bin/env python3
"""Run an isolated Gemini blind audience review and bind its JSON result."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

try:
    from scripts.ingest_gmi_blind_review import _sha256
except ModuleNotFoundError:  # direct script execution from the scripts directory
    from ingest_gmi_blind_review import _sha256

try:
    from ai_video.production.auto_production_control_plane import GmiBlindReview
except ModuleNotFoundError:  # direct CLI without the repository on PYTHONPATH
    GmiBlindReview = None


def _extract_json(value: str) -> dict:
    text = value.strip()
    candidates = [text]
    fenced = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    candidates.extend(fenced)
    starts = [m.start() for m in re.finditer(r"\{", text)]
    decoder = json.JSONDecoder()
    for start in starts:
        try:
            payload, _ = decoder.raw_decode(text[start:])
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            return payload
    for candidate in candidates:
        try:
            payload = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            return payload
    raise ValueError("GMI response did not contain a JSON object")


def build_prompt(artifact_sha256: str) -> str:
    return (
        "你是普通观众，独立盲审这个视频。只看视频本身，不读取导演稿、prompt、"
        "分镜、参考图、旧报告、已知问题或修复建议，不要提出优化方案。请完整观看后只输出JSON，"
        "字段必须是 review_scope=assembled、verdict(PASS/FAIL/NOT_EVALUATED)、"
        "blocking_findings数组、time_ranges数组、audience_observations数组、context_provided=false。"
        "记录你是否看懂、物体从哪里来和去哪、动作因果、时间线重复或倒退、空间关系和声音造成的困惑。"
        f"artifact_sha256 字段必须原样填写 {artifact_sha256}，这个字段只用于绑定审看片源。"
    )


def _not_evaluated(artifact_sha256: str, reason: str) -> dict:
    return {
        "artifact_sha256": artifact_sha256,
        "review_scope": "assembled",
        "verdict": "NOT_EVALUATED",
        "blocking_findings": [f"gmi_runner:{reason}"],
        "time_ranges": [],
        "audience_observations": [],
        "context_provided": False,
    }


def _bind_review(payload: object, artifact_sha256: str) -> dict:
    if not isinstance(payload, dict):
        return _not_evaluated(artifact_sha256, "response_not_object")
    required_fields = {
        "artifact_sha256", "review_scope", "verdict", "blocking_findings",
        "time_ranges", "audience_observations", "context_provided",
    }
    missing = sorted(required_fields - set(payload))
    if missing:
        return _not_evaluated(artifact_sha256, "response_missing_fields:" + ",".join(missing))
    if payload.get("artifact_sha256") != artifact_sha256:
        return _not_evaluated(artifact_sha256, "response_artifact_sha_mismatch")
    if payload.get("review_scope") != "assembled":
        return _not_evaluated(artifact_sha256, "response_scope_not_assembled")
    if payload.get("context_provided") is not False:
        return _not_evaluated(artifact_sha256, "response_context_provided")
    if GmiBlindReview is None:
        return _not_evaluated(artifact_sha256, "review_schema_unavailable")
    candidate = dict(payload)
    candidate["artifact_sha256"] = artifact_sha256
    try:
        return GmiBlindReview.model_validate(candidate).model_dump(mode="json")
    except Exception as exc:
        return _not_evaluated(artifact_sha256, f"response_schema_invalid:{type(exc).__name__}")


def run_review(video: Path, *, model: str = "gemini-4-neon-high", timeout: int = 240,
               allow_commands: bool = False) -> dict:
    try:
        source_sha_before = _sha256(video)
    except OSError:
        return _not_evaluated("0" * 64, "source_unreadable")
    with tempfile.TemporaryDirectory(prefix="gmi-blind-") as isolated:
        isolated_root = Path(isolated)
        isolated_video = isolated_root / "candidate.mp4"
        try:
            shutil.copy2(video, isolated_video)
            copied_sha = _sha256(isolated_video)
            source_sha_after = _sha256(video)
        except OSError:
            return _not_evaluated(source_sha_before, "source_copy_failed")
        if copied_sha != source_sha_before or source_sha_after != source_sha_before:
            return _not_evaluated(copied_sha, "source_changed_during_copy")
        command = [
            str(Path.home() / ".local/bin/agy-personal"),
            "--model", model, "--mode", "plan",
            "--add-dir", str(isolated_root),
            "--print-timeout", f"{timeout}s", "--output-format", "json",
            "-p", f"{build_prompt(copied_sha)} 只审查 {isolated_video}。",
        ]
        if allow_commands:
            # The video operator runs in an isolated temp directory containing
            # only the copied MP4. This permission is scoped to that sandbox so
            # Gemini can use its media inspection tools, while it cannot reach
            # the project Manifest, Registry or Provider credentials.
            command.insert(1, "--dangerously-skip-permissions")
        try:
            result = subprocess.run(
                command, capture_output=True, text=True, timeout=timeout + 30,
                cwd=isolated_root, start_new_session=True, check=False,
            )
        except subprocess.TimeoutExpired:
            return _not_evaluated(copied_sha, "command_timeout")
        except OSError as exc:
            return _not_evaluated(copied_sha, f"command_os_error:{type(exc).__name__}")
    if result.returncode != 0:
        return _not_evaluated(copied_sha, f"command_exit:{result.returncode}")
    try:
        envelope = json.loads(result.stdout)
        response = envelope.get("response", result.stdout)
        payload = _extract_json(response)
    except (json.JSONDecodeError, ValueError, AttributeError, TypeError):
        return _not_evaluated(copied_sha, "response_json_invalid")
    return _bind_review(payload, copied_sha)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", default="gemini-4-neon-high")
    parser.add_argument("--timeout", type=int, default=240)
    parser.add_argument("--allow-command", action="store_true",
                        help="allow media-tool commands inside the isolated review directory")
    args = parser.parse_args()
    args.output.write_text(json.dumps(run_review(args.video, model=args.model, timeout=args.timeout,
                                                 allow_commands=args.allow_command), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
