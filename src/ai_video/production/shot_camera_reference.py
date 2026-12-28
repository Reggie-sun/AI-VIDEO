"""Shot-local camera directions and optional measured Z-up geometry.

Samples describe a reference, never the output timeline or a provider camera API.
Only the existing planner resolves media, and only the Director writes final prose.
"""
from math import acos, degrees, dist, hypot, isfinite
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_serializer, model_validator

from ai_video.production.artifact_contracts import StrictModel
from ai_video.production.subject_view_coverage import SubjectTrack, view_coverage

_Number = Annotated[float, Field(strict=True, allow_inf_nan=False)]
_Positive = Annotated[_Number, Field(gt=0)]
_Point = tuple[_Number, _Number]
_Vector = tuple[_Number, _Number, _Number]
_Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9._:/-]{1,256}$")]
_EPS = 1e-5


class Perspective(StrictModel):
    projection: Literal["perspective"]
    focal_length_mm: _Positive
    sensor_width_mm: _Positive | None = None


class Orthographic(StrictModel):
    projection: Literal["orthographic"]
    scale_m: _Positive


class CameraPose(StrictModel):
    progress: Annotated[_Number, Field(ge=0, le=1)]
    position_m: _Vector
    forward: _Vector
    up: _Vector
    lens: Annotated[Perspective | Orthographic, Field(discriminator="projection")]

    @model_validator(mode="after")
    def _orientation(self):
        if (any(abs(hypot(*v) - 1) > _EPS for v in (self.forward, self.up))
                or abs(sum(a * b for a, b in zip(self.forward, self.up))) > _EPS):
            raise ValueError("forward and up must be perpendicular unit vectors")
        return self


class ActionAxis(StrictModel):
    """Directed line in a named, shared ground plane. Left/right are world sides."""
    space_id: _Id
    start_m: _Point
    end_m: _Point

    @model_validator(mode="after")
    def _line(self):
        if dist(self.start_m, self.end_m) <= _EPS:
            raise ValueError("action axis needs two distinct points")
        return self

    def side(self, point):
        x, y = self.start_m
        dx, dy = self.end_m[0] - x, self.end_m[1] - y
        offset = (dx * (point[1] - y) - dy * (point[0] - x)) / hypot(dx, dy)
        if abs(offset) <= _EPS:
            return "on_axis"
        return "left" if offset > 0 else "right"


class CameraGuide(StrictModel):
    purpose: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    control: Literal["review_only", "preferred", "required"] = "review_only"


class ShotCameraReference(StrictModel):
    segment_id: _Id | None = None
    view: CameraGuide
    path: CameraGuide | None = None
    axis: ActionAxis | None = None
    poses: tuple[CameraPose, ...] = ()
    subjects: tuple[SubjectTrack, ...] = ()

    @model_serializer(mode="wrap")
    def _serialize(self, handler):
        payload = handler(self)
        if not self.subjects:
            payload.pop("subjects", None)
        return payload

    @model_validator(mode="after")
    def _samples(self):
        if self.path and self.path.purpose == self.view.purpose:
            raise ValueError("describe camera view and path separately")
        if any(a.progress >= b.progress for a, b in zip(self.poses, self.poses[1:])):
            raise ValueError("camera sample progress must increase strictly")
        if len({p.lens.projection for p in self.poses}) > 1:
            raise ValueError("projection cannot switch inside a continuous camera reference")
        if len({s.anchor_id for s in self.subjects}) != len(self.subjects):
            raise ValueError("duplicate subject in camera segment")
        for subject in self.subjects:
            if [p.progress for p in subject.poses] != [p.progress for p in self.poses]:
                raise ValueError("subject samples must match camera progress exactly")
        for key, _, _ in self.guides():
            if len(key) > 256:
                raise ValueError("camera need ID exceeds 256 characters")
        return self

    def guides(self):
        suffix = f":{self.segment_id}" if self.segment_id else ""
        yield "auto:camera:view" + suffix, "view", self.view
        if self.path:
            yield "auto:camera:path" + suffix, "path", self.path

    def sampled_motion(self):
        if len(self.poses) < 2:
            return None
        first = self.poses[0]
        return {
            "translation": any(dist(first.position_m, p.position_m) > _EPS for p in self.poses),
            "rotation": any(dist(first.forward, p.forward) > _EPS or dist(first.up, p.up) > _EPS
                            for p in self.poses),
            "lens_change": any(first.lens != p.lens for p in self.poses),
        }

    def sampled_lateral_sides(self) -> list[str] | None:
        """Sides reached from the opening camera, including excursions that return home."""
        if not self.poses or self.poses[0].progress != 0 or self.poses[-1].progress != 1:
            return None
        first = self.poses[0]
        fx, fy, fz = first.forward
        ux, uy, uz = first.up
        right = (fy * uz - fz * uy, fz * ux - fx * uz, fx * uy - fy * ux)
        sides = set()
        for pose in self.poses[1:]:
            offset = sum((p - start) * axis for p, start, axis in
                         zip(pose.position_m, first.position_m, right, strict=True))
            if not isfinite(offset):
                return None
            if abs(offset) > _EPS:
                sides.add("right" if offset > 0 else "left")
        return sorted(sides)

    def axis_observation(self):
        if not self.axis or not self.poses:
            return "NOT_EVALUATED"
        sides = {self.axis.side(p.position_m) for p in self.poses}
        if {"left", "right"} <= sides:
            return "crossing"
        return "on_axis" if "on_axis" in sides else sides.pop()


def _shared_axis_endpoints(previous: ShotCameraReference, current: ShotCameraReference) -> bool:
    """Return True iff both references share one space, collinear axes, and cut endpoints."""
    a, b = previous.axis, current.axis
    return bool(
        a
        and b
        and a.space_id == b.space_id
        and previous.poses
        and current.poses
        and previous.poses[-1].progress == 1
        and current.poses[0].progress == 0
        and all(a.side(point) == "on_axis" for point in (b.start_m, b.end_m))
        and all(b.side(point) == "on_axis" for point in (a.start_m, a.end_m))
    )


def camera_cut(previous: ShotCameraReference, current: ShotCameraReference) -> str:
    """Compare endpoints only in a verified common frame, even for a reversed axis."""
    if not _shared_axis_endpoints(previous, current):
        return "NOT_EVALUATED"
    before = previous.axis.side(previous.poses[-1].position_m)
    after = previous.axis.side(current.poses[0].position_m)
    if "on_axis" in (before, after):
        return "on_axis"
    return "same_side" if before == after else "crossing"


def subject_cut_continuity(
    previous: ShotCameraReference,
    current: ShotCameraReference,
    *,
    max_facing_delta_deg: float = 90.0,
    max_position_delta_m: float = 1.0,
) -> dict[str, dict]:
    """Compare facing vectors and positions of shared subjects across a cut."""
    if not isfinite(max_facing_delta_deg) or not 0 < max_facing_delta_deg <= 180:
        raise ValueError("max_facing_delta_deg must be in (0, 180]")
    if not isfinite(max_position_delta_m) or max_position_delta_m < 0:
        raise ValueError("max_position_delta_m must be finite and >= 0")
    prev_tracks = {subject.anchor_id: subject for subject in previous.subjects}
    curr_tracks = {subject.anchor_id: subject for subject in current.subjects}
    shared_ids = [subject.anchor_id for subject in previous.subjects if subject.anchor_id in curr_tracks]
    if not shared_ids:
        return {}
    if not _shared_axis_endpoints(previous, current):
        return {
            anchor_id: {
                "status": "NOT_EVALUATED",
                "reason": "missing_common_space_or_endpoints",
                "facing_delta_deg": None,
                "position_delta_m": None,
            }
            for anchor_id in shared_ids
        }
    axis = previous.axis
    result: dict[str, dict] = {}
    for anchor_id in shared_ids:
        prev_pose = prev_tracks[anchor_id].poses[-1]
        curr_pose = curr_tracks[anchor_id].poses[0]
        dot = max(-1.0, min(1.0, sum(x * y for x, y in zip(prev_pose.forward, curr_pose.forward, strict=True))))
        facing_delta_deg = round(degrees(acos(dot)), 4)
        position_delta_m = round(dist(prev_pose.center_m, curr_pose.center_m), 4)
        facing_flip = facing_delta_deg > max_facing_delta_deg
        position_jump = position_delta_m > max_position_delta_m
        status = (
            "facing_flip"
            if facing_flip
            else ("position_jump" if position_jump else "consistent")
        )
        result[anchor_id] = {
            "status": status,
            "space_id": axis.space_id,
            "facing_delta_deg": facing_delta_deg,
            "max_facing_delta_deg": max_facing_delta_deg,
            "position_delta_m": position_delta_m,
            "max_position_delta_m": max_position_delta_m,
            "facing_flip": facing_flip,
            "position_jump": position_jump,
            "previous_axis_side": axis.side(prev_pose.center_m),
            "current_axis_side": axis.side(curr_pose.center_m),
        }
    return result


# Exact tokens the native compilers already accept as a locked or unauthored camera.
_STILL_CAMERA_TOKENS = frozenset({"unspecified", "locked", "locked-off"})


def camera_moves(intent) -> bool:
    """Structured motion decides when present; v1-v3 requirements cannot carry it.

    Without ``primary_camera_motion`` any camera prose other than the exact still
    tokens may describe movement, so the Director must state what it reveals. The
    prose itself is never parsed for meaning.
    """
    motion = intent.primary_camera_motion
    if motion is not None:
        return motion.movement_kind.value != "locked"
    camera = intent.camera_intent
    return camera is not None and camera.movement not in _STILL_CAMERA_TOKENS


def camera_checks(intent, *, bound_sha=None):
    """Return review observations and contradictions, without promoting them to output QA."""
    cameras = intent.reference_planning.camera_references
    endpoint = intent.camera_endpoint
    motion = intent.primary_camera_motion
    locked = bool(motion and motion.movement_kind.value == "locked")
    moving = (camera_moves(intent) or intent.reference_planning.motion_reference_policy == "required"
              or any(s.need_id == "auto:motion" for s in intent.reference_planning.selections))
    observations, gaps = [], []
    for i, camera in enumerate(cameras):
        key = camera.segment_id or "shot"
        measured = camera.sampled_motion()
        axis = camera.axis_observation()
        cut = camera_cut(cameras[i - 1], camera) if i else "NOT_EVALUATED"
        subject_cut = subject_cut_continuity(cameras[i - 1], camera) if i else {}
        enforce_subject_cut = bool(
            i
            and (
                cameras[i - 1].axis is not None
                or camera.axis is not None
                or intent.axis_continuity.crossing_policy == "forbid"
            )
        )
        for anchor_id, row in subject_cut.items():
            if row.get("facing_flip"):
                gaps.append(f"SUBJECT_FACING_FLIP:{key}:{anchor_id}")
            if row.get("position_jump"):
                gaps.append(f"SUBJECT_POSITION_JUMP:{key}:{anchor_id}")
            if row["status"] == "NOT_EVALUATED" and enforce_subject_cut:
                gaps.append(f"SUBJECT_CUT_NOT_EVALUATED:{key}:{anchor_id}")
        if measured:
            if (locked or endpoint.position_lock) and measured["translation"]:
                gaps.append(f"CAMERA_POSITION_LOCK_CONFLICT:{key}")
            if (locked or endpoint.orientation_lock) and measured["rotation"]:
                gaps.append(f"CAMERA_ORIENTATION_LOCK_CONFLICT:{key}")
            if motion and motion.movement_kind.value in {"truck_left", "truck_right"}:
                sides = camera.sampled_lateral_sides()
                measured["lateral_sides"] = sides if sides is not None else "NOT_EVALUATED"
                if sides is not None and motion.direction not in sides:
                    gaps.append(f"CAMERA_TRUCK_DIRECTION_CONFLICT:{key}")
        if ("crossing" in (axis, cut) and intent.axis_continuity.crossing_policy == "forbid"):
            gaps.append(f"CAMERA_AXIS_CROSSING_FORBIDDEN:{key}")
        coverage, issues = view_coverage(camera, intent.reference_planning, bound_sha,
                                         moving=moving)
        gaps.extend(issues)
        observations.append({
            "subject_view_coverage": coverage or "NOT_EVALUATED",
            "segment_id": camera.segment_id,
            "need_ids": [k for k, _, _ in camera.guides()],
            "sample_count": len(camera.poses),
            "sampled_motion": measured or "NOT_EVALUATED",
            "sampled_axis_side": axis,
            "cut_from_previous": cut,
            "subject_cut_from_previous": subject_cut or "NOT_EVALUATED",
            "start_pose": camera.poses[0].model_dump(mode="json") if camera.poses else None,
            "last_pose": camera.poses[-1].model_dump(mode="json") if camera.poses else None,
            "axis": camera.axis.model_dump(mode="json") if camera.axis else None,
        })
    return observations, gaps
