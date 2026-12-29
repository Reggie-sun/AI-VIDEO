"""Exercise the offline production rehearsal, including its opt-in local images."""

from hashlib import sha256
import io
import json

import numpy as np
import pytest

from ai_video.production.prop_scale_contract import AssetMetricSpec
from scripts.director_preflight import inspect_draft, main
from tests.test_director_preflight import draft


def _still(x):
    image = pytest.importorskip("PIL.Image")
    data = np.zeros((80, 160), dtype="uint8")
    data[20:52, x - 16:x + 16] = np.random.default_rng(7).integers(32, 220, (32, 32))
    stream = io.BytesIO()
    image.fromarray(data).save(stream, format="PNG")
    return stream.getvalue()


def _write(path, data):
    raw = data if isinstance(data, bytes) else json.dumps(data).encode()
    path.write_bytes(raw)
    return sha256(raw).hexdigest()


def _case(folder, x=80, role="first_frame"):
    data = draft()
    data["stage_marks"]["salt"]["door"] = [1, 0, 1]
    for shot in data["shots"]:
        planning = shot["generation"]["generation_intent"]["reference_planning"]
        for pose in planning["camera_references"][0]["poses"]:
            pose["lens"]["sensor_width_mm"] = 36
    img = _write(folder / "image.png", _still(x))
    template = _write(folder / "source.png", _still(32))
    data["native_inputs"] = [{"shot": "b", "role": role, "sha256": img, "width": 160, "height": 80}]
    target = {
        "occurrence_id": "b", "role": role,
        "image": {"path": "image.png", "sha256": img},
        "template_source": {"path": "source.png", "sha256": template},
        "rois": {"door": [16, 20, 48, 52]},
    }
    return data, {"kind": "director-alignment/1", "targets": [target], "tolerance_x": 0.02}


def _run(folder, data, plan, io, status):
    plan.setdefault("draft_sha256", _write(folder / "shot.json", data))
    _write(folder / "plan.json", plan)
    before = set(folder.iterdir())
    assert main([str(folder / "shot.json"), "--alignment", str(folder / "plan.json")]) == status
    assert set(folder.iterdir()) == before
    cap = io.readouterr()
    result = json.loads(cap.err if status == 2 else cap.out)
    assert result["can_submit"] is False
    return result


def _prop_scale_spec(folder, data, *, mode="relative_ratio", reference_sha=None):
    image_sha = data["native_inputs"][0]["sha256"]
    source_sha = sha256((folder / "source.png").read_bytes()).hexdigest()
    draft_sha = sha256(json.dumps(data).encode()).hexdigest()
    return AssetMetricSpec.create(
        shot_id="b",
        shot_content_hash=draft_sha,
        asset_sha256=image_sha,
        reference_sha256=reference_sha or source_sha,
        # The two boxes share the same centre. The asset span is 1.10x the
        # reference span, which must fail the 1.00x relative-scale requirement.
        asset_bbox={"x_min": 0.335, "y_min": 0.35, "x_max": 0.665, "y_max": 0.65},
        reference_bbox={"x_min": 0.35, "y_min": 0.35, "x_max": 0.65, "y_max": 0.65},
        axis="width",
        mode=mode,
        expected_ratio=1.0 if mode == "relative_ratio" else None,
        known_reference_length_m=1.0 if mode == "known_length" else None,
        expected_asset_length_m=1.0 if mode == "known_length" else None,
        tolerance=0.05,
    )


@pytest.mark.parametrize("role,progress", [("first_frame", 0), ("last_frame", 1)])
@pytest.mark.parametrize("x,code", [(80, 0), (116, 1)])
def test_detected_offset_is_scoped_to_exact_frame_and_shot(tmp_path, capsys, role, progress, x, code):
    data, plan = _case(tmp_path, x, role)
    report = _run(tmp_path, data, plan, capsys, code)
    assert report["actual_quality"] == "NOT_EVALUATED"
    a, b = report["shots"].values()
    assert "reference_alignment" not in a
    checked = b["reference_alignment"]
    assert checked["status"] == ("FAIL" if code else "PASS")
    point, = checked["comparisons"]
    assert point["role"] == role and point["progress"] == progress
    assert point["observed_x"] == pytest.approx(x / 160)
    assert point["error_px"] == pytest.approx(abs(x - 80))
    assert report["design_gaps"] == (["b:reference_alignment.reference_misaligned"] if code else [])
    assert b["performance_reference_plan"]["actual_quality"] == "NOT_EVALUATED"
    assert b["dynamic_reference_strategy"]["advisory_only"]


def test_same_center_prop_scale_drift_fails_explicit_metric_spec(tmp_path, capsys):
    data, plan = _case(tmp_path)
    plan["prop_scale_specs"] = [_prop_scale_spec(tmp_path, data).model_dump(mode="json")]
    report = _run(tmp_path, data, plan, capsys, 1)
    checked = report["shots"]["b"]["reference_alignment"]
    scale, = checked["prop_scale_compatibility"]
    assert checked["scope"] == "horizontal_points_and_prop_scale"
    assert scale["status"] == "FAIL"
    assert scale["reason"] == "ratio_out_of_tolerance"
    assert (
        "b:reference_alignment.prop_scale_compatibility.ratio_out_of_tolerance"
        in report["design_gaps"]
    )


@pytest.mark.parametrize("case", ["known_length", "sha_mismatch"])
def test_missing_prop_scale_calibration_or_reference_is_not_evaluated(tmp_path, capsys, case):
    data, plan = _case(tmp_path)
    reference_sha = "f" * 64 if case == "sha_mismatch" else None
    mode = "known_length" if case == "known_length" else "relative_ratio"
    metric = _prop_scale_spec(tmp_path, data, mode=mode, reference_sha=reference_sha)
    plan["prop_scale_specs"] = [metric.model_dump(mode="json")]
    report = _run(tmp_path, data, plan, capsys, 1)
    scale, = report["shots"]["b"]["reference_alignment"]["prop_scale_compatibility"]
    assert scale["status"] == "NOT_EVALUATED"
    assert scale["reason"] in {
        "known_length_requires_physical_calibration", "asset_or_reference_sha_mismatch",
    }


def test_partial_projection_of_multiple_segments_is_ambiguous(tmp_path, capsys):
    data, plan = _case(tmp_path)
    row = next(shot for shot in data["shots"] if shot["occurrence_id"] == "b")
    planning = row["generation"]["generation_intent"]["reference_planning"]
    camera, = planning["camera_references"]
    planning["events"] = [dict(event, segment_id="right") for event in planning["events"]]
    planning.update(structure="multi_shot", segment_ids=["left", "right"], camera_references=[
        dict(camera, segment_id="left", axis=dict(camera["axis"], space_id="unmeasured")),
        dict(camera, segment_id="right"),
    ])
    shot = _run(tmp_path, data, plan, capsys, 1)["shots"]["b"]
    assert len(shot["blocking"]) == 1
    assert shot["reference_alignment"]["reason"] == "ambiguous_camera"


@pytest.mark.parametrize("change", ["missing_mark", "no_stage", "same_pixels", "weak_patch"])
def test_missing_measurements_are_not_inferred_from_camera(tmp_path, capsys, change):
    data, plan = _case(tmp_path)
    target = plan["targets"][0]
    if change == "missing_mark":
        target["rois"] = {"unplanned": [16, 20, 48, 52]}
    elif change == "no_stage":
        data.pop("stage_marks")
    elif change == "same_pixels":
        target["template_source"] = target["image"]
    else:
        target["rois"]["other"] = [80, 20, 100, 45]
    report = _run(tmp_path, data, plan, capsys, 1)
    assert report["shots"]["b"]["reference_alignment"]["status"] == "NOT_EVALUATED"
    assert report["design_gaps"]


@pytest.mark.parametrize("case", [
    "stale_plan", "stale_image", "stale_template", "wrong_shot", "wrong_role",
    "duplicate", "unknown_field", "wrong_width", "missing_inventory", "escape",
    "symlink", "nonfinite", "bool_roi", "mismatched_sha", "duplicate_manifest",
])
def test_invalid_evidence_is_rejected(tmp_path, capsys, case):
    data, plan = _case(tmp_path)
    target = plan["targets"][0]
    if case == "stale_plan":
        plan["draft_sha256"] = "0" * 64
    elif case in {"stale_image", "stale_template"}:
        _write(tmp_path / ("image.png" if case == "stale_image" else "source.png"), _still(112))
    elif case == "wrong_shot":
        target["occurrence_id"] = "a"
    elif case == "wrong_role":
        target["role"] = "last_frame"
    elif case == "duplicate":
        plan["targets"].append(target)
    elif case == "unknown_field":
        target["approved"] = True
    elif case == "wrong_width":
        data["native_inputs"][0]["width"] = 161
    elif case == "missing_inventory":
        data.pop("native_inputs")
    elif case == "escape":
        target["image"]["path"] = "../" + tmp_path.name + "/image.png"
    elif case == "symlink":
        (tmp_path / "link.png").symlink_to(tmp_path / "image.png")
        target["image"]["path"] = "link.png"
    elif case == "nonfinite":
        plan["tolerance_x"] = float("nan")
    elif case == "bool_roi":
        target["rois"]["door"][0] = True
    elif case == "mismatched_sha":
        data["native_inputs"][0]["sha256"] = "0" * 64
    elif case == "duplicate_manifest":
        data["native_inputs"] *= 2
    _run(tmp_path, data, plan, capsys, 2)


def test_draft_cannot_request_local_files_with_ignored_inline_settings():
    data = draft()
    data["reference_alignment"] = {"targets": []}
    with pytest.raises(ValueError, match="--alignment"):
        inspect_draft(data)
