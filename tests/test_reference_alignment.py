"""Reference comparisons consume the same projections as the offline rehearsal."""

import json

import pytest

from ai_video.production.camera_blocking import project_stage_marks
from ai_video.production.reference_alignment import compare_reference_alignment
from tests.test_camera_blocking import camera, pose

IMAGE = {"role": "view", "sha256": "a" * 64, "width_px": 1200}


def point(mark="post", x=0.5, progress=0, *, image=IMAGE, status="visible"):
    return {"role": image["role"], "sha256": image["sha256"],
            "mark": mark, "progress": progress, "x": x, "status": status}


@pytest.fixture
def blocking():
    lens = camera(pose(0), pose(0.3, eye=(1, 0, 1)), pose(1, eye=(2, 0, 1)))
    marks = {"post": (0, 4, 1), "lamp": (0.76, 10, 1), "behind": (1, -2, 1),
             "outside": (2, 2, 1)}
    tracks = project_stage_marks(lens, marks)
    assert tracks["status"] == "PARTIAL"
    return [{"segment_id": "truck", "space_id": "hall", **tracks}]


def test_actual_sample_progress_and_decimal_tolerance_use_each_images_width(blocking):
    other = {**IMAGE, "sha256": "b" * 64, "width_px": 500}
    rows = [point(), point(x=0.27, progress=0.3, image=other), point(x=0, progress=1)]
    before = json.dumps([blocking, rows])
    report = compare_reference_alignment(blocking, [IMAGE, other], rows, tolerance_x=0.02)
    assert report["status"] == "PASS"
    assert report["can_submit"] is False
    assert (report["space_id"], report["segment_id"]) == ("hall", "truck")
    assert [r["projected_x"] for r in report["comparisons"]] == [0.5, 0.25, 0]
    assert [r["error_px"] for r in report["comparisons"]] == [0, 10, 0]
    assert json.dumps([blocking, rows]) == before


def test_one_misaligned_point_cannot_be_averaged_away_or_hidden_by_a_gap(blocking):
    rows = [point("lamp", 0.727), point(), point("behind")]
    report = compare_reference_alignment(blocking, [IMAGE], rows, tolerance_x=0.05)
    assert report["status"] == "FAIL"
    lamp, post, behind = report["comparisons"]
    assert {k: lamp[k] for k in IMAGE} == IMAGE
    assert lamp["reason"] == "tolerance_exceeded"
    assert (lamp["projected_x"], lamp["observed_x"]) == (0.576, 0.727)
    assert (lamp["error_x"], lamp["error_px"]) == (0.151, 181.2)
    assert post["status"] == "PASS"
    assert behind["reason"] == "on_or_behind_camera"
    assert behind["error_x"] is None


def test_visible_point_cannot_match_a_projection_outside_frame_by_clipping(blocking):
    report = compare_reference_alignment(blocking, [IMAGE], [point("outside", 1)], tolerance_x=1)
    row, = report["comparisons"]
    assert report["status"] == "FAIL"
    assert (row["projected_x"], row["error_px"]) == (1.5, 600)
    assert row["reason"] == "projection_outside_frame"


@pytest.mark.parametrize("observation,reason", [
    (point(status="occluded"), "occluded"),
    (point(status="ambiguous"), "ambiguous"),
    (point(status="missing"), "missing"),
    (point(x=None), "missing"),
    (point(mark="unknown"), "unknown_mark"),
    (point(progress=0.31), "unsampled_progress"),
    ({**point(), "role": "other"}, "reference_mismatch"),
    ({**point(), "sha256": "b" * 64}, "reference_mismatch"),
])
def test_gaps_and_identity_mismatches_do_not_reuse_a_plausible_x(blocking, observation, reason):
    rows = [point(x=0, progress=1), observation]
    report = compare_reference_alignment(blocking, [IMAGE], rows, tolerance_x=0)
    assert report["status"] == "NOT_EVALUATED"
    row = report["comparisons"][1]
    assert row["reason"] == reason
    assert row["error_x"] is row["error_px"] is None


def test_absent_or_ambiguous_inputs_never_choose_the_first_or_last_match(blocking):
    for tracks in (None, "NOT_EVALUATED", [], [{}], blocking * 2):
        result = compare_reference_alignment(tracks, [IMAGE], [point()], tolerance_x=0)
        assert result["status"] == "NOT_EVALUATED"
    other = {**IMAGE, "role": "other"}
    for references, rows in [
        ([IMAGE], []), ([], [point()]), ([IMAGE] * 2, [point()]),
        ([IMAGE, other], [point()]), ([IMAGE], [point(x=0.9), point()]),
    ]:
        report = compare_reference_alignment(blocking, references, rows, tolerance_x=0)
        assert report["status"] == "NOT_EVALUATED"
        assert not report["can_submit"]


def test_two_roles_cannot_assign_different_widths_to_identical_bytes(blocking):
    other = {**IMAGE, "role": "end", "width_px": 500}
    result = compare_reference_alignment(blocking, [IMAGE, other], [point(), point(image=other)],
                                         tolerance_x=0)
    assert result["status"] == "NOT_EVALUATED"
    assert result["reason"] == "inconsistent_image_width"


@pytest.mark.parametrize("samples,reason", [
    ([{"progress": 0, "x": 0.4}, {"progress": 0, "x": 0.5}], "ambiguous_sample"),
    ([{"progress": False, "x": 0.5}], "unsampled_progress"),
    ([{"progress": 0, "x": float("nan")}], "invalid_projection"),
    ([{"progress": 0, "x": 10**500}], "invalid_projection"),
    ([{"progress": 0, "x": 1e308}], "nonfinite_pixel_error"),
])
def test_corrupt_samples_never_pass_or_emit_nonfinite_json(blocking, samples, reason):
    blocking[0]["marks"]["post"]["samples"] = samples
    report = compare_reference_alignment(blocking, [IMAGE], [point()], tolerance_x=0)
    assert report["status"] == "NOT_EVALUATED"
    assert report["comparisons"][0]["reason"] == reason
    json.dumps(report, allow_nan=False)


@pytest.mark.parametrize("invalid", [True, "0.5", -0.1, 1.01, float("nan"), float("inf")])
def test_normalized_coordinates_progress_and_tolerance_are_strict(blocking, invalid):
    with pytest.raises(ValueError):
        compare_reference_alignment(blocking, [IMAGE], [point()], tolerance_x=invalid)
    for field in ("progress", "x"):
        with pytest.raises(ValueError):
            compare_reference_alignment(blocking, [IMAGE], [{**point(), field: invalid}],
                                        tolerance_x=0)


@pytest.mark.parametrize("change", [
    {"sha256": "X" * 64}, {"width_px": True}, {"width_px": 0}, {"role": " "},
])
def test_invalid_image_metadata_is_rejected(blocking, change):
    with pytest.raises(ValueError):
        compare_reference_alignment(blocking, [{**IMAGE, **change}], [point()], tolerance_x=0)
