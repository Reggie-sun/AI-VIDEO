"""Offline horizontal comparison of measured reference points and stage projections."""

from collections import Counter
from decimal import Decimal
from math import isfinite
from sys import float_info
from typing import Annotated, Literal

from pydantic import ConfigDict, Field

from ai_video.production.artifact_contracts import StrictModel

_Unit = Annotated[float, Field(strict=True, ge=0, le=1, allow_inf_nan=False)]
_Name = Annotated[str, Field(pattern=r"^\S(?:.*\S)?$")]


class _Image(StrictModel):
    model_config = ConfigDict(strict=True)

    role: _Name
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @property
    def identity(self):
        return self.role, self.sha256


class _Reference(_Image):
    width_px: int = Field(gt=0)


class _Observation(_Image):
    mark: _Name
    progress: _Unit
    status: Literal["visible", "occluded", "ambiguous", "missing"]
    x: _Unit | None = None

    @property
    def key(self):
        return self.identity, self.mark, self.progress


class _Measurements(StrictModel):
    references: list[_Reference]
    observations: list[_Observation]
    tolerance_x: _Unit


def _projection(camera, observation):
    """Consume one project_stage_marks result without interpolating samples."""
    track = camera["marks"].get(observation.mark)
    if not isinstance(track, dict):
        return None, "unknown_mark"
    if camera.get("status") not in ("PROJECTED", "PARTIAL") or track.get("status") != "PROJECTED":
        return None, track.get("reason") or "projection_unavailable"
    track_samples = track.get("samples")
    if not isinstance(track_samples, list):
        return None, "projection_unavailable"
    samples = [
        s for s in track_samples
        if isinstance(s, dict) and type(s.get("progress")) in (int, float)
        and s["progress"] == observation.progress
    ]
    if len(samples) != 1:
        return None, "unsampled_progress" if not samples else "ambiguous_sample"
    x = samples[0].get("x")
    if type(x) not in (float, int) or not abs(x) <= float_info.max:
        return None, "invalid_projection"
    return x, None


def _compare(camera, obs, width, duplicate, tolerance):
    projected, reason = _projection(camera, obs)
    observed = obs.x if obs.status == "visible" else None
    row = {
        "role": obs.role, "sha256": obs.sha256, "width_px": width,
        "mark": obs.mark, "progress": obs.progress, "observation_status": obs.status,
        "projected_x": projected, "observed_x": observed,
        "tolerance_x": tolerance, "error_x": None, "error_px": None,
        "status": "NOT_EVALUATED",
    }
    if width is None:
        return {**row, "reason": "reference_mismatch"}
    if duplicate:
        return {**row, "reason": "duplicate_observation"}
    if reason:
        return {**row, "reason": reason}
    if observed is None:
        return {**row, "reason": "missing" if obs.status == "visible" else obs.status}

    # Preserve decimal equality at the caller's tolerance boundary.
    error = abs(Decimal(str(observed)) - Decimal(str(projected)))
    pixels = float(error * width)
    if not isfinite(pixels):
        return {**row, "reason": "nonfinite_pixel_error"}
    if not 0 <= projected <= 1:
        reason = "projection_outside_frame"
    elif error > Decimal(str(tolerance)):
        reason = "tolerance_exceeded"
    return {**row, "error_x": float(error), "error_px": pixels,
            "status": "FAIL" if reason else "PASS", "reason": reason}


def compare_reference_alignment(
    camera_tracks: list[dict] | str | None, references: list[dict], observations: list[dict],
    *, tolerance_x: float,
) -> dict:
    """Compare declared points on one rehearsed camera, using full image width.

    Supply blocking from the rehearsal and role, SHA-256 and width measured
    from each reference. Include a row for every intended point, even when
    missing. The caller verifies image bytes and chooses a normalized tolerance.
    PASS covers only these horizontal distances. It establishes neither real
    3D geometry, visibility, media quality nor permission to generate.
    """
    data = _Measurements(references=references, observations=observations, tolerance_x=tolerance_x)
    result = {
        "status": "NOT_EVALUATED", "can_submit": False, "tolerance_x": data.tolerance_x,
        "comparisons": [],
    }
    if not isinstance(camera_tracks, (list, tuple)) or not camera_tracks:
        return {**result, "reason": "no_camera"}
    if len(camera_tracks) != 1:
        return {**result, "reason": "ambiguous_camera"}
    camera = camera_tracks[0]
    if not isinstance(camera, dict) or not isinstance(camera.get("marks"), dict):
        return {**result, "reason": "projection_unavailable"}
    result.update(space_id=camera.get("space_id"), segment_id=camera.get("segment_id"))
    widths = {r.identity: r.width_px for r in data.references}
    if len(widths) != len(data.references):
        return {**result, "reason": "ambiguous_reference"}
    image_widths = {r.sha256: r.width_px for r in data.references}
    if any(image_widths[r.sha256] != r.width_px for r in data.references):
        return {**result, "reason": "inconsistent_image_width"}
    if not data.observations:
        return {**result, "reason": "no_observations"}

    counts = Counter(o.key for o in data.observations)
    rows = [
        _compare(camera, o, widths.get(o.identity), counts[o.key] > 1, data.tolerance_x)
        for o in data.observations
    ]
    observed = {o.identity for o in data.observations}
    missing = [r.model_dump() for r in data.references if r.identity not in observed]
    result.update(comparisons=rows, unobserved_references=missing)
    if any(row["status"] == "FAIL" for row in rows):
        return {**result, "status": "FAIL", "reason": "reference_misaligned"}
    if missing or any(row["status"] != "PASS" for row in rows):
        return {**result, "reason": "incomplete_comparisons"}
    return {**result, "status": "PASS", "reason": None}
