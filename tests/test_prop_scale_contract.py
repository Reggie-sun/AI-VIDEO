import json

import pytest
from pydantic import ValidationError

from ai_video.production.prop_scale_contract import (
    AssetMetricSpec,
    NormalizedBoundingBox,
    evaluate_pixel_scale_compatibility,
    evaluate_prop_scale_evidence,
    reopen_prop_scale_evidence,
)

H1 = "1" * 64
H2 = "2" * 64
SHOT = "3" * 64


def make_spec(mode="relative_ratio", **updates):
    data = dict(
        shot_id="S01",
        shot_content_hash=SHOT,
        asset_sha256=H1,
        reference_sha256=H2,
        asset_bbox={"x_min": 0.2, "y_min": 0.2, "x_max": 0.5, "y_max": 0.8},
        reference_bbox={"x_min": 0.1, "y_min": 0.1, "x_max": 0.7, "y_max": 0.9},
        axis="width",
        mode=mode,
        expected_ratio=0.5 if mode == "relative_ratio" else None,
        known_reference_length_m=2.0 if mode == "known_length" else None,
        expected_asset_length_m=1.0 if mode == "known_length" else None,
        tolerance=0.01,
    )
    data.update(updates)
    return AssetMetricSpec.create(**data)


def test_normalized_bbox_and_exact_sha_are_strict():
    assert NormalizedBoundingBox(x_min=0, y_min=0, x_max=1, y_max=1).width == 1
    with pytest.raises(ValidationError):
        NormalizedBoundingBox(x_min=0.2, y_min=0, x_max=0.1, y_max=1)
    with pytest.raises(ValidationError):
        make_spec(asset_sha256="not-a-sha")


def test_relative_ratio_pass_and_pixel_compatibility():
    spec = make_spec()
    pixel = evaluate_pixel_scale_compatibility(spec)
    evidence = evaluate_prop_scale_evidence(spec)
    assert pixel.status == evidence.status == "PASS"
    assert pixel.measured_ratio == pytest.approx(0.5)
    assert evidence.measured_ratio == pytest.approx(0.5)
    assert len(evidence.content_hash) == 64


def test_relative_ratio_fail_uses_tolerance():
    evidence = evaluate_prop_scale_evidence(make_spec(expected_ratio=0.4))
    assert evidence.status == "FAIL"
    assert evidence.reason == "ratio_out_of_tolerance"


def test_pixel_scale_uses_exact_dimensions_when_supplied():
    spec = make_spec(
        asset_width_px=200,
        asset_height_px=100,
        reference_width_px=100,
        reference_height_px=100,
    )
    result = evaluate_pixel_scale_compatibility(spec,)
    assert result.measured_ratio == pytest.approx(1.0)
    assert result.asset_span_normalized == pytest.approx(0.3)
    assert result.status == "FAIL"


def test_partial_pixel_dimensions_are_rejected():
    with pytest.raises(ValidationError, match="pixel dimensions"):
        make_spec(asset_width_px=200)


def test_known_length_calibration_passes_without_expected_ratio():
    spec = make_spec("known_length")
    assert evaluate_pixel_scale_compatibility(spec).status == "NOT_EVALUATED"
    evidence = evaluate_prop_scale_evidence(spec)
    assert evidence.status == "PASS"
    assert evidence.measured_asset_length_m == pytest.approx(1.0)


def test_sha_mismatch_is_not_evaluated_and_never_guesses():
    spec = make_spec()
    pixel = evaluate_pixel_scale_compatibility(spec, asset_sha256=H2)
    evidence = evaluate_prop_scale_evidence(spec, asset_sha256=H2)
    assert pixel.status == evidence.status == "NOT_EVALUATED"
    assert evidence.reason == "asset_or_reference_sha_mismatch"


def test_content_hash_and_reopen_reject_tampering():
    spec = make_spec()
    assert AssetMetricSpec.reopen(spec.model_dump_json()) == spec
    evidence = evaluate_prop_scale_evidence(make_spec())
    reopened = reopen_prop_scale_evidence(evidence.model_dump_json())
    assert reopened == evidence
    payload = json.loads(evidence.model_dump_json())
    payload["status"] = "FAIL"
    with pytest.raises(ValidationError, match="content hash"):
        reopen_prop_scale_evidence(payload)
