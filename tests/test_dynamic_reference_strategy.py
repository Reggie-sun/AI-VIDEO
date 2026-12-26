"""Reference advice is a read-only view of the authored shot and selected inputs."""

import json

import pytest

from ai_video.planning import VideoPlanner
from ai_video.production.performance_rehearsal import performance_rehearsal
from ai_video.production.reference_strategy import (
    dynamic_reference_strategy,
    reference_strategy_report,
)
from ai_video.production.video import VideoGenerationMode
from ai_video.production.video_contracts import (
    VideoBindingCardinalityConstraint,
    VideoMediaCapability,
)
from ai_video.production.video_requirement import GenerationIntent
from tests.test_performance_direction import _beat, _complete_intent, _direction
from tests.test_production_shot_router import _variant
from tests.test_reference_authoring import LOCKED, MOVING, REVEAL, _intent
from tests.test_reference_planning import event, intent, request_for
from tests.test_shot_camera_reference import PATH, PATH_ID, VIEW, VIEW_ID, assets, camera, pose, selected


def _guides(report):
    return {row["kind"]: row for row in report["recommendations"]}


def _video_variant(max_count=1, constraints=()):
    media = VideoMediaCapability(
        kind="video", roles=("reference_video",), min_count=0, max_count=max_count,
        allowed_mime_types=("video/mp4",), max_size_bytes=100000, min_duration_millis=1,
        max_duration_millis=10000,
    )
    return _variant(VideoGenerationMode.REFERENCE_TO_VIDEO).model_copy(
        update={"media_capabilities": (media,), "binding_cardinality_constraints": constraints}
    )


def test_locked_is_explicit_unknown_stays_unknown_and_preview_is_unchanged():
    shot = _intent(LOCKED)
    before = shot.model_dump_json()
    report = dynamic_reference_strategy(shot)
    assert list(_guides(report)) == ["fixed_shot"]
    assert report["advisory_only"] is True
    assert report["unassigned_video_asset_ids"] == report["selected_mode"] == "NOT_EVALUATED"
    assert shot.model_dump_json() == before
    assert json.loads(json.dumps(report)) == report
    assert "fixed_shot" not in _guides(dynamic_reference_strategy(GenerationIntent()))


def test_performance_excludes_offscreen_and_does_not_promote_beats_to_a_video_selection():
    visible = _direction(beats=(_beat("opening"), _beat("response")))
    voice = _direction("guest", visibility="offscreen", offscreen_reason="behind the door", beats=())
    performance = _complete_intent().performance_intent.model_copy(
        update={"character_directions": (visible, voice)}
    )
    shot = _intent(LOCKED).model_copy(update={"performance_intent": performance})
    report = dynamic_reference_strategy(shot, performance=performance_rehearsal(shot))
    assert report == dynamic_reference_strategy(shot)
    assert _guides(report)["performance"]["character_ids"] == ["hero"]
    assert _guides(report)["performance"]["availability"] == "review_only"
    assert not {"action_video", "motion_video"} & _guides(report).keys()


def test_contact_alone_keeps_stills_for_review_without_requiring_motion():
    report = dynamic_reference_strategy(intent(events=[event("touch", "contact")]), assets=assets())
    assert list(_guides(report)) == ["contact"]
    assert report["unassigned_video_asset_ids"] == ["track"]
    assert report["planned_slot_counts"] == {}
    assert report["gaps"] == []


def test_camera_pan_and_locked_occlusion_are_not_translation():
    pan = _intent({**MOVING, "movement_kind": "pan_right", "direction": "right"}, [REVEAL])
    truck = _intent({**MOVING, "movement_kind": "truck_right", "direction": "right"}, [REVEAL])
    locked = _intent(LOCKED, [event("crossing", "occlusion")])
    for shot in (pan, locked, truck):
        guides = _guides(dynamic_reference_strategy(shot))
        assert "occlusion_reveal" in guides
        assert ("parallax" in guides) is (shot is truck)
        assert ("camera_path_review" in guides) is (shot is not locked)
        assert "fixed_shot" not in guides


def test_sampled_camera_translation_independently_prompts_depth_review():
    shot = intent(camera_references=[camera(poses=[pose(0), pose(1, y=-2)])])
    assert "parallax" in _guides(dynamic_reference_strategy(shot))


def test_camera_motion_does_not_fill_an_action_need_or_assign_spare_footage():
    shot = intent(
        facets=["sustained_contact", "support_transfer"],
        camera_references=[camera(path=PATH)], selections=[selected(PATH_ID, "track")],
    )
    _, footage = assets()
    spare = footage.model_copy(update={"asset_id": "spare", "asset_sha256": "b" * 64})
    report = dynamic_reference_strategy(shot, assets=(footage, spare), variant=_video_variant())
    guides = _guides(report)
    assert guides["camera_path_video"]["selected_asset_id"] == "track"
    assert guides["camera_view"]["availability"] == "review_only"
    assert guides["action_video"]["availability"] == "unbound"
    assert guides["action_video"]["priority"] == "required"
    assert report["planned_slot_counts"] == {"reference_video": 1}
    assert report["unassigned_video_asset_ids"] == ["spare"]
    assert "MISSING_REFERENCE:auto:motion" in report["gaps"]
    assert "NO_FREE_SLOT:reference_video" in report["gaps"]
    assert report["options"]


def test_declared_motion_is_not_verified_without_inventory_or_with_the_wrong_kind():
    shot = intent(selections=[selected("auto:motion", "plate")])
    row = _guides(dynamic_reference_strategy(shot))["motion_video"]
    assert row["declared_asset_id"] == "plate"
    assert row["availability"] == "NOT_EVALUATED" and row["selected_asset_id"] is None
    report = dynamic_reference_strategy(shot, assets=assets())
    assert "MISSING_REFERENCE:auto:motion" in report["gaps"]
    assert report["unassigned_video_asset_ids"] == ["track"]


def test_camera_only_motion_is_not_assigned_to_a_subject_by_default():
    shot = _intent({**MOVING, "movement_kind": "orbit_right", "direction": "right"}, [REVEAL])
    guides = _guides(dynamic_reference_strategy(shot))
    assert "action_video" not in guides
    assert guides["motion_video"]["need_id"] == "auto:motion"
    assert "camera_path_review" in guides


def test_explicit_shared_clip_is_one_planned_slot_with_two_separate_duties():
    shot = intent(camera_references=[camera(path=PATH)], selections=[
        selected(PATH_ID, "track"), selected("auto:motion", "track"),
    ])
    report = dynamic_reference_strategy(shot, assets=assets(), variant=_video_variant())
    assert report["planned_slot_counts"] == {"reference_video": 1}
    assert not report["gaps"]
    for key in ("action_video", "camera_path_video"):
        assert _guides(report)[key]["selected_asset_id"] == "track"
    assert report["actual_quality"] == "NOT_EVALUATED"


@pytest.mark.parametrize("limit", [0, 1])
def test_video_slot_and_joint_limit_explained_even_for_unbound_guide(limit):
    group = VideoBindingCardinalityConstraint(
        roles=("reference", "reference_video"), min_count=0, max_count=1
    )
    shot = intent(camera_references=[camera(view=VIEW, path=PATH)], selections=[selected(VIEW_ID, "plate")])
    report = dynamic_reference_strategy(shot, assets=assets(), variant=_video_variant(limit, (group,)))
    gap = "NO_FREE_SLOT" if limit else "ROLE_UNSUPPORTED"
    assert f"{gap}:reference_video" in report["gaps"]
    assert report["options"]


def test_unsupported_required_image_role_is_known_even_when_supply_is_unknown():
    shot = intent(anchors=[dict(anchor_id="env", role="scene_environment", purpose="保留室内布局")])
    mode = _variant(VideoGenerationMode.TEXT_TO_VIDEO)
    unverified = dynamic_reference_strategy(shot, variant=mode)
    assert unverified["gaps"] == ["ROLE_UNSUPPORTED:reference"]
    empty = dynamic_reference_strategy(shot, assets=(), variant=mode)
    assert "MISSING_REFERENCE:env" in empty["gaps"]
    assert empty["unassigned_video_asset_ids"] == []


def test_joint_slot_limit_and_video_overflow_do_not_remove_selected_inputs():
    shot = intent(camera_references=[camera(path=PATH)], selections=[
        selected(PATH_ID, "track"), selected("auto:motion", "action"),
    ])
    _, track = assets()
    action = track.model_copy(update={"asset_id": "action", "asset_sha256": "a" * 64})
    joint = VideoBindingCardinalityConstraint(
        roles=("reference_video", "reference_audio"), min_count=0, max_count=1
    )
    report = dynamic_reference_strategy(shot, assets=(track, action), variant=_video_variant(1, (joint,)))
    assert "SLOT_LIMIT_EXCEEDED:reference_video" in report["gaps"]
    assert "BINDING_CARDINALITY_CONFLICT" in report["gaps"]
    assert report["planned_slot_counts"] == {"reference_video": 2}
    assert _guides(report)["action_video"]["selected_asset_id"] == "action"
    assert _guides(report)["camera_path_video"]["selected_asset_id"] == "track"


def test_review_only_camera_path_does_not_consume_an_input_or_require_a_video_mode():
    shot = intent(camera_references=[camera(path={"purpose": "沿墙横移至窗边"})])
    report = dynamic_reference_strategy(
        shot, assets=assets(), variant=_variant(VideoGenerationMode.TEXT_TO_VIDEO)
    )
    assert _guides(report)["camera_path_video"]["availability"] == "review_only"
    assert report["planned_slot_counts"] == {}
    assert report["gaps"] == report["options"] == []


def test_strategy_report_respects_planned_inputs_and_does_not_override_execution_gaps():
    shot = intent(camera_references=[camera(view=VIEW, path=PATH)], selections=[
        selected(VIEW_ID, "plate"), selected(PATH_ID, "track"),
    ])
    requirement = VideoPlanner().plan(request_for(shot, assets=assets())).generation_requirement
    before = requirement.model_dump_json()
    report = reference_strategy_report(requirement, _variant(VideoGenerationMode.TEXT_TO_VIDEO))
    guidance = report["dynamic_reference_strategy"]
    assert guidance["planned_mode"] == "reference_to_video"
    assert guidance["selected_mode"] == "text_to_video"
    assert "SELECTED_MODE_MISMATCH" in guidance["gaps"]
    assert "ROLE_UNSUPPORTED:reference_video" in guidance["gaps"]
    assert guidance["options"]
    assert "SELECTED_MODE_MISMATCH" not in report["execution_gaps"]
    assert report["actual_model_inputs"] == "NOT_EVALUATED"
    assert requirement.model_dump_json() == before
