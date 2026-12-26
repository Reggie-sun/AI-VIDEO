"""Horizontal blocking rehearsal for static stage marks in a sampled camera reference."""

from math import isfinite

from ai_video.production.shot_camera_reference import ShotCameraReference


def _camera_gap(camera: ShotCameraReference) -> str | None:
    poses = camera.poses
    if not poses:
        return "no_camera_samples"
    if poses[0].progress != 0 or poses[-1].progress != 1:
        return "incomplete_camera_samples"
    for pose in poses:
        if pose.lens.projection != "perspective":
            return "non_perspective"
        if pose.lens.sensor_width_mm is None:
            return "missing_sensor_width"
    return None


def _unavailable(reason: str, progress: float | None = None) -> dict:
    result = {"status": "NOT_EVALUATED", "reason": reason, "samples": []}
    if progress is not None:
        result["failed_progress"] = progress
    return result


def _project_mark(camera: ShotCameraReference, point: tuple[float, float, float]) -> dict:
    if not isinstance(point, (tuple, list)) or len(point) != 3:
        return _unavailable("invalid_position")
    try:
        if any(type(v) not in (int, float) or not isfinite(v) for v in point):
            return _unavailable("invalid_position")
    except OverflowError:
        return _unavailable("invalid_position")

    samples = []
    for pose in camera.poses:
        dx, dy, dz = (v - p for v, p in zip(point, pose.position_m, strict=True))
        fx, fy, fz = pose.forward
        ux, uy, uz = pose.up
        depth = dx * fx + dy * fy + dz * fz
        if not isfinite(depth):
            return _unavailable("nonfinite_projection", pose.progress)
        if depth <= 0:
            return _unavailable("on_or_behind_camera", pose.progress)

        # Camera right is forward × up, including any roll at this sample.
        right = dx * (fy * uz - fz * uy) + dy * (fz * ux - fx * uz) + dz * (fx * uy - fy * ux)
        x = 0.5 + (right / depth) * (pose.lens.focal_length_mm / pose.lens.sensor_width_mm)
        delta = x - samples[0]["x"] if samples else 0.0
        if not isfinite(x) or not isfinite(delta):
            return _unavailable("nonfinite_projection", pose.progress)
        samples.append({
            "progress": pose.progress,
            "x": x,
            "delta_x": delta,
            "depth_m": depth,
            "in_horizontal_frame": 0 <= x <= 1,
        })
    return {"status": "PROJECTED", "reason": None, "samples": samples}


def project_stage_marks(
    camera: ShotCameraReference, marks: dict[str, tuple[float, float, float]]
) -> dict:
    """Project static points in the camera's world coordinates (metres).

    x runs from 0 at the left edge to 1 at the right, without clipping. Compare
    delta_x at matching progress values for relative motion since the first pose.
    Each track requires all samples. Horizontal bounds alone establish neither
    visibility, occlusion nor the camera motion in any rendered footage.
    """
    if not marks:
        return {"status": "NOT_EVALUATED", "reason": "no_marks", "marks": {}}
    gap = _camera_gap(camera)
    if gap:
        return {"status": "NOT_EVALUATED", "reason": gap,
                "marks": {name: _unavailable(gap) for name in marks}}
    tracks = {name: _project_mark(camera, point) for name, point in marks.items()}
    projected = sum(track["status"] == "PROJECTED" for track in tracks.values())
    if projected == len(tracks):
        return {"status": "PROJECTED", "reason": None, "marks": tracks}
    if projected:
        return {"status": "PARTIAL", "reason": "some_marks_unavailable", "marks": tracks}
    return {"status": "NOT_EVALUATED", "reason": "no_projectable_marks", "marks": tracks}
