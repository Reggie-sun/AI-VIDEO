"""Export existing footage salvage evidence for the local director review page."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path

from ai_video.production.hashing import verify_artifact_hash
from ai_video.production.models import QaPolicy
from ai_video.production.paths import _open_regular_file_nofollow
from ai_video.production.production_strategy_salvage_contracts import FrameWindow, SalvageReview, TakeAssessment


_MAX_SOURCE_BYTES = 1024 * 1024
_MAX_MEDIA_BYTES = 2_147_483_648
_SOURCE_ID = "original-review"
_DISALLOWED_TEXT = frozenset((*range(0, 9), 11, 12, *range(14, 32), 127))


def _read_source(source: Path) -> bytes:
    with _open_regular_file_nofollow(source, contained_by=source.parent) as (fd, before):
        if not 0 < before.st_size <= _MAX_SOURCE_BYTES:
            raise ValueError("Review exceeds the local director review size limit")
        with os.fdopen(os.dup(fd), "rb") as stream:
            payload = stream.read(_MAX_SOURCE_BYTES + 1)
        after = os.fstat(fd)
        if len(payload) != before.st_size or after.st_ctime_ns != before.st_ctime_ns:
            raise ValueError("Review changed during inspection")
    return payload


def _unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Review contains duplicate JSON fields")
    return fields


def _select_take(payload: bytes, take_id: str) -> tuple[TakeAssessment, str]:
    data = json.loads(payload, object_pairs_hook=_unique_fields)
    if not isinstance(data, dict):
        raise ValueError("Review must be a JSON object")
    if data.get("contract_version") == "footage-salvage/1":
        reviews = (SalvageReview.model_validate(data),)
        source_label = "原始素材审查"
    else:
        policy = QaPolicy.model_validate(data)
        if not verify_artifact_hash(policy):
            raise ValueError("QA policy seal differs from its contents")
        reviews = policy.production_salvage_reviews
        source_label = "QA policy 中的原始素材审查"
    matches = [take for review in reviews for take in review.takes if take.take_id == take_id]
    if len(matches) != 1:
        raise ValueError("Take ID must identify exactly one source in the review")
    return matches[0], source_label


def _copy_source_media(media: Path, staged: Path, take: TakeAssessment) -> None:
    digest = hashlib.sha256()
    with _open_regular_file_nofollow(media, contained_by=media.parent) as (fd, before):
        if before.st_size != take.size_bytes or before.st_size > _MAX_MEDIA_BYTES:
            raise ValueError("Source MP4 byte count differs from the Take or exceeds the export limit")
        with os.fdopen(os.dup(fd), "rb") as source, staged.open("xb") as output:
            remaining = before.st_size
            while remaining:
                chunk = source.read(min(remaining, 1024 * 1024))
                if not chunk:
                    break
                digest.update(chunk)
                output.write(chunk)
                remaining -= len(chunk)
            after = os.fstat(fd)
            if remaining or source.read(1) or after.st_ctime_ns != before.st_ctime_ns:
                raise ValueError("Source MP4 changed during export")
    if digest.hexdigest() != take.asset_sha256:
        raise ValueError("Source MP4 digest differs from the Take")


def _probe_grid(staged: Path, total_frames: int) -> tuple[Fraction, tuple[Fraction, ...]]:
    if total_frames > 100_000:
        raise ValueError("Selected Take exceeds the frame inspection limit")
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-f", "mov", "-enable_drefs", "0",
         "-show_frames", "-select_streams", "v:0", "-show_entries",
         "stream=avg_frame_rate,time_base,start_pts,duration_ts:frame=pts,pkt_pts",
         "-of", "json", str(staged)],
        capture_output=True, check=True, timeout=120,
    )
    try:
        measured = json.loads(result.stdout)
        stream, = measured["streams"]
        fps = Fraction(stream["avg_frame_rate"])
        ticks = tuple(int(frame.get("pts", frame.get("pkt_pts"))) for frame in measured["frames"])
        time_base = Fraction(stream["time_base"])
        end_pts = int(stream["start_pts"]) + int(stream["duration_ts"])
        if (0 < fps <= 240 and time_base > 0 and len(ticks) == total_frames
                and ticks[0] == int(stream["start_pts"]) and ticks[-1] < end_pts
                and all(left < right for left, right in zip(ticks, ticks[1:]))):
            return fps, tuple((pts - ticks[0]) * time_base for pts in (*ticks, end_pts))
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        pass
    raise ValueError("MP4 frame rate or decoded frame count could not be matched to the Take")


def _window(interval: FrameWindow, boundaries: tuple[Fraction, ...]) -> dict[str, int]:
    start = math.ceil(boundaries[interval.start] * 1000)
    end = math.floor(boundaries[interval.end] * 1000)
    if end <= start:
        raise ValueError("Source interval cannot be represented as a nonempty millisecond range")
    return {"startMs": start, "endMs": end}


def _text(value: str, limit: int) -> str:
    if (not value.strip() or len(value.encode("utf-16-le")) // 2 > limit
            or any(ord(char) in _DISALLOWED_TEXT for char in value)):
        raise ValueError("Review text cannot be displayed without losing information")
    return value


def _manifest(take: TakeAssessment, source: bytes, source_label: str,
              fps: Fraction, boundaries: tuple[Fraction, ...]) -> dict:
    observations = []
    for index, item in enumerate(take.observations):
        observations.append({
            "id": f"observation-{index + 1}", "label": _text(item.requirement_id, 160),
            "kind": "reaction" if item.dimension.value == "performance_quality" else "action",
            "verdict": "NOT_EVALUATED" if item.verdict == "UNREVIEWED" else item.verdict,
            "observation": _text(item.observation, 2000), "sourceId": _SOURCE_ID,
            **({"window": _window(item.window, boundaries)} if item.window else {}),
        })
    for index, defect in enumerate(take.defects):
        original_verdicts = {
            item.verdict for item in take.observations if item.requirement_id in defect.requirement_ids
        }
        observations.append({
            "id": f"defect-{index + 1}", "label": _text(defect.defect_id, 160),
            "kind": {"audio": "sound", "performance": "reaction"}.get(defect.kind, "action"),
            "verdict": "FAIL" if original_verdicts == {"FAIL"} else "NOT_EVALUATED",
            "observation": _text(defect.observation, 2000),
            "sourceId": _SOURCE_ID, "window": _window(defect.window, boundaries),
        })
    windows = [
        {"kind": kind, "window": _window(interval, boundaries), "reason": reason, "sourceId": _SOURCE_ID}
        for kind, entries, reason in (
            ("usable", take.usable_windows, "原始审查标注为可用"),
            ("protected", take.protected_windows, "原始审查标注为需保留"),
            ("removable", take.removable_windows, "原始审查标注为可移除"),
        )
        for interval in entries
    ]
    if len(observations) > 128 or len(windows) > 128:
        raise ValueError("Selected Take exceeds the local director review list limit")
    return {
        "schema": "ai-video-director-shot-review/1",
        "media": {"sha256": take.asset_sha256, "bytes": take.size_bytes,
                  "fps": float(fps), "totalFrames": take.total_frames,
                  "durationMs": math.ceil(boundaries[-1] * 1000)},
        "scene": _text(take.scene_id, 160), "shotId": _text(take.shot_id, 96),
        "takeLabel": _text(take.take_id, 160), "observations": observations, "windows": windows,
        "sources": [{"id": _SOURCE_ID, "label": source_label, "file": "review-source.json",
                     "sha256": hashlib.sha256(source).hexdigest()}],
    }


def export_review(review: Path, take_id: str, media: Path, output_dir: Path) -> Path:
    review, media, output_dir = review.absolute(), media.absolute(), output_dir.absolute()
    if media.suffix.lower() != ".mp4":
        raise ValueError("Select the original MP4")
    if output_dir.exists() or output_dir.is_symlink():
        raise FileExistsError("Select a new output directory")
    parent = output_dir.parent.resolve(strict=True)
    repo_root = Path(__file__).resolve().parents[1]
    if any(parent.is_relative_to(repo_root / folder) for folder in ("runs", "outputs")):
        raise ValueError("Select an export directory outside the repository's production data")
    output_dir = parent / output_dir.name
    source = _read_source(review)
    take, source_label = _select_take(source, take_id)
    with tempfile.TemporaryDirectory(prefix=".director-shot-", dir=output_dir.parent) as temporary:
        staging = Path(temporary)
        staged_media = staging / "take.mp4"
        _copy_source_media(media, staged_media, take)
        fps, boundaries = _probe_grid(staged_media, take.total_frames)
        manifest = _manifest(take, source, source_label, fps, boundaries)
        payload = json.dumps(manifest, ensure_ascii=False, allow_nan=False, indent=2).encode("utf-8") + b"\n"
        if len(payload) > _MAX_SOURCE_BYTES:
            raise ValueError("Projected review exceeds the local director review size limit")
        (staging / "review-source.json").write_bytes(source)
        (staging / "take.shot-review.json").write_bytes(payload)
        output_dir.mkdir(mode=0o700)
        published = []
        try:
            for name in ("take.mp4", "review-source.json", "take.shot-review.json"):
                # The manifest becomes discoverable only after both bound files exist.
                os.rename(staging / name, output_dir / name)
                published.append(output_dir / name)
        except OSError:
            for entry in reversed(published):
                entry.unlink(missing_ok=True)
            output_dir.rmdir()
            raise
    return output_dir


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--take", required=True)
    parser.add_argument("--media", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(export_review(args.review, args.take, args.media, args.output_dir))
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.exit(2, f"{exc}\n")


if __name__ == "__main__":
    main()
