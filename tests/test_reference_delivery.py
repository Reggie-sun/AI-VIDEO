"""A compiled binding, its expressed use and a successful delivery are separate evidence."""

import pytest

from ai_video.production.reference_delivery import reference_delivery_report
from ai_video.production.video_reference_controls import (
    prepared_generation_report,
    video_reference_control_report,
)
from tests.test_reference_planning_integration import motion_preparer


@pytest.mark.parametrize("supported", [True, False])
def test_prepare_uses_only_compiled_video_evidence(supported):
    orchestrator, limits, provider, _ = motion_preparer(supports_video=supported)
    prepared = orchestrator.prepare(limits=limits)
    control = prepared_generation_report(prepared)["reference_control"]
    delivery = control["reference_delivery"]
    motion, = delivery["motion_references"]
    binding, = delivery["bindings"]
    assert binding["asset_id"] == "motion"
    assert binding["need_ids"] == [motion["need_id"]] == ["auto:motion"]
    assert motion["duty"] == "unspecified_motion"
    if supported:
        assert delivery["binding_status"] == "MATCHED"
        assert motion["binding_status"] == "VIDEO_BOUND"
        assert motion["actual_index"] == binding["actual_index"] == 0
        assert binding["actual_sha256"] == prepared.resolved_request.media_bindings[0].asset_sha256
        assert binding["actual_role"] == "reference_video"
    else:
        assert motion["actual_index"] is binding["actual_index"] is None
        assert delivery["binding_status"] == motion["binding_status"] == "NOT_EVALUATED"
    assert delivery["scope"] == "COMPILED_REQUEST_ONLY"
    assert delivery["submission"] == delivery["actual_quality"] == "NOT_EVALUATED"
    assert provider.call_counts.submit == provider.call_counts.fetch == 0


@pytest.mark.parametrize("shared", [False, True])
def test_jimeng_camera_uses_the_exact_video_and_author_scope(monkeypatch, shared):
    from ai_video.production.generation_recipe import GenerationRecipe, SeedPolicy
    from tests import test_jimeng_causal_compilation as fixture
    from tests.reference_authoring_fixture import fixture_reference_planning
    from tests.test_generation_input_control import _duty, _reference_expression, _sealed_acceptance
    from tests.test_shot_camera_reference import PATH_ID, camera, selected

    original = fixture._complete_intent()
    scope = "摄影机沿桌边移动，露出手部。"
    selections = [selected(PATH_ID, "asset-whitebox")]
    if shared:
        selections.append(selected("auto:motion", "asset-whitebox"))
    planning = fixture_reference_planning(intent=original, facets=["high_speed"],
        camera_references=[camera(view={"purpose": original.camera_endpoint.start_framing},
            path={"purpose": scope, "control": "required"})],
        selections=selections)
    monkeypatch.setattr(fixture, "_complete_intent",
                        lambda: original.model_copy(update={"reference_planning": planning}))
    provider, bound, requirement = fixture._causal_reference(monkeypatch, video=True)
    asset = requirement.asset_evidence[1]
    rules = [_reference_expression("camera-track", [_duty(asset, purpose="camera", scope=scope)])]
    if shared:
        rules.append(_reference_expression("hand-action", [_duty(asset, purpose="motion", scope="握紧再松手。")]))
    acceptance = _sealed_acceptance(rules)
    recipe = GenerationRecipe(seed=SeedPolicy(kind="uncontrolled"),
        profile_sha256=bound.provider_profile.profile_sha256, compiler_hash=bound.compiler_contract.compiler_hash,
        requirement_hash=requirement.requirement_hash, rubric_hash=acceptance.profile_content_hash,
        acceptance_policy=acceptance, expressions=tuple(rules))
    bound = type(bound).create(**{name: getattr(bound, name) for name in type(bound).model_fields
        if name not in {"provider_bound_request_hash", "generation_recipe"}}, generation_recipe=recipe)
    compiled = provider.compile_request(bound, requirement)
    assert compiled.outcome == "compiled"
    control = video_reference_control_report(request=provider.resolve(compiled.request),
        requirement=requirement, expressions=bound.generation_recipe.expressions)
    delivery = control["reference_delivery"]
    camera_path, subject = delivery["motion_references"]
    assert (camera_path["duty"], camera_path["binding_status"]) == ("camera_motion", "VIDEO_BOUND")
    assert camera_path["expressed_requirement_ids"] == ["camera-track"]
    assert control["references"][camera_path["actual_index"]]["native_path"] == "materials[1]"
    assert len(compiled.request.media_bindings) == 1
    assert subject["duty"] == "subject_motion"
    if shared:
        assert subject["binding_status"] == "VIDEO_BOUND"
        assert subject["actual_index"] == camera_path["actual_index"]
        assert subject["expressed_requirement_ids"] == ["hand-action"]
    else:
        assert subject["binding_status"] == "UNBOUND"
        assert not subject["expressed_requirement_ids"]
    assert provider._transport.uploads == []


@pytest.mark.parametrize("roles", [("first_frame",), ("first_frame", "last_frame")])
def test_jimeng_endpoint_roles_use_material_indices_without_reference_markers(roles):
    from ai_video.production.jimeng import JimengVideoProvider
    from ai_video.production.video import VideoGenerationMode, VideoImageReferenceBinding
    from tests.test_jimeng_shot_modes import _profile
    from tests.test_production_minimax_h3 import _request

    profile = _profile("seedance_2.6_flash", "first_frame" if len(roles) == 1 else "first_last_frame")
    provider = JimengVideoProvider(profile=profile, transport=None, committer=None, reference_resolver=None)
    images = tuple(VideoImageReferenceBinding(role=role, asset_id=role, asset_sha256="b" * 64,
        size_bytes=1024, mime_type="image/png", width=720, height=1280) for role in roles)
    request = _request(provider_name="jimeng", provider_kind="jimeng", model_id=profile.model_id,
        provider_profile=profile.pointer(), mode=VideoGenerationMode.IMAGE_TO_VIDEO,
        image_bindings=images, output_requirement=profile.output())
    control = video_reference_control_report(request=provider.resolve(request))
    assert [ref["native_role"] for ref in control["references"]] == list(roles)
    assert [ref["native_path"] for ref in control["references"]] == [
        f"materials[{i}]" for i in range(len(roles))]
    assert all("markers" not in ref for ref in control["references"])
    assert control["reference_delivery"]["binding_status"] == "NOT_EVALUATED"  # no plan


@pytest.fixture
def projection():
    orchestrator, limits, _, _ = motion_preparer()
    control = prepared_generation_report(orchestrator.prepare(limits=limits))["reference_control"]
    return control["reference_planning"]


@pytest.mark.parametrize("mutation,change", [
    ({"asset_sha256": "f" * 64}, "sha256"),
    ({"role": "first_frame", "kind": "image", "mime_type": "image/png"}, "role"),
    ({"kind": "audio"}, "kind"),
    ({"mime_type": "video/quicktime"}, "mime_type"),
])
def test_binding_drift_cannot_count_as_a_motion_reference(projection, mutation, change):
    projection["actual_model_inputs"][0].update(mutation)
    report = reference_delivery_report(projection)
    assert report["binding_status"] == "MISMATCH"
    assert change in report["bindings"][0]["changes"]
    assert report["motion_references"][0]["binding_status"] == "UNBOUND"


def test_same_sha_other_id_preserves_missing_and_unplanned_rows(projection):
    projection["actual_model_inputs"][0]["asset_id"] = "alias"
    report = reference_delivery_report(projection)
    assert [(r["asset_id"], r["status"]) for r in report["bindings"]] == [
        ("motion", "MISSING"), ("alias", "UNPLANNED")]
    assert report["motion_references"][0]["binding_status"] == "UNBOUND"


def test_duplicate_actual_binding_is_ambiguous_instead_of_double_credit(projection):
    projection["actual_model_inputs"] *= 2
    report = reference_delivery_report(projection)
    assert report["binding_status"] == "MISMATCH"
    assert report["bindings"][0]["status"] == "AMBIGUOUS"
    assert report["motion_references"][0]["actual_index"] is None


def test_audio_video_reordering_is_visible_without_changing_the_binding(projection):
    projection["planned_model_inputs"].append(dict(asset_id="voice", sha256="b" * 64,
        mime_type="audio/wav", native_role="reference_audio", need_ids=[]))
    projection["actual_model_inputs"].insert(0, dict(asset_id="voice", asset_sha256="b" * 64,
        mime_type="audio/wav", role="reference_audio", kind="audio"))
    report = reference_delivery_report(projection)
    assert report["binding_status"] == "REORDERED"
    assert [r["actual_index"] for r in report["bindings"]] == [1, 0]
    assert all(r["changes"] == ["order"] for r in report["bindings"])
    assert report["motion_references"][0]["actual_index"] == 1


def test_text_and_review_only_paths_never_claim_video_guidance():
    from ai_video.production.reference_planning import reference_plan_report
    from tests.test_reference_planning import intent
    from tests.test_shot_camera_reference import camera

    plan = reference_plan_report(intent(facets=["high_speed"], camera_references=[camera(
        path={"purpose": "只审看摄影轨迹", "control": "review_only"})]))
    plan.update(planned_model_inputs=[], actual_model_inputs=[])
    report = reference_delivery_report(plan)
    assert report["binding_status"] == "NO_MEDIA"
    assert [row["binding_status"] for row in report["motion_references"]] == ["REVIEW_ONLY", "UNBOUND"]
