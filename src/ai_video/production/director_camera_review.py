"""Compare authored lateral motion with sampled, first-frame-relative screen offsets.

The caller identifies two stationary landmarks at different depths in one shot
and sets the measurement limits. A region match cannot establish landmark
identity, a physical camera trajectory, continuity during gaps or media quality.
"""

from decimal import Decimal
from math import isfinite
from typing import Annotated

from pydantic import ConfigDict, Field, TypeAdapter, ValidationError

from ai_video.production.artifact_contracts import StrictModel


class _Review(StrictModel):
    model_config = ConfigDict(strict=True, allow_inf_nan=False)

    movement_kind: str | None = None
    relation_kind: str | None = None
    orientation_lock: bool | None = None
    fixed_focal_length: bool | None = None
    static_near: str
    static_far: str
    min_points: int = Field(gt=0)
    max_error_px: float = Field(ge=0)
    tolerance_px: float = Field(ge=0)
    traces: list[dict[str, object]]


class _Offset(StrictModel):
    model_config = ConfigDict(strict=True, allow_inf_nan=False)

    points: int
    median_dx: float
    median_dy: float | None = None
    med_error: float = Field(ge=0)


_TIME = TypeAdapter(Annotated[float, Field(ge=0, strict=True, allow_inf_nan=False)])


def _offset(group, review):
    # A discarded or incomplete match is a gap, even if it retains an old dx.
    try:
        sample = _Offset.model_validate(group)
    except ValidationError:
        return None
    if sample.points < review.min_points or sample.med_error > review.max_error_px:
        return None
    return sample.median_dx


def _difference(a, b):
    # Preserve equality at an author-supplied decimal boundary.
    delta = float(Decimal(str(a)) - Decimal(str(b)))
    if not isfinite(delta):
        raise ValueError("camera trace differences must be finite")
    return delta


def _motion_finding(mark, track, sign, tolerance):
    """Largest observed retreat from an earlier excursion, including gradual drift."""
    peak, peak_t = 0, None
    retreat = tolerance
    finding = None
    for t, dx in track.items():
        progress = sign * dx
        if progress > peak:
            peak, peak_t = progress, t
        elif peak > tolerance and (delta := _difference(peak, progress)) > retreat:
            retreat = delta
            finding = {
                "code": "CAMERA_SCREEN_REVERSAL", "mark": mark,
                "from_t": peak_t, "to_t": t, "from_dx": sign * peak, "to_dx": dx,
                "retreat_px": retreat,
            }
    if finding:
        return finding
    t = min(track, key=lambda time: sign * track[time])
    if sign * track[t] < -tolerance:
        return {"code": "CAMERA_SCREEN_DIRECTION_CONFLICT", "mark": mark, "t": t,
                "median_dx": track[t]}


def review_camera(data: dict) -> dict:
    """Review two named static regions in a fixed-lens, fixed-heading truck.

    Each row has a strictly increasing time t (seconds) and region summaries.
    Screen x increases to the right. All dx values share one opening frame.
    tolerance_px applies to differences in measured offsets, independently
    of the per-region point count and dispersion filters.
    """
    review = _Review.model_validate(data)
    checks = {}
    result = {"status": "NOT_EVALUATED", "checks": checks, "findings": []}
    if (review.movement_kind not in ("truck_right", "truck_left")
            or review.relation_kind not in ("reveal", "fixed_frame")
            or not review.orientation_lock or not review.fixed_focal_length):
        return {**result, "reason": "outside_locked_truck_scope"}

    near, far = review.static_near, review.static_far
    if near == far or any(not k.strip() or k != k.strip() or k == "t" for k in (near, far)):
        return {**result, "reason": "distinct_static_marks_required"}

    tracks = {near: {}, far: {}}
    skipped = {near: [], far: []}
    paired = []
    previous = -1
    for row in review.traces:
        t = _TIME.validate_python(row.get("t"))
        if t <= previous:
            raise ValueError("camera trace times must increase strictly")
        previous = t
        for key, track in tracks.items():
            dx = _offset(row.get(key), review)
            if dx is None:
                skipped[key].append(t)
            else:
                track[t] = dx
        if t in tracks[near] and t in tracks[far]:
            paired.append(t)

    checks.update(paired_times=paired, skipped_times=skipped)
    if len(paired) < 2:
        return {**result, "reason": "insufficient_paired_samples"}

    def separation(t):
        return abs(_difference(tracks[near][t], tracks[far][t]))

    peak_t = max(paired, key=separation)
    gap = separation(peak_t)
    checks.update(peak_separation_px=gap, peak_t=peak_t,
                  near_dx=tracks[near][peak_t], far_dx=tracks[far][peak_t])
    if gap <= review.tolerance_px:
        result["findings"].append({"code": "CAMERA_NO_DEPTH_SEPARATION",
                                   "peak_separation_px": gap, "t": peak_t})

    # Use each landmark independently for recoil. Never borrow the other's dx.
    sign = -1 if review.movement_kind == "truck_right" else 1
    for key, track in tracks.items():
        finding = _motion_finding(key, track, sign, review.tolerance_px)
        if finding:
            result["findings"].append(finding)
    partial = any(skipped.values())
    return {**result, "status": "PARTIAL" if partial else "OBSERVED",
            "reason": "missing_or_weak_samples" if partial else None}
