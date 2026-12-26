"""An unapproved, offline Canvas draft must stop before an executable binding."""

from hashlib import sha256
from unittest.mock import Mock

import pytest

from ai_video.canvas_production import CanvasProductionService
from ai_video.errors import AiVideoError, ErrorCode
from ai_video.production.domain_acceptance import GenerationEvaluationAuthority
from ai_video.production.generation_decision import DecisionPolicy, ExecutionLimits
from ai_video.production.generation_execution import GenerationDecisionExecutionBinding
from ai_video.production.generation_recipe import RequirementExpression
from ai_video.production.hashing import canonical_sha256, seal_artifact
from ai_video.production.jimeng_contracts import JimengProfile
from ai_video.production.project import load_production_project
from ai_video.production.shot_router import RouterPolicyIdentity, VideoRoutingPolicy
from ai_video.production.video_reference_controls import prepared_generation_report
from ai_video.production.video_requirement import GenerationIntent
from production_project_factory import _p7_png
from scripts.canvas_sequence_packet import build_sequence_packet
from scripts.jimeng_feedback_driver import DriverConfiguration, create_runtime
from test_canvas_authoring import direction
from test_generation_input_control import _sealed_acceptance
from test_production_requirement_allocation import _qa_policy
from tests.reference_authoring_fixture import fixture_director_coverage, fixture_director_coverage_binding


ASSETS = {"bridge": "桥面", "lamp": "路灯", "road": "道路", "sky": "夜空"}
TEXT = "路灯依次点亮。桥面{{image:0}}，路灯{{image:1}}，道路{{image:2}}，夜空{{image:03}}。"


def _draft_qa(intent):
    path = "generation_intent.subject_action.progression"
    rule = RequirementExpression(
        requirement_id="light-change", level="acceptance", stage="raw_generation",
        dimension="input_expression", observable="路灯依次点亮", tolerance="exact",
        measurement="compare the authored text", proof="technical", production_owner="qa_acceptance",
        intent_paths=(path,), native_text=(TEXT,), native_text_mapping={
            "intent_sha256": canonical_sha256(intent.model_dump(mode="json")),
            "bindings": [{"intent_path": path, "fragment_indices": [0]}],
        })
    policy = _qa_policy(domain=_sealed_acceptance((rule,)))
    evaluator = GenerationEvaluationAuthority(evaluator=policy.semantic_authorities[0], proof="technical")
    return seal_artifact(policy.model_copy(update={"generation_evaluation_authorities": (evaluator,)}))


def _packet():
    draft = {"contentSettings": {"durationSeconds": 4, "resolution": "720p"},
             "parts": [{"type": "text", "text": TEXT}],
             "references": [{"nodeId": name, "slotId": name, "role": "reference"} for name in ASSETS]}
    nodes = [{"id": name, "type": "image", "data": {"resourceId": name}} for name in ASSETS]
    nodes.append({"id": "a", "type": "video", "data": {"generationDraft": draft}})
    edges = [{"id": name, "source": name, "target": "a", "type": "reference"} for name in ASSETS]
    return build_sequence_packet({"nodes": nodes, "edges": edges}, {"node_ids": ["a"]})


def _draft(tmp_path, *, purpose="qualification", strict=False):
    data = direction()
    data["shots"] = data["shots"][:1]
    data["storyboard"]["beats"][0]["shot_ids"] = ["one"]
    selections = []
    for index, name in enumerate(ASSETS):
        path = tmp_path / f"{name}.png"
        path.write_bytes(_p7_png(320, 320, rgba=bytes((index, 32, 64, 255))))
        selections.append({"node_id": name, "resource_id": name, "path": path,
                           "asset_id": name, "usage_license": "fixture-only"})
    data["director_coverages"] = [fixture_director_coverage()]
    data["delivery_profile"] = {"width": 1280, "height": 720, "fps": 24}
    data["scenes"][0]["visual_reference_asset_ids"] = list(ASSETS)
    row = data["shots"][0]
    if strict:
        row["preview_contract"] = "user-preview-approval/2"
    row["shot"].update(intent=TEXT, duration_policy={"mode": "fixed", "seconds": 4})
    intent = GenerationIntent.model_validate({
        "subject_action": {"progression": "路灯依次点亮"},
        "reference_planning": {
            "director_coverage": fixture_director_coverage_binding(),
            "anchors": [{"anchor_id": name, "role": "scene_environment", "purpose": ASSETS[name],
                         "owner_id": "road"} for name in ASSETS],
            "selections": [{"need_id": name, "asset_id": name} for name in ASSETS],
        }})
    row["generation"] = {
        "references": [{"role": "scene_reference", "asset_id": name} for name in reversed(ASSETS)],
        "generation_intent": intent.model_dump(mode="json"),
        "output_need": {"timing_mode": "content_driven", "duration_seconds": 4,
                        "geometry_policy": "adaptive", "aspect_ratio": "16:9", "container_mime": "video/mp4"},
        "audio_need": "required", "quality_need": {},
        "intent_evidence": {"state_change_required": True},
    }
    profile = JimengProfile(model_id="seedance_2.0_vip", account_sha256="a" * 64,
        project_id="00000000-0000-0000-0000-000000000001", node_id="node_draft", duration_seconds=4,
        resolution="720p", aspect_ratio="16:9", benefit_amount=4, benefit_type="fixture", credit_upper_bound=1)
    # These flags are router inputs. Neither runtime receives transport or a paid authorization.
    config = DriverConfiguration(row=row, jimeng_profile=profile,
        routing_policy=VideoRoutingPolicy(
            identity=RouterPolicyIdentity(policy_id="offline-draft", policy_version="1", policy_sha256="1" * 64),
            local_resources_available=False, remote_authorized=True, budget_authorized=True,
            execution_purpose=purpose),
        decision_policy=DecisionPolicy(max_resamples=0, allow_bounded_exploration=True),
        execution_limits=ExecutionLimits(task_id="offline-draft", generation_forbidden=False,
            allowed_remote_candidates=("jimeng/" + profile.capability_id,), paid_submit_ceiling=1,
            paid_submits_used=0, local_batch_limit=1, local_batch_used=0,
            local_total_used=0, local_resource_available=False))
    root = tmp_path / "project"
    root.mkdir()
    runtime = create_runtime(project_root=root, configuration=config)
    canvas = CanvasProductionService(committer=runtime.committer, packet=_packet(), direction=data,
        targets=runtime.orchestrator.targets, routing_policy=config.routing_policy,
        decision_policy=config.decision_policy)
    bundle = canvas.author(png_selections=selections, allowed_asset_root=tmp_path)
    canvas.approve_authoring(bundle=bundle, attempt_id="offline-draft", qa_policy=_draft_qa(intent))
    return canvas, runtime


def _files(root):
    return {path.relative_to(root): (path.stat().st_mtime_ns, sha256(path.read_bytes()).hexdigest())
            for path in root.rglob("*") if path.is_file()}


def test_canvas_and_driver_share_unapproved_jimeng_candidate(tmp_path, monkeypatch):
    canvas, runtime = _draft(tmp_path)
    before = _files(tmp_path)
    limits = runtime.configuration.execution_limits
    no_effect = Mock(side_effect=AssertionError("candidate attempted a production effect"))
    assert not runtime.live_transport_supplied
    monkeypatch.setattr(runtime.committer, "_paid_provider_authorizer", no_effect)
    monkeypatch.setattr(runtime.committer, "record_paid_provider_submit_intent", no_effect)
    monkeypatch.setattr(runtime.provider, "submit", no_effect)
    monkeypatch.setattr(runtime.committer, "commit", no_effect)
    with monkeypatch.context() as guard:
        guard.setattr(GenerationDecisionExecutionBinding, "create", no_effect)
        candidate = canvas.prepare_candidate(limits=limits)
        other = runtime.prepare_candidate()
        assert candidate.resolved_request is not None, candidate.compilation or candidate.decision
        assert candidate.resolved_request == other.resolved_request
        assert candidate.requirement == other.requirement
        assert candidate.requirement.generation_intent.reference_planning.preview_approval is None
        assert candidate.execution_binding is other.execution_binding is None
        assert candidate.provider is other.provider is None
        assert candidate.resolved_request.prompt_text == TEXT + "\n参考素材4 {{image:3}}"
        control = prepared_generation_report(candidate)["reference_control"]
        assert control["candidate"]["submission"] == "NOT_SUBMITTED"
        assert control["candidate"]["executable"] is False
        assert control["candidate"]["authored_text"] == TEXT
        assert [m["source"] for ref in control["references"] for m in ref["markers"]] == ["author"] * 4 + ["adapter"]
        for i, ref in enumerate(control["references"]):
            assert ref["native_index"] == i
            for marker in ref["markers"]:
                assert candidate.resolved_request.prompt_text.startswith(marker["literal"], marker["offset"])
        assert control["actual_quality"] == "NOT_EVALUATED"
        assert tuple(item.asset_id for item in candidate.resolved_request.image_bindings) == tuple(ASSETS)
        with pytest.raises(ValueError, match="exact prepared"):
            runtime.preview(other)
        with pytest.raises(ValueError, match="exact prepared"):
            runtime.start(prepared=other, attempt_id="never-start")
        assert _files(tmp_path) == before
    formal = Mock(wraps=GenerationDecisionExecutionBinding.create)
    monkeypatch.setattr(GenerationDecisionExecutionBinding, "create", formal)
    with pytest.raises(AiVideoError, match="preview_approval"):
        canvas.prepare(limits=limits)
    with pytest.raises(AiVideoError, match="preview_approval"):
        runtime.prepare()
    assert [call.kwargs["compiled_request"] for call in formal.call_args_list] == [
        candidate.resolved_request, other.resolved_request]
    no_effect.assert_not_called()
    assert _files(tmp_path) == before


def test_candidate_does_not_switch_to_qualification_when_production_is_blocked(tmp_path):
    canvas, runtime = _draft(tmp_path, purpose="production")
    before = _files(tmp_path)
    for result in (canvas.prepare_candidate(limits=runtime.configuration.execution_limits),
                   runtime.prepare_candidate()):
        assert result.decision.disposition == "BLOCKED_EXECUTION"
        assert result.decision.assessments[0].reasons == ("MODEL_UNQUALIFIED",)
        assert result.compilation is result.resolved_request is result.execution_binding is None
        assert prepared_generation_report(result)["reference_control"]["selected_route"] == "NOT_EVALUATED"
    assert _files(tmp_path) == before


def test_both_candidates_reopen_last_image_before_returning(tmp_path):
    canvas, runtime = _draft(tmp_path)
    loaded = load_production_project(runtime.committer.project_root / "project.yaml")
    loaded.asset_paths["sky"].write_bytes(loaded.asset_paths["bridge"].read_bytes())
    before = _files(tmp_path)
    with pytest.raises(AiVideoError, match="sky") as canvas_error:
        canvas.prepare_candidate(limits=runtime.configuration.execution_limits)
    with pytest.raises(AiVideoError, match="sky") as driver_error:
        runtime.prepare_candidate()
    assert canvas_error.value.code is driver_error.value.code is ErrorCode.ASSET_REGISTRY_INVALID
    assert _files(tmp_path) == before
