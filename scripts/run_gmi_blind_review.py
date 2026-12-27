#!/usr/bin/env python3
"""Run an isolated Gemini blind audience review and bind its JSON result."""

from __future__ import annotations

import argparse
import hashlib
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


def _extract_json(value: str) -> dict:
    text = value.strip()
    candidates = [text]
    fenced = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    candidates.extend(fenced)
    starts = [m.start() for m in re.finditer(r"\{", text)]
    candidates.extend(text[start:] for start in starts)
    for candidate in candidates:
        try:
            payload = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            return payload
    raise ValueError("GMI response did not contain a JSON object")


def build_prompt() -> str:
    return (
        "你是普通观众，独立盲审这个视频。只看视频本身，不读取导演稿、prompt、"
        "分镜、参考图、旧报告、已知问题或修复建议，不要提出优化方案。请完整观看后只输出JSON，"
        "字段必须是 review_scope=assembled、verdict(PASS/FAIL/NOT_EVALUATED)、"
        "blocking_findings数组、time_ranges数组、audience_observations数组、context_provided=false。"
        "记录你是否看懂、物体从哪里来和去哪、动作因果、时间线重复或倒退、空间关系和声音造成的困惑。"
    )


def run_review(video: Path, *, model: str = "gemini-4-neon-high", timeout: int = 240) -> dict:
    artifact_sha256 = _sha256(video)
    with tempfile.TemporaryDirectory(prefix="gmi-blind-") as isolated:
        isolated_root = Path(isolated)
        isolated_video = isolated_root / video.name
        shutil.copy2(video, isolated_video)
        command = [
            str(Path.home() / ".local/bin/agy-personal"),
            "--model", model,
            "--mode", "plan",
            "--add-dir", str(isolated_root),
            "--print-timeout", f"{timeout}s",
            "--output-format", "json",
            "-p", f"{build_prompt()} 只审查 {isolated_video}。",
        ]
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout + 30, check=True)
    envelope = json.loads(result.stdout)
    response = envelope.get("response", result.stdout)
    payload = _extract_json(response)
    payload["artifact_sha256"] = artifact_sha256
    payload["review_scope"] = "assembled"
    payload["context_provided"] = False
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", default="gemini-4-neon-high")
    parser.add_argument("--timeout", type=int, default=240)
    args = parser.parse_args()
    args.output.write_text(json.dumps(run_review(args.video, model=args.model, timeout=args.timeout), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
