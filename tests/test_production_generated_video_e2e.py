from __future__ import annotations

import hashlib
import json
import threading
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
pytestmark = pytest.mark.slow_e2e
from pydantic import ValidationError

from ai_video.errors import AiVideoError, ErrorCode
from ai_video.production.models import (
    AssetRegistrySnapshot,
    AssetRoleRequirement,
    AssetType,
    CommercialShotEvaluationPhase,
    DependencyLifecycle,
    EvidenceStrength,
    QaLayer,
    QaLayoutRules,
    QaPolicy,
    QaPolicyPointer,
    QaTechnicalThresholds,
    QaVerdict,
    ProductionManifest,
    RegistryDependencyEvidence,
    SourceReference,
    StateCommitStatus,
    ToolIdentity,
    VideoAttemptPhase,
    VisualStrategy,
)
from ai_video.production.domain_acceptance import DomainAcceptancePolicy
from ai_video.production.dependency import (
    build_production_dependency_graph,
    desired_fingerprints,
    resolve_dependency_state,
)
from ai_video.production.ad_creative_types import (
    AdCompositionRequirements,
    AdShotProposal,
    CompiledAdCreativeHandoff,
)
from ai_video.production.commercial_execution import (
    CommercialExecutionDisposition,
    CommercialExecutionProjection,
    CommercialShotClass,
)
from ai_video.production.ecommerce_ad_coordinator import (
    EcommerceStopReason,
    EcommerceVideoGenerationFacade,
    run_ecommerce_ad_generation,
)
from ai_video.production.ecommerce_media_acceptance import (
    CommercialShotEvaluationIntent,
    EcommerceRequirementFinding,
    SHOT_PERFORMANCE_REQUIREMENT_ID,
    GeneratedCommercialShotEvidence,
    create_qingyan_ecommerce_acceptance_profile,
)
from ai_video.production._video_project_reader import (
    load_terminal_frame_evidence,
    load_video_fetch_receipt,
    load_video_request_receipt,
    load_video_status_receipt,
)
from ai_video.production.image import (
    ContinuityTerminalImageReferenceBinding,
    ImageGenerationAuthorization,
    ImageGenerationPreview,
    ImageGenerationRequest,
    ImageProviderParameters,
    ImageReferenceBinding,
)
from ai_video.production.hyperframes import probe_clip_fd
from ai_video.production.paths import (
    _open_regular_file_nofollow,
    canonical_image_request_path,
    canonical_qa_policy_path,
    canonical_video_provenance_receipt_path,
)
from ai_video.production.hashing import canonical_sha256, seal_artifact
from ai_video.production.review import (
    ContinuityEvaluationIntent,
    GeneratedShotContinuityEvidence,
)
from ai_video.production.state_commit import (
    PreparedArtifact,
    ProductionStateCommitter,
    _canonical_json_bytes,
    _canonical_yaml_bytes,
    prepare_dependency_graph_transition,
    prepare_project_registry_commit,
)
from ai_video.production.shot_router import (
    AdapterCompilerContract,
    ContinuityMode as RouterContinuityMode,
    RoutingOutcome,
    VideoGenerationResolver,
)
from ai_video.production.video import (
    BillingKind,
    ContinuityConstraintSet,
    HardCutKeyframeBinding,
    ProviderProfilePointer,
    VideoCapabilityVariant,
    VideoExecutionKind,
    VideoFetchReceipt,
    VideoGenerationMode,
    VideoGenerationRequest,
    GeneratedCommercialShotBinding,
    VideoImageReferenceBinding,
    VideoOutputRequirement,
    VideoOutputRecoveryStrategy,
    VideoProviderCapabilities,
    VideoSubmission,
    VideoSubmitResult,
    VideoTaskObservation,
    VideoTaskState,
)
from ai_video.production.video_fake import (
    FakeVideoScenario,
    ScriptedFakeVideoProvider,
)
from ai_video.production.video_compiler import CompiledProviderVideoRequest
from ai_video.production.video_requirement import (
    AssetEvidence,
    AudioNeed,
    ContinuityMode as RequirementContinuityMode,
    GenerationIntent,
    GenerationMode as RequirementGenerationMode,
    MotionRequirement as RequirementMotionRequirement,
    OutputNeed,
    ProviderNeutralVideoRequirement,
    QualityNeed,
    SemanticReferenceRole,
    VerifiedGenerationRequirementProjection,
)
from ai_video.production.video_artifact import (
    _default_terminal_frame_extractor,
    probe_generated_video_candidate,
    VideoProbeReceipt,
    VideoProvenanceReceipt,
)
from ai_video.production.video_generation import VideoGenerationService
from ai_video.production.video_contracts import (
    VideoFlexibleOutputRequirement,
    VideoOutputCapability,
)
from ai_video.production.project import load_production_project
from production_project_factory import (
    _p7_png,
    make_p7_image_candidate_preparer,
    make_p8_video_candidate_preparer,
    make_p8_video_generation_base,
    make_composition_spec,
)
from production_generation_execution_factory import (
    NativeFixtureVideoProvider,
    activate_generated_video_shot,
    activate_fixture_generation_qa_policy,
    prepare_generation_execution,
)
from test_production_state_commit import make_image_provider_result
from test_production_video import (
    _continuity_binding,
    _paid_authorization,
    _paid_preview,
    _terminal_frame,
)
from test_production_shot_router import (
    _asset as _router_asset,
    _context as _router_context,
    _lifecycle as _router_lifecycle,
    _policy as _router_policy,
)


FIXTURE = Path(__file__).parent / "fixtures/generated_video/fake-video.mp4"
ATTEMPT_ID = "p8-generated-video-e2e"
CONTINUITY_EVALUATOR = ToolIdentity(
    name="fixture-durable-continuity-evaluator", version="1"
)
COMMERCIAL_EVALUATOR = ToolIdentity(
    name="fixture-commercial-shot-evaluator",
    version="1",
)


def _commercial_projection(
    shot_id: str,
    *,
    plan_hash: str = "a" * 64,
) -> CommercialExecutionProjection:
    values = {
        "schema_version": "commercial-execution-projection/1",
        "ad_creative_plan_id": "qingyan-ad-plan",
        "ad_creative_plan_revision": 1,
        "ad_creative_plan_hash": plan_hash,
        "target_shot_id": shot_id,
        "primary_class": CommercialShotClass.CHARACTER_PERFORMANCE,
        "product_id": None,
        "product_reference_requirement_id": None,
        "source_requirement_id": None,
        "character_requirement_ids": (
            "qingyan-miao-girl",
            "qingyan-elder",
        ),
        "scene_requirement_fingerprint": "b" * 64,
        "wardrobe_requirement_fingerprint": "c" * 64,
        "accessory_requirement_fingerprint": "d" * 64,
        "recommended_disposition": (
            CommercialExecutionDisposition.EXISTING_CHARACTER_SCENE_PLANNING
        ),
        "requires_source_materialization": False,
        "requires_source_review": False,
        "invoke_video_provider": True,
        "graphic_ids": (),
        "sound_cue_ids": (),
    }
    values["projection_hash"] = canonical_sha256(values)
    return CommercialExecutionProjection.model_validate(values)


def _commercial_handoff(
    shot_id: str,
    *,
    plan_hash: str = "a" * 64,
) -> CompiledAdCreativeHandoff:
    return CompiledAdCreativeHandoff(
        plan_id="qingyan-ad-plan",
        plan_content_hash=plan_hash,
        shot_proposals=(AdShotProposal(shot_id=shot_id, beat_ids=("beat-1",)),),
        composition_requirements=AdCompositionRequirements(),
        composition_spec=make_composition_spec(shot_ids=(shot_id,)),
        commercial_execution_projections=(
            _commercial_projection(shot_id, plan_hash=plan_hash),
        ),
    )


def _durable_tree_snapshot(root: Path) -> dict[Path, bytes]:
    return {
        path.relative_to(root): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
        and path.relative_to(root) != Path("state/commit.lock")
    }


class _MinimalCloudBackend:
    """Shared offline remote state with re-queryable, rotating output locators."""

    def __init__(self, artifact_bytes: bytes) -> None:
        self._artifact_bytes = artifact_bytes
        self._job_id: str | None = None
        self._current_output_url: str | None = None
        self.query_count = 0

    def submit(self, job_id: str) -> dict[str, str]:
        if self._job_id is not None and self._job_id != job_id:
            raise AssertionError("minimal backend job identity changed")
        self._job_id = job_id
        return {"job_id": job_id}

    def query(self, job_id: str) -> dict[str, str]:
        if job_id != self._job_id:
            raise AssertionError("minimal backend query job identity changed")
        output_url = (
            "https://offline.invalid/output.mp4?revision=" f"{self.query_count}"
        )
        self.query_count += 1
        self._current_output_url = output_url
        return {
            "job_id": job_id,
            "status": VideoTaskState.SUCCEEDED.value,
            "output_url": output_url,
        }

    def download(self, output_url: str) -> bytes:
        if output_url != self._current_output_url:
            raise AssertionError("minimal backend output locator is stale")
        return self._artifact_bytes


class _MinimalProviderResponseAdapter(NativeFixtureVideoProvider):
    """Offline adapter that parses only job/status/re-queryable output URL."""

    def __init__(self, *, backend: _MinimalCloudBackend, **kwargs: object) -> None:
        super().__init__(
            native_prompt_text="A sealed one-second archive-room push-in.",
            compiler_id="generated-video-e2e-fixture",
            **kwargs,
        )
        self._backend = backend
        self.provider_responses: list[dict[str, str]] = []

    def submit(self, *args: object, **kwargs: object) -> VideoSubmitResult:
        accepted = super().submit(*args, **kwargs)
        response = self._backend.submit(accepted.external_effect_id)
        self.provider_responses.append(response)
        return VideoSubmitResult.create(
            resolved=args[0],
            external_effect_id=response["job_id"],
            submitted_at=accepted.submitted_at,
        )

    def _query(
        self,
        submission: VideoSubmission,
        submit_receipt: object,
    ) -> tuple[VideoTaskObservation, str]:
        if (
            getattr(submit_receipt, "submit_receipt_fingerprint", None)
            != submission.paid_submit_receipt_fingerprint
        ):
            raise AssertionError("minimal response receipt identity changed")
        job_id = getattr(submit_receipt, "external_effect_id", None)
        if not isinstance(job_id, str):
            raise AssertionError("minimal response job identity is absent")
        response = self._backend.query(job_id)
        self.provider_responses.append(response)
        if response.get("job_id") != job_id:
            raise AssertionError("minimal response job identity changed")
        if response.get("status") != VideoTaskState.SUCCEEDED.value:
            raise AssertionError("minimal response status is not succeeded")
        output_url = response.get("output_url")
        if not isinstance(output_url, str):
            raise AssertionError("minimal response output locator is absent")
        self._status_calls += 1
        opaque_handle = "fake-output-" + hashlib.sha256(job_id.encode()).hexdigest()
        return (
            VideoTaskObservation.create(
                submission=submission,
                state=VideoTaskState.SUCCEEDED,
                observed_at=datetime(2026, 8, 18, 0, self._status_calls, tzinfo=UTC),
                progress_milli=1000,
                provider_file_id=opaque_handle,
            ),
            output_url,
        )

    def get_status(
        self,
        submission: VideoSubmission,
        submit_receipt: object,
    ) -> VideoTaskObservation:
        observation, _ = self._query(submission, submit_receipt)
        return observation

    def fetch(
        self,
        submission: VideoSubmission,
        submit_receipt: object,
        observation: VideoTaskObservation,
        sink: object,
    ) -> VideoFetchReceipt:
        current, output_url = self._query(submission, submit_receipt)
        if current.provider_file_id != observation.provider_file_id:
            raise AssertionError("minimal response opaque handle changed")
        artifact_bytes = self._backend.download(output_url)
        sink.write(artifact_bytes)
        self._fetch_calls += 1
        return VideoFetchReceipt.create(
            submission=submission,
            observation=observation,
            content_type="video/mp4",
            size_bytes=len(artifact_bytes),
            artifact_sha256=hashlib.sha256(artifact_bytes).hexdigest(),
            fetched_at=datetime(2026, 8, 18, 0, 10, tzinfo=UTC),
        )


def _runtime(
    root: Path,
    *,
    seal_terminal_frame: bool = False,
    continuity: bool = False,
    commercial: bool = False,
    activate_second_shot: bool = False,
    commercial_unapproved_product: bool = False,
    commercial_plan_hash: str = "a" * 64,
    status_events: tuple[VideoTaskState | str, ...] | None = None,
    activate_shot: bool = True,
    flexible_output: bool = False,
    provider_factory=NativeFixtureVideoProvider,
):
    inputs = make_p8_video_generation_base(
        root,
        schema_version=(
            "2.13"
            if commercial
            else "2.10"
            if continuity
            else "2.8"
            if seal_terminal_frame
            else "2.7"
        ),
    )
    if activate_shot:
        inputs = activate_generated_video_shot(root=root, inputs=inputs)
    if activate_second_shot:
        inputs = activate_generated_video_shot(
            root=root,
            inputs=inputs,
            target_shot_id=inputs.project.shots[1].shot_id,
            # The follow-up requests reuse the initial request's exact frame.
            # Declare it on the second Shot so it has its own matching preview.
            first_frame_asset_id=inputs.project.registry.assets[0].asset_id,
        )
    loaded = inputs.project
    commercial_profile = (
        create_qingyan_ecommerce_acceptance_profile() if commercial else None
    )
    if continuity or commercial:
        semantic_authorities = tuple(
            item
            for item in (CONTINUITY_EVALUATOR if continuity else None, COMMERCIAL_EVALUATOR if commercial else None)
            if item is not None
        )
        domain_acceptance = (
            DomainAcceptancePolicy(
                domain_id="ecommerce",
                profile_id=commercial_profile.profile_id,
                profile_version=commercial_profile.profile_version,
                profile_content_hash=commercial_profile.content_hash,
                profile_payload=commercial_profile.model_dump(mode="json"),
                measurement_contract_version=(
                    commercial_profile.measurement_contract_version
                ),
                required_requirement_ids=(
                    commercial_profile.required_requirement_ids
                ),
            )
            if commercial_profile is not None
            else None
        )
        policy = seal_artifact(
            QaPolicy(
                artifact_id="qa-policy-continuity-evaluator-v1",
                revision=1,
                content_hash="0" * 64,
                creation_receipt_id="qa-policy-continuity-evaluator-v1",
                source_provenance=(
                    SourceReference(kind="derived", reference="continuity-fixture"),
                ),
                policy_id="qa-continuity-evaluator-v1",
                policy_version="1",
                required_layers=(QaLayer.SEMANTIC,),
                technical_thresholds=QaTechnicalThresholds(
                    black_luma_max_milli=10,
                    silence_peak_max_millidb=-60_000,
                    clipping_peak_min_millidb=-100,
                ),
                layout_rules=QaLayoutRules(
                    safe_area_inset_milli=50,
                    caption_overflow_tolerance_milli=0,
                ),
                strategy_rules_version="1",
                semantic_requirement="required",
                semantic_authorities=semantic_authorities,
                domain_acceptance=domain_acceptance,
            )
        )
        committer = ProductionStateCommitter(root)
        manifest = committer._read_manifest()
        committer.activate_qa_policy(
            policy,
            expected_manifest_revision=manifest.manifest_revision,
            attempt_id="activate-generated-video-e2e-policy",
        )
        loaded = load_production_project(root / "project.yaml")
        inputs = replace(inputs, project=loaded)
    shot = loaded.shots[0]
    source = loaded.registry.assets[0]
    output = VideoOutputRequirement(
        duration_seconds=1,
        width=64,
        height=64,
        fps=24,
        container="mp4",
        mime_type="video/mp4",
        native_audio=False,
    )
    output_capability = None
    if flexible_output:
        output = VideoFlexibleOutputRequirement(
            **output.model_dump(mode="json"),
            timing_mode="exact_seconds", dimension_mode="exact",
            resolution_label="64p", ratio="1:1",
        )
        output_capability = VideoOutputCapability(
            min_duration_seconds=1, max_duration_seconds=1,
            provider_selected_duration=False, timing_modes=("exact_seconds",),
            dimension_modes=("exact",), min_width=64, max_width=64,
            min_height=64, max_height=64, dimension_multiple=1,
            resolution_labels=("64p",), ratios=("1:1",), fps_values=(24,),
            containers=("mp4",), native_audio_options=(False,),
        )
    inputs = activate_fixture_generation_qa_policy(root=root, inputs=inputs, output=output)
    loaded = inputs.project
    shot = loaded.shots[0]
    source = loaded.registry.assets[0]
    profile_sha = "d" * 64
    continuity_binding = None
    image_bindings = (
        VideoImageReferenceBinding(
            role="first_frame",
            asset_id=source.asset_id,
            asset_sha256=source.sha256,
            mime_type=source.mime_type,
            width=source.width or 64,
            height=source.height or 64,
            size_bytes=source.size_bytes,
        ),
    )
    input_artifact_ids = (shot.artifact_id, source.asset_id)
    if continuity:
        source_shot = loaded.shots[1]
        terminal = _terminal_frame(
            source_shot_id=source_shot.shot_id,
            source_shot_revision=source_shot.revision,
            source_shot_content_hash=source_shot.content_hash,
            source_video_asset_id=loaded.registry.assets[1].asset_id,
            extracted_asset_id=source.asset_id,
            extracted_sha256=source.sha256,
            extracted_mime_type=source.mime_type,
            extracted_width=source.width or 64,
            extracted_height=source.height or 64,
            extracted_size_bytes=source.size_bytes,
        )
        continuity_binding = _continuity_binding(
            terminal_frame=terminal,
            target_shot_id=shot.shot_id,
            target_shot_revision=shot.revision,
            target_shot_content_hash=shot.content_hash,
        )
        input_artifact_ids = (
            shot.artifact_id,
            terminal.source_shot_id,
            terminal.source_video_asset_id,
            source.asset_id,
        )
    commercial_binding = (
        GeneratedCommercialShotBinding.create(
            ad_creative_plan_id="qingyan-ad-plan",
            ad_creative_plan_hash=commercial_plan_hash,
            commercial_execution_projection_hash=(
                _commercial_projection(
                    shot.shot_id,
                    plan_hash=commercial_plan_hash,
                ).projection_hash
            ),
            target_shot_id=shot.shot_id,
            profile_content_hash=commercial_profile.content_hash,
            applicable_requirement_ids=(
                (
                    SHOT_PERFORMANCE_REQUIREMENT_ID,
                    "shot.product.packaging_identity",
                    "shot.product.interaction",
                )
                if commercial_unapproved_product
                else (
                    commercial_profile.shot_requirement_ids[0],
                    commercial_profile.shot_requirement_ids[1],
                    SHOT_PERFORMANCE_REQUIREMENT_ID,
                )
            ),
            product_truth_hashes=(
                ("1" * 64,) if commercial_unapproved_product else ()
            ),
            product_reference_hashes=(
                ("2" * 64,) if commercial_unapproved_product else ()
            ),
            source_approval_hashes=(
                ("3" * 64,) if commercial_unapproved_product else ()
            ),
            expected_actor_ids=("qingyan-miao-girl", "qingyan-elder"),
            output_asset_id="video-output-p8-001",
        )
        if commercial_profile is not None
        else None
    )
    request = VideoGenerationRequest.create(
        generation_id="p8-generation-001",
        provider_name="fake-video",
        provider_kind="fake_video",
        model_id="fake-h264",
        provider_profile=ProviderProfilePointer(
            profile_id="fake-video-profile",
            profile_version="v1",
            profile_path=Path(f"provider-profiles/{profile_sha}.json"),
            profile_sha256=profile_sha,
        ),
        target_shot_id=shot.shot_id,
        target_shot_revision=shot.revision,
        target_shot_content_hash=shot.content_hash,
        target_asset_role=shot.required_asset_roles[0].role,
        target_visual_strategy="generated_video",
        mode=VideoGenerationMode.IMAGE_TO_VIDEO,
        prompt_text="A sealed one-second archive-room push-in.",
        negative_prompt_text="flicker",
        image_bindings=image_bindings,
        continuity_binding=continuity_binding,
        commercial_binding=commercial_binding,
        seal_terminal_frame=seal_terminal_frame,
        output_requirement=output,
        seed=17,
        base_project=loaded.manifest.active_project,
        base_registry=loaded.manifest.active_registry,
        base_dependency_graph=loaded.manifest.active_dependency_graph,
        input_artifact_ids=input_artifact_ids,
        output_asset_id="video-output-p8-001",
    )
    variant = VideoCapabilityVariant(
        capability_id="fake-i2v-1s-64",
        provider_kind="fake_video",
        model_id="fake-h264",
        profile_version="v1",
        execution_kind=VideoExecutionKind.REMOTE,
        billing_kind=BillingKind.METERED,
        mode=VideoGenerationMode.IMAGE_TO_VIDEO,
        output=None if flexible_output else output,
        output_capability=output_capability,
        allowed_image_roles=("first_frame",),
        required_first_frame=True,
        max_reference_count=0,
        allowed_image_mime_types=(source.mime_type,),
        max_image_bytes=max(source.size_bytes, 1),
        min_image_width=1,
        min_image_height=1,
        negative_prompt_supported=True,
        seed_supported=True,
        fps_supported=True,
        idempotent_submit=False,
        lookup_supported=True,
        output_recovery_strategy=(
            VideoOutputRecoveryStrategy.REQUERY_BY_EFFECT_ID
        ),
    )
    provider = provider_factory(
        native_prompt_text="A sealed one-second archive-room push-in.",
        compiler_id="generated-video-e2e-fixture",
        capabilities=VideoProviderCapabilities.create(
            provider_name="fake-video", variants=(variant,)
        ),
        artifact_bytes=FIXTURE.read_bytes(),
        scenario=FakeVideoScenario(
            status_events=status_events
            or (
                VideoTaskState.QUEUED,
                "transient_error",
                VideoTaskState.RUNNING,
                VideoTaskState.SUCCEEDED,
            ),
        ),
    )
    direct_resolved = provider.resolve(request)
    prepared = (
        prepare_generation_execution(
            project=inputs.project,
            provider=provider,
            request=direct_resolved,
            task_id="generated-video-e2e-fixture",
            compiler_id="generated-video-e2e-fixture",
            compiler_version="1",
        )
        if activate_shot
        else None
    )
    resolved = prepared.resolved if prepared is not None else direct_resolved
    video_preview = provider.preview(resolved)
    paid_preview = _paid_preview(
        resolved,
        attempt_id=ATTEMPT_ID,
        video_preview=video_preview,
    )
    authorization = _paid_authorization(paid_preview)
    committer = ProductionStateCommitter(
        root,
        video_candidate_preparer=make_p8_video_candidate_preparer(inputs),
        paid_provider_authorizer=(
            lambda exact: authorization if exact == paid_preview else None
        ),
        paid_provider_clock=lambda: authorization.issued_at,
    )
    return (
        inputs,
        provider,
        resolved,
        prepared.binding if prepared is not None else None,
        paid_preview,
        committer,
    )


def test_minimal_cloud_response_restarts_and_stops_at_validated_candidate(
    tmp_path: Path,
) -> None:
    inputs, base_provider, direct_resolved, _, _, _ = _runtime(
        tmp_path,
        status_events=(VideoTaskState.SUCCEEDED,),
        activate_shot=False,
    )
    initial = inputs.project
    initial_shot = initial.shots[0]
    from tests.reference_authoring_fixture import (
        fixture_director_coverage_artifact, fixture_preview_approval, fixture_preview_approval_artifact,
    )
    preview = fixture_preview_approval(identity_waivers=initial_shot.character_ids,
        preview_artifacts=[{"path": "fixture/preview/first-frame.png",
            "sha256": initial.registry.assets[0].sha256, "role": "first_frame"}])
    approval_artifacts = (fixture_director_coverage_artifact(), fixture_preview_approval_artifact(preview))
    approval_references = tuple(SourceReference(kind="user_input",
        reference=a.relative_path.as_posix(), content_hash=a.relative_path.stem) for a in approval_artifacts)
    generated_shot = seal_artifact(
        initial_shot.model_copy(
            update={
                "revision": initial_shot.revision + 1,
                "source_provenance": (*initial_shot.source_provenance, *approval_references),
                "content_hash": "0" * 64,
                "visual_strategy": VisualStrategy.GENERATED_VIDEO,
                "required_asset_roles": (
                    AssetRoleRequirement(
                        role=initial_shot.required_asset_roles[0].role,
                        asset_ids=(),
                        allowed_asset_types=(AssetType.VIDEO,),
                    ),
                    AssetRoleRequirement(
                        role="first_frame",
                        asset_ids=(initial_shot.required_asset_roles[0].asset_ids[0],),
                        allowed_asset_types=(AssetType.IMAGE,),
                    ),
                ),
                "generated_video_rationale": "minimal cloud fixture generation",
                "hybrid_layers": (),
            }
        )
    )
    generated_shot_ref = initial.project.artifacts.shots[0].model_copy(
        update={
            "revision": generated_shot.revision,
            "content_hash": generated_shot.content_hash,
            "path": Path("creative/shots/shot-1-minimal-cloud.yaml"),
        }
    )
    generated_project = seal_artifact(
        initial.project.model_copy(
            update={
                "revision": initial.project.revision + 1,
                "content_hash": "0" * 64,
                "artifacts": initial.project.artifacts.model_copy(
                    update={
                        "shots": (
                            generated_shot_ref,
                            *initial.project.artifacts.shots[1:],
                        )
                    }
                ),
            }
        )
    )
    base_commit = prepare_project_registry_commit(
        manifest=initial.manifest,
        project=generated_project,
        registry=initial.registry,
        attempt_id="minimal-cloud-generated-shot",
    )
    candidate_loaded = initial.model_copy(
        update={
            "project": generated_project,
            "shots": (generated_shot, *initial.shots[1:]),
            "manifest": initial.manifest.model_copy(
                update={"active_project": base_commit.next_project}
            ),
        }
    )
    candidate_graph = build_production_dependency_graph(
        replace(inputs, project=candidate_loaded)
    )
    candidate_states = resolve_dependency_state(
        candidate_graph,
        initial.manifest.dependency_states,
    ).states
    transition = prepare_dependency_graph_transition(
        expected_manifest_revision=initial.manifest.manifest_revision,
        base_dependency_graph=initial.manifest.active_dependency_graph,
        candidate_graph=candidate_graph,
        candidate_dependency_states=candidate_states,
        expected_desired_fingerprints=desired_fingerprints(candidate_graph),
    )
    graph_bytes = _canonical_json_bytes(candidate_graph)
    shot_bytes = _canonical_yaml_bytes(generated_shot)
    commit_request = replace(
        base_commit,
        dependency_graph_transition=transition,
        artifacts=tuple(
            sorted(
                (
                    *base_commit.artifacts,
                    *approval_artifacts,
                    PreparedArtifact(
                        transition.candidate_dependency_graph.path,
                        graph_bytes,
                        hashlib.sha256(graph_bytes).hexdigest(),
                    ),
                    PreparedArtifact(
                        generated_shot_ref.path,
                        shot_bytes,
                        hashlib.sha256(shot_bytes).hexdigest(),
                    ),
                ),
                key=lambda item: item.relative_path.as_posix(),
            )
        ),
    )
    ProductionStateCommitter(tmp_path).commit(commit_request)
    loaded = load_production_project(tmp_path / "project.yaml")
    inputs = replace(inputs, project=loaded)
    assert direct_resolved.activation_scope is not None
    direct_request = direct_resolved.activation_scope.request
    shot = loaded.shots[0]
    source = loaded.registry.assets[0]
    prepared = prepare_generation_execution(
        project=loaded,
        provider=base_provider,
        request=direct_resolved,
        task_id="minimal-cloud-response-fixture",
        compiler_id="generated-video-e2e-fixture",
        compiler_version="1",
    )
    resolved = prepared.resolved
    execution_binding = prepared.binding
    video_preview = base_provider.preview(resolved)
    paid_preview = _paid_preview(
        resolved,
        attempt_id=ATTEMPT_ID,
        video_preview=video_preview,
    )
    authorization = _paid_authorization(paid_preview)
    committer = ProductionStateCommitter(
        tmp_path,
        video_candidate_preparer=make_p8_video_candidate_preparer(inputs),
        paid_provider_authorizer=(
            lambda exact: authorization if exact == paid_preview else None
        ),
        paid_provider_clock=lambda: authorization.issued_at,
    )
    scenario = FakeVideoScenario(
        status_events=(VideoTaskState.SUCCEEDED,),
        provider_file_id=(
            "fake-output-"
            + hashlib.sha256(b"fake-task-1").hexdigest()
        ),
    )
    backend = _MinimalCloudBackend(FIXTURE.read_bytes())
    provider = _MinimalProviderResponseAdapter(
        backend=backend,
        capabilities=base_provider._capabilities,
        artifact_bytes=FIXTURE.read_bytes(),
        scenario=scenario,
    )
    service = VideoGenerationService(committer=committer, provider=provider)
    before = committer._read_manifest()
    service.start(
        attempt_id=ATTEMPT_ID,
        request=resolved,
        execution_binding=execution_binding,
    )
    service.submit_once(
        attempt_id=ATTEMPT_ID,
        paid_preview=paid_preview,
        reservation_id="p8-video-reservation-1",
    )
    service.refresh_once(attempt_id=ATTEMPT_ID)
    committer.settle_paid_provider_reservation(
        attempt_id=ATTEMPT_ID,
        actual_cost_microunits=1_000_000,
    )

    restarted_provider = _MinimalProviderResponseAdapter(
        backend=backend,
        capabilities=base_provider._capabilities,
        artifact_bytes=FIXTURE.read_bytes(),
        scenario=scenario,
    )
    restarted = VideoGenerationService(
        committer=ProductionStateCommitter(
            tmp_path,
            video_candidate_preparer=make_p8_video_candidate_preparer(inputs),
        ),
        provider=restarted_provider,
    )
    restarted.fetch_once(attempt_id=ATTEMPT_ID)
    candidate = restarted.validate_once(attempt_id=ATTEMPT_ID)

    state = candidate.attempts[-1].video_generation_state
    assert state is not None and state.phase is VideoAttemptPhase.CANDIDATE
    assert candidate.active_project == before.active_project
    assert candidate.active_registry == before.active_registry
    assert candidate.active_dependency_graph == before.active_dependency_graph
    assert provider.call_counts.submit == 1
    assert provider.call_counts.status == 1
    assert restarted_provider.call_counts.status == 1
    assert restarted_provider.call_counts.fetch == 1
    assert backend.query_count == 2
    assert provider.provider_responses == [
        {"job_id": "fake-task-1"},
        {
            "job_id": "fake-task-1",
            "status": "succeeded",
            "output_url": "https://offline.invalid/output.mp4?revision=0",
        },
    ]
    assert restarted_provider.provider_responses == [
        {
            "job_id": "fake-task-1",
            "status": "succeeded",
            "output_url": "https://offline.invalid/output.mp4?revision=1",
        }
    ]
    durable_bytes = b"\n".join(_durable_tree_snapshot(tmp_path).values())
    assert b"offline.invalid" not in durable_bytes
    assert b"output_url" not in durable_bytes

    candidate_attempt = candidate.attempts[-1]
    assert candidate_attempt.candidate_registry is not None
    candidate_registry = AssetRegistrySnapshot.model_validate_json(
        (tmp_path / candidate_attempt.candidate_registry.path).read_bytes()
    )
    generated = next(
        asset
        for asset in candidate_registry.assets
        if asset.asset_id == resolved.output_asset_id
    )
    assert generated.video_metadata is not None
    provenance = VideoProvenanceReceipt.model_validate_json(
        (
            tmp_path
            / canonical_video_provenance_receipt_path(
                generated.video_metadata.provenance_receipt_id
            )
        ).read_bytes()
    )
    assert provenance.model_id == resolved.model_id
    assert provenance.profile_sha256 == resolved.provider_profile.profile_sha256

    before_replay = restarted_provider.call_counts
    before_replay_tree = _durable_tree_snapshot(tmp_path)
    with pytest.raises(AiVideoError) as replay:
        restarted.validate_once(attempt_id=ATTEMPT_ID)
    assert replay.value.code is ErrorCode.PRODUCTION_STATE_INVALID
    assert restarted_provider.call_counts == before_replay
    assert _durable_tree_snapshot(tmp_path) == before_replay_tree


def _reach_fetch(
    root: Path,
    *,
    settle: bool = True,
    seal_terminal_frame: bool = False,
    continuity: bool = False,
    commercial: bool = False,
    activate_second_shot: bool = False,
):
    inputs, provider, resolved, execution_binding, paid_preview, committer = _runtime(
        root,
        seal_terminal_frame=seal_terminal_frame,
        continuity=continuity,
        commercial=commercial,
        activate_second_shot=activate_second_shot,
    )
    service = VideoGenerationService(committer=committer, provider=provider)
    service.start(
        attempt_id=ATTEMPT_ID,
        request=resolved,
        execution_binding=execution_binding,
    )
    service.submit_once(
        attempt_id=ATTEMPT_ID,
        paid_preview=paid_preview,
        reservation_id="p8-video-reservation-1",
    )
    service.refresh_once(attempt_id=ATTEMPT_ID)
    with pytest.raises(AiVideoError):
        service.refresh_once(attempt_id=ATTEMPT_ID)
    service.refresh_once(attempt_id=ATTEMPT_ID)
    service.refresh_once(attempt_id=ATTEMPT_ID)
    if settle:
        committer.settle_paid_provider_reservation(
            attempt_id=ATTEMPT_ID,
            actual_cost_microunits=1_000_000,
        )
    return inputs, provider, resolved, committer


def test_terminal_frame_is_extracted_registered_activated_and_replayed_exactly(
    tmp_path: Path,
):
    inputs, provider, resolved, committer = _reach_fetch(
        tmp_path, seal_terminal_frame=True
    )
    service = VideoGenerationService(committer=committer, provider=provider)

    activated = service.fetch_and_activate(attempt_id=ATTEMPT_ID)
    selected = load_production_project(tmp_path / "project.yaml")
    state = activated.attempts[-1].video_generation_state

    assert state is not None
    assert state.terminal_frame_evidence is not None
    assert state.candidate_video_asset_ids == (resolved.output_asset_id,)
    assert state.candidate_continuity_asset_ids == (
        f"{resolved.output_asset_id}:terminal-frame",
    )
    video_asset, terminal_asset = selected.registry.assets[-2:]
    assert video_asset.asset_id == resolved.output_asset_id
    assert video_asset.video_metadata is not None
    provenance_payload = json.loads(
        (
            tmp_path
            / "state/video-generation/provenance"
            / f"{video_asset.video_metadata.provenance_receipt_id}.json"
        ).read_text(encoding="utf-8")
    )
    assert "paid_submit_receipt_fingerprint" in provenance_payload
    assert "local_submit_result_fingerprint" not in provenance_payload
    assert terminal_asset.asset_id == state.terminal_frame_evidence.extracted_asset_id
    assert terminal_asset.input_artifact_ids == (video_asset.asset_id,)
    assert (tmp_path / terminal_asset.artifact_path).read_bytes().startswith(
        b"\x89PNG\r\n\x1a\n"
    )
    evidence_path = tmp_path / state.terminal_frame_evidence.path
    terminal_path = tmp_path / terminal_asset.artifact_path
    before = (evidence_path.read_bytes(), terminal_path.read_bytes())

    replayed = service.fetch_and_activate(attempt_id=ATTEMPT_ID)

    assert replayed == activated
    assert (evidence_path.read_bytes(), terminal_path.read_bytes()) == before


def test_hard_cut_keyframe_activation_reopens_exact_terminal_and_replays_zero_call(
    tmp_path: Path,
) -> None:
    inputs, provider, _, source_committer = _reach_fetch(
        tmp_path,
        seal_terminal_frame=True,
        activate_second_shot=True,
    )
    VideoGenerationService(
        committer=source_committer, provider=provider
    ).fetch_and_activate(attempt_id=ATTEMPT_ID)
    selected = load_production_project(tmp_path / "project.yaml")
    source_state = selected.manifest.attempts[-1].video_generation_state
    assert source_state is not None and source_state.terminal_frame_evidence is not None
    terminal = load_terminal_frame_evidence(
        tmp_path, source_state.terminal_frame_evidence
    )
    from tests.production_generation_execution_factory import approve_fixture_preview
    # The fake image provider below returns these exact predetermined preview bytes.
    inputs = approve_fixture_preview(inputs=replace(inputs, project=selected),
        identity_waivers=selected.shots[1].character_ids,
        preview_artifacts=[{"path": "fixture/preview/first-frame.png",
            "sha256": hashlib.sha256(_p7_png()).hexdigest(), "role": "first_frame"}])
    selected = inputs.project
    target = selected.shots[1]
    character = selected.characters[0]
    scene = selected.scenes[0]
    assets = {asset.asset_id: asset for asset in selected.registry.assets}
    character_asset = assets[character.reference_asset_ids[0]]
    terminal_asset = assets[terminal.extracted_asset_id]
    constraints = ContinuityConstraintSet.create(
        scene_identity={
            "artifact_id": scene.artifact_id,
            "revision": scene.revision,
            "content_hash": scene.content_hash,
        },
        character_identities=(
            {
                "artifact_id": character.artifact_id,
                "revision": character.revision,
                "content_hash": character.content_hash,
            },
        ),
        camera_axis="camera-left-of-door-table-axis",
        framing="hard-cut-medium-from-medium-wide",
        lighting="window-key-camera-left",
        color="neutral-warm-red-scarf",
        motion_direction="screen-left-to-right",
        exit_state="right-hand-on-chair-back",
        entrance_state="right-hand-on-chair-back-continuing",
    )
    request = ImageGenerationRequest.create(
        attempt_id="hard-cut-keyframe-image",
        provider_kind="fake-local",
        model_id="fixture-image-model-1",
        target_shot_id=target.shot_id,
        target_asset_role="first_frame",
        prompt_text="Alice continues from the chair-touch exit state in a new medium framing.",
        negative_prompt_text="identity drift, axis reversal, changed wardrobe",
        parameters=ImageProviderParameters(
            seed=23,
            width=2,
            height=1,
            output_format="png",
            generation_revision=1,
        ),
        references=(
            ImageReferenceBinding(
                role="character",
                creative_artifact_id=character.artifact_id,
                creative_revision=character.revision,
                creative_content_hash=character.content_hash,
                asset_id=character_asset.asset_id,
                asset_sha256=character_asset.sha256,
            ),
            ContinuityTerminalImageReferenceBinding.create(
                role="continuity_terminal",
                terminal_frame=terminal,
                asset_id=terminal_asset.asset_id,
                asset_sha256=terminal_asset.sha256,
                target_shot_id=target.shot_id,
                target_shot_revision=target.revision,
                target_shot_content_hash=target.content_hash,
                constraints=constraints,
            ),
        ),
        base_project=selected.manifest.active_project,
        base_registry=selected.manifest.active_registry,
        base_dependency_graph=selected.manifest.active_dependency_graph,
    )
    preview = ImageGenerationPreview.create(
        request=request,
        reference_total_bytes=character_asset.size_bytes + terminal_asset.size_bytes,
    )
    authorization = ImageGenerationAuthorization.create(
        request=request,
        preview=preview,
        usage_license="fixture-only",
        policy_receipt_id="hard-cut-local-policy",
    )

    class _Provider:
        calls = 0

        def generate(self, candidate, candidate_authorization, permit):
            self.calls += 1
            assert permit._consume_image_generation_permit(
                request_fingerprint=candidate.request_fingerprint
            )
            return make_image_provider_result(
                candidate,
                candidate_authorization,
                _p7_png(),
            )

    image_provider = _Provider()
    prepare = make_p7_image_candidate_preparer(inputs)
    prepare_calls = 0

    def _prepare(*args, **kwargs):
        nonlocal prepare_calls
        prepare_calls += 1
        candidate = prepare(*args, **kwargs)
        return candidate

    image_committer = ProductionStateCommitter(
        tmp_path,
        image_candidate_preparer=_prepare,
    )
    activated = image_committer.generate_image_asset(
        request,
        preview,
        authorization,
        image_provider,
    )
    reopened = load_production_project(tmp_path / "project.yaml")

    assert activated.schema_version == "2.8"
    assert reopened.manifest == activated
    assert request.output_asset_id in {
        asset_id
        for role in reopened.shots[1].required_asset_roles
        for asset_id in role.asset_ids
    }
    replayed = image_committer.generate_image_asset(
        request,
        preview,
        authorization,
        image_provider,
    )
    assert replayed == activated
    assert image_provider.calls == 1
    assert prepare_calls == 1

    keyframe_project = reopened
    target = keyframe_project.shots[1]
    keyframe = next(
        asset
        for asset in keyframe_project.registry.assets
        if asset.asset_id == request.output_asset_id
    )
    hard_cut = HardCutKeyframeBinding.create(
        role="hard_cut_keyframe",
        terminal_frame=terminal,
        keyframe_asset_id=keyframe.asset_id,
        keyframe_asset_sha256=keyframe.sha256,
        keyframe_mime_type="image/png",
        keyframe_width=keyframe.width,
        keyframe_height=keyframe.height,
        keyframe_size_bytes=keyframe.size_bytes,
        keyframe_request_fingerprint=request.request_fingerprint,
        keyframe_provenance_receipt_id=keyframe.creation_receipt_id,
        target_shot_id=target.shot_id,
        target_shot_revision=target.revision,
        target_shot_content_hash=target.content_hash,
        constraints=constraints,
    )
    video_output = VideoOutputRequirement(
        duration_seconds=1,
        width=64,
        height=64,
        fps=24,
        container="mp4",
        mime_type="video/mp4",
        native_audio=False,
    )
    profile_sha = "e" * 64
    video_request = VideoGenerationRequest.create(
        generation_id="hard-cut-video-generation",
        provider_name="fake-hard-cut-video",
        provider_kind="fake_video",
        model_id="fake-h264",
        provider_profile=ProviderProfilePointer(
            profile_id="fake-hard-cut-profile",
            profile_version="v1",
            profile_path=Path(f"provider-profiles/{profile_sha}.json"),
            profile_sha256=profile_sha,
        ),
        target_shot_id=target.shot_id,
        target_shot_revision=target.revision,
        target_shot_content_hash=target.content_hash,
        target_asset_role=target.required_asset_roles[0].role,
        target_visual_strategy="generated_video",
        mode=VideoGenerationMode.IMAGE_TO_VIDEO,
        prompt_text="Alice pulls the chair and sits without changing axis or wardrobe.",
        negative_prompt_text="identity drift, axis reversal, lighting change",
        image_bindings=(
            VideoImageReferenceBinding(
                role="first_frame",
                asset_id=keyframe.asset_id,
                asset_sha256=keyframe.sha256,
                mime_type=keyframe.mime_type,
                width=keyframe.width,
                height=keyframe.height,
                size_bytes=keyframe.size_bytes,
            ),
        ),
        hard_cut_keyframe_binding=hard_cut,
        seal_terminal_frame=True,
        output_requirement=video_output,
        seed=29,
        base_project=keyframe_project.manifest.active_project,
        base_registry=keyframe_project.manifest.active_registry,
        base_dependency_graph=keyframe_project.manifest.active_dependency_graph,
        input_artifact_ids=(target.artifact_id, keyframe.asset_id),
        output_asset_id="video-output-hard-cut-shot-2",
    )
    variant = VideoCapabilityVariant(
        capability_id="fake-hard-cut-i2v",
        provider_kind="fake_video",
        model_id="fake-h264",
        profile_version="v1",
        execution_kind=VideoExecutionKind.REMOTE,
        billing_kind=BillingKind.METERED,
        mode=VideoGenerationMode.IMAGE_TO_VIDEO,
        output=video_output,
        allowed_image_roles=("first_frame",),
        required_first_frame=True,
        max_reference_count=0,
        allowed_image_mime_types=("image/png",),
        max_image_bytes=max(keyframe.size_bytes, 1),
        min_image_width=1,
        min_image_height=1,
        negative_prompt_supported=True,
        seed_supported=True,
        fps_supported=True,
        idempotent_submit=False,
        lookup_supported=False,
        output_recovery_strategy=VideoOutputRecoveryStrategy.REQUERY_BY_EFFECT_ID,
    )
    video_provider = NativeFixtureVideoProvider(
        native_prompt_text="Alice pulls the chair and sits without changing axis or wardrobe.",
        compiler_id="hard-cut-video-fixture",
        capabilities=VideoProviderCapabilities.create(
            provider_name="fake-hard-cut-video", variants=(variant,)
        ),
        artifact_bytes=FIXTURE.read_bytes(),
        scenario=FakeVideoScenario(
            external_effect_id="fake-hard-cut-task-2",
            provider_file_id="fake-hard-cut-file-2",
        ),
    )
    prepared_video = prepare_generation_execution(
        project=keyframe_project,
        provider=video_provider,
        request=video_provider.resolve(video_request),
        task_id="hard-cut-video-fixture",
        compiler_id="hard-cut-video-fixture",
        compiler_version="1",
    )
    resolved_video = prepared_video.resolved
    video_preview = video_provider.preview(resolved_video)
    paid_preview = _paid_preview(
        resolved_video,
        attempt_id="hard-cut-video-attempt",
        video_preview=video_preview,
    )
    paid_authorization = _paid_authorization(paid_preview)
    video_committer = ProductionStateCommitter(
        tmp_path,
        video_candidate_preparer=make_p8_video_candidate_preparer(inputs),
        paid_provider_authorizer=(
            lambda exact: paid_authorization if exact == paid_preview else None
        ),
        paid_provider_clock=lambda: paid_authorization.issued_at,
    )
    video_service = VideoGenerationService(
        committer=video_committer,
        provider=video_provider,
    )
    video_service.start(
        attempt_id="hard-cut-video-attempt",
        request=resolved_video,
        execution_binding=prepared_video.binding,
    )
    video_service.submit_once(
        attempt_id="hard-cut-video-attempt",
        paid_preview=paid_preview,
        reservation_id="hard-cut-video-reservation",
    )
    video_service.refresh_once(attempt_id="hard-cut-video-attempt")
    video_service.refresh_once(attempt_id="hard-cut-video-attempt")
    video_service.refresh_once(attempt_id="hard-cut-video-attempt")
    video_committer.settle_paid_provider_reservation(
        attempt_id="hard-cut-video-attempt",
        actual_cost_microunits=1_000_000,
    )
    video_activated = video_service.fetch_and_activate(
        attempt_id="hard-cut-video-attempt"
    )
    final_project = load_production_project(tmp_path / "project.yaml")
    before_replay = video_provider.call_counts
    video_replayed = video_service.fetch_and_activate(
        attempt_id="hard-cut-video-attempt"
    )

    assert final_project.manifest == video_activated
    assert video_replayed == video_activated
    assert video_provider.call_counts == before_replay
    assert video_provider.call_counts.submit == 1
    assert video_provider.call_counts.fetch == 1
    recovered = ProductionStateCommitter(tmp_path).recover()
    assert recovered.manifest_revision_before == video_activated.manifest_revision
    assert recovered.manifest_revision_after == video_activated.manifest_revision
    assert load_production_project(tmp_path / "project.yaml").manifest == video_activated
    assert video_provider.call_counts == before_replay

    from ai_video.production._image_video_lineage import has_exact_video_successor
    from ai_video.production._image_project_reader import verify_active_image_evidence

    final_shot = next(item for item in final_project.shots if item.shot_id == target.shot_id)
    retained_image = next(item for item in final_project.registry.assets
                          if item.asset_id == resolved_video.image_bindings[0].asset_id)
    assert has_exact_video_successor(final_project, final_shot, retained_image)
    assert not has_exact_video_successor(final_project, final_shot,
        retained_image.model_copy(update={"sha256": "0" * 64}))
    foreign_receipt_shot = final_shot.model_copy(update={"creation_receipt_id": "0" * 64})
    with pytest.raises(AiVideoError, match="P7 image candidate history"):
        verify_active_image_evidence(final_project.model_copy(update={"shots": tuple(
            foreign_receipt_shot if item.shot_id == final_shot.shot_id else item
            for item in final_project.shots)}))

    # Advance the canonical project pointer without another generation effect.
    # The retained image now depends on a historical video candidate, for which
    # the ordinary current-active-video reader no longer runs its full check.
    from ai_video.production.state_commit import (
        prepare_project_registry_commit, prepare_dependency_graph_transition,
        PreparedArtifact, _canonical_json_bytes,
    )
    from ai_video.production.paths import (
        canonical_video_probe_receipt_path, canonical_video_provenance_receipt_path,
    )
    from ai_video.production.registry import registry_semantic_sha256

    later_project = seal_artifact(final_project.project.model_copy(update={
        "revision": final_project.project.revision + 1,
        "content_hash": "0" * 64, "creation_receipt_id": "unrelated-project-revision"}))
    transition = prepare_dependency_graph_transition(
        expected_manifest_revision=final_project.manifest.manifest_revision,
        base_dependency_graph=final_project.manifest.active_dependency_graph,
        candidate_graph=final_project.dependency_graph,
        candidate_dependency_states=final_project.manifest.dependency_states,
        expected_desired_fingerprints=desired_fingerprints(final_project.dependency_graph))
    # Reorder only the video's two appended records, preserving the immutable
    # P7 registry prefix as well as all asset records and graph fingerprints.
    assert {item.asset_id for item in final_project.registry.assets[-2:]} == {
        resolved_video.output_asset_id, f"{resolved_video.output_asset_id}:terminal-frame"}
    later_registry = final_project.registry.model_copy(update={
        "assets": (*final_project.registry.assets[:-2], *reversed(final_project.registry.assets[-2:]))})
    later_registry_hash = registry_semantic_sha256(later_registry)
    later_registry = later_registry.model_copy(update={
        "revision_id": later_registry_hash, "content_hash": later_registry_hash})
    draft = prepare_project_registry_commit(manifest=final_project.manifest,
        project=later_project, registry=later_registry, attempt_id="later-project-revision")
    graph_payload = _canonical_json_bytes(final_project.dependency_graph)
    draft = replace(draft, dependency_graph_transition=transition,
        artifacts=tuple(sorted((*draft.artifacts, PreparedArtifact(
            transition.candidate_dependency_graph.path, graph_payload,
            hashlib.sha256(graph_payload).hexdigest())), key=lambda item: item.relative_path.as_posix())))
    ProductionStateCommitter(tmp_path).commit(draft)
    later = load_production_project(tmp_path / "project.yaml")
    assert later.manifest.active_project != video_activated.active_project
    assert later.manifest.active_registry != video_activated.active_registry
    output_asset = next(item for item in later.registry.assets if item.asset_id == resolved_video.output_asset_id)
    assert has_exact_video_successor(later, final_shot, retained_image)
    replaced_output = output_asset.model_copy(update={"usage_license": "different-output-record"})
    replaced_registry = later.registry.model_copy(update={"assets": tuple(
        replaced_output if item.asset_id == output_asset.asset_id else item for item in later.registry.assets)})
    replaced_bundle = later.model_copy(update={"registry": replaced_registry})
    assert not has_exact_video_successor(replaced_bundle, final_shot, retained_image)
    # The altered record first invalidates the active Registry hash, before P7.
    with pytest.raises(AiVideoError, match="Prepared image evidence is invalid") as rejected:
        verify_active_image_evidence(replaced_bundle)
    assert rejected.value.code is ErrorCode.PRODUCTION_PROJECT_INVALID
    assert rejected.value.retryable is False
    for path in (canonical_video_probe_receipt_path(output_asset.video_metadata.probe_receipt_id),
                 canonical_video_provenance_receipt_path(output_asset.video_metadata.provenance_receipt_id)):
        exact_bytes = (tmp_path / path).read_bytes()
        try:
            (tmp_path / path).write_bytes(b"{}\n")
            with pytest.raises(AiVideoError):
                load_production_project(tmp_path / "project.yaml")
        finally:
            (tmp_path / path).write_bytes(exact_bytes)
    assert load_production_project(tmp_path / "project.yaml").manifest == later.manifest
    assert video_provider.call_counts == before_replay

    (tmp_path / canonical_image_request_path(request.request_fingerprint)).write_text(
        "{}\n", encoding="utf-8"
    )
    with pytest.raises(AiVideoError, match="P7 image candidate history"):
        load_production_project(tmp_path / "project.yaml")


def test_terminal_frame_replay_rejects_tampered_evidence(tmp_path: Path):
    _, provider, _, committer = _reach_fetch(
        tmp_path, seal_terminal_frame=True
    )
    service = VideoGenerationService(committer=committer, provider=provider)
    activated = service.fetch_and_activate(attempt_id=ATTEMPT_ID)
    state = activated.attempts[-1].video_generation_state
    assert state is not None and state.terminal_frame_evidence is not None
    (tmp_path / state.terminal_frame_evidence.path).write_text(
        "{}", encoding="utf-8"
    )

    with pytest.raises(AiVideoError, match="terminal frame evidence"):
        service.fetch_and_activate(attempt_id=ATTEMPT_ID)


def test_active_project_reader_rejects_tampered_terminal_frame_evidence(
    tmp_path: Path,
):
    _, provider, _, committer = _reach_fetch(tmp_path, seal_terminal_frame=True)
    activated = VideoGenerationService(
        committer=committer, provider=provider
    ).fetch_and_activate(attempt_id=ATTEMPT_ID)
    state = activated.attempts[-1].video_generation_state
    assert state is not None and state.terminal_frame_evidence is not None
    (tmp_path / state.terminal_frame_evidence.path).write_text(
        "{}", encoding="utf-8"
    )

    with pytest.raises(AiVideoError, match="terminal frame evidence"):
        load_production_project(tmp_path / "project.yaml")


def test_active_project_reader_rejects_tampered_terminal_extraction_receipt(
    tmp_path: Path,
):
    _, provider, _, committer = _reach_fetch(tmp_path, seal_terminal_frame=True)
    activated = VideoGenerationService(
        committer=committer, provider=provider
    ).fetch_and_activate(attempt_id=ATTEMPT_ID)
    state = activated.attempts[-1].video_generation_state
    assert state is not None and state.terminal_frame_extraction is not None
    (tmp_path / state.terminal_frame_extraction.path).write_text(
        "{}", encoding="utf-8"
    )

    with pytest.raises(AiVideoError, match="terminal frame extraction"):
        load_production_project(tmp_path / "project.yaml")


def test_terminal_extraction_checkpoint_prevents_repeat_after_candidate_failure(
    tmp_path: Path,
):
    inputs, provider, _, _ = _reach_fetch(tmp_path, seal_terminal_frame=True)
    extraction_calls = 0

    def counted_extractor(source: bytes, frame_index: int):
        nonlocal extraction_calls
        extraction_calls += 1
        return _default_terminal_frame_extractor(source, frame_index)

    def failing_preparer(*_args):
        raise RuntimeError("candidate preparation interrupted")

    interrupted = VideoGenerationService(
        committer=ProductionStateCommitter(
            tmp_path, video_candidate_preparer=failing_preparer
        ),
        provider=provider,
    )
    with pytest.raises(RuntimeError, match="interrupted"):
        interrupted.fetch_and_activate(
            attempt_id=ATTEMPT_ID,
            terminal_frame_extractor=counted_extractor,
        )
    checkpointed = ProductionStateCommitter(tmp_path)._read_manifest()
    checkpoint_state = checkpointed.attempts[-1].video_generation_state
    assert checkpoint_state is not None
    assert checkpoint_state.terminal_frame_extraction is not None
    assert extraction_calls == 1
    ProductionStateCommitter(tmp_path).recover()

    resumed = VideoGenerationService(
        committer=ProductionStateCommitter(
            tmp_path,
            video_candidate_preparer=make_p8_video_candidate_preparer(inputs),
        ),
        provider=provider,
    )
    resumed.fetch_and_activate(
        attempt_id=ATTEMPT_ID,
        terminal_frame_extractor=counted_extractor,
    )

    assert extraction_calls == 1


class _CountingDurableContinuityReviewer:
    def __init__(
        self,
        *,
        fail_during_evaluation: bool = False,
        identity_match: bool = True,
        coverage_complete: bool = True,
    ) -> None:
        self.calls = 0
        self.fail_during_evaluation = fail_during_evaluation
        self.identity_match = identity_match
        self.coverage_complete = coverage_complete
        self.intent: ContinuityEvaluationIntent | None = None

    def create_intent(self, request, measured, qa_policy_content_hash):
        binding = request.continuity_binding
        original = request.activation_scope.request
        assert binding is not None
        self.intent = ContinuityEvaluationIntent.create(
            source_shot_id=binding.terminal_frame.source_shot_id,
            target_shot_id=original.target_shot_id,
            target_shot_content_hash=original.target_shot_content_hash,
            resolved_generation_hash=request.resolved_generation_hash,
            artifact_sha256=measured.artifact_sha256,
            continuity_constraints_hash=binding.constraints.content_hash,
            qa_policy_content_hash=qa_policy_content_hash,
            evaluator=CONTINUITY_EVALUATOR,
            evaluator_profile_content_hash="f" * 64,
        )
        return self.intent

    def __call__(self, held_fd, request, measured, qa_policy_content_hash):
        del held_fd
        self.calls += 1
        if self.fail_during_evaluation:
            raise RuntimeError("evaluator interrupted after durable intent")
        assert self.intent is not None
        binding = request.continuity_binding
        original = request.activation_scope.request
        assert binding is not None
        return GeneratedShotContinuityEvidence.create(
            source_shot_id=binding.terminal_frame.source_shot_id,
            target_shot_id=original.target_shot_id,
            target_shot_content_hash=original.target_shot_content_hash,
            resolved_generation_hash=request.resolved_generation_hash,
            artifact_sha256=measured.artifact_sha256,
            continuity_constraints_hash=binding.constraints.content_hash,
            qa_policy_content_hash=qa_policy_content_hash,
            evaluator=CONTINUITY_EVALUATOR,
            strength=EvidenceStrength.HUMAN,
            coverage_complete=self.coverage_complete,
            identity_match=self.identity_match,
            camera_axis_match=True,
            framing_match=True,
            motion_direction_match=True,
            entrance_state_match=True,
            exit_state_match=True,
            unexpected_reentry=False,
            evaluation_fingerprint=self.intent.evaluation_fingerprint,
            rationale="Fixture human reviewed every exact continuity dimension.",
        )


class _CountingCommercialShotReviewer:
    def __init__(
        self,
        *,
        verdict: QaVerdict = QaVerdict.PASS,
        fail_during_evaluation: bool = False,
    ) -> None:
        self.calls = 0
        self.verdict = verdict
        self.fail_during_evaluation = fail_during_evaluation
        self.intent: CommercialShotEvaluationIntent | None = None

    def create_intent(self, request, measured, qa_policy_content_hash):
        binding = request.commercial_binding
        assert binding is not None
        self.intent = CommercialShotEvaluationIntent.create(
            binding=binding,
            resolved_generation_hash=request.resolved_generation_hash,
            artifact_sha256=measured.artifact_sha256,
            measured_metadata_hash=canonical_sha256(measured),
            qa_policy_content_hash=qa_policy_content_hash,
            evaluator=COMMERCIAL_EVALUATOR,
            evaluator_profile_content_hash=binding.profile_content_hash,
        )
        return self.intent

    def __call__(self, held_fd, request, measured, intent):
        del held_fd, measured
        self.calls += 1
        if self.fail_during_evaluation:
            raise RuntimeError("commercial evaluator interrupted")
        assert self.intent == intent
        binding = request.commercial_binding
        assert binding is not None
        return GeneratedCommercialShotEvidence.create(
            intent=intent,
            strength=EvidenceStrength.HUMAN,
            findings=tuple(
                EcommerceRequirementFinding(
                    requirement_id=requirement_id,
                    verdict=self.verdict if index == 0 else QaVerdict.PASS,
                    rationale=f"reviewed {requirement_id}",
                )
                for index, requirement_id in enumerate(
                    binding.applicable_requirement_ids
                )
            ),
        )


def test_commercial_shot_pass_checkpoints_before_activation_and_reopens(
    tmp_path: Path,
) -> None:
    _, provider, resolved, committer = _reach_fetch(tmp_path, commercial=True)
    service = VideoGenerationService(committer=committer, provider=provider)
    service.fetch_once(attempt_id=ATTEMPT_ID)
    reviewer = _CountingCommercialShotReviewer()

    activated = service.fetch_and_activate(
        attempt_id=ATTEMPT_ID,
        commercial_reviewer=reviewer,
    )

    assert reviewer.calls == 1
    state = activated.attempts[-1].video_generation_state
    assert state is not None
    assert state.phase is VideoAttemptPhase.ACTIVATE
    assert state.commercial_evaluation is not None
    assert state.commercial_evaluation.evidence is not None
    loaded = load_production_project(tmp_path / "project.yaml")
    asset = next(
        item for item in loaded.registry.assets if item.asset_id == resolved.output_asset_id
    )
    assert asset.video_metadata is not None
    probe = VideoProbeReceipt.model_validate_json(
        (
            tmp_path
            / "state/video-generation/probes"
            / f"{asset.video_metadata.probe_receipt_id}.json"
        ).read_bytes()
    )
    assert probe.commercial_evidence is not None
    assert probe.commercial_evidence.content_hash == (
        state.commercial_evaluation.evidence.content_hash
    )
    downgraded = activated.model_dump(mode="python")
    downgraded["schema_version"] = "2.12"
    with pytest.raises(ValidationError, match="Commercial Shot evaluation state"):
        ProductionManifest.model_validate(downgraded)


def test_commercial_candidate_rejects_current_policy_replacement(
    tmp_path: Path,
) -> None:
    _, provider, _, committer = _reach_fetch(tmp_path, commercial=True)
    service = VideoGenerationService(committer=committer, provider=provider)
    service.fetch_once(attempt_id=ATTEMPT_ID)
    service.validate_once(
        attempt_id=ATTEMPT_ID,
        commercial_reviewer=_CountingCommercialShotReviewer(),
    )
    loaded = load_production_project(tmp_path / "project.yaml")
    assert loaded.qa_policy is not None
    replacement = seal_artifact(
        loaded.qa_policy.model_copy(
            update={
                "artifact_id": "qa-policy-commercial-replacement",
                "revision": loaded.qa_policy.revision + 1,
                "content_hash": "0" * 64,
                "semantic_authorities": (
                    ToolIdentity(name="replacement-evaluator", version="1"),
                ),
            }
        )
    )
    current = committer._read_manifest()
    committer.activate_qa_policy(
        replacement,
        expected_manifest_revision=current.manifest_revision,
        attempt_id="replace-commercial-policy",
    )

    with pytest.raises(AiVideoError) as stale:
        service.activate_once(attempt_id=ATTEMPT_ID)

    assert stale.value.code is ErrorCode.PRODUCTION_STATE_INVALID


def test_historical_commercial_pass_rejects_original_policy_byte_change(
    tmp_path: Path,
) -> None:
    _, provider, _, committer = _reach_fetch(tmp_path, commercial=True)
    service = VideoGenerationService(committer=committer, provider=provider)
    service.fetch_once(attempt_id=ATTEMPT_ID)
    service.fetch_and_activate(
        attempt_id=ATTEMPT_ID,
        commercial_reviewer=_CountingCommercialShotReviewer(),
    )
    loaded = load_production_project(tmp_path / "project.yaml")
    assert loaded.qa_policy is not None
    original_pointer = loaded.manifest.active_qa_policy
    assert original_pointer is not None
    checkpoint = next(
        item.video_generation_state.commercial_evaluation
        for item in loaded.manifest.attempts
        if item.attempt_id == ATTEMPT_ID
    )
    assert checkpoint.qa_policy == original_pointer
    revised = seal_artifact(loaded.qa_policy.model_copy(update={
        "revision": loaded.qa_policy.revision + 1,
        "policy_version": loaded.qa_policy.policy_version + "-later",
        "creation_receipt_id": loaded.qa_policy.creation_receipt_id + "-later",
        "content_hash": "0" * 64,
    }))
    committer.activate_qa_policy(
        revised,
        expected_manifest_revision=loaded.manifest.manifest_revision,
        attempt_id="later-commercial-pass-policy",
    )
    assert load_production_project(tmp_path / "project.yaml").qa_policy == revised
    checkpoint_after_qa = service.current_activated_commercial_checkpoint(
        attempt_id=ATTEMPT_ID
    )
    assert checkpoint_after_qa is not None
    assert checkpoint_after_qa.verdict is QaVerdict.PASS

    policy_path = tmp_path / original_pointer.path
    policy_path.write_bytes(policy_path.read_bytes() + b"\n")
    with pytest.raises(AiVideoError) as tampered:
        load_production_project(tmp_path / "project.yaml")
    assert tampered.value.code is ErrorCode.PRODUCTION_PROJECT_INVALID


@pytest.mark.parametrize("verdict", (QaVerdict.FAIL, QaVerdict.NOT_EVALUATED))
def test_historical_commercial_nonpass_rejects_original_policy_byte_change(
    tmp_path: Path, verdict: QaVerdict
) -> None:
    _, provider, _, committer = _reach_fetch(tmp_path, commercial=True)
    service = VideoGenerationService(committer=committer, provider=provider)
    service.fetch_once(attempt_id=ATTEMPT_ID)
    with pytest.raises(AiVideoError) as nonpass:
        service.validate_once(
            attempt_id=ATTEMPT_ID,
            commercial_reviewer=_CountingCommercialShotReviewer(verdict=verdict),
        )
    assert nonpass.value.code is ErrorCode.REVIEW_EVIDENCE_INVALID
    loaded = load_production_project(tmp_path / "project.yaml")
    assert loaded.qa_policy is not None
    original_pointer = loaded.manifest.active_qa_policy
    assert original_pointer is not None
    revised = seal_artifact(loaded.qa_policy.model_copy(update={
        "revision": loaded.qa_policy.revision + 1,
        "policy_version": loaded.qa_policy.policy_version + "-later",
        "creation_receipt_id": loaded.qa_policy.creation_receipt_id + "-later",
        "content_hash": "0" * 64,
    }))
    committer.activate_qa_policy(
        revised,
        expected_manifest_revision=loaded.manifest.manifest_revision,
        attempt_id="later-commercial-nonpass-policy",
    )
    assert load_production_project(tmp_path / "project.yaml").qa_policy == revised

    policy_path = tmp_path / original_pointer.path
    policy_path.write_bytes(policy_path.read_bytes() + b"\n")
    with pytest.raises(AiVideoError) as tampered:
        load_production_project(tmp_path / "project.yaml")
    assert tampered.value.code is ErrorCode.PRODUCTION_PROJECT_INVALID


def test_commercial_start_rejects_caller_supplied_unapproved_product_hashes(
    tmp_path: Path,
) -> None:
    _, provider, resolved, execution_binding, _, committer = _runtime(
        tmp_path,
        commercial=True,
        commercial_unapproved_product=True,
    )
    service = VideoGenerationService(committer=committer, provider=provider)

    with pytest.raises(AiVideoError) as rejected:
        service.start(
            attempt_id=ATTEMPT_ID,
            request=resolved,
            execution_binding=execution_binding,
        )

    assert rejected.value.code is ErrorCode.PRODUCTION_STATE_INVALID
    assert provider.call_counts.submit == 0


def test_paid_ecommerce_facade_enforces_real_service_barrier_and_replay(
    tmp_path: Path,
) -> None:
    _, provider, resolved, execution_binding, paid_preview, committer = _runtime(
        tmp_path,
        commercial=True,
        status_events=(VideoTaskState.SUCCEEDED,),
    )
    service = VideoGenerationService(committer=committer, provider=provider)
    facade = EcommerceVideoGenerationFacade(
        service=service,
        attempt_id=ATTEMPT_ID,
        request=resolved,
        lane="paid",
        paid_preview=paid_preview,
        reservation_id="p8-video-reservation-1",
        commercial_reviewer=_CountingCommercialShotReviewer(),
        before_validate=lambda: committer.settle_paid_provider_reservation(
            attempt_id=ATTEMPT_ID,
            actual_cost_microunits=1_000_000,
        ),
        execution_binding=execution_binding,
    )
    handoff = _commercial_handoff(resolved.commercial_binding.target_shot_id)

    result = run_ecommerce_ad_generation(
        handoff,
        facades={resolved.commercial_binding.target_shot_id: facade},
    )
    first_counts = provider.call_counts
    replay = run_ecommerce_ad_generation(
        handoff,
        facades={resolved.commercial_binding.target_shot_id: facade},
    )

    assert result.complete is True
    assert replay.complete is True
    assert provider.call_counts == first_counts
    assert first_counts.submit == 1
    assert first_counts.status == 1
    assert first_counts.fetch == 1


@pytest.mark.parametrize("preexisting_attempt", (True, False))
def test_paid_ecommerce_resume_rejects_durable_request_mismatch_before_effect(
    tmp_path: Path,
    preexisting_attempt: bool,
) -> None:
    expected_root = tmp_path / "expected"
    durable_root = tmp_path / "durable"
    _, _, expected_request, expected_execution_binding, _, _ = _runtime(expected_root, commercial=True)
    _, provider, durable_request, durable_execution_binding, durable_preview, committer = _runtime(
        durable_root,
        commercial=True,
        commercial_plan_hash="b" * 64,
        status_events=(VideoTaskState.SUCCEEDED,),
    )
    service = VideoGenerationService(committer=committer, provider=provider)
    if preexisting_attempt:
        service.start(
            attempt_id=ATTEMPT_ID,
            request=durable_request,
            execution_binding=durable_execution_binding,
        )
    binding = expected_request.commercial_binding
    assert binding is not None
    facade = EcommerceVideoGenerationFacade(
        service=service,
        attempt_id=ATTEMPT_ID,
        request=expected_request,
        lane="paid",
        paid_preview=durable_preview,
        reservation_id="p8-video-reservation-1",
        commercial_reviewer=_CountingCommercialShotReviewer(),
        execution_binding=expected_execution_binding,
    )
    competing_start_done = preexisting_attempt

    def start_competing_request_after_preflight() -> bool:
        nonlocal competing_start_done
        if not competing_start_done:
            service.start(
                attempt_id=ATTEMPT_ID,
                request=durable_request,
                execution_binding=durable_execution_binding,
            )
            competing_start_done = True
        return False

    result = run_ecommerce_ad_generation(
        _commercial_handoff(binding.target_shot_id),
        facades={binding.target_shot_id: facade},
        stop_requested=start_competing_request_after_preflight,
    )

    assert result.stop_reason is EcommerceStopReason.CHECKPOINT_INVALID
    assert provider.call_counts.submit == 0
    assert provider.call_counts.status == 0
    assert provider.call_counts.fetch == 0


def test_paid_ecommerce_duplicate_coordinator_claims_poll_once(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, provider, resolved, execution_binding, paid_preview, committer = _runtime(
        tmp_path,
        commercial=True,
        status_events=(VideoTaskState.SUCCEEDED,),
    )
    service = VideoGenerationService(committer=committer, provider=provider)
    service.start(
        attempt_id=ATTEMPT_ID,
        request=resolved,
        execution_binding=execution_binding,
    )
    service.submit_once(
        attempt_id=ATTEMPT_ID,
        paid_preview=paid_preview,
        reservation_id="p8-video-reservation-1",
    )
    facade = EcommerceVideoGenerationFacade(
        service=service,
        attempt_id=ATTEMPT_ID,
        request=resolved,
        lane="paid",
        paid_preview=paid_preview,
        reservation_id="p8-video-reservation-1",
        commercial_reviewer=_CountingCommercialShotReviewer(),
        before_validate=lambda: committer.settle_paid_provider_reservation(
            attempt_id=ATTEMPT_ID,
            actual_cost_microunits=1_000_000,
        ),
        execution_binding=execution_binding,
    )
    binding = resolved.commercial_binding
    assert binding is not None
    handoff = _commercial_handoff(binding.target_shot_id)
    first_poll_entered = threading.Event()
    release_first_poll = threading.Event()
    poll_invocations = 0
    original_get_status = provider.get_status

    def blocking_get_status(*args, **kwargs):
        nonlocal poll_invocations
        poll_invocations += 1
        if poll_invocations == 1:
            first_poll_entered.set()
            assert release_first_poll.wait(timeout=10)
        return original_get_status(*args, **kwargs)

    monkeypatch.setattr(provider, "get_status", blocking_get_status)
    results = []

    first = threading.Thread(
        target=lambda: results.append(
            run_ecommerce_ad_generation(
                handoff,
                facades={binding.target_shot_id: facade},
            )
        )
    )
    first.start()
    assert first_poll_entered.wait(timeout=10)
    duplicate = run_ecommerce_ad_generation(
        handoff,
        facades={binding.target_shot_id: facade},
    )
    release_first_poll.set()
    first.join(timeout=10)

    assert first.is_alive() is False
    assert poll_invocations == 1
    assert duplicate.stop_reason is EcommerceStopReason.SERVICE_STOP
    assert results[0].complete is True


@pytest.mark.parametrize("verdict", (QaVerdict.FAIL, QaVerdict.NOT_EVALUATED))
def test_commercial_shot_nonpass_is_durable_and_never_reruns_reviewer(
    tmp_path: Path,
    verdict: QaVerdict,
) -> None:
    _, provider, _, committer = _reach_fetch(tmp_path, commercial=True)
    service = VideoGenerationService(committer=committer, provider=provider)
    service.fetch_once(attempt_id=ATTEMPT_ID)
    reviewer = _CountingCommercialShotReviewer(verdict=verdict)

    with pytest.raises(AiVideoError) as first:
        service.fetch_and_activate(
            attempt_id=ATTEMPT_ID,
            commercial_reviewer=reviewer,
        )
    assert first.value.code is ErrorCode.REVIEW_EVIDENCE_INVALID
    assert reviewer.calls == 1

    with pytest.raises(AiVideoError) as replay:
        service.fetch_and_activate(
            attempt_id=ATTEMPT_ID,
            commercial_reviewer=reviewer,
        )
    assert replay.value.code is ErrorCode.REVIEW_EVIDENCE_INVALID
    assert reviewer.calls == 1


def test_commercial_shot_intent_only_requires_explicit_recovery(
    tmp_path: Path,
) -> None:
    _, provider, _, committer = _reach_fetch(tmp_path, commercial=True)
    service = VideoGenerationService(committer=committer, provider=provider)
    service.fetch_once(attempt_id=ATTEMPT_ID)
    reviewer = _CountingCommercialShotReviewer(fail_during_evaluation=True)

    with pytest.raises(AiVideoError) as interrupted:
        service.fetch_and_activate(
            attempt_id=ATTEMPT_ID,
            commercial_reviewer=reviewer,
        )
    assert interrupted.value.code is ErrorCode.REVIEW_EVIDENCE_INVALID
    assert reviewer.calls == 1

    with pytest.raises(AiVideoError) as replay:
        service.fetch_and_activate(
            attempt_id=ATTEMPT_ID,
            commercial_reviewer=reviewer,
        )
    assert replay.value.code is ErrorCode.PRODUCTION_STATE_OUTCOME_UNKNOWN
    assert reviewer.calls == 1


def test_commercial_not_evaluated_evidence_repair_reuses_media_without_submit(
    tmp_path: Path,
) -> None:
    _, provider, _, committer = _reach_fetch(tmp_path, commercial=True)
    service = VideoGenerationService(committer=committer, provider=provider)
    service.fetch_once(attempt_id=ATTEMPT_ID)
    first_reviewer = _CountingCommercialShotReviewer(
        verdict=QaVerdict.NOT_EVALUATED
    )

    with pytest.raises(AiVideoError) as first:
        service.validate_once(
            attempt_id=ATTEMPT_ID,
            commercial_reviewer=first_reviewer,
        )
    assert first.value.code is ErrorCode.REVIEW_EVIDENCE_INVALID
    before = committer._read_manifest()
    before_state = before.attempts[-1].video_generation_state
    assert before_state is not None
    assert before_state.commercial_evaluation is not None
    assert before_state.commercial_evaluation.evidence is not None
    before_evidence = before_state.commercial_evaluation.evidence.content_hash
    submit_calls = provider.call_counts.submit

    repaired_reviewer = _CountingCommercialShotReviewer(verdict=QaVerdict.PASS)
    repaired_reviewer.intent = first_reviewer.intent
    service.validate_once(
        attempt_id=ATTEMPT_ID,
        commercial_reviewer=repaired_reviewer,
        repair_commercial_evidence=True,
    )
    service.activate_once(attempt_id=ATTEMPT_ID)

    after = committer._read_manifest()
    after_state = after.attempts[-1].video_generation_state
    assert after_state is not None
    assert after_state.phase is VideoAttemptPhase.ACTIVATE
    assert after_state.commercial_evaluation is not None
    assert after_state.commercial_evaluation.evidence is not None
    assert after_state.commercial_evaluation.evidence.content_hash != before_evidence
    assert repaired_reviewer.calls == 1
    assert provider.call_counts.submit == submit_calls


def test_known_duplicate_evidence_repair_preserves_prior_checkpoint(
    tmp_path: Path,
) -> None:
    _, provider, _, committer = _reach_fetch(tmp_path, commercial=True)
    service = VideoGenerationService(committer=committer, provider=provider)
    service.fetch_once(attempt_id=ATTEMPT_ID)
    first_reviewer = _CountingCommercialShotReviewer(
        verdict=QaVerdict.NOT_EVALUATED
    )
    with pytest.raises(AiVideoError):
        service.validate_once(
            attempt_id=ATTEMPT_ID,
            commercial_reviewer=first_reviewer,
        )
    before = committer._read_manifest()
    previous = before.attempts[-1].video_generation_state.commercial_evaluation
    assert previous is not None and previous.evidence is not None
    submit_calls = provider.call_counts.submit

    duplicate_reviewer = _CountingCommercialShotReviewer(
        verdict=QaVerdict.NOT_EVALUATED
    )
    duplicate_reviewer.intent = first_reviewer.intent
    with pytest.raises(AiVideoError) as duplicate:
        service.validate_once(
            attempt_id=ATTEMPT_ID,
            commercial_reviewer=duplicate_reviewer,
            repair_commercial_evidence=True,
        )
    assert duplicate.value.code is ErrorCode.REVIEW_EVIDENCE_INVALID
    after = committer._read_manifest()
    retained = after.attempts[-1].video_generation_state.commercial_evaluation
    assert retained is not None
    assert retained.phase is CommercialShotEvaluationPhase.EVIDENCED
    assert retained.evidence == previous.evidence
    assert provider.call_counts.submit == submit_calls

    passing_reviewer = _CountingCommercialShotReviewer(verdict=QaVerdict.PASS)
    passing_reviewer.intent = first_reviewer.intent
    service.validate_once(
        attempt_id=ATTEMPT_ID,
        commercial_reviewer=passing_reviewer,
        repair_commercial_evidence=True,
    )
    assert provider.call_counts.submit == submit_calls


def test_interrupted_commercial_evidence_repair_is_unknown_and_not_repeated(
    tmp_path: Path,
) -> None:
    _, provider, _, committer = _reach_fetch(tmp_path, commercial=True)
    service = VideoGenerationService(committer=committer, provider=provider)
    service.fetch_once(attempt_id=ATTEMPT_ID)
    first_reviewer = _CountingCommercialShotReviewer(
        verdict=QaVerdict.NOT_EVALUATED
    )
    with pytest.raises(AiVideoError):
        service.validate_once(
            attempt_id=ATTEMPT_ID,
            commercial_reviewer=first_reviewer,
        )
    before = committer._read_manifest().attempts[-1].video_generation_state
    assert before is not None
    assert before.commercial_evaluation is not None
    prior_evidence = before.commercial_evaluation.evidence
    assert prior_evidence is not None

    repair_reviewer = _CountingCommercialShotReviewer(
        fail_during_evaluation=True
    )
    repair_reviewer.intent = first_reviewer.intent
    with pytest.raises(AiVideoError) as interrupted:
        service.validate_once(
            attempt_id=ATTEMPT_ID,
            commercial_reviewer=repair_reviewer,
            repair_commercial_evidence=True,
        )
    assert interrupted.value.code is ErrorCode.REVIEW_EVIDENCE_INVALID
    assert repair_reviewer.calls == 1
    interrupted_state = committer._read_manifest().attempts[-1].video_generation_state
    assert interrupted_state is not None
    assert interrupted_state.commercial_evaluation is not None
    assert (
        interrupted_state.commercial_evaluation.phase
        is CommercialShotEvaluationPhase.INTENT
    )
    assert interrupted_state.commercial_evaluation.evidence_history == (prior_evidence,)

    with pytest.raises(AiVideoError) as replay:
        service.validate_once(
            attempt_id=ATTEMPT_ID,
            commercial_reviewer=repair_reviewer,
            repair_commercial_evidence=True,
        )
    assert replay.value.code is ErrorCode.PRODUCTION_STATE_INVALID
    assert repair_reviewer.calls == 1


def test_repaired_evidence_write_without_manifest_commit_is_not_repeated(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, provider, _, committer = _reach_fetch(tmp_path, commercial=True)
    service = VideoGenerationService(committer=committer, provider=provider)
    service.fetch_once(attempt_id=ATTEMPT_ID)
    first_reviewer = _CountingCommercialShotReviewer(
        verdict=QaVerdict.NOT_EVALUATED
    )
    with pytest.raises(AiVideoError):
        service.validate_once(
            attempt_id=ATTEMPT_ID,
            commercial_reviewer=first_reviewer,
        )

    repaired_reviewer = _CountingCommercialShotReviewer(verdict=QaVerdict.PASS)
    repaired_reviewer.intent = first_reviewer.intent
    original_write = committer._write_manifest_atomic
    writes = 0

    def fail_evidence_manifest_write(manifest):
        nonlocal writes
        writes += 1
        if writes == 2:
            raise RuntimeError("fixture interrupted after immutable evidence write")
        return original_write(manifest)

    monkeypatch.setattr(
        committer,
        "_write_manifest_atomic",
        fail_evidence_manifest_write,
    )
    with pytest.raises(RuntimeError, match="immutable evidence write"):
        service.validate_once(
            attempt_id=ATTEMPT_ID,
            commercial_reviewer=repaired_reviewer,
            repair_commercial_evidence=True,
        )
    assert repaired_reviewer.calls == 1
    state = committer._read_manifest().attempts[-1].video_generation_state
    assert state is not None
    assert state.commercial_evaluation is not None
    assert state.commercial_evaluation.phase is CommercialShotEvaluationPhase.INTENT

    monkeypatch.setattr(committer, "_write_manifest_atomic", original_write)
    with pytest.raises(AiVideoError) as replay:
        service.validate_once(
            attempt_id=ATTEMPT_ID,
            commercial_reviewer=repaired_reviewer,
            repair_commercial_evidence=True,
        )
    assert replay.value.code is ErrorCode.PRODUCTION_STATE_INVALID
    assert repaired_reviewer.calls == 1

def test_commercial_shot_validate_once_cannot_bypass_missing_reviewer(
    tmp_path: Path,
) -> None:
    _, provider, _, committer = _reach_fetch(tmp_path, commercial=True)
    service = VideoGenerationService(committer=committer, provider=provider)
    service.fetch_once(attempt_id=ATTEMPT_ID)

    with pytest.raises(AiVideoError) as rejected:
        service.validate_once(attempt_id=ATTEMPT_ID)

    assert rejected.value.code is ErrorCode.PRODUCTION_STATE_INVALID
    state = committer._read_manifest().attempts[-1].video_generation_state
    assert state is not None and state.phase is VideoAttemptPhase.VALIDATE
    assert state.commercial_evaluation is None


def test_continuity_and_commercial_share_one_authoritative_probe(
    tmp_path: Path,
) -> None:
    _, provider, resolved, committer = _reach_fetch(
        tmp_path,
        continuity=True,
        commercial=True,
    )
    service = VideoGenerationService(committer=committer, provider=provider)
    service.fetch_once(attempt_id=ATTEMPT_ID)
    activated = service.fetch_and_activate(
        attempt_id=ATTEMPT_ID,
        continuity_reviewer=_CountingDurableContinuityReviewer(),
        commercial_reviewer=_CountingCommercialShotReviewer(),
    )

    state = activated.attempts[-1].video_generation_state
    assert state is not None and state.continuity_evaluation is not None
    assert state.commercial_evaluation is not None
    assert state.continuity_evaluation.probe is not None
    probe = VideoProbeReceipt.model_validate_json(
        (tmp_path / state.continuity_evaluation.probe.path).read_bytes()
    )
    assert probe.continuity_evidence is not None
    assert probe.commercial_evidence is not None
    loaded = load_production_project(tmp_path / "project.yaml")
    asset = next(
        item for item in loaded.registry.assets if item.asset_id == resolved.output_asset_id
    )
    assert asset.video_metadata is not None
    assert asset.video_metadata.probe_receipt_id == probe.content_hash


def test_new_commercial_attempt_rejects_manifest_212_before_provider_submit(
    tmp_path: Path,
) -> None:
    _, provider, resolved, execution_binding, _, committer = _runtime(tmp_path, commercial=True)
    manifest_path = tmp_path / "state/manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["schema_version"] = "2.12"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    before = provider.call_counts

    with pytest.raises(AiVideoError) as rejected:
            VideoGenerationService(committer=committer, provider=provider).start(
                attempt_id=ATTEMPT_ID,
                request=resolved,
                execution_binding=execution_binding,
            )

    assert rejected.value.code is ErrorCode.PRODUCTION_STATE_INVALID
    assert provider.call_counts == before
    assert provider.call_counts.submit == 0


def test_commercial_evidence_checkpoint_prevents_repeat_after_candidate_failure(
    tmp_path: Path,
) -> None:
    inputs, provider, _, committer = _reach_fetch(tmp_path, commercial=True)
    VideoGenerationService(committer=committer, provider=provider).fetch_once(
        attempt_id=ATTEMPT_ID
    )
    reviewer = _CountingCommercialShotReviewer()

    def failing_preparer(*_args):
        raise RuntimeError("candidate preparation interrupted")

    interrupted = VideoGenerationService(
        committer=ProductionStateCommitter(
            tmp_path,
            video_candidate_preparer=failing_preparer,
        ),
        provider=provider,
    )
    with pytest.raises(RuntimeError, match="interrupted"):
        interrupted.fetch_and_activate(
            attempt_id=ATTEMPT_ID,
            commercial_reviewer=reviewer,
        )
    assert reviewer.calls == 1
    checkpointed = ProductionStateCommitter(tmp_path)._read_manifest()
    state = checkpointed.attempts[-1].video_generation_state
    assert state is not None and state.commercial_evaluation is not None
    assert state.commercial_evaluation.evidence is not None
    ProductionStateCommitter(tmp_path).recover()

    resumed = VideoGenerationService(
        committer=ProductionStateCommitter(
            tmp_path,
            video_candidate_preparer=make_p8_video_candidate_preparer(inputs),
        ),
        provider=provider,
    )
    resumed.fetch_and_activate(attempt_id=ATTEMPT_ID)

    assert reviewer.calls == 1


def test_continuity_fail_checkpoints_probe_and_provenance_before_adjudication(
    tmp_path: Path,
) -> None:
    _, provider, _, committer = _reach_fetch(tmp_path, continuity=True)
    VideoGenerationService(committer=committer, provider=provider).fetch_once(
        attempt_id=ATTEMPT_ID
    )

    with pytest.raises(AiVideoError) as rejected:
        VideoGenerationService(committer=committer, provider=provider).fetch_and_activate(
            attempt_id=ATTEMPT_ID,
            continuity_reviewer=_CountingDurableContinuityReviewer(
                identity_match=False
            ),
        )

    assert rejected.value.code is ErrorCode.REVIEW_EVIDENCE_INVALID
    checkpointed = ProductionStateCommitter(tmp_path)._read_manifest()
    state = checkpointed.attempts[-1].video_generation_state
    assert state is not None and state.continuity_evaluation is not None
    assert state.continuity_evaluation.probe is not None
    assert state.continuity_evaluation.provenance is not None
    assert (tmp_path / state.continuity_evaluation.probe.path).is_file()
    assert (tmp_path / state.continuity_evaluation.provenance.path).is_file()
    load_production_project(tmp_path / "project.yaml")


def test_historical_manifest_29_evidenced_replay_reuses_evaluator_evidence(
    tmp_path: Path,
) -> None:
    _, provider, _, committer = _reach_fetch(tmp_path, continuity=True)
    VideoGenerationService(committer=committer, provider=provider).fetch_once(
        attempt_id=ATTEMPT_ID
    )
    original = _CountingDurableContinuityReviewer(identity_match=False)
    service = VideoGenerationService(committer=committer, provider=provider)
    with pytest.raises(AiVideoError):
        service.fetch_and_activate(
            attempt_id=ATTEMPT_ID,
            continuity_reviewer=original,
        )

    manifest = committer._read_manifest()
    attempt = manifest.attempts[-1]
    state = attempt.video_generation_state
    assert state is not None and state.continuity_evaluation is not None
    historical_evaluation = state.continuity_evaluation.model_copy(
        update={"probe": None, "provenance": None}
    )
    historical_state = state.model_copy(
        update={"continuity_evaluation": historical_evaluation}
    )
    historical_attempt = attempt.model_copy(
        update={"video_generation_state": historical_state}
    )
    historical = manifest.model_copy(
        update={
            "schema_version": "2.9",
            "attempts": (*manifest.attempts[:-1], historical_attempt),
        }
    )
    (tmp_path / "state/manifest.json").write_text(
        historical.model_dump_json(indent=2), encoding="utf-8"
    )
    reopened = load_production_project(tmp_path / "project.yaml")
    assert reopened.manifest.schema_version == "2.9"
    before = _durable_tree_snapshot(tmp_path)
    replay_reviewer = _CountingDurableContinuityReviewer(identity_match=True)

    with pytest.raises(AiVideoError) as replayed:
        VideoGenerationService(
            committer=ProductionStateCommitter(tmp_path),
            provider=provider,
        ).fetch_and_activate(
            attempt_id=ATTEMPT_ID,
            continuity_reviewer=replay_reviewer,
        )

    assert replayed.value.code is ErrorCode.REVIEW_EVIDENCE_INVALID
    assert replay_reviewer.calls == 0
    assert _durable_tree_snapshot(tmp_path) == before


def test_new_continuity_attempt_rejects_manifest_29_before_provider_submit(
    tmp_path: Path,
) -> None:
    _, provider, resolved, execution_binding, _, committer = _runtime(tmp_path, continuity=True)
    manifest_path = tmp_path / "state/manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["schema_version"] = "2.9"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    before = provider.call_counts

    with pytest.raises(AiVideoError) as rejected:
        VideoGenerationService(committer=committer, provider=provider).start(
            attempt_id=ATTEMPT_ID,
            request=resolved,
            execution_binding=execution_binding,
        )

    assert rejected.value.code is ErrorCode.PRODUCTION_STATE_INVALID
    assert provider.call_counts == before
    assert provider.call_counts.submit == 0


def test_continuity_evidence_checkpoint_prevents_repeat_after_candidate_failure(
    tmp_path: Path,
) -> None:
    inputs, provider, _, committer = _reach_fetch(tmp_path, continuity=True)
    VideoGenerationService(committer=committer, provider=provider).fetch_once(
        attempt_id=ATTEMPT_ID
    )
    reviewer = _CountingDurableContinuityReviewer()

    def failing_preparer(*_args):
        raise RuntimeError("candidate preparation interrupted")

    interrupted = VideoGenerationService(
        committer=ProductionStateCommitter(
            tmp_path, video_candidate_preparer=failing_preparer
        ),
        provider=provider,
    )
    with pytest.raises(RuntimeError, match="candidate preparation interrupted"):
        interrupted.fetch_and_activate(
            attempt_id=ATTEMPT_ID,
            continuity_reviewer=reviewer,
        )
    checkpointed = ProductionStateCommitter(tmp_path)._read_manifest()
    checkpoint_state = checkpointed.attempts[-1].video_generation_state
    assert checkpoint_state is not None
    assert checkpoint_state.continuity_evaluation is not None
    assert checkpoint_state.continuity_evaluation.phase.value == "evidenced"
    assert reviewer.calls == 1
    ProductionStateCommitter(tmp_path).recover()

    resumed = VideoGenerationService(
        committer=ProductionStateCommitter(
            tmp_path,
            video_candidate_preparer=make_p8_video_candidate_preparer(inputs),
        ),
        provider=provider,
    )
    activated = resumed.fetch_and_activate(attempt_id=ATTEMPT_ID)
    replayed = resumed.fetch_and_activate(attempt_id=ATTEMPT_ID)

    assert replayed == activated
    assert reviewer.calls == 1
    manifest_29 = activated.model_dump(mode="json")
    manifest_29["schema_version"] = "2.9"
    with pytest.raises(ValueError, match="Manifest 2.10 is required"):
        ProductionManifest.model_validate(manifest_29)
    incomplete_210 = activated.model_dump(mode="json")
    incomplete_210["attempts"][-1]["video_generation_state"][
        "continuity_evaluation"
    ].pop("probe")
    with pytest.raises(ValueError, match="exact probe and provenance"):
        ProductionManifest.model_validate(incomplete_210)
    manifest_211 = activated.model_dump(mode="json")
    manifest_211["schema_version"] = "2.11"
    assert ProductionManifest.model_validate(manifest_211).schema_version == "2.11"
    historical_shape = activated.model_dump(mode="json")
    historical_shape["schema_version"] = "2.8"
    with pytest.raises(ValueError, match="Manifest 2.9 is required"):
        ProductionManifest.model_validate(historical_shape)


def test_continuity_intent_only_retry_never_repeats_unknown_evaluator(
    tmp_path: Path,
) -> None:
    _, provider, _, committer = _reach_fetch(tmp_path, continuity=True)
    VideoGenerationService(committer=committer, provider=provider).fetch_once(
        attempt_id=ATTEMPT_ID
    )
    reviewer = _CountingDurableContinuityReviewer(fail_during_evaluation=True)
    service = VideoGenerationService(committer=committer, provider=provider)

    with pytest.raises(AiVideoError, match="evaluator failed"):
        service.fetch_and_activate(
            attempt_id=ATTEMPT_ID,
            continuity_reviewer=reviewer,
        )
    assert reviewer.calls == 1
    with pytest.raises(AiVideoError) as unknown:
        service.fetch_and_activate(
            attempt_id=ATTEMPT_ID,
            continuity_reviewer=reviewer,
        )

    assert unknown.value.code is ErrorCode.PRODUCTION_STATE_OUTCOME_UNKNOWN
    assert reviewer.calls == 1


def test_recovery_rejects_tampered_continuity_evidence_checkpoint(
    tmp_path: Path,
) -> None:
    _, provider, _, committer = _reach_fetch(tmp_path, continuity=True)
    VideoGenerationService(committer=committer, provider=provider).fetch_once(
        attempt_id=ATTEMPT_ID
    )
    reviewer = _CountingDurableContinuityReviewer()

    def failing_preparer(*_args):
        raise RuntimeError("candidate preparation interrupted")

    with pytest.raises(RuntimeError, match="candidate preparation interrupted"):
        VideoGenerationService(
            committer=ProductionStateCommitter(
                tmp_path, video_candidate_preparer=failing_preparer
            ),
            provider=provider,
        ).fetch_and_activate(
            attempt_id=ATTEMPT_ID,
            continuity_reviewer=reviewer,
        )
    manifest = ProductionStateCommitter(tmp_path)._read_manifest()
    state = manifest.attempts[-1].video_generation_state
    assert state is not None and state.continuity_evaluation is not None
    assert state.continuity_evaluation.evidence is not None
    (tmp_path / state.continuity_evaluation.evidence.path).write_text(
        "{}", encoding="utf-8"
    )

    with pytest.raises(AiVideoError) as rejected:
        ProductionStateCommitter(tmp_path).recover()

    assert rejected.value.code is ErrorCode.PRODUCTION_STATE_RECOVERY_FAILED


def test_fake_video_fetch_activate_reopen_and_replay_are_exact(tmp_path: Path):
    inputs, provider, resolved, committer = _reach_fetch(tmp_path)
    restarted = VideoGenerationService(
        committer=ProductionStateCommitter(
            tmp_path,
            video_candidate_preparer=make_p8_video_candidate_preparer(inputs),
        ),
        provider=provider,
    )
    before = load_production_project(tmp_path / "project.yaml")
    unaffected_assets = {
        asset.asset_id: asset
        for asset in before.registry.assets
        if asset.asset_id != "image-shot-1"
    }
    unaffected_states = {
        state.node_id: state
        for state in before.manifest.dependency_states
        if state.node_id
        in {
            "asset:image-shot-2",
            "asset:voice-narration",
            "creative:shot:shot-2:visual",
        }
    }
    probe_calls = 0

    def counted_probe(held_fd: int):
        nonlocal probe_calls
        probe_calls += 1
        return probe_clip_fd(held_fd)

    activated = restarted.fetch_and_activate(
        attempt_id=ATTEMPT_ID,
        probe=counted_probe,
    )
    selected = load_production_project(tmp_path / "project.yaml")

    attempt = activated.attempts[-1]
    state = attempt.video_generation_state
    assert attempt.status is StateCommitStatus.SUCCEEDED
    assert state is not None and state.phase is VideoAttemptPhase.ACTIVATE
    assert selected.manifest == activated
    assert selected.manifest.active_project != before.manifest.active_project
    assert selected.manifest.active_registry != before.manifest.active_registry
    assert selected.manifest.active_dependency_graph != before.manifest.active_dependency_graph
    generated = selected.registry.assets[-1]
    assert generated.asset_id == "video-output-p8-001"
    assert generated.video_metadata is not None
    assert (tmp_path / generated.artifact_path).read_bytes() == FIXTURE.read_bytes()
    assert next(
        item for item in selected.shots if item.shot_id == "shot-1"
    ).visual_strategy.value == "generated_video"
    assert next(item for item in selected.shots if item.shot_id == "shot-2") == next(
        item for item in before.shots if item.shot_id == "shot-2"
    )
    assert {
        asset.asset_id: asset
        for asset in selected.registry.assets
        if asset.asset_id in unaffected_assets
    } == unaffected_assets
    selected_states = {state.node_id: state for state in selected.manifest.dependency_states}
    for node_id, before_state in unaffected_states.items():
        after_state = selected_states[node_id]
        assert after_state.lifecycle == before_state.lifecycle
        assert after_state.desired_fingerprint == before_state.desired_fingerprint
        assert after_state.applied_evidence == before_state.applied_evidence
        assert after_state.blocked_by == before_state.blocked_by
    for node_id in (
        "creative:shot:shot-1:visual",
        "asset:video-output-p8-001",
    ):
        applied = selected_states[node_id]
        assert applied.lifecycle is DependencyLifecycle.FRESH
        assert applied.applied_fingerprint == applied.desired_fingerprint
        assert applied.applied_evidence is not None
    video_evidence = selected_states[
        "asset:video-output-p8-001"
    ].applied_evidence
    assert isinstance(video_evidence, RegistryDependencyEvidence)
    assert video_evidence.pointer == selected.manifest.active_registry
    assert video_evidence.artifact_fingerprint == selected_states[
        "asset:video-output-p8-001"
    ].desired_fingerprint

    reopened_request = load_video_request_receipt(tmp_path, state.request)
    reopened_observation = load_video_status_receipt(
        tmp_path, state.latest_observation
    )
    reopened_fetch = load_video_fetch_receipt(tmp_path, state.fetch_receipt)
    original = reopened_request.activation_scope
    assert reopened_request == resolved
    assert original is not None
    assert original.request.target_shot_id == "shot-1"
    assert original.request.target_asset_role == "still"
    assert original.request.prompt_text == resolved.prompt_text
    assert original.request.image_bindings == resolved.image_bindings
    assert reopened_observation.provider_file_id == reopened_fetch.provider_file_id
    assert reopened_fetch.artifact_sha256 == generated.sha256
    assert generated.tool is not None
    assert generated.tool.name == resolved.provider_kind
    assert generated.input_fingerprint == resolved.resolved_generation_hash
    assert selected.manifest.active_paid_provider_budget is not None
    assert generated.cost_receipt_id == (
        selected.manifest.active_paid_provider_budget.content_hash
    )
    assert generated.video_metadata.request_receipt_fingerprint == (
        resolved.desired_generation_fingerprint
    )
    assert provider.call_counts.submit == 1
    assert provider.call_counts.status == 4
    assert provider.call_counts.fetch == 1
    assert probe_calls == 1

    files_before = tuple(
        sorted(
            (
                path.relative_to(tmp_path),
                path.stat().st_mtime_ns,
                hashlib.sha256(path.read_bytes()).hexdigest(),
            )
            for path in tmp_path.rglob("*")
            if path.is_file()
        )
    )
    replayed = restarted.fetch_and_activate(
        attempt_id=ATTEMPT_ID,
        probe=counted_probe,
    )
    files_after = tuple(
        sorted(
            (
                path.relative_to(tmp_path),
                path.stat().st_mtime_ns,
                hashlib.sha256(path.read_bytes()).hexdigest(),
            )
            for path in tmp_path.rglob("*")
            if path.is_file()
        )
    )
    assert replayed == activated
    assert files_after == files_before
    assert provider.call_counts.submit == 1
    assert provider.call_counts.fetch == 1
    assert probe_calls == 1


def test_active_video_reopens_after_later_paid_budget_revision(tmp_path: Path):
    inputs, provider, resolved, committer = _reach_fetch(
        tmp_path, activate_second_shot=True
    )
    VideoGenerationService(committer=committer, provider=provider).fetch_and_activate(
        attempt_id=ATTEMPT_ID
    )
    selected = load_production_project(tmp_path / "project.yaml")
    generated = next(
        asset for asset in selected.registry.assets
        if asset.asset_id == resolved.output_asset_id
    )
    historical_cost_id = generated.cost_receipt_id
    assert historical_cost_id is not None
    scope = resolved.activation_scope
    assert scope is not None
    next_values = scope.request.model_dump(
        mode="python", exclude={"request_input_hash"}
    )
    next_values.update(
        generation_id="p8-generation-002",
        output_asset_id="video-output-p8-002",
        target_shot_id=selected.shots[1].shot_id,
        target_shot_revision=selected.shots[1].revision,
        target_shot_content_hash=selected.shots[1].content_hash,
        target_asset_role=selected.shots[1].required_asset_roles[0].role,
        base_project=selected.manifest.active_project,
        base_registry=selected.manifest.active_registry,
        base_dependency_graph=selected.manifest.active_dependency_graph,
        input_artifact_ids=(
            selected.shots[1].artifact_id,
            selected.registry.assets[0].asset_id,
        ),
    )
    next_request = VideoGenerationRequest.create(**next_values)
    prepared_next = prepare_generation_execution(
        project=selected,
        provider=provider,
        request=provider.resolve(next_request),
        task_id="later-paid-budget-fixture",
        compiler_id="generated-video-e2e-fixture",
        compiler_version="1",
    )
    next_resolved = prepared_next.resolved
    next_attempt_id = "p8-generated-video-next"
    next_preview = _paid_preview(
        next_resolved,
        attempt_id=next_attempt_id,
        video_preview=provider.preview(next_resolved),
    )
    next_authorization = _paid_authorization(next_preview)
    next_committer = ProductionStateCommitter(
        tmp_path,
        video_candidate_preparer=make_p8_video_candidate_preparer(
            replace(inputs, project=selected)
        ),
        paid_provider_authorizer=(
            lambda exact: next_authorization if exact == next_preview else None
        ),
        paid_provider_clock=lambda: next_authorization.issued_at,
    )
    next_service = VideoGenerationService(
        committer=next_committer,
        provider=provider,
    )
    next_service.start(
        attempt_id=next_attempt_id,
        request=next_resolved,
        execution_binding=prepared_next.binding,
    )
    next_committer.record_paid_provider_submit_intent(
        next_preview,
        reservation_id="p8-video-reservation-2",
    )

    advanced = load_production_project(tmp_path / "project.yaml")
    assert advanced.manifest.active_project == selected.manifest.active_project
    assert advanced.manifest.active_registry == selected.manifest.active_registry
    assert (
        advanced.manifest.active_dependency_graph
        == selected.manifest.active_dependency_graph
    )
    assert advanced.manifest.active_paid_provider_budget is not None
    assert advanced.manifest.active_paid_provider_budget.content_hash != historical_cost_id
    reopened = next(
        asset for asset in advanced.registry.assets
        if asset.asset_id == resolved.output_asset_id
    )
    assert reopened.cost_receipt_id == historical_cost_id


@pytest.mark.parametrize("seal_terminal_frame", (False, True))
def test_candidate_recovery_keeps_old_tuple_until_explicit_activation(
    tmp_path: Path, seal_terminal_frame: bool
):
    inputs, provider, _, committer = _reach_fetch(
        tmp_path, seal_terminal_frame=seal_terminal_frame
    )
    service = VideoGenerationService(committer=committer, provider=provider)
    service.fetch_once(attempt_id=ATTEMPT_ID)
    base = committer._read_manifest()
    candidate = committer.prepare_video_activation_candidate(attempt_id=ATTEMPT_ID)
    candidate_attempt = candidate.attempts[-1]
    assert candidate_attempt.video_generation_state is not None
    assert candidate_attempt.video_generation_state.phase is VideoAttemptPhase.CANDIDATE
    assert bool(
        candidate_attempt.video_generation_state.terminal_frame_evidence
    ) is seal_terminal_frame
    assert candidate.active_project == base.active_project
    assert candidate.active_registry == base.active_registry
    assert candidate.active_dependency_graph == base.active_dependency_graph

    recovered_committer = ProductionStateCommitter(
        tmp_path,
        video_candidate_preparer=make_p8_video_candidate_preparer(inputs),
    )
    recovered_committer.recover()
    recovered = recovered_committer._read_manifest()
    assert recovered.attempts[-1].status is StateCommitStatus.INTERRUPTED
    assert recovered.active_project == base.active_project

    final = recovered_committer.activate_video_candidate(attempt_id=ATTEMPT_ID)
    assert final.attempts[-1].status is StateCommitStatus.SUCCEEDED
    assert final.active_project == candidate_attempt.candidate_project


def test_candidate_recovery_rejects_tampered_terminal_frame_evidence(
    tmp_path: Path,
):
    _, provider, _, committer = _reach_fetch(
        tmp_path, seal_terminal_frame=True
    )
    VideoGenerationService(committer=committer, provider=provider).fetch_once(
        attempt_id=ATTEMPT_ID
    )
    candidate = committer.prepare_video_activation_candidate(
        attempt_id=ATTEMPT_ID
    )
    state = candidate.attempts[-1].video_generation_state
    assert state is not None and state.terminal_frame_evidence is not None
    (tmp_path / state.terminal_frame_evidence.path).write_text(
        "{}", encoding="utf-8"
    )

    with pytest.raises(AiVideoError) as exc_info:
        ProductionStateCommitter(tmp_path).recover()

    assert exc_info.value.code is ErrorCode.PRODUCTION_STATE_RECOVERY_FAILED


def test_activation_rejects_tampered_terminal_extraction_receipt(tmp_path: Path):
    _, provider, _, committer = _reach_fetch(tmp_path, seal_terminal_frame=True)
    VideoGenerationService(committer=committer, provider=provider).fetch_once(
        attempt_id=ATTEMPT_ID
    )
    candidate = committer.prepare_video_activation_candidate(
        attempt_id=ATTEMPT_ID
    )
    state = candidate.attempts[-1].video_generation_state
    assert state is not None and state.terminal_frame_extraction is not None
    (tmp_path / state.terminal_frame_extraction.path).write_text(
        "{}", encoding="utf-8"
    )

    with pytest.raises(AiVideoError, match="terminal frame extraction"):
        committer.activate_video_candidate(attempt_id=ATTEMPT_ID)


def test_candidate_recovery_rejects_tampered_terminal_extraction_receipt(
    tmp_path: Path,
):
    _, provider, _, committer = _reach_fetch(tmp_path, seal_terminal_frame=True)
    VideoGenerationService(committer=committer, provider=provider).fetch_once(
        attempt_id=ATTEMPT_ID
    )
    candidate = committer.prepare_video_activation_candidate(
        attempt_id=ATTEMPT_ID
    )
    state = candidate.attempts[-1].video_generation_state
    assert state is not None and state.terminal_frame_extraction is not None
    (tmp_path / state.terminal_frame_extraction.path).write_text(
        "{}", encoding="utf-8"
    )

    with pytest.raises(AiVideoError) as exc_info:
        ProductionStateCommitter(tmp_path).recover()

    assert exc_info.value.code is ErrorCode.PRODUCTION_STATE_RECOVERY_FAILED


def test_candidate_rejects_fetch_path_replacement_after_held_fd_probe(tmp_path: Path):
    inputs, provider, _, committer = _reach_fetch(tmp_path)
    VideoGenerationService(committer=committer, provider=provider).fetch_once(
        attempt_id=ATTEMPT_ID
    )
    before = committer._read_manifest()
    state = before.attempts[-1].video_generation_state
    assert state is not None and state.fetch_receipt is not None
    fetch_path = tmp_path / state.fetch_receipt.artifact_path
    original_preparer = make_p8_video_candidate_preparer(inputs)

    def replacing_preparer(*args):
        fetch_path.write_bytes(b"X" * fetch_path.stat().st_size)
        return original_preparer(*args)

    tampering_committer = ProductionStateCommitter(
        tmp_path,
        video_candidate_preparer=replacing_preparer,
    )
    with pytest.raises(AiVideoError, match="changed after held-file validation"):
        tampering_committer.prepare_video_activation_candidate(
            attempt_id=ATTEMPT_ID
        )

    after = tampering_committer._read_manifest()
    attempt = after.attempts[-1]
    assert attempt.video_generation_state is not None
    assert attempt.video_generation_state.phase is VideoAttemptPhase.VALIDATE
    assert attempt.candidate_project is None
    assert not (tmp_path / "assets/files" / f"{state.fetch_receipt.artifact_sha256}.mp4").exists()


def test_known_success_video_activates_with_reserved_upper_bound_without_claiming_cost(tmp_path: Path):
    _, provider, _, committer = _reach_fetch(tmp_path, settle=False)
    VideoGenerationService(committer=committer, provider=provider).fetch_once(
        attempt_id=ATTEMPT_ID
    )
    committer.prepare_video_activation_candidate(attempt_id=ATTEMPT_ID)
    committer.activate_video_candidate(attempt_id=ATTEMPT_ID)
    loaded = load_production_project(tmp_path / "project.yaml")
    attempt = next(a for a in loaded.manifest.attempts if a.attempt_id == ATTEMPT_ID)
    assert attempt.video_generation_state is not None
    assert attempt.video_generation_state.phase is VideoAttemptPhase.ACTIVATE
    assert attempt.paid_provider_state.phase.value == "accepted"
    budget = committer._reopen_paid_budget(loaded.manifest.active_paid_provider_budget)
    reservation = next(r for r in budget.reservations if r.attempt_id == ATTEMPT_ID)
    assert reservation.status.value == "reserved"
    assert reservation.upper_bound_microunits is not None
    assert reservation.actual_cost_microunits is None
    committer.settle_paid_provider_reservation(
        attempt_id=ATTEMPT_ID, actual_cost_microunits=300,
    )
    settled = load_production_project(tmp_path / "project.yaml")
    settled_attempt = next(a for a in settled.manifest.attempts if a.attempt_id == ATTEMPT_ID)
    assert settled_attempt.paid_provider_state.phase.value == "settled"
    assert settled_attempt.video_generation_state.phase is VideoAttemptPhase.ACTIVATE


@pytest.mark.parametrize(
    "invalid_measurement",
    (
        "non_mp4",
        "multiple_video_streams",
        "duration",
        "resolution",
        "fps",
        "frame_count",
        "native_audio",
        "oversize",
        "empty",
    ),
)
def test_generated_video_probe_rejects_invalid_measured_artifacts(
    tmp_path: Path,
    invalid_measurement: str,
):
    _, provider, resolved, committer = _reach_fetch(tmp_path)
    VideoGenerationService(committer=committer, provider=provider).fetch_once(
        attempt_id=ATTEMPT_ID
    )
    state = committer._read_manifest().attempts[-1].video_generation_state
    assert state is not None and state.fetch_receipt is not None
    fetch_receipt = load_video_fetch_receipt(tmp_path, state.fetch_receipt)
    source_path = tmp_path / state.fetch_receipt.artifact_path
    max_size_bytes = 1 if invalid_measurement == "oversize" else 2_147_483_648

    if invalid_measurement == "empty":
        source_path = tmp_path / "state/video-generation/fetch/empty.mp4"
        source_path.write_bytes(b"")
        fetch_receipt = fetch_receipt.model_copy(
            update={
                "size_bytes": 0,
                "artifact_sha256": hashlib.sha256(b"").hexdigest(),
            }
        )

    def invalid_probe(held_fd: int):
        measured = deepcopy(probe_clip_fd(held_fd))
        video = next(
            item for item in measured["streams"] if item.get("codec_type") == "video"
        )
        if invalid_measurement == "non_mp4":
            measured["format"]["format_name"] = "matroska"
        elif invalid_measurement == "multiple_video_streams":
            measured["streams"].append(dict(video))
        elif invalid_measurement == "duration":
            video["duration"] = "2.0"
        elif invalid_measurement == "resolution":
            video["width"] = 65
        elif invalid_measurement == "fps":
            video["avg_frame_rate"] = "25/1"
        elif invalid_measurement == "frame_count":
            video["nb_frames"] = "25"
        elif invalid_measurement == "native_audio":
            measured["streams"].append({"codec_type": "audio"})
        return measured

    with _open_regular_file_nofollow(
        source_path,
        contained_by=tmp_path / "state/video-generation/fetch",
    ) as (held_fd, _):
        with pytest.raises(AiVideoError) as exc_info:
            probe_generated_video_candidate(
                held_fd,
                resolved,
                fetch_receipt,
                probe=invalid_probe,
                max_size_bytes=max_size_bytes,
            )

    assert exc_info.value.code is ErrorCode.VIDEO_ARTIFACT_INVALID
