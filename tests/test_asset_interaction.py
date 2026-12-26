"""Offline shot interaction checks, with no media, provider or timeline inference."""

import json
from math import inf, nextafter

import pytest
from pydantic import ValidationError

from ai_video.production.asset_interaction import AssetInteraction, interaction_report


def report(**measurements):
    item = AssetInteraction(actor_id="B", object_id="cup", **measurements)
    return interaction_report(item)


def test_contact_in_world_space_uses_all_axes_and_includes_the_tolerance():
    points = dict(surface_xyz_m=[0, 0, 0], hand_xyz_m=[0, 0, 0.002])
    result = report(**points, contact_tolerance_m=0.002)
    assert result["contact_distance_m"] == 0.002
    assert result["contact"] == "within_tolerance"
    assert result["gaps"] == []
    assert result["reach"] == result["handoff"] == "NOT_EVALUATED"
    separated = report(**points, contact_tolerance_m=0.00199)
    assert separated["contact"] == "separated"
    assert separated["gaps"] == ["ASSET_CONTACT_SEPARATED:B:cup"]


def test_reach_uses_distance_to_the_surface_and_never_implies_contact():
    points = dict(shoulder_xyz_m=[-0.3, 0, 1.5], surface_xyz_m=[0, 0, 1.9])
    result = report(**points, max_reach_m=0.5)
    assert result["reach_distance_m"] == pytest.approx(0.5)
    assert result["reach"] == "within_range"
    assert result["contact"] == "NOT_EVALUATED"
    assert not result["gaps"]
    assert report(**points, max_reach_m=0.49)["gaps"] == ["ASSET_OUT_OF_REACH:B:cup"]


def test_nonzero_origin_does_not_shift_the_contact_or_reach_boundary():
    measurements = dict(
        hand_xyz_m=[0.3, 0.4, 0], shoulder_xyz_m=[0.4, 0.3, 0],
        contact_tolerance_m=0.1, max_reach_m=0.1,
    )
    at_limit = report(surface_xyz_m=[0.4, 0.4, 0], **measurements)
    assert at_limit["contact_distance_m"] == at_limit["reach_distance_m"] == 0.1
    assert at_limit["gaps"] == []
    over = nextafter(0.4, inf)
    outside = report(surface_xyz_m=[over, over, 0], **measurements)
    assert outside["gaps"] == ["ASSET_CONTACT_SEPARATED:B:cup", "ASSET_OUT_OF_REACH:B:cup"]


def test_coincidence_cannot_override_impossible_reach_or_missing_grip_evidence():
    result = report(
        shoulder_xyz_m=[0, 0, 1.3], max_reach_m=0.6,
        hand_xyz_m=[0, 0, 2], surface_xyz_m=[0, 0, 2], contact_tolerance_m=0,
        giver_id="A",
    )
    assert result["contact"] == "within_tolerance"
    assert result["handoff"] == "NOT_EVALUATED"
    assert result["gaps"] == [
        "ASSET_OUT_OF_REACH:B:cup", "ASSET_HANDOFF_NOT_EVALUATED:B:cup:A",
    ]


@pytest.mark.parametrize("lead", [-0.1, 0])
@pytest.mark.parametrize("giver", ["A", "C"])
def test_giver_must_release_strictly_after_receiver_has_a_stable_grip(lead, giver):
    result = report(giver_id=giver, grip_lead_seconds=lead)
    assert result["handoff"] == "release_before_or_at_grip"
    assert result["gaps"] == [f"ASSET_HANDOFF_RELEASE_TOO_EARLY:B:cup:{giver}"]


def test_transfer_order_is_independent_of_measured_geometry():
    result = report(giver_id="A", grip_lead_seconds=0.1)
    assert result["handoff"] == "grip_before_release"
    assert result["contact"] == result["reach"] == "NOT_EVALUATED"
    assert result["gaps"] == []
    result = report(
        giver_id="A", grip_lead_seconds=0.1,
        hand_xyz_m=[1, 1, 1], surface_xyz_m=[1, 1, 2], contact_tolerance_m=0.001,
    )
    assert result["gaps"] == ["ASSET_CONTACT_SEPARATED:B:cup"]


@pytest.mark.parametrize(("data", "domain"), [
    ({}, "INTERACTION"),
    ({"surface_xyz_m": [0, 0, 0]}, "INTERACTION"),
    ({"hand_xyz_m": [1, 0, 0], "surface_xyz_m": [1, 0, 0]}, "CONTACT"),
    ({"hand_xyz_m": [0, 0, 0], "contact_tolerance_m": 0}, "CONTACT"),
    ({"max_reach_m": 0.7}, "REACH"),
    ({"grip_lead_seconds": 0.1}, "HANDOFF"),
])
def test_incomplete_data_never_implies_an_observation(data, domain):
    result = report(**data)
    assert result["contact"] == result["reach"] == result["handoff"] == "NOT_EVALUATED"
    assert result["gaps"] == [f"ASSET_{domain}_NOT_EVALUATED:B:cup"]


def test_distance_overflow_is_unknown_and_safe_for_json():
    result = report(
        hand_xyz_m=[-1e308, 0, 0], surface_xyz_m=[1e308, 0, 0], contact_tolerance_m=0,
    )
    assert result["contact_distance_m"] is None
    assert result["gaps"] == ["ASSET_CONTACT_NOT_EVALUATED:B:cup"]
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("bad", [
    {"giver_id": "B"}, {"giver_id": " "}, {"max_reach_m": 0},
    {"contact_tolerance_m": -1}, {"grip_lead_seconds": float("nan")},
    {"surface_xyz_m": [1, 2]}, {"hand_xyz_m": [1, 2, float("inf")]},
    {"shoulder_xyz_m": [False, 1, 1]}, {"grip_lead_seconds": "0.1"},
    {"hand_xyz_cm": [1, 2, 3]}, {"faces": ["front"]}, {"release_frame": 42},
])
def test_reject_invalid_evidence_and_alternate_timeline_fields(bad):
    with pytest.raises(ValidationError):
        report(**bad)
