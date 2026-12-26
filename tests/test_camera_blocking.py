"""Stage marks exercise the real camera schema without rendering or media."""

import json

import pytest

from ai_video.production.camera_blocking import project_stage_marks
from ai_video.production.shot_camera_reference import ShotCameraReference


def pose(progress, *, eye=(0, 0, 1), forward=(0, 1, 0), up=(0, 0, 1), focal=36, width=36):
    return {
        "progress": progress, "position_m": eye, "forward": forward, "up": up,
        "lens": {"projection": "perspective", "focal_length_mm": focal, "sensor_width_mm": width},
    }


def camera(*poses):
    return ShotCameraReference.model_validate({"view": {"purpose": "检查柱、演员站位与远灯的横向关系"},
                                               "poses": poses})


def test_lateral_return_reveals_parallax_at_the_authored_middle_sample():
    reference = camera(pose(0), pose(0.3, eye=(1, 0, 1)), pose(1))
    saved = reference.model_dump_json()
    marks = {"柱": (0, 2, 1), "站位": (0, 4, 0), "灯": (0, 10, 4)}
    result = project_stage_marks(reference, marks)

    assert result["status"] == "PROJECTED"
    for name, shift in (("柱", -0.5), ("站位", -0.25), ("灯", -0.1)):
        track = result["marks"][name]
        assert track["status"] == "PROJECTED"
        samples = track["samples"]
        assert [s["progress"] for s in samples] == [0, 0.3, 1]
        assert [s["depth_m"] for s in samples] == [marks[name][1]] * 3
        assert [s["x"] for s in samples] == pytest.approx([0.5, 0.5 + shift, 0.5])
        assert [s["delta_x"] for s in samples] == pytest.approx([0, shift, 0])
    assert reference.model_dump_json() == saved
    assert marks == {"柱": (0, 2, 1), "站位": (0, 4, 0), "灯": (0, 10, 4)}


def test_unclipped_horizontal_bounds_do_not_claim_visibility():
    reference = camera(pose(0), pose(1, focal=72))
    tracks = project_stage_marks(reference, {"left": (-1, 2, 1), "right": (1, 2, 100)})["marks"]
    for name, edge, outside in (("left", 0, -0.5), ("right", 1, 1.5)):
        start, end = tracks[name]["samples"]
        assert start == {"progress": 0, "x": edge, "delta_x": 0, "depth_m": 2,
                         "in_horizontal_frame": True}
        assert end == {"progress": 1, "x": outside, "delta_x": outside - edge, "depth_m": 2,
                       "in_horizontal_frame": False}


def test_each_pose_uses_its_own_orientation_and_sensor_width():
    reference = camera(pose(0), pose(0.5, forward=(1, 0, 0)),
                       pose(1, forward=(1, 0, 0), up=(0, -1, 0), width=72))
    samples = project_stage_marks(reference, {"mark": (2, 4, 2)})["marks"]["mark"]["samples"]
    assert [s["depth_m"] for s in samples] == [4, 2, 2]
    assert [s["x"] for s in samples] == [1, -1.5, 0.25]
    assert [s["delta_x"] for s in samples] == [0, -2.5, -0.75]


@pytest.mark.parametrize("poses,reason", [
    ([], "no_camera_samples"),
    ([pose(0)], "incomplete_camera_samples"),
    ([pose(0.1), pose(1)], "incomplete_camera_samples"),
    ([pose(0), pose(0.9)], "incomplete_camera_samples"),
    ([pose(0), pose(0.5, width=None), pose(1)], "missing_sensor_width"),
    ([{**pose(t), "lens": {"projection": "orthographic", "scale_m": 4}} for t in (0, 1)],
     "non_perspective"),
])
def test_camera_gaps_never_guess_a_path_or_lens(poses, reason):
    result = project_stage_marks(camera(*poses), {"mark": (0, 2, 1)})
    assert result == {"status": "NOT_EVALUATED", "reason": reason, "marks": {
        "mark": {"status": "NOT_EVALUATED", "reason": reason, "samples": []}}}


def test_crossing_camera_plane_invalidates_only_the_affected_tracks():
    reference = camera(pose(0), pose(0.5, eye=(0, 2, 1)), pose(1))
    result = project_stage_marks(reference, {"plane": (1, 2, 1), "behind": (0, 1, 1), "far": (0, 8, 1)})
    assert result["status"] == "PARTIAL"
    assert result["marks"]["far"]["status"] == "PROJECTED"
    for name in ("plane", "behind"):
        assert result["marks"][name] == {"status": "NOT_EVALUATED", "reason": "on_or_behind_camera",
                                         "failed_progress": 0.5, "samples": []}


def test_empty_or_invalid_geometry_cannot_yield_a_projection_or_nonfinite_json():
    reference = camera(pose(0), pose(1))
    assert project_stage_marks(reference, {})["status"] == "NOT_EVALUATED"
    result = project_stage_marks(reference, {
        "nan": (float("nan"), 1, 0), "inf": (0, float("inf"), 0), "bad": (True, 1, 0),
        "overflow": (1e308, 0.1, 0), "too_large": (10**500, 1, 0),
    })
    assert result["status"] == "NOT_EVALUATED"
    assert result["marks"]["overflow"]["reason"] == "nonfinite_projection"
    assert all(track["samples"] == [] for track in result["marks"].values())
    json.dumps(result, allow_nan=False)
