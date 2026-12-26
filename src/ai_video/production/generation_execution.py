"""Immutable execution binding for a selected generation decision.

The Router remains the selection owner.  This module only seals the exact
pure inputs, result, and compiled request that may cross into a Provider
effect boundary.
"""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
import hashlib
from typing import Literal

from pydantic import Field, PrivateAttr, SerializerFunctionWrapHandler, model_serializer, model_validator

from ai_video.errors import AiVideoError, ErrorCode
from ai_video.production._shot_router_contracts import (
    ContinuityProviderRouteBinding,
    ProviderRouteIdentity,
    ShotRoutingContext,
    VideoGenerationLifecycleEnvelope,
    VideoRoutingPolicy,
)
from ai_video.production.artifact_contracts import StrictModel
from ai_video.production.generation_decision import DecisionInputs, GenerationDecision
from ai_video.production.hashing import canonical_sha256
from ai_video.production.models import AssetType, VisualStrategy
from ai_video.production.shot_router import VideoGenerationResolver
from ai_video.production.video import ResolvedVideoGenerationRequest
from ai_video.production.video_requirement import VerifiedGenerationRequirementProjection


_SHA256 = r"^[0-9a-f]{64}$"
_QUALIFICATION_MINT_TOKEN = object()


def _json_safe(value):
    if isinstance(value, bytes):
        return {"bytes_sha256": hashlib.sha256(value).hexdigest()}
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, tuple | list):
        return tuple(_json_safe(item) for item in value)
    return value


class GenerationDecisionExecutionBinding(StrictModel):
    """A replayable decision and the one compiled request it authorized."""

    schema_version: Literal["1"] = "1"
    projection: VerifiedGenerationRequirementProjection
    context: ShotRoutingContext
    policy: VideoRoutingPolicy
    lifecycle: VideoGenerationLifecycleEnvelope
    inputs: DecisionInputs
    decision: GenerationDecision
    continuity_routing: ContinuityProviderRouteBinding | None = None
    unsubmitted_predecessor_evidence_hash: str | None = Field(default=None, pattern=_SHA256)
    compiled_request: ResolvedVideoGenerationRequest
    binding_hash: str = Field(pattern=_SHA256)

    @staticmethod
    def _payload(values: dict[str, object]) -> dict[str, object]:
        return {
            "schema": "generation-decision-execution-binding/1",
            **{name: value for name, value in values.items() if name != "binding_hash"},
        }

    @model_serializer(mode="wrap")
    def _serialize_unsubmitted_predecessor(
        self, handler: SerializerFunctionWrapHandler
    ) -> dict[str, object]:
        data = handler(self)
        if self.unsubmitted_predecessor_evidence_hash is None:
            data.pop("unsubmitted_predecessor_evidence_hash", None)
        return data

    @model_validator(mode="after")
    def _validate_binding(self) -> "GenerationDecisionExecutionBinding":
        expected_hash = canonical_sha256(
            self._payload(self.model_dump(mode="json", exclude={"binding_hash"}))
        )
        if self.binding_hash != expected_hash:
            raise ValueError("generation execution binding hash is invalid")
        predecessor_hash = self.unsubmitted_predecessor_evidence_hash
        if predecessor_hash is not None:
            matches = [
                evidence for evidence in self.inputs.evidence
                if evidence.evidence_hash == predecessor_hash
            ]
            experience_matches = [
                evidence for experience in self.inputs.experiences
                for evidence in experience.evidence
                if evidence.evidence_hash == predecessor_hash
            ]
            if (
                len(matches) != 1
                or len(experience_matches) != 1
                or matches[0] != experience_matches[0]
                or matches[0].outcome != "not_submitted"
                or matches[0].artifact_sha256 is not None
                or matches[0].findings
                or matches[0].unresolved_quality_refs
                or matches[0].task_id != self.inputs.limits.task_id
                or matches[0].shot_id != self.context.target_shot_id
            ):
                raise ValueError("unsubmitted predecessor evidence does not match this Shot and task")
        from ai_video.production.generation_decision import resolve_generation_decision
        expected = resolve_generation_decision(VideoGenerationResolver(),
            projection=self.projection,
            context=self.context,
            policy=self.policy,
            lifecycle=self.lifecycle,
            inputs=self.inputs,
            continuity_routing=self.continuity_routing,
        )
        if expected != self.decision:
            raise ValueError("generation execution decision is stale or altered")
        if (
            self.decision.disposition != "GENERATE_ONCE"
            or self.decision.selected_candidate_id is None
            or self.decision.routing is None
            or self.decision.routing.provider_bound_request is None
        ):
            raise ValueError("generation execution binding requires one submit decision")
        bound = self.decision.routing.provider_bound_request
        request = self.compiled_request
        selected = next(
            (item for item in self.inputs.candidates if item.candidate_id == self.decision.selected_candidate_id),
            None,
        )
        if selected is not None and self.policy.execution_purpose == "qualification":
            selected_variant = next(
                (
                    item
                    for item in selected.capabilities.variants
                    if item.capability_id == selected.capability_id
                ),
                None,
            )
            limits = self.inputs.limits
            runtime_repair = self.decision.runtime_repair
            from ai_video.production.generation_runtime_repair import (
                is_paid_no_effect_repair_grant_for_evidence,
            )

            paid_retarget = (
                runtime_repair.paid_no_effect_retarget
                if runtime_repair is not None
                and runtime_repair.schema_version in {"runtime-repair/3", "runtime-repair/6"}
                else None
            )
            initial_trial = (
                limits.paid_submit_ceiling == 1
                and limits.paid_submits_used == 0
                and runtime_repair is None
            )
            recovery_trial = (
                limits.paid_submit_ceiling == 2
                and limits.paid_submits_used == 1
                and paid_retarget is not None
                and paid_retarget.target_scope_hash == selected.scope_hash
                and runtime_repair.evidence_hash == self.inputs.latest_attempt_hash
                and any(
                    not grant.consumed and grant.authorization == runtime_repair
                    for grant in self.inputs.runtime_repairs
                )
            )
            recovery_trial_three = False
            if (
                limits.paid_submit_ceiling == 3
                and limits.paid_submits_used == 2
                and runtime_repair is not None
                and runtime_repair.schema_version == "runtime-repair/3"
                and paid_retarget is not None
                and paid_retarget.target_scope_hash == selected.scope_hash
                and runtime_repair.evidence_hash == self.inputs.latest_attempt_hash
                and len(self.inputs.runtime_repairs) == 2
                and sum(grant.consumed for grant in self.inputs.runtime_repairs) == 1
                and sum(grant.authorization == runtime_repair
                        for grant in self.inputs.runtime_repairs) == 1
                and all(
                    grant.authorization.schema_version == "runtime-repair/3"
                    and grant.authorization.paid_no_effect_retarget is not None
                    for grant in self.inputs.runtime_repairs
                )
                and len({grant.authorization.attempt_id for grant in self.inputs.runtime_repairs}) == 2
            ):
                repair_evidence = []
                for grant in self.inputs.runtime_repairs:
                    matches = [
                        evidence for evidence in self.inputs.evidence
                        if evidence.attempt_id == grant.authorization.attempt_id
                        and evidence.evidence_hash == grant.authorization.evidence_hash
                    ]
                    if (
                        len(matches) != 1
                        or matches[0].outcome not in {"runtime_failure", "not_submitted"}
                        or matches[0].artifact_sha256 is not None
                        or matches[0].findings
                        or matches[0].unresolved_quality_refs
                    ):
                        break
                    repair_evidence.append(matches[0])
                recovery_trial_three = (
                    len(repair_evidence) == 2
                    and runtime_repair.evidence_hash == repair_evidence[-1].evidence_hash
                    and not next(
                        grant for grant in self.inputs.runtime_repairs
                        if grant.authorization == runtime_repair
                    ).consumed
                    and (repair_evidence[-1].outcome != "not_submitted"
                         or any(is_paid_no_effect_repair_grant_for_evidence(grant, repair_evidence[-1])
                                for grant in self.inputs.runtime_repairs))
                )
            recovery_trial_four = False
            if (
                limits.paid_submit_ceiling == 4
                and limits.paid_submits_used == 3
                and runtime_repair is not None
                and runtime_repair.schema_version == "runtime-repair/6"
                and paid_retarget is not None
                and paid_retarget.target_scope_hash == selected.scope_hash
                and runtime_repair.evidence_hash == self.inputs.latest_attempt_hash
                and len(self.inputs.runtime_repairs) == 3
                and len({grant.authorization.attempt_id for grant in self.inputs.runtime_repairs}) == 3
                and sum(grant.consumed for grant in self.inputs.runtime_repairs) == 2
                and sum(grant.authorization == runtime_repair
                        for grant in self.inputs.runtime_repairs) == 1
            ):
                prior_grants = [
                    grant for grant in self.inputs.runtime_repairs
                    if grant.authorization != runtime_repair
                ]
                repair_evidence = []
                for grant in self.inputs.runtime_repairs:
                    matches = [
                        evidence for evidence in self.inputs.evidence
                        if evidence.attempt_id == grant.authorization.attempt_id
                        and evidence.evidence_hash == grant.authorization.evidence_hash
                    ]
                    if (
                        len(matches) != 1
                        or matches[0].outcome not in {"runtime_failure", "not_submitted"}
                        or matches[0].artifact_sha256 is not None
                        or matches[0].findings
                        or matches[0].unresolved_quality_refs
                        or matches[0].task_id != limits.task_id
                        or matches[0].shot_id != self.context.target_shot_id
                    ):
                        break
                    repair_evidence.append(matches[0])
                extension = runtime_repair.paid_no_effect_extension
                current_grants = [
                    grant for grant in self.inputs.runtime_repairs
                    if grant.authorization == runtime_repair
                ]
                recovery_trial_four = (
                    len(repair_evidence) == 3
                    and len(prior_grants) == 2
                    and all(
                        grant.consumed
                        and grant.authorization.schema_version == "runtime-repair/3"
                        and grant.authorization.paid_no_effect_retarget is not None
                        for grant in prior_grants
                    )
                    and extension is not None
                    and extension.ceiling == 3
                    and extension.task_id == limits.task_id
                    and extension.shot_id == self.context.target_shot_id
                    and repair_evidence[-1].evidence_hash == runtime_repair.evidence_hash
                    and repair_evidence[-1].outcome == "not_submitted"
                    and len(current_grants) == 1
                    and not current_grants[0].consumed
                    and is_paid_no_effect_repair_grant_for_evidence(
                        current_grants[0], repair_evidence[-1]
                    )
                )
            recovery_trial_five = False
            if (
                limits.paid_submit_ceiling == 5
                and limits.paid_submits_used == 4
                and runtime_repair is not None
                and runtime_repair.schema_version == "runtime-repair/6"
                and paid_retarget is not None
                and paid_retarget.target_scope_hash == selected.scope_hash
                and runtime_repair.evidence_hash == self.inputs.latest_attempt_hash
                and len(self.inputs.runtime_repairs) == 4
                and len({grant.authorization.attempt_id for grant in self.inputs.runtime_repairs}) == 4
                and sum(grant.consumed for grant in self.inputs.runtime_repairs) == 3
                and sum(grant.authorization == runtime_repair
                        for grant in self.inputs.runtime_repairs) == 1
            ):
                prior_grants = [
                    grant for grant in self.inputs.runtime_repairs
                    if grant.authorization != runtime_repair
                ]
                repair_evidence = []
                for grant in self.inputs.runtime_repairs:
                    matches = [
                        evidence for evidence in self.inputs.evidence
                        if evidence.attempt_id == grant.authorization.attempt_id
                        and evidence.evidence_hash == grant.authorization.evidence_hash
                    ]
                    if (
                        len(matches) != 1
                        or matches[0].outcome not in {"runtime_failure", "not_submitted"}
                        or matches[0].artifact_sha256 is not None
                        or matches[0].findings
                        or matches[0].unresolved_quality_refs
                        or matches[0].task_id != limits.task_id
                        or matches[0].shot_id != self.context.target_shot_id
                    ):
                        break
                    repair_evidence.append(matches[0])
                extension = runtime_repair.paid_no_effect_extension
                current_grants = [
                    grant for grant in self.inputs.runtime_repairs
                    if grant.authorization == runtime_repair
                ]
                prior_extensions = [
                    grant.authorization.paid_no_effect_extension
                    for grant in prior_grants
                    if grant.authorization.schema_version == "runtime-repair/6"
                ]
                recovery_trial_five = (
                    len(repair_evidence) == 4
                    and len(prior_grants) == 3
                    and sum(grant.authorization.schema_version == "runtime-repair/3"
                            and grant.authorization.paid_no_effect_retarget is not None
                            for grant in prior_grants) == 2
                    and len(prior_extensions) == 1
                    and prior_extensions[0] is not None
                    and prior_extensions[0].ceiling == 3
                    and prior_extensions[0].task_id == limits.task_id
                    and prior_extensions[0].shot_id == self.context.target_shot_id
                    and extension is not None
                    and extension.ceiling == 4
                    and extension.task_id == limits.task_id
                    and extension.shot_id == self.context.target_shot_id
                    and repair_evidence[-1].evidence_hash == runtime_repair.evidence_hash
                    and repair_evidence[-1].outcome == "runtime_failure"
                    and len(current_grants) == 1
                    and not current_grants[0].consumed
                )
            from ai_video.production._qualification_quality_repair import allows_one_known_quality_repair

            quality_repair_trial = allows_one_known_quality_repair(self, selected)
            from ai_video.production._qualification_compiler_repair import allows_first_no_effect_compiler_repair

            compiler_repair_trial = allows_first_no_effect_compiler_repair(self, selected)
            from ai_video.production._qualification_visual_revision import allows_authored_visual_revision

            visual_revision_trial = allows_authored_visual_revision(self, selected)
            from ai_video.production.generation_coverage_revision import allows_authored_coverage_revision

            coverage_revision_trial = allows_authored_coverage_revision(self, selected)
            from ai_video.production.generation_resolution_revision import allows_authored_resolution_revision

            resolution_revision_trial = allows_authored_resolution_revision(self, selected)
            from ai_video.production._qualification_authoring_revision import (
                allows_authored_generation_revision,
            )

            authored_generation_revision_trial = allows_authored_generation_revision(self, selected)
            if (
                len(self.inputs.candidates) != 1
                or selected_variant is None
                or selected_variant.production_qualification != "UNQUALIFIED"
                or selected_variant.execution_kind.value != "remote"
                or selected_variant.billing_kind.value != "metered"
                or self.inputs.policy.max_resamples != 0
                or limits.generation_forbidden
                or limits.allowed_remote_candidates != (selected.candidate_id,)
                or not (initial_trial or recovery_trial or recovery_trial_three
                        or recovery_trial_four or recovery_trial_five or quality_repair_trial
                        or visual_revision_trial or coverage_revision_trial or resolution_revision_trial
                        or authored_generation_revision_trial or compiler_repair_trial)
                or not self.policy.remote_authorized
                or not self.policy.budget_authorized
            ):
                raise ValueError(
                    "qualification execution binding exceeds its bounded remote trial scope"
                )
        if selected is None or (
            request.generation_id != self.lifecycle.generation_id
            or request.output_asset_id != self.lifecycle.output_asset_id
            or request.requirement_hash != self.projection.requirement.requirement_hash
            or request.provider_bound_request_hash != bound.provider_bound_request_hash
            or request.provider_name != bound.provider_name
            or request.provider_kind != bound.provider_kind
            or request.model_id != bound.model_id
            or request.provider_profile != bound.provider_profile
            or request.capability_id != bound.capability_id
            or request.mode is not bound.mode
            or request.effective_output != bound.output_requirement
            or request.adapter_compiler_id != selected.compiler_contract.compiler_id
            or request.adapter_compiler_version != selected.compiler_contract.compiler_version
            or request.adapter_compiler_hash != selected.compiler_contract.compiler_hash
        ):
            raise ValueError("compiled request does not match the selected decision")
        recipe = bound.generation_recipe
        sealed = request.activation_scope.request if request.activation_scope else None
        if sealed is None:
            raise ValueError("production execution binding requires an activation scope")
        if self.projection.requirement.target_shot.preserved_source_expression is not None:
            from ai_video.production.seedance_source_expression import validate_preserved_source_request

            validate_preserved_source_request(bound, self.projection.requirement, request)
        if request.subject_bindings or (request.adapter_compiler_id == "vidu-video-compiler"
                                       and request.adapter_compiler_version == "4"):
            from ai_video.production._vidu_subjects import validate_vidu_subject_prompt

            validate_vidu_subject_prompt(self.projection.requirement, bound, request.subject_bindings, request.prompt_text)
        if recipe is not None:
            expected_seed = recipe.seed.value
            if request.effective_seed != expected_seed or sealed.seed != expected_seed:
                raise ValueError("compiled request seed does not match the selected recipe")
            if recipe.comparison is not None:
                from ai_video.production.generation_diagnosis import (
                    compiled_comparison_errors,
                )

                if compiled_comparison_errors(recipe.comparison, sealed):
                    raise ValueError("compiled request delta does not match the intervention")
        return self

    @classmethod
    def create(
        cls,
        *,
        projection: VerifiedGenerationRequirementProjection,
        context: ShotRoutingContext,
        policy: VideoRoutingPolicy,
        lifecycle: VideoGenerationLifecycleEnvelope,
        inputs: DecisionInputs,
        decision: GenerationDecision,
        compiled_request: ResolvedVideoGenerationRequest,
        continuity_routing: ContinuityProviderRouteBinding | None = None,
        unsubmitted_predecessor_evidence_hash: str | None = None,
        source_project=None,
    ) -> "GenerationDecisionExecutionBinding":
        values: dict[str, object] = {
            "schema_version": "1",
            "projection": projection,
            "context": context,
            "policy": policy,
            "lifecycle": lifecycle,
            "inputs": inputs,
            "decision": decision,
            "continuity_routing": continuity_routing,
            "unsubmitted_predecessor_evidence_hash": unsubmitted_predecessor_evidence_hash,
            "compiled_request": compiled_request,
        }
        provisional = cls.model_construct(**values, binding_hash="0" * 64)
        provisional._require_fresh_authoring(source_project)
        values["binding_hash"] = canonical_sha256(
            cls._payload(
                provisional.model_dump(mode="json", exclude={"binding_hash"})
            )
        )
        return cls.model_validate(values)

    def _require_fresh_performance(self) -> None:
        from ai_video.production.performance_authoring import require_performance_authoring

        routing = self.decision.routing
        bound = routing.provider_bound_request if routing is not None else None
        recipe = bound.generation_recipe if bound is not None else None
        require_performance_authoring(self.projection.requirement,
            recipe.acceptance_policy if recipe is not None else None)

    def _require_fresh_authoring(self, project) -> None:
        """Use the same checks before sealing and before accepting a new request."""
        from ai_video.production.commercial_execution import require_commercial_performance_review
        from ai_video.production.reference_authoring import require_reference_authoring

        requirement = self.projection.requirement
        request = self.compiled_request
        self._require_fresh_performance()
        require_commercial_performance_review(requirement, request.commercial_binding)
        self._validate_seedance_admission(project)
        require_reference_authoring(requirement, project=project,
            commercial_binding=request.commercial_binding, resolved_request=request)

    @property
    def selected_provider_route(self) -> ProviderRouteIdentity:
        bound = self.decision.routing.provider_bound_request
        return ProviderRouteIdentity.create(**{name: getattr(bound, name) for name in (
            "provider_name", "provider_kind", "model_id", "provider_profile", "capability_id",
            "capability_fingerprint", "execution_kind", "billing_kind", "compiler_contract")})

    def validate_request(self, request: ResolvedVideoGenerationRequest) -> None:
        reopened = GenerationDecisionExecutionBinding.model_validate(self.model_dump(mode="python"))
        if request != reopened.compiled_request:
            raise ValueError("generation execution request is stale or altered")

    def validate_current_project(self, project, *, preparing_voice: bool = False,
                                 voice_attempt_id: str | None = None, selection_only: bool = False) -> None:
        """Bind a self-consistent decision to the currently loaded source bytes."""

        if self._is_exact_replay(project):
            if not (preparing_voice or selection_only):
                from .jimeng_preview_content import require_persisted_preview
                require_persisted_preview(project, self, self.compiled_request)
        elif preparing_voice or selection_only:
            # These checks do not admit a new video request.
            if self.compiled_request.provider_name == "seedance":
                self._require_fresh_performance()
            self._validate_seedance_admission(project)
        else:
            self._require_fresh_authoring(project)
        if self.continuity_routing is not None:
            from ai_video.production._sequence_source import require_sequence_source
            require_sequence_source(loaded=project, routing=self.continuity_routing,
                requirement=self.projection.requirement, lifecycle=self.lifecycle)
        if self.inputs.policy.version != "3":
            raise ValueError("new execution requires final-output no-regression decision policy/3")
        if self.inputs.abandoned_result is not None:
            from ai_video.production._generation_feedback_reader import load_generation_quality_rejection

            receipt = self.inputs.abandoned_result
            prior = next((a for a in project.manifest.attempts if a.attempt_id == receipt.attempt_id), None)
            state = prior.video_generation_state if prior is not None else None
            if (state is None or state.quality_rejection is None
                    or receipt.qa_policy != project.manifest.active_qa_policy
                    or load_generation_quality_rejection(project.root, state.quality_rejection) != receipt):
                raise ValueError("abandoned result has no matching canonical terminal authority")
        if project.qa_policy is None:
            raise ValueError("generation execution requires a current QA policy")
        if any(candidate.final_output_goal != project.qa_policy.final_output
               for candidate in self.inputs.candidates):
            raise ValueError("generation final-output goal differs from the current QA owner")
        request = self.compiled_request
        scope = request.activation_scope
        if scope is None:
            raise ValueError("production execution binding requires an activation scope")
        sealed = scope.request
        if (
            sealed.base_project != project.manifest.active_project
            or sealed.base_registry != project.manifest.active_registry
            or sealed.base_dependency_graph != project.manifest.active_dependency_graph
            or sealed.target_shot_id != self.context.target_shot_id
            or sealed.target_shot_revision != self.context.target_shot_revision
            or sealed.target_shot_content_hash != self.context.target_shot_content_hash
            or sealed.target_asset_role != self.lifecycle.target_asset_role
        ):
            raise ValueError("generation execution binding has stale project lineage")
        shots = tuple(
            shot for shot in project.shots if shot.shot_id == sealed.target_shot_id
        )
        if len(shots) != 1:
            raise ValueError("generation execution target Shot is not current and unique")
        shot = shots[0]
        if shot != self.projection.requirement.target_shot:
            raise ValueError("generation execution must retain the exact canonical Shot")
        if (shot.preserved_source_expression is not None and shot.preserved_source_expression.opening
                and self.continuity_routing is None and not selection_only):
            raise ValueError("source-grounded Router seed cannot execute without its materialized sequence edge")
        if shot.preserved_source_expression is not None and self.continuity_routing is not None:
            from ai_video.production._sequence_source import build_verified_causal_opening_expression
            from ai_video.production.seedance_source_expression import compile_preserved_source

            bound = self.decision.routing.provider_bound_request
            expression = build_verified_causal_opening_expression(loaded=project,
                routing=self.continuity_routing, requirement=self.projection.requirement, provider_bound=bound)
            compile_preserved_source(bound, self.projection.requirement,
                provider_name=bound.provider_name,
                compiler_id=bound.compiler_contract.compiler_id,
                compiler_version=bound.compiler_contract.compiler_version,
                continuity_expression=expression)
        if request.subject_bindings or shot.preserved_source_expression is not None:
            requirement = self.projection.requirement
            current_characters = {c.character_id: c for c in project.characters}
            current_scenes = {s.scene_id: s for s in project.scenes}
            if (any(current_characters.get(c.character_id) != c for c in requirement.characters)
                    or current_scenes.get(requirement.scene.scene_id) != requirement.scene):
                raise ValueError("named subject artifacts differ from the current canonical project")
        if self.projection.requirement.voice_routing is not None:
            from ai_video.production.voice_routing import validate_voice_execution

            validate_voice_execution(self, project, preparing_voice=preparing_voice,
                                     voice_attempt_id=voice_attempt_id)
        roles = tuple(
            role
            for role in shot.required_asset_roles
            if role.role == sealed.target_asset_role
        )
        if (
            shot.revision != sealed.target_shot_revision
            or shot.content_hash != sealed.target_shot_content_hash
            or shot.visual_strategy is not VisualStrategy.GENERATED_VIDEO
            or len(roles) != 1
            or roles[0].asset_ids
            or roles[0].allowed_asset_types != (AssetType.VIDEO,)
        ):
            raise ValueError("generation execution target Shot or role is stale")
        assets = {asset.asset_id: asset for asset in project.registry.assets}
        for binding in request.image_bindings:
            asset = assets.get(binding.asset_id)
            if (
                asset is None
                or asset.asset_type is not AssetType.IMAGE
                or asset.sha256 != binding.asset_sha256
                or asset.mime_type != binding.mime_type
                or asset.width != binding.width
                or asset.height != binding.height
                or (
                    binding.size_bytes is not None
                    and asset.size_bytes != binding.size_bytes
                )
                or binding.asset_id not in project.asset_paths
            ):
                raise ValueError("generation execution image reference is not current")
        for binding in request.media_bindings:
            asset = assets.get(binding.asset_id)
            if (
                asset is None
                or asset.sha256 != binding.asset_sha256
                or asset.mime_type != binding.mime_type
                or asset.size_bytes != binding.size_bytes
                or binding.asset_id not in project.asset_paths
            ):
                raise ValueError("generation execution media reference is not current")

    def _validate_seedance_admission(self, project):
        """Seedance and Jimeng: a new seal carries the author's own final text."""
        routing = self.decision.routing
        bound = routing.provider_bound_request if routing is not None else None
        if (bound is not None and bound.provider_name == "jimeng") or self.compiled_request.provider_name == "jimeng":
            from ai_video.production.jimeng_authored_prompt import lacks_authored_text, missing_authored_text_error

            if bound is None or lacks_authored_text(bound, self.compiled_request.prompt_text):
                raise missing_authored_text_error()
        if bound is not None and bound.provider_name == "seedance":
            self._require_fresh_seedance_expression(bound=bound, source_project=project)

    def _require_fresh_seedance_expression(self, *, bound, source_project):
        from ai_video.production.seedance_native_prompt import require_fresh_seedance_request

        compiled_request = self.compiled_request
        continuity_routing = self.continuity_routing
        selected = next(item for item in self.inputs.candidates if item.candidate_id == self.decision.selected_candidate_id)
        expression = None
        requirement = self.projection.requirement
        if requirement.target_shot.preserved_source_expression is not None:
            from ai_video.production.seedance_source_expression import validate_preserved_source_request

            validate_preserved_source_request(bound, requirement, compiled_request)
        if (compiled_request.adapter_compiler_version in {"2", "3", "4"}
                and requirement.generation_intent.open_state.kind.value == "typed_hash"):
            from ai_video.production._sequence_source import (
                build_verified_causal_opening_expression, build_verified_source_selection_expression,
            )
            if source_project is None:
                raise AiVideoError(code=ErrorCode.VIDEO_REQUEST_INVALID,
                    user_message="Fresh Seedance continuity expression requires the current sequence source.")
            if (compiled_request.adapter_compiler_version == "3"
                    and requirement.target_shot.preserved_source_expression is not None
                    and continuity_routing is None):
                expression = build_verified_source_selection_expression(loaded=source_project,
                    requirement=requirement, provider_bound=bound)
            elif continuity_routing is not None:
                expression = build_verified_causal_opening_expression(loaded=source_project,
                    routing=continuity_routing, requirement=requirement, provider_bound=bound)
            else:
                raise AiVideoError(code=ErrorCode.VIDEO_REQUEST_INVALID,
                    user_message="Fresh Seedance continuity expression requires the current sequence route.")
        require_fresh_seedance_request(bound, requirement, compiled_request, selected.capabilities,
            continuity_expression=expression)

    def _is_exact_replay(self, project) -> bool:
        """Only an exact Manifest-owned request/binding can use legacy replay.

        A self-consistent hash or model_validate is not durable authority. Read
        only this generation's request receipt; do not traverse old history.
        """
        request = self.compiled_request
        states = [attempt.video_generation_state for attempt in project.manifest.attempts
            if attempt.video_generation_state is not None
            and attempt.video_generation_state.generation_id == request.generation_id]
        if states:
            from ai_video.production._video_project_reader import load_video_request_receipt

            if len(states) != 1:
                raise ValueError("authored-text replay requires one exact durable generation")
            state = states[0]
            pointer = state.execution_binding
            if (pointer is None or pointer.binding_hash != self.binding_hash
                    or pointer.request_fingerprint != request.resolved_generation_hash
                    or load_video_request_receipt(project.root, state.request) != request):
                raise ValueError("authored-text replay requires its Manifest-owned request and binding")
            return True
        return False


def require_sequence_destination_selection(
    *, selection, target_shot, target_generation_intent_hash, destination_execution_stack,
    lifecycle, destination_route=None, project=None, source_request_content_hash=None,
) -> GenerationDecisionExecutionBinding:
    """Recompute prior Router authority; never promote a route/candidate/hash to it."""
    if selection is None:
        raise ValueError("cross-stack sequence requires a prior Router execution binding")
    selection = GenerationDecisionExecutionBinding.model_validate(
        selection.model_dump(mode="python") if isinstance(selection, GenerationDecisionExecutionBinding)
        else selection)
    if selection.continuity_routing is not None:
        raise ValueError("destination selection cannot depend on a preselected continuity route")
    requirement = selection.projection.requirement
    if (requirement.target_shot != target_shot
            or requirement.generation_intent_hash != target_generation_intent_hash
            or selection.lifecycle != lifecycle
            or selection.compiled_request.execution_stack_hash != destination_execution_stack.execution_stack_hash
            or lifecycle.execution_stack_hash != destination_execution_stack.execution_stack_hash
            or destination_route is not None and selection.selected_provider_route != destination_route):
        raise ValueError("destination selection does not match exact target, intent, lifecycle, stack or route")
    ContinuityProviderRouteBinding._validate_route_stack(
        selection.selected_provider_route, destination_execution_stack)
    if (source_request_content_hash is not None
            and requirement.source_request_content_hash != source_request_content_hash):
        raise ValueError("destination selection is not bound to the exact unmaterialized planning seed")
    if project is not None:
        selection.validate_current_project(project, selection_only=True)
    return selection


class _QualificationExecutionBinding(StrictModel):
    """Private service proof for the two existing qualification callers."""

    schema_version: Literal["1"] = "1"
    qualification_kind: Literal["source_boundary", "m0"]
    request_input_hash: str = Field(pattern=_SHA256)
    resolved_generation_hash: str = Field(pattern=_SHA256)
    closure_hash: str = Field(pattern=_SHA256)
    binding_hash: str = Field(pattern=_SHA256)
    _mint_token: object | None = PrivateAttr(default=None)

    @model_validator(mode="after")
    def _validate_binding(self) -> "_QualificationExecutionBinding":
        expected = canonical_sha256(
            {
                "schema": "qualification-execution-binding/1",
                **self.model_dump(mode="json", exclude={"binding_hash"}),
            }
        )
        if self.binding_hash != expected:
            raise ValueError("qualification execution binding hash is invalid")
        return self

    @classmethod
    def create(cls, *, qualification_kind: Literal["source_boundary", "m0"], request, closure) -> "_QualificationExecutionBinding":
        try:
            closure_payload = (
                closure.model_dump(mode="json")
                if hasattr(closure, "model_dump")
                else asdict(closure)
                if is_dataclass(closure)
                else None
            )
            if closure_payload is None:
                raise ValueError("qualification closure proof is not serializable")
            closure_hash = canonical_sha256(_json_safe(closure_payload))
            request_input_hash = request.request_input_hash
            resolved_generation_hash = request.resolved_generation_hash
        except (AttributeError, TypeError, ValueError) as exc:
            raise ValueError("qualification requires typed request and closure proof") from exc
        values = {
            "schema_version": "1",
            "qualification_kind": qualification_kind,
            "request_input_hash": request_input_hash,
            "resolved_generation_hash": resolved_generation_hash,
            "closure_hash": closure_hash,
        }
        values["binding_hash"] = canonical_sha256(
            {"schema": "qualification-execution-binding/1", **values}
        )
        return cls.model_validate(values)

    def validate_request(self, request) -> None:
        if (
            request.request_input_hash != self.request_input_hash
            or request.resolved_generation_hash != self.resolved_generation_hash
        ):
            raise ValueError("qualification execution request is stale or altered")

    def _consume_fresh_mint(self) -> bool:
        if self._mint_token is not _QUALIFICATION_MINT_TOKEN:
            return False
        self._mint_token = None
        return True


def _mint_qualification_execution_binding(
    *, qualification_kind: Literal["source_boundary", "m0"], request, proof
) -> _QualificationExecutionBinding:
    """Consume an owner-issued proof after its dedicated closure reopen.

    A preflight snapshot is data, not authority.  Only the concrete source or
    M0 owner may issue the one-use proof after reopening its own profile,
    compiler, stack, project and input closure.
    """

    if qualification_kind == "source_boundary":
        from ai_video.production.shot_continuity_source_qualification import (
            _SourceQualificationExecutionProof,
        )

        if type(proof) is not _SourceQualificationExecutionProof:
            raise ValueError("source qualification requires an owner-issued closure proof")
    else:
        from ai_video.production.shot_continuity_m0_caller import (
            _M0QualificationExecutionProof,
        )

        if type(proof) is not _M0QualificationExecutionProof:
            raise ValueError("M0 qualification requires an owner-issued closure proof")
    closure = proof._consume_for_binding(request)
    if any(
        not hasattr(request, field)
        for field in (
            "request_input_hash",
            "resolved_generation_hash",
            "execution_stack_hash",
            "capability_id",
            "effective_seed",
        )
    ):
        raise ValueError("qualification mint requires the exact reopened closure")
    binding = _QualificationExecutionBinding.create(
        qualification_kind=qualification_kind,
        request=request,
        closure=closure,
    )
    binding._mint_token = _QUALIFICATION_MINT_TOKEN
    return binding
