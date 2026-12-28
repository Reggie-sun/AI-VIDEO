"""Offline camera planning through the real selection and recipe boundaries."""
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from ai_video.planning import AssetRole, PlanOutcome, VideoPlanner
from ai_video.production.reference_planning import plan_shot_references, reference_plan_report
from ai_video.production.reference_strategy import (
    camera_binding_issues, compiled_reference_issues, reference_execution_gaps, reference_prompt_issues,
    select_reference_inputs,
)
from ai_video.production.shot_camera_reference import ShotCameraReference, camera_cut
from ai_video.production.video_requirement import AxisContinuity, CameraEndpoint, GenerationIntent
from tests.fixtures.planning_factory import make_available_asset, make_scene
from tests.test_generation_input_control import _duty, _reference_expression
from tests.test_reference_planning import intent, request_for

VIEW = {"purpose": "从车身近侧低机位同时看见三轮", "control": "required"}
PATH = {"purpose": "摄影机沿车侧后移露出车尾", "control": "required"}
AXIS = {"space_id": "salt", "start_m": [0, 0], "end_m": [1, 0]}
VIEW_ID = "auto:camera:view"
PATH_ID = "auto:camera:path"


def pose(t, y=-3, **overrides):
    return {"progress": t, "position_m": [1, y, 1], "forward": [0, 1, 0], "up": [0, 0, 1],
            "lens": {"projection": "perspective", "focal_length_mm": 55}, **overrides}


def camera(**overrides):
    return {"view": {"purpose": VIEW["purpose"]}, **overrides}


def selected(key, asset_id):
    return {"need_id": key, "asset_id": asset_id}


def assets():
    scene = make_scene()
    return (make_available_asset(role=AssetRole.SCENE_REFERENCE, asset_id="plate",
                canonical_owner_id=scene.scene_id, canonical_owner_content_hash=scene.content_hash),
            make_available_asset(role=AssetRole.EXISTING_VIDEO, asset_id="track", mime_type="video/mp4"))


def test_default_shape_and_hash_survive_while_lens_changes_invalidate_the_shot():
    empty = intent().model_dump(mode="json")
    assert "camera_references" not in empty["reference_planning"]
    assert intent(camera_references=[]).model_dump(mode="json") == empty
    a = intent(camera_references=[camera(poses=[pose(0)])])
    b = intent(camera_references=[camera(poses=[pose(0, lens={
        "projection": "perspective", "focal_length_mm": 42})])])
    assert GenerationIntent.model_validate_json(a.model_dump_json()) == a
    assert plan_shot_references(a).source_intent_hash != plan_shot_references(b).source_intent_hash


def test_review_only_does_not_order_images_or_accept_unrequested_uploads():
    directed = intent(camera_references=[camera()])
    plan = VideoPlanner().plan(request_for(directed, assets=assets()))
    assert plan.outcome == PlanOutcome.PROPOSED
    assert plan.generation_mode.value == "text_to_video"
    assert not plan.generation_requirement.asset_evidence
    assert plan.reference_plan["image_preparation"]["new_image_count_if_no_reuse"] == 0
    assert not plan.reference_plan["image_preparation"]["review_only_state_ids"]
    assert reference_prompt_issues(plan.generation_requirement, "只有车")
    assert not reference_prompt_issues(plan.generation_requirement, VIEW["purpose"])
    unapproved = intent(camera_references=[camera()], selections=[selected(VIEW_ID, "plate")])
    assert select_reference_inputs(unapproved, assets())[1] == (f"NON_PROVIDER_REFERENCE_SELECTION:{VIEW_ID}",)


def test_required_view_is_a_shot_image_not_a_keyframe_and_never_auto_picks_scene():
    directed = intent(camera_references=[camera(view=VIEW)])
    plan = VideoPlanner().plan(request_for(directed, assets=assets()))
    assert plan.outcome == PlanOutcome.BLOCKED
    assert "MISSING_REFERENCE:" + VIEW_ID in plan.reference_plan["execution_gaps"]
    assert plan.reference_plan["keyframe_count"] == 0
    assert plan.reference_plan["image_preparation"]["model_image_need_ids"] == [VIEW_ID]
    assert plan.reference_plan["camera_reference"]["output_camera_match"] == "NOT_EVALUATED"


def test_exact_view_and_trajectory_are_independent_at_planner_and_compiler_boundaries():
    directed = intent(camera_references=[camera(view=VIEW, path=PATH)], facets=["complex_camera"],
                      selections=[selected(VIEW_ID, "plate"), selected(PATH_ID, "track")])
    plan = VideoPlanner().plan(request_for(directed, assets=assets()))
    assert plan.outcome == PlanOutcome.PROPOSED
    req = plan.generation_requirement
    assert {n.need_id for n in plan_shot_references(directed).needs} == {VIEW_ID, PATH_ID}
    assert not reference_execution_gaps(req)
    assert "CONTINUOUS_MOTION_REFERENCE_UNSUPPORTED" in reference_execution_gaps(
        req, SimpleNamespace(media_capabilities=(), allowed_image_roles=("reference",)))
    assert len(camera_binding_issues(req, None)) == 2
    assert reference_prompt_issues(req, VIEW["purpose"])[0].endswith("path.purpose")
    assert not reference_prompt_issues(req, VIEW["purpose"] + PATH["purpose"])
    refs = {a.asset_id: a for a in req.asset_evidence}
    view = _duty(refs["plate"], purpose="camera", scope=VIEW["purpose"])
    path = _duty(refs["track"], purpose="camera", scope=PATH["purpose"])

    def recipe(*duties):
        return SimpleNamespace(expressions=(_reference_expression("camera", duties),))

    assert not camera_binding_issues(req, recipe(view, path))
    text = VIEW["purpose"] + PATH["purpose"]
    assert not compiled_reference_issues(req, None, text, recipe(view, path))
    assert compiled_reference_issues(req, None, text, recipe(view))[0].endswith("path.binding")
    for bad in ({"purpose": "motion"}, {"scope_text": VIEW["purpose"]}, {"asset_sha256": "0" * 64}):
        assert camera_binding_issues(req, recipe(view, path.model_copy(update=bad)))[0].endswith("path.binding")


def test_image_and_video_are_not_interchangeable():
    directed = intent(camera_references=[camera(view=VIEW, path=PATH)],
                      selections=[selected(VIEW_ID, "track"), selected(PATH_ID, "plate")])
    assert set(select_reference_inputs(directed, assets())[1]) == {
        f"MISSING_REFERENCE:{VIEW_ID}", f"MISSING_REFERENCE:{PATH_ID}"}


def test_subject_motion_is_independent_but_explicit_shared_guide_uses_one_asset():
    def directed(*selections):
        return intent(camera_references=[camera(path=PATH)], motion_reference_policy="required",
                      selections=selections)

    path, action = selected(PATH_ID, "track"), selected("auto:motion", "track")
    assert select_reference_inputs(directed(path), assets())[1] == ("MISSING_REFERENCE:auto:motion",)
    assert select_reference_inputs(directed(action), assets())[1] == (f"MISSING_REFERENCE:{PATH_ID}",)
    plan = VideoPlanner().plan(request_for(directed(path, action), assets=assets()))
    assert plan.outcome == PlanOutcome.PROPOSED
    assert len(plan.generation_requirement.asset_evidence) == 1
    assert plan.reference_plan["planned_model_inputs"][0]["need_ids"] == [PATH_ID, "auto:motion"]


@pytest.mark.parametrize("samples", [
    [pose(0), pose(0)], [pose(1), pose(.5)], [pose(-1)], [pose(float("nan"))],
    [pose(0, forward=[0, 0, 0])], [pose(0, up=[0, 1, 0])], [pose(0, y=float("inf"))],
    [pose(0, lens={"projection": "perspective", "focal_length_mm": -1})],
    [pose(0, lens={"projection": "orthographic", "focal_length_mm": 10})],
    [pose(0), pose(1, lens={"projection": "orthographic", "scale_m": 10})],
])
def test_invalid_optics_and_geometry_are_rejected(samples):
    with pytest.raises(ValidationError):
        intent(camera_references=[camera(poses=samples)])


def test_sampled_pan_and_translation_checked_against_independent_locks():
    pan = pose(1, forward=[1, 0, 0])
    for end, expected in [(pan, "ORIENTATION"), (pose(1, -5), "POSITION")]:
        directed = intent(camera_references=[camera(poses=[pose(0), end])]).model_copy(update={
            "camera_endpoint": CameraEndpoint(position_lock=True, orientation_lock=True)})
        result = VideoPlanner().plan(request_for(directed))
        assert result.outcome == PlanOutcome.BLOCKED
        assert result.reference_plan["camera_reference"]["conflicts"] == [f"CAMERA_{expected}_LOCK_CONFLICT:shot"]


def truck_intent(direction, samples):
    from tests.test_reference_authoring import MOVING

    return GenerationIntent.model_validate({
        "primary_camera_motion": {**MOVING, "movement_kind": f"truck_{direction}", "direction": direction},
        "reference_planning": {
            "events": [{"event_id": "reveal", "kind": "composition", "phase": "end",
                        "visual_state": "前景移开露出车尾", "purpose": "看清后轮位置"}],
            "camera_references": [camera(poses=samples)],
        },
    })


@pytest.mark.parametrize(("direction", "end"), [
    ("right", pose(1)),  # The foreground reveal alone does not move the camera.
    ("right", pose(1, forward=[1, 0, 0])),
    ("right", pose(1, y=-1)),
    ("right", pose(1, position_m=[0, -3, 1])),
    ("left", pose(1, position_m=[2, -3, 1])),
    ("left", pose(1, position_m=[1 - 1e-6, -3, 1])),
])
def test_structured_truck_blocks_contradictory_camera_samples(direction, end):
    directed = truck_intent(direction, [pose(0), end])
    conflict = "CAMERA_TRUCK_DIRECTION_CONFLICT:shot"
    assert select_reference_inputs(directed, ())[1] == (conflict,)
    assert reference_plan_report(directed)["camera_reference"]["conflicts"] == [conflict]


@pytest.mark.parametrize(("direction", "middle_y"), [("right", -4), ("left", -2)])
def test_truck_uses_the_initial_camera_right_axis_and_all_samples(direction, middle_y):
    # Looking along +X, local right is -Y. The middle pose also pans before returning home.
    directed = truck_intent(direction, [
        pose(0, forward=[1, 0, 0]), pose(.5, y=middle_y), pose(1, forward=[1, 0, 0]),
    ])
    assert not select_reference_inputs(directed, ())[1]
    report = reference_plan_report(directed)["camera_reference"]
    assert report["observations"][0]["sampled_motion"]["lateral_sides"] == [direction]
    assert report["output_camera_match"] == "NOT_EVALUATED"


@pytest.mark.parametrize("samples", [[], [pose(0)], [pose(.2), pose(1)], [pose(0), pose(.8)]])
def test_truck_without_full_reference_interval_is_not_evaluated(samples):
    directed = truck_intent("right", samples)
    assert not select_reference_inputs(directed, ())[1]
    measured = reference_plan_report(directed)["camera_reference"]["observations"][0]["sampled_motion"]
    assert measured == "NOT_EVALUATED" or measured["lateral_sides"] == "NOT_EVALUATED"


def test_bound_path_video_cannot_clear_a_fixed_reference_camera_conflict():
    data = truck_intent("right", [pose(0), pose(1)]).model_dump(mode="json")
    planning = data["reference_planning"]
    planning["camera_references"][0]["path"] = {"purpose": "向右横移", "control": "required"}
    planning["selections"] = [selected(PATH_ID, "track")]
    directed = GenerationIntent.model_validate(data)
    _, gaps, bindings = select_reference_inputs(directed, assets())
    assert bindings == ((PATH_ID, "track"),)
    assert gaps == ("CAMERA_TRUCK_DIRECTION_CONFLICT:shot",)


def test_legacy_camera_text_does_not_impose_a_structured_truck_constraint():
    directed = GenerationIntent.model_validate({
        "camera_intent": {"movement": "truck_right"},
        "reference_planning": {"camera_references": [camera(poses=[pose(0), pose(1)])]},
    })
    assert not select_reference_inputs(directed, ())[1]
    report = reference_plan_report(directed)["camera_reference"]
    assert "lateral_sides" not in report["observations"][0]["sampled_motion"]


def test_axis_crossing_through_middle_is_visible_and_forbid_blocks():
    directed = intent(camera_references=[camera(axis=AXIS, poses=[pose(0), pose(.5, 2), pose(1)])])
    row = reference_plan_report(directed)["camera_reference"]["observations"][0]
    assert row["sampled_axis_side"] == "crossing"
    assert not select_reference_inputs(directed, ())[1]
    prevent = directed.model_copy(update={"axis_continuity": AxisContinuity(crossing_policy="forbid")})
    assert select_reference_inputs(prevent, ())[1] == ("CAMERA_AXIS_CROSSING_FORBIDDEN:shot",)


def test_cut_requires_shared_coordinates_collinear_axis_and_measured_endpoints():
    def at(t, y, **axis):
        return ShotCameraReference.model_validate(camera(axis={**AXIS, **axis}, poses=[pose(t, y)]))
    before = at(1, -1)
    assert camera_cut(before, at(0, -1, end_m=[-1, 0])) == "same_side"
    assert camera_cut(before, at(0, 2)) == "crossing"
    assert camera_cut(before, at(0, 0)) == "on_axis"
    for other in (at(0, 2, space_id="unknown"), at(.5, 2), at(0, 2, end_m=[1, 1])):
        assert camera_cut(before, other) == "NOT_EVALUATED"
    with pytest.raises(ValidationError):
        at(0, 2, end_m=[0, 0])


def test_segment_camera_coverage_is_exact_ordered_and_preserves_native_multishot_limit():
    a = camera(segment_id="a", axis=AXIS, poses=[pose(1)])
    b = camera(segment_id="b", axis=AXIS, poses=[pose(0, 3)])
    with pytest.raises(ValidationError):
        intent(camera_references=[a])
    for invalid in ([b, a], [a, a], [a], [a, camera(segment_id="c")]):
        with pytest.raises(ValidationError):
            intent(structure="multi_shot", segment_ids=["a", "b"], camera_references=invalid)
    directed = intent(structure="multi_shot", segment_ids=["a", "b"], camera_references=[a, b])
    report = reference_plan_report(directed)
    assert [n["need_id"] for n in report["needs"]] == [VIEW_ID + ":a", VIEW_ID + ":b"]
    assert report["camera_reference"]["observations"][1]["cut_from_previous"] == "crossing"
    assert "MULTI_SHOT_NATIVE_CONTROL_UNDECLARED" in report["risks"]


def test_canvas_cut_checks_composition_order_never_skips_unmeasured_shot():
    from ai_video.canvas_preflight import canvas_reference_preflight

    def row(name, y):
        item = {"occurrence_id": name, "shot": {"shot_id": "shot-" + name, "intent": VIEW["purpose"]}}
        if y:
            item["generation"] = {"generation_intent": {
                "axis_continuity": {"crossing_policy": "forbid"},
                "reference_planning": {"camera_references": [
                    camera(axis=AXIS, poses=[pose(0, y), pose(1, y)])]}}}
        return item

    packet = {"source_snapshot_sha256": "b" * 64, "units": [
        {"occurrence_id": name, "source_text": name} for name in "abc"]}
    direction = {"project_id": "views", "shots": [row("a", 2), row("b", None), row("c", -2)],
                 "composition_order": ["c", "a", "b"]}
    report = canvas_reference_preflight(packet=packet, direction=direction, registry=SimpleNamespace(assets=()))
    first, second = report["camera_cuts"]
    assert first == {"from_shot": "shot-c", "to_shot": "shot-a", "sampled_axis": "crossing",
                     "incoming_policy": "forbid", "conflict": True}
    assert second["sampled_axis"] == "NOT_EVALUATED"
    assert report["production_acceptance"] == "NOT_EVALUATED"


def test_path_requires_a_visible_composition_event_and_independent_subject_duty():
    from ai_video.production.reference_authoring import reference_authoring_issues
    from tests.test_reference_authoring import REVEAL

    directed = intent(camera_references=[camera(path=PATH)], motion_reference_policy="required",
                      selections=[selected(PATH_ID, "track"), selected("auto:motion", "track")])
    assert reference_authoring_issues(directed, ecommerce=True) == (
        "generation_intent.reference_planning.events[composition]",)
    assert not reference_authoring_issues(intent(camera_references=[camera(path=PATH)],
                                                 events=[REVEAL]), ecommerce=True)
    req = VideoPlanner().plan(request_for(directed, assets=assets())).generation_requirement
    track = req.asset_evidence[0]
    camera_duty = _duty(track, purpose="camera", scope=PATH["purpose"])
    motion = _duty(track, purpose="motion", scope="车轮同步制动")

    def recipe(*duties):
        return SimpleNamespace(expressions=(_reference_expression("controls", duties),))

    assert camera_binding_issues(req, recipe(camera_duty))[0].endswith("auto:motion")
    assert not camera_binding_issues(req, recipe(camera_duty, motion))


def test_pure_camera_path_with_blocking_retains_previs_advice_without_extra_video():
    directed = intent(facets=["complex_camera", "spatial_precision"], camera_references=[
        camera(path={"purpose": PATH["purpose"], "control": "preferred"})])
    plan = plan_shot_references(directed)
    assert plan.whitebox_decision == "reuse_motion_first"
    assert [n.need_id for n in plan.needs if n.mechanism == "reference_video"] == [PATH_ID]
    assert not select_reference_inputs(directed, assets())[0]


def test_view_survives_canonical_project_loading_and_feedback(tmp_path):
    from ai_video.canvas_planning import canvas_feedback_context
    from tests.test_production_generation_decision import setup_decision
    from tests.test_reference_planning_integration import load_canvas

    authored = {"camera_references": [camera(poses=[pose(0)])]}
    loaded, row, _ = load_canvas(tmp_path, authored)
    current = canvas_feedback_context(loaded=loaded, row=row, policy=setup_decision()["policy"])
    plan = VideoPlanner().plan(current["planning_request"])
    assert plan.outcome == PlanOutcome.PROPOSED
    assert plan.reference_plan["camera_reference"]["observations"][0]["start_pose"]["lens"]["focal_length_mm"] == 55


def test_undeclared_camera_review_is_visible_without_changing_legacy_selection():
    directed = intent(facets=["complex_camera"])
    report = reference_plan_report(directed)
    assert report["camera_reference"]["review"] == ["view", "path"]
    assert report["camera_reference"]["status"] == "not_declared"
    assert not select_reference_inputs(directed, assets())[0]
    assert [n["need_id"] for n in report["needs"]] == ["auto:motion"]


def test_locked_camera_with_rotating_source_is_rejected_even_without_endpoint_flags():
    from tests.test_reference_authoring import LOCKED

    directed = GenerationIntent.model_validate({"primary_camera_motion": LOCKED, "reference_planning": {
        "camera_references": [camera(poses=[pose(0), pose(1, forward=[1, 0, 0])])]}})
    assert select_reference_inputs(directed, ())[1] == ("CAMERA_ORIENTATION_LOCK_CONFLICT:shot",)


def test_jimeng_compiler_binds_camera_path_and_rejects_action_substitution(monkeypatch):
    from tests import test_jimeng_causal_compilation as fixture
    from tests.reference_authoring_fixture import fixture_reference_planning

    # Inject authored input before the fixture seals its projection. No provider IO.
    original = fixture._complete_intent()
    scope = "白模素材asset-whitebox只引导抓握动作和运镜，不继承外观与材质。"
    planning = fixture_reference_planning(intent=original, camera_references=[camera(
        view={"purpose": original.camera_endpoint.start_framing},
        path={"purpose": scope, "control": "required"})],
        selections=[selected(PATH_ID, "asset-whitebox")])
    monkeypatch.setattr(fixture, "_complete_intent",
                        lambda: original.model_copy(update={"reference_planning": planning}))
    provider, bound, requirement = fixture._causal_reference(monkeypatch, video=True)
    camera_bound, _ = fixture._with_reference_duty(bound, requirement, purpose="camera", asset_index=1)
    action_bound, _ = fixture._with_reference_duty(bound, requirement, purpose="motion", asset_index=1)
    compiled = provider.compile_request(camera_bound, requirement)
    assert compiled.outcome == "compiled", compiled
    assert scope in compiled.request.prompt_text
    assert len(compiled.request.media_bindings) == 1
    assert compiled.request.media_bindings[0].asset_id == "asset-whitebox"
    assert provider.compile_request(action_bound, requirement).outcome == "unsupported"
    assert provider._transport.uploads == []


def test_subject_cut_continuity_detects_facing_flip_and_missing_space():
    from ai_video.production.reference_authoring import reference_authoring_issues
    from ai_video.production.shot_camera_reference import subject_cut_continuity

    def subj(forward, t_values):
        return [{
            "anchor_id": "father",
            "poses": [{
                "progress": t,
                "center_m": [1, 0, 1],
                "forward": forward,
                "up": [0, 0, 1],
                "half_extents_m": [0.2, 0.25, 0.85],
            } for t in t_values],
        }]

    a = ShotCameraReference.model_validate(
        camera(segment_id="a", axis=AXIS, poses=[pose(0), pose(1)], subjects=subj([1, 0, 0], [0, 1]))
    )
    flipped = ShotCameraReference.model_validate(
        camera(segment_id="b", axis=AXIS, poses=[pose(0), pose(1)], subjects=subj([-1, 0, 0], [0, 1]))
    )
    turned_90 = ShotCameraReference.model_validate(
        camera(segment_id="b", axis=AXIS, poses=[pose(0), pose(1)], subjects=subj([0, 1, 0], [0, 1]))
    )
    other_space = ShotCameraReference.model_validate(
        camera(
            segment_id="b",
            axis={**AXIS, "space_id": "other"},
            poses=[pose(0), pose(1)],
            subjects=subj([1, 0, 0], [0, 1]),
        )
    )
    missing_endpoint = ShotCameraReference.model_validate(
        camera(segment_id="b", axis=AXIS, poses=[pose(0.5)], subjects=subj([1, 0, 0], [0.5]))
    )

    flip_report = subject_cut_continuity(a, flipped)
    assert flip_report["father"]["status"] == "facing_flip"
    assert flip_report["father"]["facing_delta_deg"] == 180.0
    assert subject_cut_continuity(a, turned_90)["father"]["status"] == "consistent"
    assert subject_cut_continuity(a, turned_90)["father"]["facing_delta_deg"] == 90.0
    assert subject_cut_continuity(a, other_space)["father"]["status"] == "NOT_EVALUATED"
    assert subject_cut_continuity(a, missing_endpoint)["father"]["status"] == "NOT_EVALUATED"
    with pytest.raises(ValueError, match="max_facing_delta_deg"):
        subject_cut_continuity(a, flipped, max_facing_delta_deg=0)

    father_anchor = [{"anchor_id": "father", "role": "identity", "owner_id": "father", "purpose": "父亲身份与朝向"}]
    directed_flip = intent(
        structure="multi_shot",
        segment_ids=["a", "b"],
        anchors=father_anchor,
        camera_references=[a.model_dump(mode="json"), flipped.model_dump(mode="json")],
    )
    assert "SUBJECT_FACING_FLIP:b:father" in select_reference_inputs(directed_flip, ())[1]
    assert any(
        "SUBJECT_FACING_FLIP:b:father" in issue
        for issue in reference_authoring_issues(directed_flip, ecommerce=True)
    )
    directed_unknown = intent(
        structure="multi_shot",
        segment_ids=["a", "b"],
        anchors=father_anchor,
        camera_references=[a.model_dump(mode="json"), other_space.model_dump(mode="json")],
    )
    assert "SUBJECT_CUT_NOT_EVALUATED:b:father" in select_reference_inputs(directed_unknown, ())[1]

    no_axis_a = ShotCameraReference.model_validate(
        camera(segment_id="a", poses=[pose(0), pose(1)], subjects=subj([1, 0, 0], [0, 1]))
    )
    no_axis_b = ShotCameraReference.model_validate(
        camera(segment_id="b", poses=[pose(0), pose(1)], subjects=subj([1, 0, 0], [0, 1]))
    )
    no_axis_forbid = intent(
        structure="multi_shot",
        segment_ids=["a", "b"],
        anchors=father_anchor,
        camera_references=[no_axis_a.model_dump(mode="json"), no_axis_b.model_dump(mode="json")],
    ).model_copy(update={"axis_continuity": AxisContinuity(crossing_policy="forbid")})
    assert "SUBJECT_CUT_NOT_EVALUATED:b:father" in select_reference_inputs(no_axis_forbid, ())[1]

    jumped = ShotCameraReference.model_validate(
        camera(
            segment_id="b",
            axis=AXIS,
            poses=[pose(0), pose(1)],
            subjects=[{
                "anchor_id": "father",
                "poses": [{
                    "progress": t,
                    "center_m": [3.5, 0, 1],
                    "forward": [1, 0, 0],
                    "up": [0, 0, 1],
                    "half_extents_m": [0.2, 0.25, 0.85],
                } for t in (0, 1)],
            }],
        )
    )
    jump_report = subject_cut_continuity(a, jumped)
    assert jump_report["father"]["status"] == "position_jump"
    assert jump_report["father"]["position_jump"] is True
    directed_jump = intent(
        structure="multi_shot",
        segment_ids=["a", "b"],
        anchors=father_anchor,
        camera_references=[a.model_dump(mode="json"), jumped.model_dump(mode="json")],
    )
    assert "SUBJECT_POSITION_JUMP:b:father" in select_reference_inputs(directed_jump, ())[1]
    with pytest.raises(ValueError, match="max_position_delta_m"):
        subject_cut_continuity(a, jumped, max_position_delta_m=-0.1)
