"""Fresh-generation reference-planning obligations.

The Director layer decides Shot type, reference duties, whitebox use and what a
camera move should reveal. This module checks for missing or contradictory
declarations before a new generation. It never judges their quality or runs
on history reads, so legacy requests reopen unchanged.

Structured reference planning is shared by every genre. Director evidence stays
per domain: drama binds exact Director coverage sealed in the Project, while
ecommerce binds its own AdCreativePlan through the commercial request binding,
which the commercial owners verify. Neither domain borrows the other's layer.

Two obligations close shortcuts observed in practice (2026-10-30): drama must
bind the user's approval of a cheap visual preview before paid generation, and a
visibly performing character cannot silently leave identity continuity (which drops
the identity reference the planner would require) unless the Director states an
explicit ``identity_waivers`` entry with its reason.
"""
from ai_video.errors import AiVideoError, ErrorCode
from ai_video.production.asset_interaction import interaction_report
from ai_video.production.asset_sequence import requirement_sound_gaps
from ai_video.production.shot_camera_reference import camera_checks, camera_moves as _camera_moves

_ROOT = "generation_intent.reference_planning"
_UNCOMPILED = object()


def is_ecommerce_requirement(requirement, commercial_binding=None) -> bool:
    return (commercial_binding is not None and commercial_binding is not _UNCOMPILED) or (
        getattr(requirement, "commercial_execution_class", None) is not None)


def _visible_performers(intent) -> tuple[str, ...]:
    performance = intent.performance_intent
    if performance is None:
        return ()
    return tuple(direction.character_id for direction in performance.character_directions
                 if direction.visibility == "visible")


def _camera_lock_issues(intent) -> tuple[str, ...]:
    """Only reject motion that necessarily changes a locked component of the pose."""
    motion = intent.primary_camera_motion
    if motion is None:
        return ()
    kind = motion.movement_kind.value
    endpoint = intent.camera_endpoint
    if endpoint.position_lock and kind in {
        "truck_left", "truck_right", "dolly_in", "dolly_out", "pedestal_up", "pedestal_down",
        "crane_up", "crane_down", "orbit_left", "orbit_right",
    }:
        return ("generation_intent.camera_endpoint.position_lock",)
    if endpoint.orientation_lock and kind in {"pan_left", "pan_right", "tilt_up", "tilt_down"}:
        return ("generation_intent.camera_endpoint.orientation_lock",)
    return ()


def reference_authoring_issues(intent, *, ecommerce: bool = False) -> tuple[str, ...]:
    authored = intent.reference_planning
    issues = list(_camera_lock_issues(intent))
    if authored is None:
        return (_ROOT, *issues)
    identities = set(intent.identity_continuity.character_ids)
    waivers = [waiver.character_id for waiver in authored.identity_waivers]
    if len(set(waivers)) != len(waivers) or set(waivers) & identities:
        issues.append(f"{_ROOT}.identity_waivers")
    # Only a required identity anchor creates a reference duty the planner enforces;
    # a preferred one would let the identity sheet silently drop out again.
    covered = identities | set(waivers) | {
        anchor.owner_id for anchor in authored.anchors
        if anchor.role.value == "identity" and anchor.priority == "required" and anchor.owner_id is not None}
    for character_id in _visible_performers(intent):
        if character_id not in covered:
            # Silently dropping a performer from identity continuity is how a Shot dodged
            # the identity reference; prepare it (identity/required anchor) or waive it explicitly.
            issues.append(f"generation_intent.identity_continuity.character_ids[{character_id}]")
    composition_segments = {e.segment_id for e in authored.events if e.kind == "composition"}
    if (_camera_moves(intent) and not composition_segments
            or any(c.path and c.segment_id not in composition_segments for c in authored.camera_references)):
        # A moving camera must name the visible relation it changes; the existing
        # compiler then requires that visual_state/purpose in the native text.
        issues.append(f"{_ROOT}.events[composition]")
    if authored.asset_interaction is not None:
        issues.extend(f"{_ROOT}.asset_interaction[{gap}]"
                      for gap in interaction_report(authored.asset_interaction)["gaps"])
    if authored.camera_references:
        # Share the planner's sampled geometry and subject checks even for an empty scene.
        issues.extend(f"{_ROOT}.camera_references[{gap}]" for gap in camera_checks(intent)[1])
    if ecommerce:
        if authored.director_coverage is not None:
            issues.append(f"{_ROOT}.director_coverage[ecommerce_uses_ad_creative_plan]")
    else:
        if authored.director_coverage is None:
            issues.append(f"{_ROOT}.director_coverage")
        if authored.preview_approval is None:
            issues.append(f"{_ROOT}.preview_approval")
    return tuple(issues)


def _sealed_for_shot(reference, project, target):
    """A Project source is shared. A Shot-local source is scoped to its actual owner."""
    if reference in project.project.source_provenance:
        return True
    return any(shot == target and reference in shot.source_provenance for shot in project.shots)


def director_coverage_evidence_issues(binding, project, *, target=None) -> tuple[str, ...]:
    """Reopen the exact content-addressed coverage sealed into Project provenance."""
    from ai_video.production.authoring_input import PREFIX, reopen_authoring_input
    from ai_video.production.director_coverage import CoverageValidationError, validate_director_coverage
    from ai_video.production.models import SourceReference

    path = f"{_ROOT}.director_coverage"
    reference = SourceReference(kind="user_input", reference=f"{PREFIX}{binding.coverage_hash}.json",
                                content_hash=binding.coverage_hash)
    if not _sealed_for_shot(reference, project, target):
        return (f"{path}.coverage_hash",)
    try:
        coverage = reopen_authoring_input(project.root, reference)
        validate_director_coverage(coverage)
    except (CoverageValidationError, ValueError, OSError):
        return (f"{path}.coverage_hash",)
    if binding.unit_id not in {unit.get("unit_id") for unit in coverage["coverage_units"]}:
        return (f"{path}.unit_id",)
    return ()


def preview_approval_evidence_issues(binding, coverage, project, *, target=None) -> tuple[str, ...]:
    """Reopen the sealed user preview approval and bind it to this exact coverage unit."""
    from ai_video.production.authoring_input import PREFIX, reopen_authoring_input
    from ai_video.production.models import SourceReference
    from ai_video.production.preview_approval import PreviewApprovalError, validate_preview_approval

    path = f"{_ROOT}.preview_approval.approval_hash"
    reference = SourceReference(kind="user_input", reference=f"{PREFIX}{binding.approval_hash}.json",
                                content_hash=binding.approval_hash)
    if not _sealed_for_shot(reference, project, target):
        return (path,)
    try:
        approval = reopen_authoring_input(project.root, reference)
        validate_preview_approval(approval)
    except (PreviewApprovalError, ValueError, OSError):
        return (path,)
    if coverage is not None and (approval["coverage_hash"] != coverage.coverage_hash
                                 or coverage.unit_id not in approval["unit_ids"]):
        return (f"{_ROOT}.preview_approval[coverage_unit]",)
    return ()


def identity_waiver_approval_issues(planning, project) -> tuple[str, ...]:
    """Each identity waiver must be one the user saw and approved in the sealed preview."""
    from ai_video.production.authoring_input import PREFIX, reopen_authoring_input
    from ai_video.production.models import SourceReference

    if not planning.identity_waivers:
        return ()
    binding = planning.preview_approval
    reference = SourceReference(kind="user_input", reference=f"{PREFIX}{binding.approval_hash}.json",
                                content_hash=binding.approval_hash)
    approved = set(reopen_authoring_input(project.root, reference).get("identity_waivers", ()))
    missing = [w.character_id for w in planning.identity_waivers if w.character_id not in approved]
    return tuple(f"{_ROOT}.identity_waivers[{character_id}][not_in_preview_approval]" for character_id in missing)


def director_coverage_authoring_input(coverage):
    """Validate drama Director coverage and return its sealable authoring input.

    Pass the artifact to an existing authoring/bootstrap owner (for Canvas,
    ``author_canvas_project(asset_artifacts=...)``); bind ``coverage_hash`` in the
    Shot's ``reference_planning.director_coverage``. Nothing is written here.
    """
    import hashlib
    from pathlib import Path

    from ai_video.production.authoring_input import authoring_input_payload, authoring_input_reference
    from ai_video.production.director_coverage import validate_director_coverage
    from ai_video.production.state_commit import PreparedArtifact

    validate_director_coverage(coverage)
    reference = authoring_input_reference(coverage)
    payload = authoring_input_payload(coverage)
    return reference.content_hash, PreparedArtifact(Path(reference.reference), payload,
                                                    hashlib.sha256(payload).hexdigest())


def shot_identity_issues(requirement):
    """Shot cast and typed visible directions carry the same obligations at preview and bind."""
    intent = requirement.generation_intent
    planning = intent.reference_planning
    target = getattr(requirement, "target_shot", None)
    issues = []
    if planning is not None and target is not None:
        covered = set(intent.identity_continuity.character_ids) | {w.character_id for w in planning.identity_waivers} | {
            a.owner_id for a in planning.anchors if a.role.value == "identity" and a.priority == "required"}
        directions = intent.performance_intent.character_directions if intent.performance_intent else ()
        offscreen = {d.character_id for d in directions
                     if d.visibility == "offscreen" and d.offscreen_reason and d.offscreen_reason.strip()}
        # A contradictory visible direction cannot be waived by an offscreen declaration.
        offscreen -= set(_visible_performers(intent))
        for character_id in target.character_ids:
            if character_id not in covered | offscreen:
                issue = f"generation_intent.identity_continuity.character_ids[{character_id}]"
                if issue not in issues:
                    issues.append(issue)
    return tuple(issues)


def require_reference_authoring(requirement, *, project=None, commercial_binding=_UNCOMPILED,
                                resolved_request=None) -> None:
    """Structural obligations always; exact evidence whenever its owner input is supplied.

    Before compilation the commercial binding is unknown; at execution-binding
    creation an ecommerce requirement must already be bound to its AdCreativePlan.
    """
    ecommerce = is_ecommerce_requirement(requirement, commercial_binding)
    intent = requirement.generation_intent
    issues = list(reference_authoring_issues(intent, ecommerce=ecommerce))
    issues.extend(requirement_sound_gaps(requirement))
    planning = intent.reference_planning
    target = getattr(requirement, "target_shot", None)
    issues.extend(i for i in shot_identity_issues(requirement) if i not in issues)
    if not ecommerce and project is None and (commercial_binding is not _UNCOMPILED or resolved_request is not None):
        issues.append(f"{_ROOT}.source_project")
    if ecommerce and project is not None and target is not None:
        from ai_video.production.jimeng_preview_content import is_strict
        if is_strict(project, getattr(target, "shot_id", None)):
            issues.append(f"{_ROOT}.preview_approval[strict_narrative]")
    if ecommerce:
        if commercial_binding is None:
            issues.append("commercial_binding.ad_creative_plan_hash")
    elif not issues and project is not None:
        planning = intent.reference_planning
        issues.extend(director_coverage_evidence_issues(planning.director_coverage, project, target=target))
        if not issues:
            issues.extend(preview_approval_evidence_issues(planning.preview_approval,
                                                           planning.director_coverage, project, target=target))
        if not issues:
            issues.extend(identity_waiver_approval_issues(planning, project))
    if not issues and planning is not None and ecommerce and planning.identity_waivers:
        if project is None or planning.preview_approval is None:
            issues.append(f"{_ROOT}.identity_waivers[sealed_preview_required]")
        else:
            issues.extend(preview_approval_evidence_issues(planning.preview_approval, None, project, target=target))
            if not issues:
                issues.extend(identity_waiver_approval_issues(planning, project))
    if not issues and project is not None and resolved_request is not None:
        from ai_video.production.reference_editions import verify_selected_inputs
        try:
            verify_selected_inputs(project, requirement, resolved_request)
        except (ValueError, OSError) as exc:
            raise AiVideoError(code=ErrorCode.VIDEO_REQUEST_INVALID,
                user_message=f"Invalid reference choices: {exc}", retryable=False) from exc
    if not issues and not ecommerce and resolved_request is not None:
        from ai_video.production.authoring_input import PREFIX, reopen_authoring_input
        from ai_video.production.models import SourceReference

        binding = planning.preview_approval
        reference = SourceReference(kind="user_input", reference=f"{PREFIX}{binding.approval_hash}.json",
                                    content_hash=binding.approval_hash)
        approval = reopen_authoring_input(project.root, reference)
        from ai_video.production.jimeng_preview_content import verify_unit

        try:
            verify_unit(approval, project, requirement, resolved_request)
        except (ValueError, OSError) as exc:
            raise AiVideoError(code=ErrorCode.VIDEO_REQUEST_INVALID,
                user_message=f"Invalid preview_approval: {exc}", retryable=False) from exc
        approved = {artifact["sha256"] for artifact in approval["preview_artifacts"]}
        for asset in (*resolved_request.image_bindings, *resolved_request.media_bindings):
            if asset.asset_sha256 not in approved:
                issues.append(f"{_ROOT}.preview_approval[input_asset:{asset.asset_id}]")
    if issues:
        raise AiVideoError(code=ErrorCode.VIDEO_REQUEST_INVALID,
            user_message="Author Director reference planning before new generation: " + ", ".join(issues),
            technical_detail=("A visible performer needs identity_continuity, a required identity anchor, "
                              "or a user-approved identity_waivers entry; drama needs a sealed preview_approval."))


__all__ = ["director_coverage_authoring_input", "director_coverage_evidence_issues", "is_ecommerce_requirement",
           "identity_waiver_approval_issues", "preview_approval_evidence_issues", "reference_authoring_issues",
           "require_reference_authoring"]
