"""Automatic observations through Shot planning, with no Registry or media I/O."""

from hashlib import sha256

import pytest

from ai_video.planning import PlanOutcome, VideoPlanner
from ai_video.production.asset_observation import AssetObservation
from ai_video.production.asset_view_selection import select_views
from ai_video.production.video_requirement import GenerationIntent
from tests.test_reference_planning import intent, request_for
from tests.test_shot_camera_reference import camera, selected
from tests.test_subject_view_coverage import BODY, TAIL, box, orbit, plate, study, tag


def image(name, *faces, digest=None, subject="body", confidence=0.95, source="vision"):
    return AssetObservation(
        asset_id=name,
        asset_sha256=digest or sha256(name.encode()).hexdigest(),
        subject=subject,
        source=source,
        confidence=confidence,
        faces=faces,
        details=("verified image detail",),
    )


def test_optimizes_all_exposed_faces_not_greedy_and_preserves_the_original_intent():
    cam = orbit(3, -3)
    cam["poses"][0]["position_m"] = [3, -4, 4]
    cam["poses"][1].update(position_m=[-3, 4, -1], forward=[0, -1, 0])
    original = study(
        cam, selections=[], anchors=[dict(BODY, role="identity", owner_id="pilot")]
    )
    before = original.model_dump_json()
    greedy = image("a", "front", "left", "top", confidence=1.0)
    first = image("b", "front", "right", "top")
    last = image("c", "rear", "left", "bottom", source="blender")
    candidates = {"body": [greedy, first, last]}

    proposal, report = select_views(original, candidates, max_images=2)
    assert not report["gaps"]
    assert report["new_image_count"] == 2
    plan = proposal.reference_planning
    assert {s.asset_id for s in plan.selections} == {"b", "c"}
    assert {a.owner_id for a in plan.anchors} == {"pilot"}
    assert {a.role.value for a in plan.anchors} == {"identity"}
    assert len(plan.anchors) == 2
    for item in plan.selections:
        view = item.subject_view
        assert view.subject_anchor_id == "body"
        assert view.observation in (first, last)
        assert view.asset_sha256 == view.observation.asset_sha256
    assert GenerationIntent.model_validate_json(proposal.model_dump_json()) == proposal
    assert original.model_dump_json() == before
    assert candidates == {"body": [greedy, first, last]}
    reversed_group = {"body": [last, first, greedy]}
    assert select_views(original, reversed_group) == (proposal, report)
    repeated, again = select_views(proposal, reversed_group)
    assert repeated == proposal
    assert again["new_image_count"] == 0
    assert again["selected"] == report["selected"]


def test_preselected_primary_remains_and_supplement_passes_the_existing_video_planner():
    front = image("front", "front", "right")
    tail = image("rear", "rear", "right")
    original = study(orbit(3, -3), selections=[selected("body", "front")])
    proposal, report = select_views(original, {"body": [tail, front]})
    assert not report["gaps"]
    assert report["new_image_count"] == 1
    assert proposal.reference_planning.selections[0].asset_id == "front"
    result = VideoPlanner().plan(
        request_for(
            proposal,
            assets=[
                plate("front", front.asset_sha256),
                plate("rear", tail.asset_sha256),
            ],
        )
    )
    assert result.outcome == PlanOutcome.PROPOSED
    assert result.reference_plan["image_preparation"]["missing_subject_views"] == []


def test_never_uses_manual_face_labels_and_does_not_substitute_another_version():
    original = study(
        orbit(3), selections=[tag("body", "main", "1" * 64, "front", "right")]
    )
    proposal, report = select_views(
        original,
        {
            "body": [
                image("main", "right", digest="1" * 64),
                image("fuzzy", "front", confidence=0.3),
            ]
        },
    )
    view = proposal.reference_planning.selections[0].subject_view
    assert view.faces == ("right",)
    assert view.observation.source == "vision"
    assert report["gaps"] == ["MISSING_SUBJECT_VIEW:shot:body:front"]

    changed = image("main", "front", "right", digest="2" * 64)
    for group in ([], [changed]):
        blocked, report = select_views(original, {"body": group})
        assert blocked == original
        assert report["selected"] == []
        assert "UNVERIFIED_SUBJECT_VIEW:body:main" in report["gaps"]
        assert "MISSING_SUBJECT_VIEW:shot:body:front" in report["gaps"]
        assert "MISSING_SUBJECT_VIEW:shot:body:right" in report["gaps"]


def test_segments_and_owners_are_isolated_and_suggestions_locate_the_missing_view():
    first, second = orbit(3, segment_id="a"), orbit(-3, segment_id="b")
    second["subjects"].append({"anchor_id": "other", "poses": [box(0)]})
    shot = intent(
        structure="multi_shot",
        segment_ids=["a", "b"],
        camera_references=[first, second],
        anchors=[BODY, dict(BODY, anchor_id="other")],
    )
    candidates = {
        "body": [image("A", "front", "right"), image("B", "rear", "right")],
        "other": [image("C", "right", subject="other")],
    }
    proposal, report = select_views(shot, candidates)
    assert report["gaps"] == ["MISSING_SUBJECT_VIEW:b:other:rear"]
    assert report["suggested_views"] == [
        {"segment_id": "b", "anchor_id": "other", "face": "rear", "progress": 0}
    ]
    assert {s.asset_id for s in proposal.reference_planning.selections} == {
        "A",
        "B",
        "C",
    }


def test_budget_includes_pinned_style_images_excludes_motion_and_maximizes_partial_coverage():
    style = dict(anchor_id="look", role="style_lighting", purpose="明亮")
    existing = [selected("look", "look-asset"), selected("auto:motion", "guide")]
    original = study(orbit(3, -3), anchors=[style, BODY], selections=existing)
    candidates = {"body": [image("rear", "rear"), image("front", "front", "right")]}
    proposal, report = select_views(original, candidates, max_images=2)
    assert "ASSET_IMAGE_LIMIT_EXCEEDED:3:2" in report["gaps"]
    assert report["new_image_count"] == 1
    assert [r["asset_id"] for r in report["selected"]] == ["front"]
    assert (
        proposal.reference_planning.selections[:2]
        == original.reference_planning.selections
    )
    assert report["suggested_views"] == [
        {"segment_id": None, "anchor_id": "body", "face": "rear", "progress": 1.0}
    ]
    capped, report = select_views(original, candidates, max_images=0)
    assert capped == original
    assert report["new_image_count"] == 0
    assert "ASSET_IMAGE_LIMIT_EXCEEDED:3:0" in report["gaps"]


def test_reuses_existing_image_instead_of_adding_more_images():
    original = study(
        orbit(3), anchors=[BODY, TAIL], selections=[selected("tail", "loaded")]
    )
    proposal, report = select_views(
        original,
        {
            "body": [
                image("preferred", "front", "right", confidence=1.0),
                image("loaded", "front", "right", confidence=0.9),
            ]
        },
        max_images=1,
    )
    assert not report["gaps"]
    assert report["new_image_count"] == 0
    assert (
        proposal.reference_planning.selections[0]
        == original.reference_planning.selections[0]
    )
    assert proposal.reference_planning.selections[1].asset_id == "loaded"


def test_same_image_can_cover_two_grouped_product_subjects_but_not_two_identities():
    cam = orbit(3)
    cam["subjects"].append({"anchor_id": "other", "poses": [box(0)]})
    anchors = [BODY, dict(BODY, anchor_id="other")]
    candidates = {
        key: [
            image("joint", "front", "right", subject=key),
            image(key, "front", "right", subject=key, confidence=1.0),
        ]
        for key in ["body", "other"]
    }
    proposal, report = select_views(
        study(cam, anchors=anchors, selections=[]), candidates, max_images=1
    )
    assert not report["gaps"]
    assert report["new_image_count"] == 1
    assert [s.asset_id for s in proposal.reference_planning.selections] == [
        "joint",
        "joint",
    ]
    identities = [dict(a, role="identity", owner_id=a["anchor_id"]) for a in anchors]
    proposal, report = select_views(
        study(cam, anchors=identities, selections=[]), candidates
    )
    assert not report["gaps"]
    assert report["rejected"] == ["INDEPENDENT_IDENTITY_BYTES_CONFLICT"]
    assert [s.asset_id for s in proposal.reference_planning.selections] == [
        "body",
        "other",
    ]


def test_conflicting_versions_and_contradictory_byte_labels_are_not_combined():
    shot = study(orbit(3), selections=[])
    ambiguous = [
        image("a", "front", digest="a" * 64),
        image("a", "right", digest="b" * 64),
        image("b", "front", digest="c" * 64),
        image("c", "right", digest="c" * 64),
    ]
    proposal, report = select_views(shot, {"body": ambiguous})
    assert proposal == shot
    assert len(report["rejected"]) == 2
    assert len(report["suggested_views"]) == 2


def test_incomplete_motion_samples_remain_unknown_and_legacy_intents_are_untouched():
    candidates = {"body": [image("main", "front", "right")]}
    unknown = study(orbit(3), selections=[], motion_reference_policy="required")
    proposal, report = select_views(unknown, candidates)
    assert proposal == unknown
    assert report["gaps"] == ["SUBJECT_VIEW_NOT_EVALUATED:shot:body"]
    for legacy in [
        GenerationIntent(),
        study(camera(), selections=[selected("body", "main")]),
    ]:
        proposal, report = select_views(legacy, candidates)
        assert proposal == legacy
        assert not report["gaps"]
        assert not report["selected"]


def test_deterministic_tie_break_and_existing_identifier_collision():
    tail = image("tail", "rear")
    collision = f"subject-view:{tail.asset_sha256[:16]}:1"
    shot = study(
        orbit(3, -3), anchors=[BODY, dict(TAIL, anchor_id=collision)], selections=[]
    )
    group = [image("b", "front", "right"), image("a", "front", "right"), tail]
    proposal, report = select_views(shot, {"body": group})
    assert not report["gaps"]
    assert [s.asset_id for s in proposal.reference_planning.selections] == ["a", "tail"]
    assert proposal.reference_planning.anchors[-1].anchor_id != collision


@pytest.mark.parametrize("value", [-1, False, 0.5])
def test_invalid_budgets_do_not_silently_disable_the_limit(value):
    with pytest.raises(ValueError, match="max_images"):
        select_views(GenerationIntent(), {}, max_images=value)


def test_legacy_image_budget_is_enforced_without_changing_the_plan():
    legacy = study(camera(), selections=[selected("body", "main")])
    proposal, report = select_views(legacy, {}, max_images=0)
    assert proposal is legacy
    assert report["gaps"] == ["ASSET_IMAGE_LIMIT_EXCEEDED:1:0"]


def test_decimal_confidence_tie_uses_stable_image_ids():
    cam = orbit(3, -3)
    cam["poses"][1].update(position_m=[-3, 4, 1], forward=[0, -1, 0])
    group = [
        image("a", "front", "right", confidence=0.80),
        image("b", "rear", "left", confidence=0.94),
        image("c", "front", "left", confidence=0.81),
        image("d", "rear", "right", confidence=0.93),
    ]
    proposal, report = select_views(study(cam, selections=[]), {"body": group})
    assert not report["gaps"]
    assert {s.asset_id for s in proposal.reference_planning.selections} == {"a", "b"}


def test_preselected_supplement_can_bind_an_empty_primary_at_zero_cost():
    obs = image("extra", "front", "right")
    original = study(
        orbit(3),
        anchors=[BODY, TAIL],
        selections=[tag("tail", "extra", obs.asset_sha256, "right")],
    )
    proposal, report = select_views(original, {"body": [obs]}, max_images=1)
    assert not report["gaps"]
    assert report["new_image_count"] == 0
    assert {s.need_id for s in proposal.reference_planning.selections} == {
        "body",
        "tail",
    }
    assert {s.asset_id for s in proposal.reference_planning.selections} == {"extra"}


@pytest.mark.parametrize("role", ["identity", "product_object"])
def test_untracked_owner_pin_cannot_supply_other_tracked_owner(role):
    anchors = [
        dict(BODY, role=role, owner_id="alice"),
        dict(TAIL, role=role, owner_id="bob"),
    ]
    shot = study(orbit(3), anchors=anchors, selections=[selected("tail", "locked")])
    evidence = image("locked", "front", "right")
    fallback = image("for-alice", "front", "right")
    proposal, result = select_views(shot, {"body": [evidence, fallback]}, max_images=2)
    assert not result["gaps"]
    assert [s.asset_id for s in proposal.reference_planning.selections] == [
        "locked",
        "for-alice",
    ]
    _, capped = select_views(shot, {"body": [evidence, fallback]}, max_images=1)
    assert capped["gaps"] and not capped["selected"]
    if role == "identity":
        alias = evidence.model_copy(update={"asset_id": "alias"})
        _, result = select_views(shot, {"body": [alias, evidence]})
        assert result["gaps"] and not result["selected"]


def test_one_registry_asset_cannot_have_competing_product_owners():
    cam = orbit(3)
    cam["subjects"].append({"anchor_id": "other", "poses": [box(0)]})
    anchors = [dict(BODY, anchor_id=k, owner_id=k) for k in ("body", "other")]
    shot = study(cam, anchors=anchors, selections=[])
    options = {
        k: [image("shared", "front", "right"), image(k, "front", "right")]
        for k in ("body", "other")
    }
    _, report = select_views(shot, options)
    assert not report["gaps"]
    assert {row["asset_id"] for row in report["selected"]} == {"body", "other"}
    assert "CONFLICTING_ASSET_OWNER:shared" in report["rejected"]
