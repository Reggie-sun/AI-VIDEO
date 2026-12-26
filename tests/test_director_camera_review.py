"""Offline, screen-space checks use named static regions and a common opening frame."""

import json

import pytest

from ai_video.production.director_camera_review import review_camera


def sample(dx):
    return {"points": 15, "median_dx": dx, "median_dy": 0, "med_error": 0.3}


def request(*offsets, **changes):
    return {
        "movement_kind": "truck_right", "relation_kind": "reveal",
        "orientation_lock": True, "fixed_focal_length": True,
        "static_near": "pillar", "static_far": "sign",
        "min_points": 10, "max_error_px": 1, "tolerance_px": 2,
        "traces": [
            {"t": i / 2, "pillar": sample(a), "sign": sample(b), "actor": sample(i * 8)}
            for i, (a, b) in enumerate(offsets, start=1)
        ],
        **changes,
    }


@pytest.mark.parametrize("direction,sign", [("truck_left", 1), ("truck_right", -1)])
def test_expected_motion_ignores_actor_and_retains_input(direction, sign):
    data = request((0, 0), (12 * sign, 4 * sign), (12 * sign, 4 * sign), movement_kind=direction)
    original = json.dumps(data)
    result = review_camera(data)
    assert result["status"] == "OBSERVED"
    assert result["findings"] == []
    assert result["checks"]["peak_separation_px"] == 8
    assert json.dumps(data) == original


def test_common_screen_shift_without_depth_separation_is_not_a_return():
    result = review_camera(request((-4, -4), (-15, -14), (-20, -18)))
    assert result["findings"] == [
        {"code": "CAMERA_NO_DEPTH_SEPARATION", "peak_separation_px": 2, "t": 1.5}
    ]


def test_gradual_far_mark_reversal_even_when_the_mark_never_crosses_zero():
    result = review_camera(request((8, 4), (16, 8), (20, 6), (21, 5), movement_kind="truck_left"))
    assert result["findings"] == [{
        "code": "CAMERA_SCREEN_REVERSAL", "mark": "sign",
        "from_t": 1, "to_t": 2, "from_dx": 8, "to_dx": 5, "retreat_px": 3,
    }]


def test_observed_returns_keep_individual_endpoints_and_never_fill_gaps():
    data = request((-10, -4), (-24, -8), (0, 0), (-32, 1), (-20, 0))
    data["traces"][2]["sign"] = {"points": 0}
    data["traces"][2]["pillar"]["discard"] = "obstructed"
    del data["traces"][4]["sign"]
    result = review_camera(data)
    assert result["status"] == "PARTIAL"
    assert result["checks"]["paired_times"] == [0.5, 1, 2]
    assert result["checks"]["skipped_times"] == {"pillar": [1.5], "sign": [1.5, 2.5]}
    assert [(r["mark"], r["from_t"], r["to_t"], r["retreat_px"]) for r in result["findings"]] == [
        ("pillar", 2, 2.5, 12), ("sign", 1, 2, 9),
    ]


def test_opposite_direction_without_outbound_motion_is_not_a_reversal():
    result = review_camera(request((0, 0), (12, 5)))
    assert [(r["code"], r["mark"]) for r in result["findings"]] == [
        ("CAMERA_SCREEN_DIRECTION_CONFLICT", "pillar"),
        ("CAMERA_SCREEN_DIRECTION_CONFLICT", "sign"),
    ]


def test_decimal_noise_boundary_does_not_trigger_a_return():
    result = review_camera(request((-1.1, -0.6), (-1, -0.5), tolerance_px=0.1))
    assert result["findings"] == []


@pytest.mark.parametrize("changes", [
    {"movement_kind": "pan_right"}, {"orientation_lock": False}, {"fixed_focal_length": False},
    {"relation_kind": "follow"}, {"relation_kind": "lead"}, {"relation_kind": "maintain_offset"},
    {"relation_kind": None}, {"static_far": "pillar"}, {"static_near": " "}, {"static_far": "t"},
    {"traces": []},
])
def test_inapplicable_intent_or_missing_identity_does_not_trigger_findings(changes):
    result = review_camera(request((-12, -6), (0, 0), **changes))
    assert result["status"] == "NOT_EVALUATED"
    assert result["findings"] == []


@pytest.mark.parametrize("invalid", [
    {"points": 9}, {"points": True}, {"med_error": -1}, {"med_error": 1.01},
    {"median_dx": float("nan")}, {"median_dx": float("inf")}, {"median_dx": "0"},
    {"discard": "unreliable"}, {"occluded": True},
])
def test_two_concurrent_pairs_are_required_even_if_one_track_is_complete(invalid):
    data = request((-12, -6), (0, 0))
    data["traces"][1]["sign"].update(invalid)
    result = review_camera(data)
    assert result["status"] == "NOT_EVALUATED"
    assert result["reason"] == "insufficient_paired_samples"
    assert result["checks"]["skipped_times"]["sign"] == [1]
    assert result["findings"] == []
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("timestamp", [False, -1, 0.4, 0.5, "1", float("inf")])
def test_trace_times_must_be_real_ordered_and_unique(timestamp):
    data = request((-12, -6), (0, 0))
    data["traces"][1]["t"] = timestamp
    with pytest.raises(ValueError):
        review_camera(data)


@pytest.mark.parametrize("invalid", [
    {"orientation_lock": 1}, {"min_points": 0}, {"min_points": True}, {"max_error_px": -1},
    {"tolerance_px": -1}, {"tolerance_px": float("inf")}, {"unexpected": 2},
])
def test_rejects_ambiguous_limits_or_extra_options(invalid):
    with pytest.raises(ValueError):
        review_camera(request((0, 0), (-1, -1), **invalid))


def test_missing_tolerance_is_not_replaced_by_a_default_and_overflow_is_rejected():
    data = request((0, 0), (-2, -2))
    del data["tolerance_px"]
    with pytest.raises(ValueError):
        review_camera(data)
    with pytest.raises(ValueError, match="finite"):
        review_camera(request((0, 0), (1e308, -1e308)))
