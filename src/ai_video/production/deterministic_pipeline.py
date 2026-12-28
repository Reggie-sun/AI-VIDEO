"""Provider-free deterministic fallback plan for failed state chains."""

from __future__ import annotations

from math import acos, degrees, hypot, isfinite
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

_EPS = 1e-5


class SpatialEndpoint(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    space_id: str = Field(pattern=r"^[A-Za-z0-9._:/-]{1,256}$")
    axis_side: Literal["left", "right", "on_axis"]
    actor_facing: tuple[float, float, float]
    prop_zone: str = Field(min_length=1)
    action_phase: str = Field(min_length=1)

    @model_validator(mode="after")
    def valid_unit_facing(self) -> "SpatialEndpoint":
        if not self.prop_zone.strip():
            raise ValueError("prop_zone must not be blank")
        if not self.action_phase.strip():
            raise ValueError("action_phase must not be blank")
        if not all(isfinite(v) for v in self.actor_facing):
            raise ValueError("actor_facing must contain finite numbers")
        if abs(hypot(*self.actor_facing) - 1.0) > _EPS:
            raise ValueError("actor_facing must be a unit vector")
        return self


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
    open_spatial: SpatialEndpoint | None = None
    close_spatial: SpatialEndpoint | None = None

    @model_validator(mode="after")
    def valid_range(self) -> "DeterministicSegment":
        if self.end_frame <= self.start_frame:
            raise ValueError("deterministic segment must have a positive frame range")
        if self.source_kind == "still_hold":
            raise ValueError("still_hold cannot satisfy a deterministic motion transition")
        if (self.open_spatial is None) != (self.close_spatial is None):
            raise ValueError(
                "deterministic segment must declare both open_spatial and close_spatial or neither"
            )
        if self.open_spatial is not None and self.close_spatial is not None:
            if self.open_spatial.space_id != self.close_spatial.space_id:
                raise ValueError(
                    "deterministic segment cannot change space_id inside one segment"
                )
            if {self.open_spatial.axis_side, self.close_spatial.axis_side} == {"left", "right"}:
                raise ValueError(
                    "deterministic segment cannot cross axis inside one segment"
                )
        return self


class DeterministicPipelineInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    project_id: str = Field(min_length=1)
    target_duration_frames: int = Field(gt=0)
    segments: tuple[DeterministicSegment, ...] = Field(min_length=1)
    required_final_state: str = Field(min_length=1)
    require_spatial_continuity: bool = False
    max_facing_delta_deg: float = Field(default=90.0, gt=0.0, le=180.0)


class DeterministicPipelinePlan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    strategy: Literal["deterministic_timeline"] = "deterministic_timeline"
    project_id: str
    target_duration_frames: int
    segments: tuple[DeterministicSegment, ...]
    final_state: str
    requires_user_review: bool = True


def _validate_spatial_handoffs(request: DeterministicPipelineInput) -> None:
    enforce_spatial = request.require_spatial_continuity or any(
        s.open_spatial is not None for s in request.segments
    )
    if not enforce_spatial:
        return
    for seg in request.segments:
        if seg.open_spatial is None or seg.close_spatial is None:
            raise ValueError(f"NOT_EVALUATED: missing spatial endpoints for {seg.segment_id}")
    for previous, current in zip(request.segments, request.segments[1:]):
        prev_sp = previous.close_spatial
        curr_sp = current.open_spatial
        if prev_sp.space_id != curr_sp.space_id:
            raise ValueError(
                f"deterministic spatial space_id mismatch: {previous.segment_id}->{current.segment_id} "
                f"({prev_sp.space_id}!={curr_sp.space_id})"
            )
        if {prev_sp.axis_side, curr_sp.axis_side} == {"left", "right"}:
            raise ValueError(
                f"deterministic spatial axis crossing: {previous.segment_id}->{current.segment_id}"
            )
        dot = max(-1.0, min(1.0, sum(a * b for a, b in zip(prev_sp.actor_facing, curr_sp.actor_facing, strict=True))))
        delta_deg = degrees(acos(dot))
        if delta_deg > request.max_facing_delta_deg:
            raise ValueError(
                f"deterministic spatial actor facing flip ({delta_deg:.1f}deg > {request.max_facing_delta_deg:.1f}deg): "
                f"{previous.segment_id}->{current.segment_id}"
            )
        if prev_sp.prop_zone != curr_sp.prop_zone:
            raise ValueError(
                f"deterministic spatial prop_zone mismatch: {previous.segment_id}->{current.segment_id} "
                f"({prev_sp.prop_zone}!={curr_sp.prop_zone})"
            )
        if prev_sp.action_phase != curr_sp.action_phase:
            raise ValueError(
                f"deterministic spatial action_phase mismatch: {previous.segment_id}->{current.segment_id}"
            )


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
    _validate_spatial_handoffs(request)
    return DeterministicPipelinePlan(
        project_id=request.project_id,
        target_duration_frames=request.target_duration_frames,
        segments=request.segments,
        final_state=request.required_final_state,
    )
