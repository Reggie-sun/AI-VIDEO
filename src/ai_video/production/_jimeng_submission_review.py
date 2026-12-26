"""Read-only Jimeng checks at the durable request and paid admission boundaries."""

from ._state_commit_common import _state_invalid
from .models import VideoAttemptPhase


def check_service_preview(attempt_id, request, provider_preview, paid):
    if request.provider_name != "jimeng":
        return
    if (paid is None or paid.attempt_id != attempt_id or paid.operation != "video_generation"
            or paid.request_fingerprint != request.resolved_generation_hash
            or paid.provider_kind != request.provider_kind or paid.model_id != request.model_id
            or paid.currency != provider_preview.currency or paid.destination != provider_preview.destination
            or paid.estimated_cost_upper_bound_microunits != provider_preview.estimated_cost_upper_bound_microunits):
        raise _state_invalid("Jimeng authorization must match this attempt and exact provider preview.")


def check_jimeng_preview(committer, preview, *, manifest=None, request=None):
    """Reject a changed persisted input before authorization and again inside the lock."""
    from .jimeng_contracts import JIMENG_ORIGIN, jimeng_egress_items

    before_lock = manifest is None
    if before_lock:
        manifest = committer._read_manifest()
    attempt = committer._paid_attempt(manifest, preview.attempt_id)
    state = attempt.video_generation_state
    if before_lock and state is not None:
        request = committer._reopen_video_request(state.request)
    if preview.provider_kind != "jimeng" and getattr(request, "provider_name", None) != "jimeng":
        return
    if (state is None or state.execution_binding is None or state.phase is not VideoAttemptPhase.REQUEST
            or attempt.paid_provider_state is not None):
        raise _state_invalid("Jimeng authorization needs an unsubmitted video request.")
    if (request.provider_kind != preview.provider_kind or request.model_id != preview.model_id
            or request.resolved_generation_hash != preview.request_fingerprint
            or preview.egress_items != jimeng_egress_items(request)
            or preview.destination != JIMENG_ORIGIN or preview.billing_mode != "remote_metered"):
        raise _state_invalid("Jimeng paid preview or ordered egress differs from the persisted request.")
    if before_lock:
        binding = committer._reopen_generation_execution_binding(state.execution_binding)
        binding.validate_request(request)
        loaded = committer._load_production_project(committer._project_root / "project.yaml")
        binding.validate_current_project(loaded)


def compare_dispatch(committer, project, attempt):
    """Compare only what the retained decision, Gate, dispatch and receipt can establish."""
    from .hashing import canonical_sha256
    from .jimeng_preview_content import is_strict, preview_content, require_persisted_preview

    state, paid = attempt.video_generation_state, attempt.paid_provider_state
    result = {"mapping": "NOT_EVALUATED", "quality": "NOT_EVALUATED",
              "outcome": "NOT_EVALUATED", "attempt_id": attempt.attempt_id}
    if not state or not state.execution_binding:
        return result
    request = committer._reopen_video_request(state.request)
    binding = committer._reopen_generation_execution_binding(state.execution_binding)
    requirement = binding.projection.requirement
    if request.provider_name != "jimeng" or not is_strict(project, requirement.target_shot.shot_id):
        return result
    binding.validate_request(request)
    require_persisted_preview(project, binding, request)
    result["content_sha256"] = canonical_sha256(preview_content(
        project=project, requirement=requirement, request=request))
    if not paid or not paid.submit_receipt:
        return result
    receipt = committer._reopen_paid_submit(paid.submit_receipt)
    result["outcome"] = receipt.outcome.value
    dispatch = committer.read_jimeng_dispatch(attempt.attempt_id, required=False)
    if dispatch is None:
        return result
    gate = committer._reopen_paid_gate(paid.gate_receipt)
    result["mapping"] = _mapping(attempt.attempt_id, request, receipt, dispatch, gate)
    return result


def read_dispatch_mapping(root, attempt, request):
    """For a previously verified preview, project only the retained mapping, never a permit."""
    from ai_video.errors import AiVideoError
    from ._jimeng_project_reader import _dispatch_for_attempt
    from ._paid_provider_project_reader import load_paid_provider_gate_receipt, load_paid_provider_submit_receipt

    paid = attempt.paid_provider_state
    if not paid or not paid.submit_receipt or not paid.gate_receipt:
        return "NOT_EVALUATED"
    try:
        receipt = load_paid_provider_submit_receipt(root, paid.submit_receipt)
        gate = load_paid_provider_gate_receipt(root, paid.gate_receipt)
        dispatch = _dispatch_for_attempt(root, attempt.attempt_id)
        return _mapping(attempt.attempt_id, request, receipt, dispatch, gate)
    except (AiVideoError, ValueError, OSError):
        return "NOT_EVALUATED"


def _mapping(attempt_id, request, receipt, dispatch, gate):
    from .jimeng_contracts import dispatch_matches_request, jimeng_egress_items
    from .paid_provider import PaidProviderSubmitOutcome

    if (dispatch.attempt_id != attempt_id or receipt.attempt_id != dispatch.attempt_id
            or gate.preview.attempt_id != attempt_id or gate.preview.operation != "video_generation"
            or receipt.gate_receipt_fingerprint != gate.gate_receipt_fingerprint
            or receipt.reservation_id != gate.reservation_id
            or gate.preview.request_fingerprint != request.resolved_generation_hash
            or dispatch.request_fingerprint != request.resolved_generation_hash
            or receipt.request_fingerprint != dispatch.request_fingerprint
            or receipt.preview_fingerprint != dispatch.preview_fingerprint
            or gate.preview.preview_fingerprint != dispatch.preview_fingerprint
            or gate.preview.egress_items != jimeng_egress_items(request)
            or not dispatch_matches_request(dispatch, request)):
        return "FAIL"
    if receipt.outcome == PaidProviderSubmitOutcome.ACCEPTED and receipt.jimeng_accepted_artifacts:
        return "PASS" if receipt.jimeng_accepted_artifacts.dispatch_hash == dispatch.content_hash else "FAIL"
    return "NOT_EVALUATED"
