"""Sequence checks are canonical Shot extensions, not a separate edit order."""

from copy import deepcopy
from itertools import pairwise

import pytest
from pydantic import ValidationError

from ai_video.canvas_authoring import author_canvas_project
from ai_video.planning import VideoPlanner, PlanOutcome
from ai_video.production.asset_sequence import asset_sequence_report
from ai_video.production.reference_planning_contracts import ReferencePlanningIntent
from tests.test_reference_planning import request_for, intent, event
from test_canvas_authoring import packet, direction

EFFECT = dict(event_id="light", asset_id="jar", field="glow", before="off", after="on")
HANDOFF = dict(actor_id="B", object_id="jar", giver_id="A", grip_lead_seconds=0.1)
HANDOFF_GAP = "ASSET_HANDOFF_STATE_MISMATCH:B:jar:A:b"
CONTACT = dict(
    actor_id="pilot",
    object_id="jar",
    hand_xyz_m=[0, 0, 0],
    surface_xyz_m=[0.1, 0, 0],
    contact_tolerance_m=0.01,
)


def row(**plan):
    return dict(audio_need="required", generation_intent=dict(reference_planning=plan))


def test_legacy_and_sequence():
    data = direction()
    shots = data["shots"]
    assert asset_sequence_report(shots, ["a", "b"]) == {}
    assert not {"asset_state", "asset_sound", "asset_interaction"}.intersection(
        ReferencePlanningIntent().model_dump()
    )
    shots[0]["generation"] = row(
        events=[event("light")],
        asset_state=dict(initial={"jar": {"glow": "off"}}, changes=[EFFECT]),
    )
    shots[1]["generation"] = row(asset_state=dict(initial={"jar": {"glow": "on"}}))
    before = deepcopy(data)
    info = asset_sequence_report(shots, ["a", "b"])
    assert not info["gaps"]
    assert info["state"]["shots"]["a"]["end"] == info["state"]["shots"]["b"]["start"]
    assert data == before
    assert asset_sequence_report(shots, ["b", "a"])["gaps"]
    with pytest.raises(ValueError):
        asset_sequence_report(shots, ["a", "a"])
    data["composition_order"] = ["b", "a"]
    with pytest.raises(ValueError, match="ASSET_STATE_"):
        author_canvas_project(packet=packet(), direction=data)


@pytest.mark.parametrize("events", [[], [event("other")]])
def test_no_orphaned_effects(events):
    with pytest.raises(ValidationError):
        intent(events=events, asset_state=dict(changes=[EFFECT]))


def test_order_follows_events():
    with pytest.raises(ValidationError):
        intent(
            events=[event("light"), event("move")],
            asset_state=dict(changes=[dict(EFFECT, event_id="move"), EFFECT]),
        )


def test_three_checks_are_combined():
    shots = direction()["shots"]
    shots[0]["generation"] = row(
        asset_interaction=CONTACT, asset_sound=dict(native_sound_required=True)
    )
    shots[0]["composition"] = {"muted": True}
    shots[1]["generation"] = row(asset_state=dict(initial={"jar": {"glow": "on"}}))
    info = asset_sequence_report(shots, ["a", "b"])
    assert len(info["gaps"]) == 2 and info["output_match"] == "NOT_EVALUATED"
    assert info["interactions"]["a"]["contact"] == "separated"


def handoff_direction(*holders):
    data = direction()
    first, second = data["shots"]
    first["generation"] = row(
        asset_state=dict(initial={"jar": {"held_by": holders[0]}})
    )
    changes = [
        dict(event_id=f"pass{i}", asset_id="jar", field="held_by", before=a, after=b)
        for i, (a, b) in enumerate(pairwise(holders))
    ]
    second["generation"] = row(
        events=[event(change["event_id"]) for change in changes],
        asset_interaction=HANDOFF,
        **({"asset_state": dict(changes=changes)} if changes else {}),
    )
    return data


@pytest.mark.parametrize("holders", [("A",), ("A", "C"), ("C", "B"), ("A", "C", "B")])
def test_tracked_handoff_requires_the_declared_transfer_in_this_shot(holders):
    data = handoff_direction(*holders)
    report = asset_sequence_report(data["shots"], ["a", "b"])
    assert report["interactions"]["b"]["handoff"] == "grip_before_release"
    assert report["gaps"] == [HANDOFF_GAP]
    with pytest.raises(ValueError, match=HANDOFF_GAP):
        author_canvas_project(packet=packet(), direction=data)


@pytest.mark.parametrize("holders", [("A", "B"), ("C", "A", "B", "C")])
def test_tracked_handoff_can_match_an_intermediate_transfer(holders):
    data = handoff_direction(*holders)
    assert asset_sequence_report(data["shots"], ["a", "b"])["gaps"] == []


def test_rejected_event_cannot_prove_a_handoff():
    data = handoff_direction("A", "B")
    plan = data["shots"][1]["generation"]["generation_intent"]["reference_planning"]
    plan["asset_state"]["changes"].append(dict(EFFECT, event_id="pass0"))
    report = asset_sequence_report(data["shots"], ["a", "b"])
    assert report["state"]["shots"]["b"]["applied_event_ids"] == []
    assert HANDOFF_GAP in report["gaps"]


@pytest.mark.parametrize("asset,field", [("cup", "held_by"), ("jar", "owner")])
def test_other_state_changes_cannot_prove_a_handoff(asset, field):
    shots = handoff_direction("A", "B")["shots"]
    shots[0]["generation"] = row(
        asset_state=dict(
            initial={"jar": {"held_by": "A", "owner": "A"}, "cup": {"held_by": "A"}}
        )
    )
    plan = shots[1]["generation"]["generation_intent"]["reference_planning"]
    plan["asset_state"]["changes"][0].update(asset_id=asset, field=field)
    assert asset_sequence_report(shots, ["a", "b"])["gaps"] == [HANDOFF_GAP]


def test_handoff_check_needs_both_participants_and_tracking_for_the_same_object():
    shots = direction()["shots"]
    shots[1]["generation"] = row(asset_interaction=HANDOFF)
    assert not asset_sequence_report(shots, ["a", "b"])["gaps"]
    shots[0]["generation"] = row(
        asset_state=dict(initial={"jar": {"glow": "on"}, "cup": {"held_by": "A"}})
    )
    assert not asset_sequence_report(shots, ["a", "b"])["gaps"]
    shots[1]["generation"] = row(
        asset_interaction=dict(CONTACT, object_id="cup", hand_xyz_m=[0.1, 0, 0])
    )
    assert not asset_sequence_report(shots, ["a", "b"])["gaps"]


@pytest.mark.parametrize(
    "plan,prefix",
    [
        (dict(asset_interaction=CONTACT), "ASSET_CONTACT_SEPARATED"),
        (
            dict(asset_sound=dict(native_sound_required=True)),
            "ASSET_SOUND_NATIVE_NOT_REQUIRED",
        ),
    ],
)
def test_planner_blocks(plan, prefix):
    result = VideoPlanner().plan(request_for(intent(**plan)))
    assert result.outcome == PlanOutcome.BLOCKED
    assert any(
        gap.startswith(prefix) for gap in result.reference_plan["execution_gaps"]
    )


def test_canvas_projects_state_across_undeclared_shot():
    from types import SimpleNamespace
    from ai_video.canvas_preflight import canvas_reference_preflight

    data = direction()
    data["shots"][0]["generation"] = row(
        events=[event("light")],
        asset_state=dict(initial={"jar": {"glow": "off"}}, changes=[EFFECT]),
    )
    data["shots"][0]["generation"]["generation_intent"] = intent(
        **data["shots"][0]["generation"]["generation_intent"]["reference_planning"]
    ).model_dump(mode="json")
    bundle = author_canvas_project(packet=packet(), direction=data)
    report = canvas_reference_preflight(
        packet=packet(), direction=data, registry=SimpleNamespace(assets=())
    )
    assert bundle.project
    assert (
        report["asset_sequence"]["state"]["shots"]["b"]["start"]["jar"]["glow"] == "on"
    )
    assert report["asset_sequence"]["gaps"] == []


def test_authoring_refuses_undeclared_sound_asset_even_without_preflight():
    data = direction()
    data["shots"][0]["generation"] = row(
        asset_sound=dict(mechanical=[dict(source_id="motor", asset_id="ghost")])
    )
    with pytest.raises(
        ValueError, match="ASSET_SOUND_UNREGISTERED:a:mechanical:motor:ghost"
    ):
        author_canvas_project(packet=packet(), direction=data)
