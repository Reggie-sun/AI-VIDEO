"""Coverage from synchronized camera/subject data through real planning and compiler checks."""

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from ai_video.planning import AssetRole, PlanOutcome, VideoPlanner
from ai_video.production.reference_planning import reference_plan_report
from ai_video.production.reference_strategy import (
    compiled_reference_issues,
    reference_execution_gaps,
    select_reference_inputs,
)
from ai_video.production.video_requirement import GenerationIntent
from scripts.blender_camera_samples import read_samples
from tests.fixtures.planning_factory import make_available_asset, make_scene
from tests.test_generation_input_control import _duty, _reference_expression
from tests.test_reference_planning import intent, request_for
from tests.test_shot_camera_reference import camera, pose, selected

BODY = {"anchor_id": "body", "role": "product_object", "purpose": "车头和右侧涂装"}
TAIL = {"anchor_id": "tail", "role": "product_object", "purpose": "后门编号和铰链"}


def box(t, **changes):
    return {
        "progress": t,
        "center_m": [0, 0, 1],
        "forward": [1, 0, 0],
        "up": [0, 0, 1],
        "half_extents_m": [1, 0.5, 1],
        **changes,
    }


def orbit(*xs, **changes):
    samples = [
        pose(i / max(1, len(xs) - 1), position_m=[x, -4, 1]) for i, x in enumerate(xs)
    ]
    track = {"anchor_id": "body", "poses": [box(p["progress"]) for p in samples]}
    return camera(**{"poses": samples, "subjects": [track], **changes})


def tag(need, name, digest, *faces, subject="body"):
    return {
        **selected(need, name),
        "subject_view": {
            "subject_anchor_id": subject,
            "asset_sha256": digest,
            "faces": list(faces),
        },
    }


def plate(name, digest):
    scene = make_scene()
    return make_available_asset(
        role=AssetRole.SCENE_REFERENCE,
        asset_id=name,
        asset_sha256=digest,
        canonical_owner_id=scene.scene_id,
        canonical_owner_content_hash=scene.content_hash,
    )


def study(cam, *, rear=False, **overrides):
    anchors = [BODY]
    images = [tag("body", "a", "1" * 64, "front", "right")]
    if rear:
        anchors.append(TAIL)
        images.append(tag("tail", "b", "2" * 64, "rear", "right"))
    return intent(
        **{
            "camera_references": [cam],
            "anchors": anchors,
            "selections": images,
            **overrides,
        }
    )


def coverage(report, segment=0):
    return report["camera_reference"]["observations"][segment]["subject_view_coverage"][
        0
    ]


def test_rear_visible_only_halfway_blocks_even_if_unselected_image_exists():
    directed = study(orbit(3, -3, 3))
    report = reference_plan_report(directed)
    row = coverage(report)
    assert row["missing_faces"] == ["rear"]
    assert row["suggested_views"] == [{"face": "rear", "progress": 0.5}]
    assert row["exposure"]["rear"] == {
        "first_progress": 0.5,
        "last_progress": 0.5,
        "best_progress": 0.5,
        "sample_count": 1,
    }
    assert row["basis"] == "declarations"
    plan = VideoPlanner().plan(
        request_for(directed, assets=[plate("a", "1" * 64), plate("b", "2" * 64)])
    )
    assert plan.outcome == PlanOutcome.BLOCKED
    assert (
        "MISSING_SUBJECT_VIEW:shot:body:rear" in plan.reference_plan["execution_gaps"]
    )
    assert coverage(plan.reference_plan)["basis"] == "selected_bytes"
    assert len(plan.reference_plan["planned_model_inputs"]) == 1
    assert plan.reference_plan["image_preparation"]["missing_subject_views"] == [
        {"segment_id": None, "anchor_id": "body", "face": "rear", "progress": 0.5}
    ]


def test_second_anchor_fixes_only_the_correct_shot_and_requires_compiled_appearance_duty():
    directed = study(orbit(3, -3), rear=True)
    plan = VideoPlanner().plan(
        request_for(directed, assets=[plate("a", "1" * 64), plate("b", "2" * 64)])
    )
    assert plan.outcome == PlanOutcome.PROPOSED
    req = plan.generation_requirement
    assert coverage(plan.reference_plan)["status"] == "covered"
    assert not reference_execution_gaps(req)
    assert GenerationIntent.model_validate_json(directed.model_dump_json()) == directed
    main, rear = (
        _duty(a, purpose="appearance", scope=s["purpose"])
        for a, s in zip(req.asset_evidence, (BODY, TAIL), strict=True)
    )

    def issues(*duties):
        recipe = SimpleNamespace(
            expressions=(_reference_expression("appearance", duties),)
        )
        prompt = BODY["purpose"] + TAIL["purpose"] + orbit(3)["view"]["purpose"]
        return compiled_reference_issues(req, None, prompt, recipe)

    assert not issues(main, rear)
    assert issues(main)[0].endswith("subject_view.binding")
    for update in [
        {"asset_sha256": "3" * 64},
        {"purpose": "whitebox"},
        {"scope_text": "背景"},
    ]:
        assert issues(main, rear.model_copy(update=update))


@pytest.mark.parametrize(
    "other",
    [
        (),
        (plate("b", "9" * 64),),
        (
            make_available_asset(
                role=AssetRole.EXISTING_VIDEO,
                asset_id="b",
                asset_sha256="2" * 64,
                mime_type="video/mp4",
            ),
        ),
    ],
)
def test_unresolved_changed_or_video_bytes_cannot_fill_the_back(other):
    directed = study(orbit(3, -3), rear=True)
    _, gaps, _ = select_reference_inputs(directed, (plate("a", "1" * 64), *other))
    assert "SUBJECT_VIEW_UNBOUND:shot:body:tail" in gaps
    assert "MISSING_SUBJECT_VIEW:shot:body:rear" in gaps


def test_subject_motion_changes_exposure_even_when_camera_is_locked():
    cam = orbit(3, 3, 3)
    samples = cam["subjects"][0]["poses"]
    samples[1]["center_m"] = [5, 0, 1]
    samples[2]["forward"] = [-1, 0, 0]
    row = coverage(reference_plan_report(study(cam)))
    assert row["missing_faces"] == ["left", "rear"]
    assert row["exposure"]["rear"]["first_progress"] == 0.5
    assert row["exposure"]["left"]["first_progress"] == 1


def test_parallel_view_uses_ray_and_perspective_uses_plane_not_center():
    cam = orbit(1, -0.9)
    assert set(coverage(reference_plan_report(study(cam)))["exposure"]) == {"right"}
    cam = orbit(3, -3)
    for sample in cam["poses"]:
        sample["lens"] = {"projection": "orthographic", "scale_m": 12}
    assert set(coverage(reference_plan_report(study(cam)))["exposure"]) == {"right"}
    cam["poses"][1]["forward"] = [0.6, 0.8, 0]
    assert coverage(reference_plan_report(study(cam)))["missing_faces"] == ["rear"]


def test_overhead_and_low_angle_are_separate_faces():
    cam = orbit(0, 0)
    for i, height in enumerate([4, -1]):
        cam["poses"][i]["position_m"][2] = height
    assert coverage(reference_plan_report(study(cam)))["missing_faces"] == [
        "bottom",
        "top",
    ]


def test_segment_and_subject_are_isolated():
    first, second = orbit(3, segment_id="a"), orbit(-3, segment_id="b")
    second["subjects"].append({"anchor_id": "other", "poses": [box(0)]})
    report = reference_plan_report(
        study(
            first,
            rear=True,
            structure="multi_shot",
            segment_ids=["a", "b"],
            camera_references=[first, second],
            anchors=[BODY, TAIL, dict(BODY, anchor_id="other")],
        )
    )
    assert coverage(report)["status"] == "covered"
    assert coverage(report, 1)["status"] == "covered"
    assert report["camera_reference"]["conflicts"] == [
        "MISSING_SUBJECT_VIEW:b:other:rear",
        "MISSING_SUBJECT_VIEW:b:other:right",
    ]


@pytest.mark.parametrize(
    "cam",
    [
        orbit(),
        orbit(3, path={"purpose": "经过车侧"}),
        orbit(
            0,
            subjects=[{"anchor_id": "body", "poses": [box(0, center_m=[0, -4.1, 1])]}],
        ),
        orbit(
            0,
            subjects=[{"anchor_id": "body", "poses": [box(0, center_m=[0, -3.9, 1])]}],
        ),
    ],
)
def test_missing_incomplete_behind_or_inside_never_counts_as_covered(cam):
    directed = study(cam)
    assert coverage(reference_plan_report(directed))["status"] == "NOT_EVALUATED"
    assert (
        "SUBJECT_VIEW_NOT_EVALUATED:shot:body"
        in select_reference_inputs(directed, [plate("a", "1" * 64)])[1]
    )


@pytest.mark.parametrize(
    "change",
    [
        {"progress": 0.3},
        {"forward": [0, 0, 1]},
        {"up": [0, 0, 0.4]},
        {"half_extents_m": [1, 1, 0]},
        {"center_m": [0, 1, float("nan")]},
    ],
)
def test_subject_samples_fail_closed(change):
    cam = orbit(3, -3)
    cam["subjects"][0]["poses"][0].update(change)
    with pytest.raises(ValidationError):
        study(cam)


def test_unmeasured_old_inputs_keep_serialization_and_are_never_certified():
    original = study(camera(), selections=[selected("body", "a")])
    obj = original.model_dump(mode="json")["reference_planning"]
    assert obj["selections"] == [selected("body", "a")]
    assert obj["camera_references"][0].keys() == {
        "view",
        "path",
        "segment_id",
        "poses",
        "axis",
    }
    report = reference_plan_report(original)["camera_reference"]
    assert report["observations"][0]["subject_view_coverage"] == "NOT_EVALUATED"
    assert not report["conflicts"]


@pytest.mark.parametrize(
    "bad",
    [
        tag("tail", "b", "1" * 64, "rear"),
        tag("tail", "b", "2" * 64, "rear", "rear"),
        tag("tail", "b", "2" * 64, "other"),
        tag("tail", "b", "x", "rear"),
        tag("auto:motion", "b", "2" * 64, "rear"),
        tag("tail", "b", "2" * 64, "rear", subject="other"),
    ],
)
def test_reject_untrusted_face_annotations(bad):
    with pytest.raises(ValidationError):
        study(
            orbit(3), rear=True, selections=[tag("body", "a", "1" * 64, "front"), bad]
        )


def test_scene_or_distinct_identity_cannot_supply_another_subject():
    for role, owner in [("scene_environment", "room"), ("identity", "bob")]:
        with pytest.raises(ValidationError):
            study(
                orbit(3),
                rear=True,
                anchors=[
                    dict(BODY, role="identity", owner_id="alice"),
                    dict(TAIL, role=role, owner_id=owner),
                ],
            )


def test_blender_requires_explicit_distinct_axes():
    for obj, front in [(None, "-X"), ("body", "-Z")]:
        with pytest.raises(ValueError, match="axes"):
            read_samples(None, None, [1], obj, subject_front=front)


def test_suggests_an_informative_view_after_first_reveal_and_flags_authoring():
    from ai_video.production.reference_authoring import reference_authoring_issues

    cam = orbit(3, -1.1, -4)
    directed = study(cam)
    row = coverage(reference_plan_report(directed))
    assert row["exposure"]["rear"]["first_progress"] == 0.5
    assert row["suggested_views"] == [{"face": "rear", "progress": 1}]
    assert any(
        "MISSING_SUBJECT_VIEW" in path for path in reference_authoring_issues(directed)
    )
    assert not any(
        "SUBJECT_VIEW" in path
        for path in reference_authoring_issues(study(cam, rear=True))
    )


def test_canvas_checks_the_actual_registered_shot_images_not_just_the_tags():
    from ai_video.canvas_preflight import canvas_reference_preflight

    directed = study(orbit(3, -3), rear=True)
    packet = {
        "source_snapshot_sha256": "b" * 64,
        "units": [{"occurrence_id": "a", "source_text": "绕拍"}],
    }
    generation = {"generation_intent": directed.model_dump(mode="json")}
    row = {
        "occurrence_id": "a",
        "shot": {"shot_id": "shot-a", "intent": "绕拍"},
        "generation": generation,
    }
    result = canvas_reference_preflight(
        packet=packet,
        direction={"project_id": "views", "shots": [row]},
        registry=SimpleNamespace(assets=()),
    )
    obs = coverage(result["shots"][0]["reference_planning"])
    assert obs["status"] == "incomplete"
    assert obs["rejected_need_ids"] == ["body", "tail"]
    assert result["production_acceptance"] == "NOT_EVALUATED"


@pytest.mark.parametrize("movement", ["camera", "subject"])
def test_legacy_motion_text_or_required_motion_cannot_use_a_single_sample(movement):
    from ai_video.production.video_requirement import CameraIntent

    directed = study(orbit(3))
    if movement == "camera":
        directed = directed.model_copy(
            update={"camera_intent": CameraIntent(movement="绕到后方")}
        )
    else:
        directed = study(orbit(3), motion_reference_policy="required")
    assert (
        coverage(reference_plan_report(directed))["unmeasured_reason"]
        == "incomplete_path"
    )


def test_single_multiview_sheet_covers_the_entire_track_without_extra_uploads():
    directed = study(
        orbit(3, -3),
        selections=[tag("body", "sheet", "1" * 64, "front", "right", "rear")],
    )
    assets = [plate("sheet", "1" * 64)]
    plan = VideoPlanner().plan(request_for(directed, assets=assets))
    assert plan.outcome == PlanOutcome.PROPOSED
    assert len(plan.reference_plan["planned_model_inputs"]) == 1
    assert plan.reference_plan["image_preparation"]["missing_subject_views"] == []
