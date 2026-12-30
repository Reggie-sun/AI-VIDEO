from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Callable

from pydantic import ValidationError

from ai_video.errors import AiVideoError, ErrorCode
from ai_video.production.manifest_schema import ManifestCapability, manifest_supports
from ai_video.production.models import (
    PaidProviderAttemptPhase,
    PaidProviderAttemptState,
    PaidProviderBudgetSnapshotPointer,
    PaidProviderGateReceiptPointer,
    PaidProviderSubmitReceiptPointer,
    ProductionManifest,
    StateCommitAttempt,
    StateCommitStatus,
    VideoAttemptPhase,
)
from ai_video.production.paid_provider import (
    PaidProviderAuthorizationDecision,
    PaidProviderBudgetSnapshot,
    PaidProviderCallPreview,
    PaidProviderGateReceipt,
    PaidProviderSubmitOutcome,
    PaidProviderSubmitReceipt,
    apply_paid_provider_submit_receipt,
    reserve_paid_provider_budget,
    settle_paid_provider_budget,
    validate_paid_provider_authorization,
)
from ai_video.production.paths import (
    _read_regular_file_nofollow,
    canonical_paid_provider_budget_path,
    canonical_paid_provider_gate_path,
    canonical_paid_provider_submit_path,
)

from ._state_commit_common import (
    _canonical_json_bytes,
    _state_invalid,
    _timestamp,
    _validated_transition,
)
from ._state_commit_jimeng import _StateCommitJimengMixin
from ._jimeng_submission_review import check_jimeng_preview
from .asset_runtime_admission import (
    AssetRuntimeAdmission,
    require_preview_admission,
    require_production_admission,
)
from ._state_commit_contracts import (
    _PAID_PROVIDER_PERMIT_TOKEN,
    PreparedArtifact,
    _DurablePaidProviderSubmitPermit,
)

PaidProviderAuthorizer = Callable[
    [PaidProviderCallPreview], PaidProviderAuthorizationDecision | None
]


def _artifact(path: Path, model: object) -> PreparedArtifact:
    payload = _canonical_json_bytes(model)  # type: ignore[arg-type]
    return PreparedArtifact(
        relative_path=path,
        payload=payload,
        file_sha256=hashlib.sha256(payload).hexdigest(),
    )


class _StateCommitPaidProviderMixin(_StateCommitJimengMixin):
    def reconcile_paid_provider_no_effect(
        self,
        reconciliation,
        *,
        evidence_artifacts: tuple[PreparedArtifact, ...],
        authorizer,
    ) -> ProductionManifest:
        """Explicitly close one already-sealed unknown paid video submission."""

        from ai_video.production.paid_provider_no_effect_reconciliation import (
            reconcile_paid_provider_no_effect,
        )

        return reconcile_paid_provider_no_effect(
            self,
            reconciliation,
            evidence_artifacts=evidence_artifacts,
            authorizer=authorizer,
        )

    def _reopen_paid_budget(
        self, pointer: PaidProviderBudgetSnapshotPointer
    ) -> PaidProviderBudgetSnapshot:
        from ai_video.production._paid_provider_project_reader import load_paid_provider_budget
        try:
            return load_paid_provider_budget(self._project_root, pointer)
        except Exception as exc:
            raise _state_invalid("Paid Provider budget could not be reopened.", str(exc)) from exc

    def extend_paid_provider_budget(self, entry):
        """Atomically select one sealed, explicit ledger-ceiling extension."""
        from ai_video.production.paid_provider_budget_extension import PaidProviderBudgetCeilingExtension

        if not isinstance(entry, PaidProviderBudgetCeilingExtension):
            raise _state_invalid("Paid Provider budget extension is invalid.")
        try:
            entry = PaidProviderBudgetCeilingExtension.model_validate_json(entry.model_dump_json())
        except ValueError as exc:
            raise _state_invalid("Paid Provider budget extension seal is invalid.", str(exc)) from exc
        with self._exclusive_lock():
            manifest = self._read_manifest()
            current = manifest.active_paid_provider_budget
            if current is None:
                raise _state_invalid("Paid Provider budget extension requires an active ledger.")
            from ai_video.production.project import load_production_project
            try:
                loaded = load_production_project(self._project_root / "project.yaml")
                if loaded.manifest != manifest:
                    raise ValueError("Manifest changed during budget extension validation")
            except Exception as exc:
                raise _state_invalid("Paid Provider budget extension requires a standard project reopen.", str(exc)) from exc
            budget = self._reopen_paid_budget(current)
            existing = next((x for x in budget.ceiling_extensions if x.extension_id == entry.extension_id), None)
            if existing is not None:
                if existing != entry:
                    raise _state_invalid("Paid Provider budget extension ID collision differs.")
                return manifest
            from ai_video.production.video_pre_generation import verified_fetched_prior_for_new_goal

            pending = tuple(a for a in manifest.attempts if a.status in {
                StateCommitStatus.RUNNING, StateCommitStatus.OUTCOME_UNKNOWN})
            retained_new_goal = (len(pending) == 1
                and verified_fetched_prior_for_new_goal(self, loaded, pending[0]) is not None)
            if (
                entry.project_id != manifest.project_id
                or entry.explicit_opt_in is not True
                or not entry.authorization_receipt_id
                or entry.expected_manifest_revision != manifest.manifest_revision
                or entry.base_budget != current
                or entry.policy_id != budget.policy_id
                or entry.currency != budget.currency
                or entry.old_ceiling_microunits != budget.project_ceiling_microunits
                or not entry.valid_at(self._paid_provider_clock())
                or budget.blocked
                or (pending and not retained_new_goal)
                or any(r.status.value == "unsettled" for r in budget.reservations)
            ):
                raise _state_invalid("Paid Provider budget extension preconditions are not current.")
            updated = PaidProviderBudgetSnapshot.create(
                revision=budget.revision + 1,
                policy_id=budget.policy_id,
                currency=budget.currency,
                project_ceiling_microunits=entry.new_ceiling_microunits,
                subscription_submit_limit=budget.subscription_submit_limit,
                reservations=budget.reservations,
                ceiling_extensions=(*budget.ceiling_extensions, entry),
                submit_quota_extensions=budget.submit_quota_extensions,
                blocked=False,
            )
            artifact = _artifact(canonical_paid_provider_budget_path(updated.content_hash), updated)
            pointer = PaidProviderBudgetSnapshotPointer(
                path=artifact.relative_path, revision=updated.revision,
                content_hash=updated.content_hash, file_sha256=artifact.file_sha256,
            )
            self._write_immutable_artifact(artifact, attempt_id=entry.extension_id)
            next_manifest = _validated_transition(manifest, {
                "manifest_revision": manifest.manifest_revision + 1,
                "active_paid_provider_budget": pointer,
            })
            self._write_manifest_atomic(next_manifest)
            self._reopen_paid_budget(pointer)
            return self._read_manifest()

    def extend_paid_provider_submit_quota(self, entry):
        from ai_video.production.paid_provider_submit_quota import (
            _extend_paid_provider_submit_quota,
        )

        return _extend_paid_provider_submit_quota(self, entry)

    def _reopen_paid_gate(
        self, pointer: PaidProviderGateReceiptPointer
    ) -> PaidProviderGateReceipt:
        try:
            raw = _read_regular_file_nofollow(
                self._project_root / pointer.path,
                contained_by=self._project_root / "state",
            )
            receipt = PaidProviderGateReceipt.model_validate_json(raw.data)
        except (OSError, ValidationError, ValueError) as exc:
            raise _state_invalid("Paid Provider Gate receipt could not be reopened.", str(exc)) from exc
        if (
            raw.file_sha256 != pointer.file_sha256
            or receipt.gate_receipt_fingerprint != pointer.gate_receipt_fingerprint
        ):
            raise _state_invalid("Paid Provider Gate receipt identity is invalid.")
        return receipt

    def _reopen_paid_submit(
        self, pointer: PaidProviderSubmitReceiptPointer
    ) -> PaidProviderSubmitReceipt:
        try:
            raw = _read_regular_file_nofollow(
                self._project_root / pointer.path,
                contained_by=self._project_root / "state",
            )
            receipt = PaidProviderSubmitReceipt.model_validate_json(raw.data)
        except (OSError, ValidationError, ValueError) as exc:
            raise _state_invalid("Paid Provider submit receipt could not be reopened.", str(exc)) from exc
        if (
            raw.file_sha256 != pointer.file_sha256
            or receipt.submit_receipt_fingerprint != pointer.submit_receipt_fingerprint
        ):
            raise _state_invalid("Paid Provider submit receipt identity is invalid.")
        return receipt

    @staticmethod
    def _paid_attempt(manifest: ProductionManifest, attempt_id: str) -> StateCommitAttempt:
        attempt = next(
            (item for item in manifest.attempts if item.attempt_id == attempt_id), None
        )
        if attempt is None:
            raise _state_invalid("Paid Provider attempt does not exist.")
        return attempt

    def record_paid_provider_submit_intent(
        self,
        preview: PaidProviderCallPreview,
        *,
        reservation_id: str,
        asset_admission: AssetRuntimeAdmission | None = None,
        asset_admission_mode: str = "legacy",
    ) -> _DurablePaidProviderSubmitPermit:
        """Atomically select the exact reservation/Gate evidence and mint one permit."""

        authorizer: PaidProviderAuthorizer | None = self._paid_provider_authorizer
        if authorizer is None:
            raise _state_invalid("Paid Provider authorizer is not configured.")
        if asset_admission_mode not in {"legacy", "preview", "production"}:
            raise _state_invalid("Unknown asset admission mode.")
        if asset_admission_mode == "legacy" and asset_admission is not None:
            raise _state_invalid("Asset admission requires preview or production mode.")
        if asset_admission_mode == "production" and asset_admission is None:
            raise _state_invalid("Production asset admission is required.")
        if asset_admission is not None:
            if asset_admission_mode == "preview":
                require_preview_admission(asset_admission)
            elif asset_admission_mode == "production":
                require_production_admission(asset_admission)
        if preview.operation == "video_generation":
            check_jimeng_preview(self, preview)
        authorization = authorizer(preview)
        if authorization is None:
            raise _state_invalid("Paid Provider authorization was denied.")
        with self._exclusive_lock():
            validate_paid_provider_authorization(
                preview, authorization, now=self._paid_provider_clock()
            )
            manifest = self._read_manifest()
            if not manifest_supports(
                manifest.schema_version, ManifestCapability.VOICE_STATE
            ):
                raise _state_invalid("Paid Provider submit intent requires a provider-aware Manifest.")
            attempt = self._paid_attempt(manifest, preview.attempt_id)
            runtime_repair = None
            if (
                attempt.status is not StateCommitStatus.RUNNING
                or attempt.paid_provider_state is not None
                or attempt.base_manifest_revision > manifest.manifest_revision
            ):
                raise _state_invalid("Paid Provider intent requires an exact current running attempt.")
            if preview.operation == "voice_generation":
                receipt = attempt.voice_request
                if (
                    attempt.operation != "voice_generation"
                    or attempt.voice_phase != "submit_intent"
                    or receipt is None
                    or receipt.attempt_id != preview.attempt_id
                    or receipt.request_fingerprint != preview.request_fingerprint
                    or receipt.provider_kind != preview.provider_kind
                    or receipt.model_id != preview.model_id
                    or receipt.destination != preview.destination
                ):
                    raise _state_invalid(
                        "Paid Provider preview does not match the durable operation request."
                    )
                if receipt.routing_binding_hash is not None:
                    from ai_video.production._voice_project_reader import read_canonical_voice_model
                    from ai_video.production.audio import (
                        VoiceCallAuthorization,
                        VoiceGenerationPreview,
                        VoiceGenerationRequest,
                    )

                    try:
                        voice_request, _ = read_canonical_voice_model(
                            self._project_root, attempt.attempt_id, "request.json", VoiceGenerationRequest
                        )
                        voice_preview, _ = read_canonical_voice_model(
                            self._project_root, attempt.attempt_id, "preview.json", VoiceGenerationPreview
                        )
                        if self._voice_receipt(
                            voice_request,
                            voice_preview,
                            read_canonical_voice_model(
                                self._project_root, attempt.attempt_id, "authorization.json",
                                VoiceCallAuthorization,
                            )[0],
                            routing_task_id=receipt.routing_task_id,
                            routing_binding_hash=receipt.routing_binding_hash,
                        ) != receipt:
                            raise ValueError("voice request evidence is not exact")
                        envelope = self._require_current_voice_routing_binding(
                            manifest, voice_request, voice_preview, receipt
                        )
                    except (AiVideoError, OSError, ValueError) as exc:
                        raise _state_invalid(
                            "Routed voice evidence is not current and exact.", str(exc)
                        ) from exc
                    if envelope is not None:
                        from ai_video.production.video import build_video_paid_permit_binding
                        from ai_video.production.voice_routing import validate_routed_paid_voice_preview

                        try:
                            validate_routed_paid_voice_preview(
                                envelope.binding, voice_preview, preview
                            )
                        except ValueError as exc:
                            raise _state_invalid(
                                "Routed voice Paid Provider preview is not the sealed handoff.",
                                str(exc),
                            ) from exc

                        video_authorization = authorizer(envelope.video_paid_preview)
                        if video_authorization is None:
                            raise _state_invalid("Routed voice requires current video budget authorization.")
                        validate_paid_provider_authorization(
                            envelope.video_paid_preview,
                            video_authorization,
                            now=self._paid_provider_clock(),
                        )
                        try:
                            build_video_paid_permit_binding(
                                envelope.binding.compiled_request,
                                envelope.video_preview,
                                envelope.video_paid_preview,
                                video_authorization,
                            )
                            joint_budget = (
                                self._reopen_paid_budget(manifest.active_paid_provider_budget)
                                if manifest.active_paid_provider_budget is not None else None
                            )
                            joint_budget, _ = reserve_paid_provider_budget(
                                joint_budget,
                                preview=preview,
                                authorization=authorization,
                                reservation_id=f"voice-route-{preview.attempt_id}",
                            )
                            reserve_paid_provider_budget(
                                joint_budget,
                                preview=envelope.video_paid_preview,
                                authorization=video_authorization,
                                reservation_id=(
                                    f"voice-route-video-{envelope.video_paid_preview.attempt_id}"
                                ),
                            )
                        except (AiVideoError, ValueError) as exc:
                            raise _state_invalid(
                                "Routed voice and selected video do not fit the current shared budget.",
                                str(exc),
                            ) from exc
            elif preview.operation == "image_generation":
                from ai_video.production._remote_image_reader import validate_remote_image_paid_intent
                try:
                    validate_remote_image_paid_intent(self._project_root, attempt, preview, authorization)
                except (ValueError, OSError) as exc:
                    raise _state_invalid("Image paid intent does not match its durable request.") from exc
            elif preview.operation == "ad_generation":
                from ai_video.production.vidu_ad_reader import validate_ad_intent
                try:
                    validate_ad_intent(self._project_root, manifest, attempt, preview,
                                       self._paid_provider_clock())
                except (ValueError, OSError, AttributeError) as exc:
                    raise _state_invalid("Ad submit intent does not match its durable request.") from exc
            elif preview.operation == "video_generation":
                video_state = attempt.video_generation_state
                if video_state is None:
                    raise _state_invalid("Paid Provider video intent requires durable video state.")
                request = self._reopen_video_request(video_state.request)
                if request.provider_name == "jimeng":
                    check_jimeng_preview(self, preview, manifest=manifest, request=request)
                _paid_binding, runtime_repair = self._require_submit_execution_binding(
                    manifest, video_state, request
                )
                if (runtime_repair is not None and runtime_repair.paid_no_effect_retarget is None
                        and runtime_repair.paid_known_failure_retarget is None
                        and runtime_repair.paid_cross_provider_no_effect_retarget is None):
                    raise _state_invalid(
                        "Paid Provider submit cannot consume a runtime repair grant."
                    )
                if (
                    video_state.qualification_binding is not None
                    or not manifest_supports(manifest.schema_version, ManifestCapability.VIDEO_GENERATION)
                    or attempt.operation != "video_generation"
                    or video_state.phase is not VideoAttemptPhase.REQUEST
                    or request.resolved_generation_hash != preview.request_fingerprint
                    or request.provider_kind != preview.provider_kind
                    or request.model_id != preview.model_id
                ):
                    raise _state_invalid("Paid Provider preview does not match the durable video request.")
            else:
                raise _state_invalid(
                    "Paid Provider preview has no supported durable operation request."
                )
            current_budget = (
                self._reopen_paid_budget(manifest.active_paid_provider_budget)
                if manifest.active_paid_provider_budget is not None
                else None
            )
            next_budget, reservation = reserve_paid_provider_budget(
                current_budget,
                preview=preview,
                authorization=authorization,
                reservation_id=reservation_id,
            )
            budget_artifact = _artifact(
                canonical_paid_provider_budget_path(next_budget.content_hash), next_budget
            )
            gate = PaidProviderGateReceipt.create(
                preview=preview,
                authorization=authorization,
                reservation_id=reservation.reservation_id,
                budget_snapshot_revision=next_budget.revision,
                budget_snapshot_content_hash=next_budget.content_hash,
                budget_snapshot_file_sha256=budget_artifact.file_sha256,
            )
            gate_artifact = _artifact(
                canonical_paid_provider_gate_path(gate.gate_receipt_fingerprint), gate
            )
            validate_paid_provider_authorization(
                preview, authorization, now=self._paid_provider_clock()
            )
            self._write_immutable_artifact(budget_artifact, attempt_id=preview.attempt_id)
            self._write_immutable_artifact(gate_artifact, attempt_id=preview.attempt_id)
            budget_pointer = PaidProviderBudgetSnapshotPointer(
                path=budget_artifact.relative_path,
                revision=next_budget.revision,
                content_hash=next_budget.content_hash,
                file_sha256=budget_artifact.file_sha256,
            )
            gate_pointer = PaidProviderGateReceiptPointer(
                path=gate_artifact.relative_path,
                gate_receipt_fingerprint=gate.gate_receipt_fingerprint,
                file_sha256=gate_artifact.file_sha256,
            )
            paid_state = PaidProviderAttemptState(
                gate_receipt=gate_pointer,
                reservation_id=reservation.reservation_id,
                phase=PaidProviderAttemptPhase.SUBMIT_INTENT,
            )
            attempt_update: dict[str, object] = {
                "paid_provider_state": paid_state
            }
            if preview.operation == "video_generation":
                assert attempt.video_generation_state is not None
                attempt_update["video_generation_state"] = (
                    attempt.video_generation_state.model_copy(
                        update={"phase": VideoAttemptPhase.SUBMIT_INTENT}
                    )
                )
            next_attempt = _validated_transition(attempt, attempt_update)
            from ._state_commit_video_runtime_repair import submit_attempts_with_consumed_repair

            next_manifest = _validated_transition(
                manifest,
                {
                    "schema_version": (
                        manifest.schema_version
                        if manifest_supports(manifest.schema_version, ManifestCapability.VIDEO_GENERATION)
                        else "2.6"
                    ),
                    "manifest_revision": manifest.manifest_revision + 1,
                    "active_paid_provider_budget": budget_pointer,
                    "attempts": submit_attempts_with_consumed_repair(manifest, next_attempt, runtime_repair),
                },
            )
            self._write_manifest_atomic(next_manifest)
            reopened = self._read_manifest()
            self._reopen_paid_budget(budget_pointer)
            self._reopen_paid_gate(gate_pointer)
            manifest_raw = _read_regular_file_nofollow(
                self._project_root / "state/manifest.json",
                contained_by=self._project_root / "state",
            )
            binding = {
                "attempt_id": preview.attempt_id,
                "operation": preview.operation,
                "request_fingerprint": preview.request_fingerprint,
                "preview_fingerprint": preview.preview_fingerprint,
                "gate_receipt_fingerprint": gate.gate_receipt_fingerprint,
                "reservation_id": reservation.reservation_id,
                "destination": preview.destination,
                "provider_kind": preview.provider_kind,
                "model_id": preview.model_id,
                "currency": preview.currency,
                "estimated_cost_upper_bound_microunits": str(
                    preview.estimated_cost_upper_bound_microunits
                ),
                "authorization_fingerprint": authorization.authorization_fingerprint,
                "provider_policy_snapshot_id": preview.provider_policy_snapshot_id,
                "retention_mode": preview.retention_mode,
                "secret_reference_kind": preview.secret_reference.kind,
                "secret_reference_id": preview.secret_reference.reference_id,
            }
            return _DurablePaidProviderSubmitPermit(
                _PAID_PROVIDER_PERMIT_TOKEN,
                binding=binding,
                durability_validator=lambda: self._paid_intent_is_current(
                    reopened.manifest_revision,
                    manifest_raw.file_sha256,
                    binding,
                ),
            )

    def _paid_intent_is_current(
        self,
        manifest_revision: int,
        manifest_file_sha256: str,
        binding: dict[str, str],
    ) -> bool:
        try:
            raw = _read_regular_file_nofollow(
                self._project_root / "state/manifest.json",
                contained_by=self._project_root / "state",
            )
            manifest = ProductionManifest.model_validate_json(raw.data)
            attempt = self._paid_attempt(manifest, binding["attempt_id"])
            state = attempt.paid_provider_state
            if attempt.operation == "image_generation":
                from ai_video.production._remote_image_reader import (
                    validate_remote_image_paid_intent, reopen_remote_image_authority,
                )
                gate = self._reopen_paid_gate(state.gate_receipt)
                validate_remote_image_paid_intent(self._project_root, attempt, gate.preview, gate.authorization)
                request, preview, _ = reopen_remote_image_authority(self._project_root, attempt)
                self._validate_image_request_context(manifest, request, preview)
            if attempt.operation == "ad_generation":
                from ai_video.production.vidu_ad_reader import reopen_ad_request, validate_ad_images
                from ai_video.production.vidu_ad_provider import ad_preview
                request, profile = reopen_ad_request(self._project_root, attempt)
                validate_ad_images(self._project_root, attempt)
                if (ad_preview(request, profile, attempt.attempt_id).preview_fingerprint
                        != binding["preview_fingerprint"]
                        or not profile.pricing_observed_at <= self._paid_provider_clock()
                        < min(profile.pricing_expires_at, request.expires_at)):
                    return False
            return bool(
                raw.file_sha256 == manifest_file_sha256
                and manifest.manifest_revision == manifest_revision
                and state is not None
                and state.phase is PaidProviderAttemptPhase.SUBMIT_INTENT
                and state.reservation_id == binding["reservation_id"]
                and state.gate_receipt.gate_receipt_fingerprint
                == binding["gate_receipt_fingerprint"]
                and (
                    gate := self._reopen_paid_gate(state.gate_receipt)
                ).preview.preview_fingerprint
                == binding["preview_fingerprint"]
                and gate.authorization.authorization_fingerprint
                == binding["authorization_fingerprint"]
                and gate.reservation_id == binding["reservation_id"]
            )
        except Exception:
            return False

    def record_paid_provider_submit_receipt(
        self, receipt: PaidProviderSubmitReceipt
    ) -> ProductionManifest:
        with self._exclusive_lock():
            manifest = self._read_manifest()
            attempt = self._paid_attempt(manifest, receipt.attempt_id)
            state = attempt.paid_provider_state
            if (
                not manifest_supports(manifest.schema_version, ManifestCapability.PAID_PROVIDER)
                or state is None
                or state.phase is not PaidProviderAttemptPhase.SUBMIT_INTENT
                or manifest.active_paid_provider_budget is None
            ):
                raise _state_invalid("Paid Provider submit receipt requires exact current intent.")
            gate = self._reopen_paid_gate(state.gate_receipt)
            if (
                receipt.request_fingerprint != gate.preview.request_fingerprint
                or receipt.preview_fingerprint != gate.preview.preview_fingerprint
                or receipt.gate_receipt_fingerprint != gate.gate_receipt_fingerprint
                or receipt.reservation_id != state.reservation_id
            ):
                raise _state_invalid("Paid Provider submit receipt identity does not match intent.")
            if (gate.preview.provider_kind == "jimeng"
                    and receipt.outcome is PaidProviderSubmitOutcome.OUTCOME_UNKNOWN):
                from ai_video.production.jimeng_contracts import dispatch_matches_request

                dispatch = self.read_jimeng_dispatch(receipt.attempt_id, required=False)
                canvas = (self.read_jimeng_canvas_snapshot(
                    receipt.attempt_id, required=False) if dispatch is not None else None)
                video_state = attempt.video_generation_state
                if (receipt.jimeng_unknown_dispatch_hash
                        != (dispatch.content_hash if dispatch is not None else None)
                        or receipt.jimeng_unknown_canvas_hash
                            != (canvas.content_hash if canvas is not None else None)
                        or (canvas is not None and canvas.dispatch_hash != dispatch.content_hash)
                        or video_state is None
                        or (dispatch is not None and not dispatch_matches_request(
                            dispatch, self._reopen_video_request(video_state.request)))):
                    raise _state_invalid("Jimeng unknown receipt differs from durable dispatch.")
            elif receipt.jimeng_unknown_dispatch_hash is not None:
                raise _state_invalid("Jimeng unknown dispatch anchor is invalid for this submit.")
            if gate.preview.provider_kind == "jimeng" and receipt.outcome is PaidProviderSubmitOutcome.ACCEPTED:
                from ai_video.production.jimeng_contracts import dispatch_matches_request

                binding = receipt.jimeng_accepted_artifacts
                dispatch = self.read_jimeng_dispatch(receipt.attempt_id)
                canvas = self.read_jimeng_canvas_snapshot(receipt.attempt_id)
                video_state = attempt.video_generation_state
                if (binding is None or video_state is None
                        or receipt.external_effect_id is None
                        or receipt.external_effect_id.split(":", 1)[0] != dispatch.effect_anchor
                        or binding.dispatch_hash != dispatch.content_hash
                        or binding.canvas_hash != canvas.content_hash
                        or canvas.dispatch_hash != dispatch.content_hash
                        or not dispatch_matches_request(
                            dispatch, self._reopen_video_request(video_state.request))):
                    raise _state_invalid("Jimeng accepted receipt provenance differs from its request.")
            elif receipt.jimeng_accepted_artifacts is not None:
                raise _state_invalid("Jimeng artifact binding is invalid for this submit.")
            if receipt.external_effect_id is not None:
                for existing_attempt in manifest.attempts:
                    existing_state = existing_attempt.paid_provider_state
                    if existing_state is None or existing_state.submit_receipt is None:
                        continue
                    existing = self._reopen_paid_submit(existing_state.submit_receipt)
                    if existing.external_effect_id == receipt.external_effect_id:
                        raise _state_invalid(
                            "Paid Provider external effect identity is already owned."
                        )
            budget = apply_paid_provider_submit_receipt(
                self._reopen_paid_budget(manifest.active_paid_provider_budget), receipt
            )
            budget_artifact = _artifact(
                canonical_paid_provider_budget_path(budget.content_hash), budget
            )
            submit_artifact = _artifact(
                canonical_paid_provider_submit_path(receipt.submit_receipt_fingerprint),
                receipt,
            )
            self._write_immutable_artifact(budget_artifact, attempt_id=receipt.attempt_id)
            self._write_immutable_artifact(submit_artifact, attempt_id=receipt.attempt_id)
            budget_pointer = PaidProviderBudgetSnapshotPointer(
                path=budget_artifact.relative_path,
                revision=budget.revision,
                content_hash=budget.content_hash,
                file_sha256=budget_artifact.file_sha256,
            )
            submit_pointer = PaidProviderSubmitReceiptPointer(
                path=submit_artifact.relative_path,
                submit_receipt_fingerprint=receipt.submit_receipt_fingerprint,
                file_sha256=submit_artifact.file_sha256,
            )
            phase = PaidProviderAttemptPhase(receipt.outcome.value)
            attempt_update: dict[str, object] = {
                "paid_provider_state": state.model_copy(
                    update={"phase": phase, "submit_receipt": submit_pointer}
                )
            }
            if (
                attempt.operation == "video_generation"
                and receipt.outcome is PaidProviderSubmitOutcome.ACCEPTED
            ):
                video_state = attempt.video_generation_state
                if (
                    video_state is None
                    or video_state.phase is not VideoAttemptPhase.SUBMIT_INTENT
                    or video_state.resolved_generation_hash
                    != receipt.request_fingerprint
                ):
                    raise _state_invalid(
                        "Paid Provider submit receipt does not match video intent."
                    )
                attempt_update["video_generation_state"] = video_state.model_copy(
                    update={
                        "phase": VideoAttemptPhase.SUBMITTED,
                        "paid_submit_receipt": submit_pointer,
                    }
                )
            if receipt.outcome is PaidProviderSubmitOutcome.OUTCOME_UNKNOWN:
                attempt_update.update(
                    status=StateCommitStatus.OUTCOME_UNKNOWN,
                    finished_at=_timestamp(),
                    error_code=ErrorCode.PAID_PROVIDER_OUTCOME_UNKNOWN.value,
                    error_message="Paid Provider submit outcome is unknown; blind retry is forbidden.",
                )
            elif receipt.outcome is PaidProviderSubmitOutcome.KNOWN_NO_EFFECT:
                attempt_update.update(
                    status=StateCommitStatus.FAILED,
                    finished_at=_timestamp(),
                    error_code=ErrorCode.PAID_PROVIDER_KNOWN_NO_EFFECT.value,
                    error_message="Paid Provider confirmed that no billable effect occurred.",
                )
            next_attempt = _validated_transition(attempt, attempt_update)
            next_manifest = _validated_transition(
                manifest,
                {
                    "manifest_revision": manifest.manifest_revision + 1,
                    "active_paid_provider_budget": budget_pointer,
                    "attempts": tuple(
                        next_attempt if item.attempt_id == attempt.attempt_id else item
                        for item in manifest.attempts
                    ),
                },
            )
            self._write_manifest_atomic(next_manifest)
            reopened = self._read_manifest()
            self._reopen_paid_budget(budget_pointer)
            self._reopen_paid_submit(submit_pointer)
            return reopened

    def settle_paid_provider_reservation(
        self,
        *,
        attempt_id: str,
        actual_cost_microunits: int,
    ) -> ProductionManifest:
        with self._exclusive_lock():
            manifest = self._read_manifest()
            attempt = self._paid_attempt(manifest, attempt_id)
            state = attempt.paid_provider_state
            if (
                state is None
                or state.phase is not PaidProviderAttemptPhase.ACCEPTED
                or manifest.active_paid_provider_budget is None
            ):
                raise _state_invalid("Paid Provider settlement requires exact active evidence.")
            budget = settle_paid_provider_budget(
                self._reopen_paid_budget(manifest.active_paid_provider_budget),
                reservation_id=state.reservation_id,
                actual_cost_microunits=actual_cost_microunits,
            )
            artifact = _artifact(
                canonical_paid_provider_budget_path(budget.content_hash), budget
            )
            self._write_immutable_artifact(artifact, attempt_id=attempt_id)
            pointer = PaidProviderBudgetSnapshotPointer(
                path=artifact.relative_path,
                revision=budget.revision,
                content_hash=budget.content_hash,
                file_sha256=artifact.file_sha256,
            )
            next_attempt = _validated_transition(
                attempt,
                {
                    "paid_provider_state": state.model_copy(
                        update={"phase": PaidProviderAttemptPhase.SETTLED}
                    )
                },
            )
            next_manifest = _validated_transition(
                manifest,
                {
                    "manifest_revision": manifest.manifest_revision + 1,
                    "active_paid_provider_budget": pointer,
                    "attempts": tuple(
                        next_attempt if item.attempt_id == attempt_id else item
                        for item in manifest.attempts
                    ),
                },
            )
            self._write_manifest_atomic(next_manifest)
            self._reopen_paid_budget(pointer)
            return self._read_manifest()

    def _recover_paid_provider_intents(
        self, manifest: ProductionManifest
    ) -> tuple[ProductionManifest, tuple[object, ...]]:
        """Seal an interrupted submit intent as outcome_unknown without reminting."""

        from ai_video.production.models import RecoveryDisposition, RecoveryItem

        if manifest.active_paid_provider_budget is None:
            return manifest, ()
        attempts = list(manifest.attempts)
        items: list[RecoveryItem] = []
        changed = False
        budget = self._reopen_paid_budget(manifest.active_paid_provider_budget)
        for index, attempt in enumerate(attempts):
            state = attempt.paid_provider_state
            if (
                attempt.status is not StateCommitStatus.RUNNING
                or state is None
                or state.phase is not PaidProviderAttemptPhase.SUBMIT_INTENT
            ):
                continue
            gate = self._reopen_paid_gate(state.gate_receipt)
            dispatch_hash, canvas_hash = self._jimeng_unknown_evidence_hashes(attempt, gate)
            receipt = PaidProviderSubmitReceipt.create(
                attempt_id=attempt.attempt_id,
                request_fingerprint=gate.preview.request_fingerprint,
                preview_fingerprint=gate.preview.preview_fingerprint,
                gate_receipt_fingerprint=gate.gate_receipt_fingerprint,
                reservation_id=state.reservation_id,
                outcome=PaidProviderSubmitOutcome.OUTCOME_UNKNOWN,
                external_effect_id=None,
                jimeng_unknown_dispatch_hash=dispatch_hash,
                jimeng_unknown_canvas_hash=canvas_hash,
                recorded_at=self._paid_provider_clock(),
            )
            budget = apply_paid_provider_submit_receipt(budget, receipt)
            submit_artifact = _artifact(
                canonical_paid_provider_submit_path(receipt.submit_receipt_fingerprint),
                receipt,
            )
            self._write_immutable_artifact(
                submit_artifact, attempt_id=attempt.attempt_id
            )
            submit_pointer = PaidProviderSubmitReceiptPointer(
                path=submit_artifact.relative_path,
                submit_receipt_fingerprint=receipt.submit_receipt_fingerprint,
                file_sha256=submit_artifact.file_sha256,
            )
            attempts[index] = _validated_transition(
                attempt,
                {
                    "status": StateCommitStatus.OUTCOME_UNKNOWN,
                    "paid_provider_state": state.model_copy(
                        update={
                            "phase": PaidProviderAttemptPhase.OUTCOME_UNKNOWN,
                            "submit_receipt": submit_pointer,
                        }
                    ),
                    "finished_at": _timestamp(),
                    "error_code": ErrorCode.PAID_PROVIDER_OUTCOME_UNKNOWN.value,
                    "error_message": "Paid Provider submit outcome is unknown; blind retry is forbidden.",
                },
            )
            items.append(
                RecoveryItem(
                    path=submit_pointer.path,
                    disposition=RecoveryDisposition.INTERRUPTED_RECORDED,
                    sha256=submit_pointer.file_sha256,
                )
            )
            changed = True
        if not changed:
            return manifest, ()
        budget_artifact = _artifact(
            canonical_paid_provider_budget_path(budget.content_hash), budget
        )
        self._write_immutable_artifact(
            budget_artifact, attempt_id="paid-provider-recovery"
        )
        budget_pointer = PaidProviderBudgetSnapshotPointer(
            path=budget_artifact.relative_path,
            revision=budget.revision,
            content_hash=budget.content_hash,
            file_sha256=budget_artifact.file_sha256,
        )
        recovered = _validated_transition(
            manifest,
            {
                "manifest_revision": manifest.manifest_revision + 1,
                "active_paid_provider_budget": budget_pointer,
                "attempts": tuple(attempts),
            },
        )
        self._write_manifest_atomic(recovered)
        return self._read_manifest(), tuple(items)
