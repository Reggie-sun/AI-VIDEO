"""Provider-free deterministic fallback plan for failed state chains."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DeterministicSegment(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    segment_id: str = Field(min_length=1)
    source_kind: Literal["dynamic_media", "deterministic_animation", "still_hold"]
    source_path: str = Field(min_length=1)
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    start_frame: int = Field(ge=0)
    end_frame: int = Field(gt=0)
    open_state: str = Field(min_length=1)
    close_state: str = Field(min_length=1)

    @model_validator(mode="after")
    def valid_range(self) -> "DeterministicSegment":
        if self.end_frame <= self.start_frame:
            raise ValueError("deterministic segment must have a positive frame range")
        if self.source_kind == "still_hold":
            raise ValueError("still_hold cannot satisfy a deterministic motion transition")
        return self


class DeterministicPipelineInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    project_id: str = Field(min_length=1)
    target_duration_frames: int = Field(gt=0)
    segments: tuple[DeterministicSegment, ...] = Field(min_length=1)
    required_final_state: str = Field(min_length=1)


class DeterministicPipelinePlan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    strategy: Literal["deterministic_timeline"] = "deterministic_timeline"
    project_id: str
    target_duration_frames: int
    segments: tuple[DeterministicSegment, ...]
    final_state: str
    requires_user_review: bool = True


def build_deterministic_pipeline_plan(
    request: DeterministicPipelineInput,
) -> DeterministicPipelinePlan:
    """Build an exact timeline plan without invoking a generative Provider."""

    if request.segments[-1].close_state != request.required_final_state:
        raise ValueError("deterministic plan does not reach the required final state")
    total = sum(s.end_frame - s.start_frame for s in request.segments)
    if total != request.target_duration_frames:
        raise ValueError(
            f"deterministic plan duration mismatch: expected {request.target_duration_frames}, got {total}"
        )
    for previous, current in zip(request.segments, request.segments[1:]):
        if previous.close_state != current.open_state:
            raise ValueError(
                f"deterministic state handoff mismatch: {previous.segment_id}->{current.segment_id}"
            )
    return DeterministicPipelinePlan(
        project_id=request.project_id,
        target_duration_frames=request.target_duration_frames,
        segments=request.segments,
        final_state=request.required_final_state,
    )
