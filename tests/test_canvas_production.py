"""Shared entry reaches real reader/committer/Router with scripted media only."""
import asyncio
from copy import deepcopy
import hashlib
from types import MethodType

import pytest

from ai_video.canvas_production import CanvasProductionService
from ai_video.canvas_dependencies import canvas_video_candidate_preparer
from ai_video.production.generation_feedback import RegisteredGenerationTarget
from ai_video.production.models import AssetRegistrySnapshot
from ai_video.production.registry import registry_semantic_sha256
from ai_video.production.hashing import seal_artifact
from ai_video.production.state_commit import PreparedArtifact, ProductionStateCommitter
from ai_video.production.video import VideoProviderCapabilities, VideoTaskState
from ai_video.production.generation_evaluation import GenerationEvaluationSource, GenerationObservation
from test_canvas_authoring import direction, packet
from test_generation_feedback_review import Session
from test_production_generated_video_e2e import _runtime
from production_generation_execution_factory import fixture_generation_expression
from test_production_generation_decision import acceptance_policy
from test_production_video import _paid_preview, _paid_authorization
from tests.reference_authoring_fixture import fixture_director_coverage, fixture_preview_approval, fixture_preview_approval_binding, fixture_reference_planning


def runtime(tmp_path, *, status_events=(VideoTaskState.SUCCEEDED,), native_media=None):
    template = tmp_path / "template"
    template.mkdir()
    inputs, provider, _, prepared, _, _ = _runtime(template, status_events=status_events)
    if native_media is not None:
        variant = provider.capabilities().variants[0]
        variant = variant.model_copy(update={"output": variant.output.model_copy(update={"native_audio": True})})
        provider._capabilities = VideoProviderCapabilities.create(provider_name="fake-video", variants=(variant,))
        provider._artifact_bytes = native_media
    def compile_canvas_fixture(self, bound, requirement):
        from ai_video.production.video_compiler import compile_provider_video_request, ProviderNativePrompt
        text = getattr(self, "prompt_text", "Walk into the road.")
        return compile_provider_video_request(provider_bound=bound, requirement=requirement,
            compiler_id="generated-video-e2e-fixture", compiler_version="1", capabilities=self.capabilities(),
            native_prompt=ProviderNativePrompt(grammar_contract="generated-video-e2e-fixture-v1",
                prompt_text=text, prompt_sha256=hashlib.sha256(text.encode()).hexdigest(),
                expressed_control_paths=("generation_intent.subject_action.progression",)))
    provider.compile_request = MethodType(compile_canvas_fixture, provider)
    root = tmp_path / "canvas"
    root.mkdir()
    data = direction()
    data["delivery_profile"] = {"width": 64, "height": 64, "fps": 24}
    # Drama Director coverage is sealed with the Project so each fresh generation binds it.
    data["director_coverages"] = [fixture_director_coverage()]
    source = inputs.project.registry.assets[0]
    source = source.model_copy(update={"input_artifact_ids": ()})
    approval = fixture_preview_approval()
    approval["preview_artifacts"] = [{"path": str(source.artifact_path), "sha256": source.sha256,
                                      "role": "approved fixture first frame"}]
    data["preview_approvals"] = [approval]
    registry = AssetRegistrySnapshot(revision_id="0" * 64, content_hash="0" * 64, assets=(source,))
    sha = registry_semantic_sha256(registry)
    registry = registry.model_copy(update={"revision_id": sha, "content_hash": sha})
    for row in data["shots"]:
        row["shot"]["required_asset_roles"].append({"role": "first_frame", "asset_ids": [source.asset_id],
                                                    "allowed_asset_types": ["image"]})
        row["generation"] = {"generation_intent": {"subject_action": {"progression": "walk into the road"},
                "reference_planning": fixture_reference_planning(camera_moves=False,
                    preview_approval=fixture_preview_approval_binding(approval)).model_dump(mode="json")},
            "audio_need": "required" if native_media is not None else "forbidden", "quality_need": {},
            "references": [{"role": "approved_keyframe", "asset_id": source.asset_id}],
            "intent_evidence": {"character_action_required": True}}
        row["composition"] = {"muted": native_media is None}
    binding = prepared
    candidate = binding.inputs.candidates[0]
    output = candidate.output_requirement.model_copy(update={"native_audio": True}) if native_media is not None else candidate.output_requirement
    no_cast_acceptance = acceptance_policy((fixture_generation_expression(output),))
    technical_authority = next((
        authority for authority in inputs.project.qa_policy.generation_evaluation_authorities
        if authority.proof == "technical"
    ), None)
    if technical_authority is None:
        from ai_video.production.domain_acceptance import GenerationEvaluationAuthority
        technical_authority = GenerationEvaluationAuthority(
            evaluator=inputs.project.qa_policy.semantic_authorities[0], proof="technical")
    fixture_qa_policy = seal_artifact(inputs.project.qa_policy.model_copy(update={
        "artifact_id": "canvas-no-cast-fixture-qa-policy",
        "revision": inputs.project.qa_policy.revision + 1,
        "content_hash": "0" * 64,
        "creation_receipt_id": "canvas-no-cast-fixture-qa-policy",
        "domain_acceptance": no_cast_acceptance,
        "generation_acceptance": None,
        "generation_evaluation_authorities": (technical_authority,),
    }))
    target = RegisteredGenerationTarget(provider, candidate.provider_profile, candidate.compiler_contract, output)
    authorizations = {}
    committer = ProductionStateCommitter(root, video_candidate_preparer=canvas_video_candidate_preparer(),
        paid_provider_authorizer=lambda preview: authorizations.get(preview.preview_fingerprint),
        paid_provider_clock=lambda: next(iter(authorizations.values())).issued_at)
    service = CanvasProductionService(committer=committer, packet=packet(), direction=data,
        targets=(target,), routing_policy=binding.policy, decision_policy=binding.inputs.policy)
    payload = inputs.project.asset_paths[source.asset_id].read_bytes()
    bundle = service.author(registry=registry, asset_artifacts=(PreparedArtifact(source.artifact_path,
        payload, hashlib.sha256(payload).hexdigest()),))
    service.approve_authoring(bundle=bundle, attempt_id="canvas-author", qa_policy=fixture_qa_policy)
    limits = binding.inputs.limits.model_copy(update={"task_id": "canvas-task", "paid_submit_ceiling": 2,
        "allowed_remote_candidates": ("registered-0-fake-video-i2v-1s-64px",)})
    # Candidate IDs are generated by the existing candidate producer, not story code.
    from ai_video.production.generation_feedback import create_generation_candidates
    from ai_video.canvas_planning import canvas_feedback_context
    loaded = service._load()
    context = canvas_feedback_context(loaded=loaded, row=data["shots"][0], policy=binding.policy)
    candidates, _ = create_generation_candidates(projection=context["projection"], targets=(target,),
        acceptance=loaded.qa_policy.selected_generation_acceptance())
    limits = limits.model_copy(update={"allowed_remote_candidates": tuple(c.candidate_id for c in candidates)})
    return service, provider, limits, authorizations


def pass_evaluation(review):
    return (GenerationEvaluationSource(request_hash=review.request.request_input_hash,
        artifact_sha256=review.analysis.artifact_sha256, rubric_hash=review.recipe.rubric_hash,
        qa_policy_content_hash=review.qa_policy.content_hash, analysis_evidence=review.analysis,
        evaluator=review.qa_policy.semantic_authorities[0], proof="technical",
        observations=(GenerationObservation(requirement_id="duration", verdict="PASS",
            observation="Explicit scripted duration observation; no live media acceptance"),)),)


def submit_and_fetch(service, provider, limits, authorizations):
    position = service.start(limits=limits)
    _, state = service._service(position.attempt_id)._state(position.attempt_id)
    request = service.committer._reopen_video_request(state.request)
    preview = _paid_preview(request, attempt_id=position.attempt_id, video_preview=provider.preview(request))
    authorization = _paid_authorization(preview)
    authorizations[preview.preview_fingerprint] = authorization
    service.execute(action="submit", paid_preview=preview, reservation_id="reservation-" + position.attempt_id)
    service.execute(action="poll")
    service.committer.settle_paid_provider_reservation(attempt_id=position.attempt_id, actual_cost_microunits=1_000_000)
    service.execute(action="fetch")
    return position


def _strategy_canvas_with_explicit_ordinary_layers(
    root, *, generation_only=False, reverse_composition_order=False,
):
    from ai_video.canvas_authoring import direction_reference
    from ai_video.production.hashing import seal_artifact
    from ai_video.production.project import load_production_project
    from ai_video.production.state_commit import prepare_project_registry_commit
    from production_strategy_factory import make_persisted_strategy_fixture

    fixture = make_persisted_strategy_fixture(root, generation_only=generation_only)
    loaded = load_production_project(root / "project.yaml")
    packet_data = {"fixture": "canvas-strategy"}
    direction_data = {"project_id": loaded.project.project_id, "shots": []}
    for beat in loaded.storyboard.beats:
        for shot_id in beat.shot_ids:
            row = {"occurrence_id": shot_id, "shot": {"shot_id": shot_id}}
            shot = next(item for item in loaded.shots if item.shot_id == shot_id)
            if shot_id != fixture.parent_shot_id:
                role = next(item for item in shot.required_asset_roles if item.asset_ids)
                row["composition"] = {"asset_role": role.role, "asset_id": role.asset_ids[0]}
            direction_data["shots"].append(row)
    if reverse_composition_order:
        direction_data["composition_order"] = [
            row["occurrence_id"] for row in reversed(direction_data["shots"])
        ]
    project = seal_artifact(loaded.project.model_copy(update={
        "revision": loaded.project.revision + 1,
        "content_hash": "0" * 64,
        "source_provenance": (*loaded.project.source_provenance,
            direction_reference(packet_data, direction_data)),
    }))
    request = prepare_project_registry_commit(manifest=loaded.manifest, project=project,
        registry=loaded.registry, attempt_id="canvas-binding")
    from ai_video.production.production_strategy_dependency import prepare_strategy_dependency_transition

    request = prepare_strategy_dependency_transition(base_loaded=loaded,
        candidate_loaded=loaded.model_copy(update={"project": project}), request=request)
    fixture.committer.commit(request)
    service = CanvasProductionService(committer=fixture.committer, packet=packet_data,
        direction=direction_data, targets=())
    return fixture, service


def test_shared_flow_requires_explicit_gate_and_resumes_without_resubmit(tmp_path):
    service, provider, limits, auth = runtime(tmp_path)
    assert service.position().next_action == "prepare"
    first = service.prepare(limits=limits)
    assert first.execution_binding is not None, first.decision
    assert provider.call_counts.submit == 0
    position = submit_and_fetch(service, provider, limits, auth)
    assert service.position().next_action == "validate"
    with pytest.raises(Exception, match="media Gate"):
        service.execute(action="validate")
    session = Session()
    result = asyncio.run(service.evaluate(session=session, adjudicate=pass_evaluation))
    assert result.all_required_observed_pass
    service.execute(action="validate")
    service.execute(action="activate")
    reopened = CanvasProductionService(committer=ProductionStateCommitter(service.committer.project_root,
        video_candidate_preparer=canvas_video_candidate_preparer()), packet=service.packet,
        direction=service.direction, targets=service.targets, routing_policy=service.routing_policy,
        decision_policy=service.decision_policy)
    assert reopened.position().shot_id == "two"
    assert reopened.position().next_action == "prepare"
    assert provider.call_counts.submit == 1
    assert session.calls == 1
    assert reopened.start(limits=limits).next_action == "submit"
    assert reopened.start(limits=limits).next_action == "submit"
    assert provider.call_counts.submit == 1


def test_changed_director_data_is_blocked_before_provider_effect(tmp_path):
    service, provider, limits, _ = runtime(tmp_path)
    changed = deepcopy(service.direction)
    changed["shots"][0]["shot"]["dialogue"] = "invented line"
    reopened = CanvasProductionService(committer=service.committer, packet=service.packet, direction=changed,
        targets=service.targets, routing_policy=service.routing_policy, decision_policy=service.decision_policy)
    with pytest.raises(Exception, match="director data changed"):
        reopened.prepare(limits=limits)
    assert provider.call_counts.submit == 0


def declare_intent_revision(previous, changed, shot_id):
    from ai_video.canvas_source_revision import _previous_director, retained_source_revision

    packet = _previous_director(previous)["packet"]
    row = next(r for r in changed["shots"] if r["shot"]["shot_id"] == shot_id)
    row["source_revision"] = retained_source_revision(previous=previous, packet=packet, row=row,
        reason="Explicit director viewpoint revision; inspected source retained.")


def test_authoring_revision_rebases_canonical_graph_without_rewriting_history(tmp_path):
    from ai_video.production.dependency import desired_fingerprints
    service, provider, _, _ = runtime(tmp_path)
    before = service._load()
    old_bytes = {p: p.read_bytes() for p in service.committer.project_root.rglob("*") if p.is_file()}
    changed = deepcopy(service.direction)
    changed["shots"][0]["shot"]["intent"] = "Observe an arrival from the side"
    declare_intent_revision(before, changed, "one")
    revised = CanvasProductionService(committer=service.committer, packet=service.packet, direction=changed)
    revised.revise_authoring(attempt_id="canvas-director-revision")
    after = revised._load()
    assert after.project.revision == before.project.revision + 1
    assert after.shots[0].revision == before.shots[0].revision + 1
    assert after.shots[1] == before.shots[1]
    assert after.brief == before.brief and after.story == before.story and after.scenes == before.scenes
    old, new = desired_fingerprints(before.dependency_graph), desired_fingerprints(after.dependency_graph)
    affected = {node for node in old if old[node] != new.get(node)}
    assert affected
    assert all("one" in node for node in affected), affected
    assert all(p.read_bytes() == value for p, value in old_bytes.items()
               if p.name not in {"manifest.json", "project.yaml"})
    assert provider.call_counts.submit == 0


def test_revision_preserves_an_unrelated_already_adopted_shot(tmp_path):
    service, provider, limits, auth = runtime(tmp_path)
    submit_and_fetch(service, provider, limits, auth)
    asyncio.run(service.evaluate(session=Session(), adjudicate=pass_evaluation))
    service.execute(action="validate")
    service.execute(action="activate")
    before = service._load()
    changed = deepcopy(service.direction)
    changed["shots"][1]["shot"]["intent"] = "Watch the road from a new viewpoint"
    declare_intent_revision(before, changed, "two")
    revised = CanvasProductionService(committer=service.committer, packet=service.packet, direction=changed)
    revised.revise_authoring(attempt_id="second-director-revision")
    after = revised._load()
    assert after.shots[0] == before.shots[0]
    assert after.project.artifacts.shots[0] == before.project.artifacts.shots[0]
    assert after.registry == before.registry
    assert revised.position().shot_id == "two"
    assert revised.position().next_action == "prepare"
    assert provider.call_counts.submit == 1


def test_missing_director_boundary_does_not_become_an_independent_shot():
    from ai_video.canvas_authoring import author_canvas_project
    data = direction()
    data["shots"][1].pop("boundary")
    with pytest.raises(ValueError, match="explicit boundary"):
        author_canvas_project(packet=packet(), direction=data)


def test_unknown_does_not_remint_or_start_next_shot(tmp_path):
    from dataclasses import replace
    from ai_video.errors import AiVideoError
    service, provider, limits, auth = runtime(tmp_path)
    provider._scenario = replace(provider._scenario, submit_outcome="outcome_unknown")
    position = service.start(limits=limits)
    _, state = service._service(position.attempt_id)._state(position.attempt_id)
    request = service.committer._reopen_video_request(state.request)
    preview = _paid_preview(request, attempt_id=position.attempt_id, video_preview=provider.preview(request))
    auth[preview.preview_fingerprint] = _paid_authorization(preview)
    with pytest.raises(AiVideoError):
        service.execute(action="submit", paid_preview=preview, reservation_id="unknown-reservation")
    assert service.position().next_action == "stop"
    attempt_count = len(service._load().manifest.attempts)
    assert service.start(limits=limits).next_action == "stop"
    with pytest.raises(Exception, match="durable next action"):
        service.execute(action="submit", paid_preview=preview, reservation_id="new-reservation")
    assert provider.call_counts.submit == 1
    assert len(service._load().manifest.attempts) == attempt_count


def test_same_entry_generates_two_shots_then_renders_and_delivers(tmp_path, monkeypatch):
    from dataclasses import replace
    import subprocess
    from production_e2e_support import DeterministicHyperFramesRunner, require_audio_toolchain
    from ai_video.production.hyperframes import RendererCommandResult
    from test_canvas_render import _executable
    service, provider, limits, auth = runtime(tmp_path)
    tools = require_audio_toolchain()
    second_media = tmp_path / "second-scripted.mp4"
    subprocess.run([str(tools.ffmpeg_path), "-nostdin", "-v", "error", "-y", "-f", "lavfi",
        "-i", "color=c=green:s=64x64:r=24:d=1", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-threads", "1", str(second_media)], capture_output=True, check=True)
    for index in range(2):
        if index:
            provider._artifact_bytes = second_media.read_bytes()
        provider._scenario = replace(provider._scenario, external_effect_id=f"canvas-effect-{index}")
        submit_and_fetch(service, provider, limits, auth)
        asyncio.run(service.evaluate(session=Session(), adjudicate=pass_evaluation))
        service.execute(action="validate")
        service.execute(action="activate")
    assert service.position().next_action == "compose"
    spec, timeline = service.compose()
    assert spec.shot_ids == ("one", "two")
    assert [span.start_frame for span in timeline.visual_spans] == [0, 24]
    assert all(span.asset_id.startswith("canvas-video-") for span in timeline.visual_spans)
    class TwoSecondRenderer(DeterministicHyperFramesRunner):
        def run(self, command, args, **kwargs):
            if command != "render":
                return super().run(command, args, **kwargs)
            output = args[args.index("-o") + 1]
            result = subprocess.run([str(tools.ffmpeg_path), "-nostdin", "-v", "error", "-y",
                "-f", "lavfi", "-i", "color=c=blue:s=64x64:r=24:d=2", "-c:v", "libx264",
                "-pix_fmt", "yuv420p", "-threads", "1", output], capture_output=True, check=False)
            return RendererCommandResult(returncode=result.returncode, stdout=result.stdout.decode(),
                                         stderr=result.stderr.decode())
    runner = TwoSecondRenderer(tools.ffmpeg_path)
    import ai_video.production.hyperframes as hyperframes
    monkeypatch.setattr(hyperframes, "_NetworkIsolatedHyperFramesRunner", lambda **kwargs: runner)
    fake_tools = tmp_path / "tools"
    toolchain = {"binary_path": fake_tools / "node_modules/.bin/hyperframes",
        **{name + "_path": _executable(fake_tools / name) for name in ("browser", "unshare", "ip", "bash")},
        "ffmpeg_path": tools.ffmpeg_path, "ffprobe_path": tools.ffprobe_path}
    service.render(attempt_id="canvas-generated-render", toolchain=toolchain)
    delivered, final_timeline = service.deliver()
    assert final_timeline == timeline
    assert delivered.render_state.output.size_bytes > 0
    assert provider.call_counts.submit == 2


def test_native_audio_registration_uses_exact_accepted_video_and_replays(tmp_path):
    import subprocess
    from production_e2e_support import require_audio_toolchain
    tools = require_audio_toolchain()
    media = tmp_path / "native-scripted.mp4"
    subprocess.run([str(tools.ffmpeg_path), "-nostdin", "-v", "error", "-y", "-f", "lavfi",
        "-i", "color=c=red:s=64x64:r=24:d=1", "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-threads", "1", "-c:a", "aac", "-ar", "48000",
        "-ac", "2", str(media)], capture_output=True, check=True)
    service, provider, limits, auth = runtime(tmp_path, native_media=media.read_bytes())
    submit_and_fetch(service, provider, limits, auth)
    asyncio.run(service.evaluate(session=Session(), adjudicate=pass_evaluation))
    service.execute(action="validate")
    service.execute(action="activate")
    args = {"shot_id": "one", "audio_kind": "ambience", "usage_license": "fixture-only", "toolchain": tools}
    registered = service.register_native_audio(**args)
    current = service._load()
    audio = next(a for a in current.registry.assets if a.audio_metadata is not None)
    assert audio.audio_metadata.source.input_fingerprint == next(
        a.sha256 for a in current.registry.assets if a.asset_type.value == "video")
    assert audio.audio_metadata.duration_samples > 0
    before = current.manifest.manifest_revision
    assert service.register_native_audio(**args) == registered
    assert service._load().manifest.manifest_revision == before
    assert provider.call_counts.submit == 1


def test_materialized_existing_source_continues_through_canvas_compose_and_render(tmp_path, monkeypatch):
    fixture, service = _strategy_canvas_with_explicit_ordinary_layers(tmp_path)
    decision = service.prepare_production(parent_shot_id=fixture.parent_shot_id)
    assert decision.selected is not None and decision.selected.new_generation_count == 0
    service.materialize_production(decision=decision, attempt_id="canvas-existing-source")

    position = service.position()
    assert position.next_action == "compose"

    spec, timeline = service.compose()
    selected = decision.selected.units[0].source
    loaded = service._load()
    ordinary = next(item for item in loaded.shots if item.shot_id == "shot-2")
    ordinary_asset_id = ordinary.required_asset_roles[0].asset_ids[0]
    assert spec.shot_ids == (fixture.child_shot_id, "shot-2")
    assert [(layer.asset_id, layer.trim_start_frame, layer.trim_duration_frames, layer.source_time_map)
            for layer in spec.layers] == [
                (selected.asset_id, selected.start, selected.duration, None),
                (ordinary_asset_id, 0, None, None),
            ]
    assert [span.asset_id for span in timeline.visual_spans] == [selected.asset_id, ordinary_asset_id]
    assert [(track.track_id, track.shot_id) for track in spec.audio_tracks] == [
        ("strategy-dialogue", fixture.child_shot_id)]
    assert [(caption.binding_id, caption.shot_id) for caption in spec.caption_tracks] == [
        ("strategy-caption", fixture.child_shot_id)]

    import ai_video.production.hyperframes as hyperframes

    observed = {}
    result = object()

    def render_owner(**kwargs):
        observed.update(kwargs)
        return result

    monkeypatch.setattr(hyperframes, "render_with_hyperframes", render_owner)
    from ai_video.production.captions import caption_style_fingerprint

    style = spec.caption_tracks[0].style_reference
    style_payload = (loaded.root / style.path).read_bytes()
    style_fingerprints = ((style.artifact_id, caption_style_fingerprint(style, style_payload)),)
    assert service.render(attempt_id="canvas-existing-render", toolchain={},
                          caption_style_fingerprints=style_fingerprints) is result
    assert observed["timeline"] == timeline
    assert set(observed["asset_sources"]) == {
        selected.asset_id, ordinary_asset_id, "voice-dialogue", "caption-asset-1", "caption-style-1"
    }
    assert not any(attempt.video_generation_state for attempt in service._load().manifest.attempts)


def test_materialized_family_keeps_authored_custom_order_with_ordinary_rows(tmp_path):
    fixture, service = _strategy_canvas_with_explicit_ordinary_layers(
        tmp_path, reverse_composition_order=True
    )
    decision = service.prepare_production(parent_shot_id=fixture.parent_shot_id)
    service.materialize_production(decision=decision, attempt_id="canvas-custom-order")

    spec, timeline = service.compose()

    assert spec.shot_ids == ("shot-2", fixture.child_shot_id)
    assert tuple(span.shot_id for span in timeline.visual_spans) == spec.shot_ids
    assert [(track.track_id, track.shot_id) for track in spec.audio_tracks] == [
        ("strategy-dialogue", fixture.child_shot_id)
    ]
    assert [(caption.binding_id, caption.shot_id) for caption in spec.caption_tracks] == [
        ("strategy-caption", fixture.child_shot_id)
    ]


def test_materialized_pending_generation_does_not_advance_to_canvas_generation(tmp_path, monkeypatch):
    from ai_video.planning.production_strategy import ProductionCapabilities, ProductionStrategyPolicy
    from ai_video.production_planning import ProductionPlanningService

    fixture, service = _strategy_canvas_with_explicit_ordinary_layers(tmp_path, generation_only=True)
    service.production_policy = ProductionStrategyPolicy(allow_generation_exploration=True)
    monkeypatch.setattr(ProductionPlanningService, "_capabilities",
                        lambda self: ProductionCapabilities(generation_available=True))
    decision = service.prepare_production(parent_shot_id=fixture.parent_shot_id)
    assert decision.selected is not None and decision.selected.new_generation_count == 1
    service.materialize_production(decision=decision, attempt_id="canvas-pending-generation")

    position = service.position()

    assert position.next_action == "prepare_production"
    assert not any(attempt.video_generation_state for attempt in service._load().manifest.attempts)

    from types import SimpleNamespace
    unknown = SimpleNamespace(status=SimpleNamespace(value="outcome_unknown"), attempt_id="pending-unknown")
    monkeypatch.setattr(service, "_attempts", lambda loaded, shot_id:
                        [unknown] if shot_id == fixture.child_shot_id else [])
    assert service.position().next_action == "stop"


def test_materialized_existing_source_position_stops_on_unknown_and_blocks_unqualified(tmp_path, monkeypatch):
    fixture, service = _strategy_canvas_with_explicit_ordinary_layers(tmp_path)
    decision = service.prepare_production(parent_shot_id=fixture.parent_shot_id)
    service.materialize_production(decision=decision, attempt_id="canvas-qualified-source")

    from types import SimpleNamespace

    unknown = SimpleNamespace(status=SimpleNamespace(value="outcome_unknown"),
                              attempt_id="unknown-attempt")
    monkeypatch.setattr(service, "_attempts", lambda loaded, shot_id:
                        [unknown] if shot_id == fixture.child_shot_id else [])
    position = service.position()
    assert position.next_action == "stop"
    assert position.attempt_id == "unknown-attempt"

    monkeypatch.undo()
    actual_load = service._load

    def without_current_policy():
        loaded = actual_load()
        return loaded.model_copy(update={
            "manifest": loaded.manifest.model_copy(update={"active_qa_policy": None})
        })

    monkeypatch.setattr(service, "_load", without_current_policy)
    position = service.position()
    assert position.next_action == "prepare_production"


def test_toonflow_director_revision_stale_base_and_wrong_content(tmp_path):
    from ai_video.canvas_authoring import direction_reference
    from scripts.toonflow_production import guarded_revision

    service, provider, _, _ = runtime(tmp_path)
    previous = service._load()
    changed = deepcopy(service.direction)
    changed["shots"][0]["shot"]["intent"] = "Show the arrival from behind the door"
    declare_intent_revision(previous, changed, "one")
    revised = CanvasProductionService(committer=service.committer, packet=service.packet, direction=changed)
    sha = direction_reference(revised.packet, revised.direction).content_hash
    rev = previous.manifest.manifest_revision
    for bad_revision, bad_hash in [(rev+1, sha), (rev, "0"*64), (rev, None)]:
        with pytest.raises(Exception, match="version changed|requires both"):
            revised.revise_authoring(attempt_id="guard-base", expected_manifest_revision=bad_revision,
                                     expected_direction_hash=bad_hash)
        assert service._load().manifest == previous.manifest
    guarded_revision(revised, base_revision=rev, director_digest=sha, attempt_id="adopt-copy")
    current = revised._load()
    assert current.shots[1] == previous.shots[1] and current.shots[0] != previous.shots[0]
    with pytest.raises(Exception, match="version changed"):
        guarded_revision(revised, base_revision=rev, director_digest=sha, attempt_id="old-replay")
    assert provider.call_counts.submit == 0


def test_toonflow_operator_runs_real_two_shot_owners_without_live_provider(tmp_path, monkeypatch):
    from dataclasses import replace
    import subprocess
    from production_e2e_support import DeterministicHyperFramesRunner, require_audio_toolchain
    from ai_video.production.hyperframes import RendererCommandResult
    import ai_video.production.hyperframes as hyperframes
    from scripts.toonflow_production import produce
    from test_canvas_render import _executable

    service, provider, limits, auth = runtime(tmp_path)
    tools = require_audio_toolchain()
    session = Session()
    order = []

    def video(target, seconds):
        subprocess.run([str(tools.ffmpeg_path), "-nostdin", "-loglevel", "error", "-y", "-f", "lavfi",
            "-i", f"color=c=orange:s=64x64:r=24:d={seconds}", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-threads", "1", str(target)], capture_output=True, check=True)

    class Runner(DeterministicHyperFramesRunner):
        def run(self, command, args, **kwargs):
            if command != "render":
                return super().run(command, args, **kwargs)
            video(args[args.index("-o") + 1], 2)
            return RendererCommandResult(returncode=0, stdout="", stderr="")

    def submission(position):
        order.append("submit-" + position.shot_id)
        if position.shot_id == "two":
            second = tmp_path / "second.mp4"
            video(second, 1)
            provider._artifact_bytes = second.read_bytes()
        provider._scenario = replace(provider._scenario, external_effect_id="bridge-effect-" + position.shot_id)
        _, state = service._service(position.attempt_id)._state(position.attempt_id)
        request = service.committer._reopen_video_request(state.request)
        preview = _paid_preview(request, attempt_id=position.attempt_id, video_preview=provider.preview(request))
        auth[preview.preview_fingerprint] = _paid_authorization(preview)
        return {"paid_preview": preview, "reservation_id": "reservation-" + position.attempt_id}

    def review(review):
        order.append("review-" + service.position().shot_id)
        return pass_evaluation(review)

    def settle(position):
        service.committer.settle_paid_provider_reservation(attempt_id=position.attempt_id,
                                                          actual_cost_microunits=1_000_000)

    runner = Runner(tools.ffmpeg_path)
    monkeypatch.setattr(hyperframes, "_NetworkIsolatedHyperFramesRunner", lambda **kwargs: runner)
    fake_tools = tmp_path / "tools"
    toolchain = {"binary_path": fake_tools / "node_modules/.bin/hyperframes",
        **{name + "_path": _executable(fake_tools / name) for name in ("browser", "unshare", "ip", "bash")},
        "ffmpeg_path": tools.ffmpeg_path, "ffprobe_path": tools.ffprobe_path}
    options = dict(session=session, adjudicate=review, limits_for=lambda p: limits,
                   submission_for=submission, after_poll=settle, guard=lambda p: True,
                   max_submissions=2, understand_audio=False, poll_seconds=0,
                   render_options=lambda: {"attempt_id": "bridge-render", "toolchain": toolchain})
    path, sha = asyncio.run(produce(service, **options))
    assert hashlib.sha256(path.read_bytes()).hexdigest() == sha
    assert order == ["submit-one", "review-one", "submit-two", "review-two"]
    assert asyncio.run(produce(service, **options)) == (path, sha)
    assert session.calls == 2 and provider.call_counts.submit == 2
