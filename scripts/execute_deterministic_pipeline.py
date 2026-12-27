#!/usr/bin/env python3
"""Execute a deterministic timeline plan with exact frame-bound trims."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from ai_video.production.deterministic_pipeline import (
    DeterministicPipelineInput,
    build_deterministic_pipeline_plan,
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def execute(plan: DeterministicPipelineInput, *, output: Path, fps: int = 24) -> None:
    validated = build_deterministic_pipeline_plan(plan)
    with tempfile.TemporaryDirectory(prefix="deterministic-pipeline-") as temp:
        temp_root = Path(temp)
        rendered: list[Path] = []
        for index, segment in enumerate(validated.segments):
            source = Path(segment.source_path)
            if not source.is_absolute():
                source = Path.cwd() / source
            if sha256(source) != segment.source_sha256:
                raise ValueError(f"source SHA mismatch for {segment.segment_id}")
            start = segment.start_frame / fps
            end = segment.end_frame / fps
            target = temp_root / f"{index:04d}.mp4"
            subprocess.run([
                "ffmpeg", "-y", "-v", "error", "-i", str(source),
                "-vf", f"trim=start_frame={segment.start_frame}:end_frame={segment.end_frame},setpts=PTS-STARTPTS",
                "-af", f"atrim=start={start}:end={end},asetpts=PTS-STARTPTS",
                "-r", str(fps), "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-ac", "2",
                "-b:a", "192k", str(target),
            ], check=True)
            rendered.append(target)
        concat = temp_root / "concat.txt"
        concat.write_text("".join(f"file '{p.as_posix()}'\n" for p in rendered), encoding="utf-8")
        output.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
            "-i", str(concat), "-vf", f"fps={fps}", "-r", str(fps),
            "-t", str(validated.target_duration_frames / fps),
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-ac", "2",
            "-b:a", "192k", "-movflags", "+faststart", str(output),
        ], check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan_json", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--fps", type=int, default=24)
    args = parser.parse_args()
    plan = DeterministicPipelineInput.model_validate(
        json.loads(args.plan_json.read_text(encoding="utf-8"))
    )
    execute(plan, output=args.output, fps=args.fps)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
