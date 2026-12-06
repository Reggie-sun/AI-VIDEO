"""Read a local render export's timing evidence for the director review console."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from contextlib import ExitStack, contextmanager
from pathlib import Path

from pydantic import BaseModel, Field

from ai_video.errors import AiVideoError, ErrorCode
from ai_video.production.composition import _sample_at_frame, timeline_fingerprint
from ai_video.production.composition_contracts import ResolvedTimeline
from ai_video.production.hashing import verify_artifact_hash
from ai_video.production.hyperframes import _validate_measured_timeline
from ai_video.production.models import MeasuredRenderMetadata
from ai_video.production.paths import _open_regular_file_nofollow


_MAX_METADATA_BYTES = 4 * 1024 * 1024


class _ExportReceipt(BaseModel):
    """The fields of a local export receipt which tie its media to a timeline."""

    output: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    bytes: int | None = Field(default=None, gt=0, strict=True)
    size_bytes: int | None = Field(default=None, gt=0, strict=True)
    timeline_frames: int | None = Field(default=None, gt=0, strict=True)
    timeline_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    measured: MeasuredRenderMetadata


@contextmanager
def _stable_file(path: Path, root: Path):
    with _open_regular_file_nofollow(path, contained_by=root) as (fd, before):
        if before.st_nlink != 1:
            raise ValueError("Expected one regular file")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            yield stream, before.st_size
        after = os.fstat(fd)
        if (before.st_size, before.st_ctime_ns) != (after.st_size, after.st_ctime_ns):
            raise ValueError("Evidence changed during inspection")


def _unique_fields(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Ambiguous JSON fields")
    return obj


def _metadata(stack: ExitStack, root: Path, name: str):
    stream, size = stack.enter_context(_stable_file(root / name, root))
    if size > _MAX_METADATA_BYTES:
        raise ValueError("Metadata exceeds inspection limit")
    data = stream.read(size + 1)
    if len(data) != size:
        raise ValueError("Metadata size changed")
    return json.loads(data, object_pairs_hook=_unique_fields)


def _label(value: str) -> str:
    if not value or "/" in value or "\\" in value or not value.isprintable():
        raise ValueError("Expected a display identifier")
    return value


def _media_name(output: str, root: Path) -> str:
    path = Path(output)
    if ".." in path.parts or path.suffix.lower() != ".mp4":
        raise ValueError("Invalid render output reference")
    if path.parent != Path(".") and path.absolute().parent != root:
        raise ValueError("Render output is outside the selected directory")
    return _label(path.name)


def _project_spans(timeline: ResolvedTimeline):
    fps = timeline.delivery_profile.fps

    def sample_at(frame):
        return _sample_at_frame(frame, fps=fps, sample_rate=timeline.sample_rate)

    if sample_at(timeline.total_frames) != timeline.total_samples:
        raise ValueError("Timeline frame and sample bounds disagree")
    visual = []
    for span in timeline.visual_spans:
        end = span.start_frame + span.duration_frames
        if (end > timeline.total_frames or span.start_sample != sample_at(span.start_frame)
                or span.start_sample + span.duration_samples != sample_at(end)):
            raise ValueError("Visual range does not match the timeline")
        video = span.asset_mime_type == "video/mp4"
        visual.append({
            "shot": _label(span.shot_id), "asset": _label(span.asset_id),
            "layerId": _label(span.layer_id), "role": _label(span.asset_role),
            "mimeType": span.asset_mime_type, "sha256": span.asset_sha256,
            "startFrame": span.start_frame, "endFrame": end,
            "sourceStartFrame": span.trim_start_frame if video else None,
            "sourceDurationFrames": (span.trim_duration_frames or span.duration_frames) if video else None,
        })
    audio = []
    for span in timeline.audio_spans:
        ranges = [(span.start_sample, span.duration_samples,
                   span.source_start_sample, span.source_duration_samples)]
        if span.native_audio_retime is not None:
            ranges = [(span.start_sample + segment.output_offset_sample, segment.output_duration_samples,
                       segment.source_start_sample, segment.source_duration_samples)
                      for segment in span.native_audio_retime.segments]
        for start, duration, source, length in ranges:
            audio.append({
                "asset": _label(span.asset_id), "sha256": span.asset_sha256, "trackId": _label(span.track_id),
                "startSample": start, "endSample": start + duration,
                "sourceStartSample": source, "sourceDurationSamples": length,
            })
    return visual, audio


def project_directory(directory: Path) -> dict:
    """Return read-only editorial evidence from the selected local directory."""
    try:
        root = directory.absolute()
        if root != root.resolve(strict=True):
            raise ValueError("Expected a physical directory")
        with ExitStack() as stack:
            receipt = _ExportReceipt.model_validate(_metadata(stack, root, "render-receipt.json"))
            timeline = ResolvedTimeline.model_validate(_metadata(stack, root, "resolved-timeline.json"))
            if (not verify_artifact_hash(timeline)
                    or timeline.composition_fingerprint != timeline_fingerprint(timeline)
                    or receipt.timeline_fingerprint != timeline.composition_fingerprint
                    or receipt.timeline_frames not in (None, timeline.total_frames)):
                raise ValueError("Render and timeline identities disagree")
            _validate_measured_timeline(receipt.measured, timeline)
            visual, audio = _project_spans(timeline)
            name = _media_name(receipt.output, root)
            media, size = stack.enter_context(_stable_file(root / name, root))
            sizes = {s for s in (receipt.bytes, receipt.size_bytes) if s is not None}
            if sizes != {size} or hashlib.file_digest(media, "sha256").hexdigest() != receipt.sha256:
                raise ValueError("Exported media differs from receipt")
            return {
                "mediaName": name,
                "version": {
                    "sha256": receipt.sha256, "title": name, "baseSha256": None,
                    "timelineFingerprint": receipt.timeline_fingerprint,
                    "fps": timeline.delivery_profile.fps, "totalFrames": timeline.total_frames,
                    "kind": "timeline", "sections": [], "visualSpans": visual, "audioSpans": audio,
                    "sampleRate": timeline.sample_rate, "audioMatch": None,
                },
            }
    except (OSError, ValueError, AiVideoError, RuntimeError) as exc:
        raise AiVideoError(ErrorCode.REVIEW_EVIDENCE_INVALID, "不可核验此目录的成片与时间线。") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", required=True, type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(project_directory(args.directory), ensure_ascii=False, allow_nan=False))
    except AiVideoError as exc:
        print(json.dumps({"error": exc.code.value, "retryable": exc.retryable}), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
