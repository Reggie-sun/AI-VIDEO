"""Predict exposed sides of moving subject boxes. No pixel, occlusion or output QA."""

from math import hypot, isfinite
from typing import Annotated

from pydantic import Field, model_serializer, model_validator

from ai_video.production.artifact_contracts import StrictModel
from ai_video.production.asset_observation import AssetObservation, Face

_Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9._:/-]{1,256}$")]
_Number = Annotated[float, Field(strict=True, allow_inf_nan=False)]
_Size = Annotated[_Number, Field(gt=0)]
_Vector = tuple[_Number, _Number, _Number]
_PAIRS = (("front", "rear"), ("left", "right"), ("top", "bottom"))
_EPS = 1e-5


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def _cross(a, b):
    x, y, z = a
    u, v, w = b
    return y * w - z * v, z * u - x * w, x * v - y * u


class SubjectPose(StrictModel):
    """Oriented box in the camera's world space. Extents follow front, left, up."""

    progress: Annotated[_Number, Field(ge=0, le=1)]
    center_m: _Vector
    forward: _Vector
    up: _Vector
    half_extents_m: tuple[_Size, _Size, _Size]

    @model_validator(mode="after")
    def _orientation(self):
        if (
            any(abs(hypot(*v) - 1) > _EPS for v in (self.forward, self.up))
            or abs(_dot(self.forward, self.up)) > _EPS
        ):
            raise ValueError(
                "subject forward and up must be perpendicular unit vectors"
            )
        return self


class SubjectTrack(StrictModel):
    anchor_id: _Id
    poses: tuple[SubjectPose, ...]


class SubjectView(StrictModel):
    """Director's description of what these specific image bytes document."""

    subject_anchor_id: _Id
    asset_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    faces: Annotated[tuple[Face, ...], Field(min_length=1)]

    observation: AssetObservation | None = None

    @model_serializer(mode="wrap")
    def _serialize(self, handler):
        payload = handler(self)
        if self.observation is None:
            payload.pop("observation", None)
        return payload

    @model_validator(mode="after")
    def _unique(self):
        obs = self.observation
        if obs is not None and (not obs.usable or obs.asset_sha256 != self.asset_sha256
                                or set(obs.faces) != set(self.faces)):
            raise ValueError("view must match usable observation and exact image bytes")
        if len(set(self.faces)) != len(self.faces):
            raise ValueError("duplicate view face")
        return self


def _faces(camera, subject):
    delta = tuple(
        x - y for x, y in zip(camera.position_m, subject.center_m, strict=True)
    )
    depth = -_dot(delta, camera.forward)
    if not isfinite(depth) or depth <= _EPS:
        return ()
    parallel = camera.lens.projection == "orthographic"
    ray = tuple(-v for v in camera.forward) if parallel else delta
    axes = (subject.forward, _cross(subject.up, subject.forward), subject.up)
    result = {}
    for axis, half, pair in zip(axes, subject.half_extents_m, _PAIRS, strict=True):
        projection = _dot(ray, axis)
        if not isfinite(projection):
            return ()
        # Perspective requires the eye outside this plane. An orthographic
        # camera uses its ray direction, independent of lateral translation.
        if abs(projection) > (_EPS if parallel else half + _EPS):
            face = pair[0] if projection > 0 else pair[1]
            result[face] = abs(projection) / hypot(*ray)
    return result


def exposed_faces(camera, subject) -> tuple[Face, ...]:
    """Return potential sides in the same order used for the shot coverage test."""
    return tuple(_faces(camera, subject))


def _exposure(camera, track, moving):
    poses = camera.poses
    if (
        not poses
        or poses[0].progress != 0
        or (len(poses) > 1 and poses[-1].progress != 1)
    ):
        return {}, "incomplete_samples"
    if (camera.path or moving) and len(poses) < 2:
        return {}, "incomplete_path"
    exposure, best = {}, {}
    for eye, box in zip(poses, track.poses, strict=True):
        faces = _faces(eye, box)
        if not faces:
            return exposure, "indeterminate_geometry"
        for face, alignment in faces.items():
            record = exposure.setdefault(
                face, {"first_progress": eye.progress, "sample_count": 0}
            )
            if alignment > best.get(face, -1):
                best[face] = alignment
                record["best_progress"] = eye.progress
            record["last_progress"] = eye.progress
            record["sample_count"] += 1
    return exposure, None


def view_coverage(camera, planning, bound_sha=None, *, moving=False):
    """Use declared selections in authoring, then only exact resolved bytes at execution."""
    key = camera.segment_id or "shot"
    rows, gaps = [], []
    for track in camera.subjects:
        subject = track.anchor_id
        exposure, unknown = _exposure(camera, track, moving)
        covered, inputs, rejected = set(), [], []
        for selection in planning.selections:
            view = selection.subject_view
            if not view or view.subject_anchor_id != subject:
                continue
            if (
                bound_sha is not None
                and bound_sha.get(selection.need_id) != view.asset_sha256
            ):
                rejected.append(selection.need_id)
                gaps.append(f"SUBJECT_VIEW_UNBOUND:{key}:{subject}:{selection.need_id}")
                continue
            covered.update(view.faces)
            inputs.append(
                {
                    "need_id": selection.need_id,
                    "asset_id": selection.asset_id,
                    "asset_sha256": view.asset_sha256,
                    "faces": list(view.faces),
                    **({"source": view.observation.source, "confidence": view.observation.confidence}
                       if view.observation else {}),
                }
            )
        missing = sorted(exposure.keys() - covered)
        if unknown:
            gaps.append(f"SUBJECT_VIEW_NOT_EVALUATED:{key}:{subject}")
        gaps.extend(f"MISSING_SUBJECT_VIEW:{key}:{subject}:{face}" for face in missing)
        rows.append(
            {
                "anchor_id": subject,
                "sample_count": len(camera.poses),
                "status": (
                    "NOT_EVALUATED"
                    if unknown
                    else "incomplete"
                    if missing or rejected
                    else "covered"
                ),
                "basis": "selected_bytes" if bound_sha is not None else "declarations",
                "unmeasured_reason": unknown,
                "exposure": exposure,
                "inputs": inputs,
                "rejected_need_ids": rejected,
                "missing_faces": missing,
                "suggested_views": [
                    {"face": face, "progress": exposure[face]["best_progress"]}
                    for face in missing
                ],
            }
        )
    return rows, gaps
