"""Technical motion evidence extraction for dynamic media."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from ai_video.production.auto_production_control_plane import MotionEvidence


class MotionWindowMeasurement(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    start_seconds: float = Field(ge=0)
    end_seconds: float = Field(gt=0)
    mean_frame_delta: float = Field(ge=0)
    active_frame_ratio: float = Field(ge=0, le=1)


class MotionEvidenceReport(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    video_path: str
    fps: float = Field(gt=0)
    frame_count: int = Field(ge=1)
    windows: tuple[MotionWindowMeasurement, ...] = Field(min_length=1)
    evidence: MotionEvidence


def extract_motion_evidence(
    path: str | Path,
    *,
    windows: tuple[tuple[float, float], ...] | None = None,
    min_mean_delta: float = 0.8,
    min_active_ratio: float = 0.05,
) -> MotionEvidenceReport:
    """Measure frame motion without claiming semantic or physical success."""

    import cv2
    import numpy as np

    source = Path(path).resolve(strict=True)
    capture = cv2.VideoCapture(str(source))
    if not capture.isOpened():
        raise ValueError(f"could not open video: {source}")
    fps = float(capture.get(cv2.CAP_PROP_FPS) or 0)
    frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    if fps <= 0 or frame_count <= 0:
        capture.release()
        raise ValueError("video has no usable fps/frame_count")
    samples: list[tuple[float, float]] = []
    previous = None
    index = 0
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.resize(gray, (64, 36), interpolation=cv2.INTER_AREA).astype(np.float32)
        if previous is not None:
            delta = float(np.mean(np.abs(gray - previous)))
            samples.append((index / fps, delta))
        previous = gray
        index += 1
    capture.release()
    if windows is None:
        windows = ((0.0, index / fps),)
    measurements: list[MotionWindowMeasurement] = []
    blockers: list[str] = []
    for start, end in windows:
        values = [d for t, d in samples if start <= t < end]
        mean_delta = float(np.mean(values)) if values else 0.0
        active_ratio = float(np.mean([d >= min_mean_delta for d in values])) if values else 0.0
        measurements.append(MotionWindowMeasurement(
            start_seconds=start, end_seconds=end,
            mean_frame_delta=mean_delta, active_frame_ratio=active_ratio,
        ))
        if not values:
            blockers.append(f"motion_window_missing:{start}-{end}")
        elif mean_delta < min_mean_delta or active_ratio < min_active_ratio:
            blockers.append(f"motion_window_static:{start}-{end}")
    verdict = "FAIL" if blockers else "PASS"
    evidence = MotionEvidence(
        source_kind="dynamic_media",
        verdict=verdict,
        blocking_findings=tuple(blockers),
        time_ranges=tuple(f"{m.start_seconds:.3f}-{m.end_seconds:.3f}" for m in measurements if blockers),
    )
    return MotionEvidenceReport(
        video_path=str(source), fps=fps, frame_count=index,
        windows=tuple(measurements), evidence=evidence,
    )
