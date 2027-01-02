#!/usr/bin/env python3
"""Run an authorized Gemini media operation and write evidence only."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _run_audio(media: Path, expected_sha: str, output: Path) -> dict[str, object]:
    sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "src"))
    from ai_video_mcp.config import ServerConfig
    from ai_video_mcp.tools.audio_understand import audio_understand

    config = ServerConfig(
        audio_media_root=str(Path(__file__).resolve().parents[4]),
        audio_runtime_factory="ai_video_mcp.audio_operator:build_runtime",
        audio_model_id="gemini-3.8-flash",
    )
    result = audio_understand(str(media), config, expected_sha256=expected_sha, execute=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def _run_video(media: Path, expected_sha: str, output: Path) -> dict[str, object]:
    if _sha256(media) != expected_sha:
        raise ValueError("selected media SHA-256 does not match")
    prompt = (
        "Watch candidate.mp4 in the isolated workspace. Return only JSON with fields "
        "artifact_sha256, review_scope='assembled', verdict='PASS'|'FAIL'|'NOT_EVALUATED', "
        "blocking_findings, time_ranges, audience_observations, context_provided=false. "
        f"artifact_sha256 must be exactly {expected_sha}. Do not modify files."
    )
    with tempfile.TemporaryDirectory(prefix="gemini-video-operator-") as isolated:
        isolated_root = Path(isolated)
        isolated_video = isolated_root / "candidate.mp4"
        isolated_video.write_bytes(media.read_bytes())
        command = [
            str(Path.home() / ".local/bin/agy-personal"),
            "--dangerously-skip-permissions",
            "--model", "gemini-4-neon-medium", "--mode", "plan",
            "--add-dir", str(isolated_root), "--print-timeout", "120s",
            "--output-format", "json", "-p", prompt,
        ]
        completed = subprocess.run(command, cwd=isolated_root, capture_output=True,
                                   text=True, timeout=180, check=False)
    if completed.returncode != 0:
        result = {
            "artifact_sha256": expected_sha, "review_scope": "assembled",
            "verdict": "NOT_EVALUATED", "blocking_findings": [f"gemini_operator:command_exit:{completed.returncode}"],
            "time_ranges": [], "audience_observations": [], "context_provided": False,
            "operator_stderr_tail": completed.stderr[-4000:],
            "operator_stdout_tail": completed.stdout[-4000:],
        }
        output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return result
    envelope = json.loads(completed.stdout)
    response = envelope.get("response", completed.stdout) if isinstance(envelope, dict) else completed.stdout
    import re
    match = re.search(r"\{.*\}", response, re.DOTALL)
    if not match:
        raise RuntimeError("Gemini video operator returned no JSON object")
    result = json.loads(match.group(0))
    if result.get("artifact_sha256") != expected_sha or result.get("review_scope") != "assembled":
        raise RuntimeError("Gemini video operator returned an unbound artifact or scope")
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--media", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--mode", choices=("audio", "video"), required=True)
    args = parser.parse_args()
    if _sha256(args.media) != args.sha256:
        raise SystemExit("selected media SHA-256 does not match")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    output = args.output_dir / ("audio-understanding.json" if args.mode == "audio" else "video-understanding.json")
    result = _run_audio(args.media, args.sha256, output) if args.mode == "audio" else _run_video(args.media, args.sha256, output)
    print(json.dumps({"mode": args.mode, "source_sha256": args.sha256, "output": str(output), "verdict": result.get("verdict")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
