"""Execution feasibility and evidence-scoped advice using canonical capabilities."""

from ai_video.production._video_requirement_routing import native_binding_role
from ai_video.production.asset_interaction import interaction_report
from ai_video.production.asset_sequence import requirement_sound_gaps
from ai_video.production.dynamic_reference_strategy import dynamic_reference_advice
from ai_video.production.reference_planning import plan_shot_references, reference_plan_report
from ai_video.production.reference_planning_contracts import ReferenceRole as Role
from ai_video.production.video_requirement import SemanticReferenceRole
from ai_video.production.shot_camera_reference import camera_checks


# The planner also supplies AssetRole values. Only translate its aliases here.
_PLANNING_ALIASES = {
    "character_reference": SemanticReferenceRole.IDENTITY,
    "scene_reference": SemanticReferenceRole.SCENE,
    "approved_keyframe": SemanticReferenceRole.FIRST_FRAME,
    "approved_reusable_plate": SemanticReferenceRole.FIRST_FRAME,
    "previous_shot_terminal": SemanticReferenceRole.CONTINUITY_TERMINAL,
    "existing_video": SemanticReferenceRole.VIDEO_REFERENCE,
    "reference_audio": SemanticReferenceRole.AUDIO_REFERENCE,
}


def native_role(asset):
    role = asset.role.value
    try:
        semantic = SemanticReferenceRole(_PLANNING_ALIASES.get(role, role))
    except ValueError:
        return None
    return native_binding_role(semantic)


def _matches(need, asset, product_first_frame_id=None):
    role = native_role(asset)
    if need.owner_id is not None and need.owner_id != asset.canonical_owner_id:
        return False
    if need.mechanism == "reference_video":
        return role == "reference_video" and asset.mime_type.startswith("video/")
    if need.mechanism in {"first_frame", "last_frame"}:
        return role == need.mechanism and asset.mime_type.startswith("image/")
    if need.mechanism not in {"reference", "exact_time"} or not asset.mime_type.startswith("image/"):
        return False
    if need.role is Role.IDENTITY:
        return asset.role.value in {"identity", "character_reference"}
    if need.role is Role.SCENE:
        return asset.role.value in {"scene", "scene_reference"}
    if need.role is Role.PRODUCT and asset.asset_id == product_first_frame_id:
        return role == "first_frame"
    return role == "reference"


def select_reference_inputs(intent, assets, *, product_first_frame_id=None):
    """Select by explicit duty, or an unambiguous canonical persistent owner.

    The caller supplies only assets that passed its existing identity/readiness
    seam. This function cannot bless unregistered images or infer motion from one.
    """
    plan = plan_shot_references(intent)
    authored = intent.reference_planning
    if authored is None:
        return (), (), ()
    selected, gaps, bindings = [], [], []
    if authored.asset_interaction:
        gaps.extend(interaction_report(authored.asset_interaction)["gaps"])
    needs = {need.need_id: need for need in plan.needs}
    selections = {s.need_id: s.asset_id for s in authored.selections}
    gaps.extend(f"UNKNOWN_REFERENCE_NEED:{key}" for key in sorted(set(selections) - needs.keys()))
    for need in plan.needs:
        asset_id = selections.get(need.need_id)
        if need.mechanism in {"review_only", "composition", "previsualization"}:
            if asset_id is not None:
                gaps.append(f"NON_PROVIDER_REFERENCE_SELECTION:{need.need_id}")
            continue
        candidates = [a for a in assets if _matches(need, a, product_first_frame_id)]
        if asset_id is not None:
            candidates = [a for a in candidates if a.asset_id == asset_id]
        elif need.scope == "persistent" and need.role in {Role.IDENTITY, Role.SCENE}:
            # Same owner, competing interpretations: require a director choice.
            pass
        elif need.mechanism in {"first_frame", "last_frame"}:
            pass
        elif need.role is Role.PRODUCT and product_first_frame_id is not None:
            candidates = [a for a in candidates if a.asset_id == product_first_frame_id]
        else:
            candidates = []  # Ordinary footage cannot silently acquire a motion duty.
        if len(candidates) == 1:
            asset = candidates[0]
            if asset not in selected:
                selected.append(asset)
            bindings.append((need.need_id, asset.asset_id))
        elif asset_id is not None or need.priority == "required":
            gaps.append(f"{'AMBIGUOUS' if len(candidates) > 1 else 'MISSING'}_REFERENCE:{need.need_id}")
    if authored.camera_references:
        gaps.extend(camera_checks(intent, bound_sha=_bound_sha(selected, bindings))[1])
    independent = {}
    for need_id, asset_id in bindings:
        need = needs[need_id]
        if need.role is Role.IDENTITY:
            asset = next(a for a in selected if a.asset_id == asset_id)
            independent.setdefault(asset.asset_sha256, set()).add(need.owner_id)
    if any(len(owners) > 1 for owners in independent.values()):
        gaps.append("INDEPENDENT_IDENTITY_BYTES_CONFLICT")
    return tuple(selected), tuple(sorted(set(gaps))), tuple(bindings)


def _bound_sha(selected, bindings):
    hashes = {a.asset_id: a.asset_sha256 for a in selected}
    return {need: hashes[asset] for need, asset in bindings}


def _requirement_selection(requirement):
    approval = requirement.approved_commercial_source
    return select_reference_inputs(requirement.generation_intent, requirement.asset_evidence,
        product_first_frame_id=approval.keyframe_asset_id if approval is not None
        and requirement.capability_need.needs_product_fidelity else None)


def dynamic_reference_strategy(intent, *, performance=None, assets=None, variant=None):
    """Rehearse reference choices without changing the plan or authorizing inputs.

    Supply the same ready candidate pool as select_reference_inputs. Omission
    leaves availability unknown. Only selected assets count towards slots.
    """
    if assets is not None:
        assets = tuple(assets)
    selected, missing, bindings = (
        select_reference_inputs(intent, assets) if assets is not None else ((), (), ())
    )
    return dynamic_reference_advice(
        intent, plan_shot_references(intent), performance=performance, assets=assets,
        planned_roles=[native_role(a) for a in selected], bindings=bindings,
        missing=missing, variant=variant,
    )


def reference_event_timing_gaps(plan, output):
    """Check events against the sealed OutputNeed bound, without a new timeline."""
    duration = (output.frame_count / output.fps
        if output.frame_count is not None and output.fps is not None
        else output.duration_seconds)
    return tuple(f"EVENT_OUTSIDE_SHOT:{need.need_id}" for need in plan.needs
        if duration is not None and need.at_seconds is not None and need.at_seconds > duration)


def reference_execution_gaps(requirement, variant=None):
    """Additional semantic guard; ordinary mode/count/bytes checks stay in Router."""
    intent = requirement.generation_intent
    if intent.reference_planning is None:
        return ()
    plan = plan_shot_references(intent)
    _, missing, bindings = _requirement_selection(requirement)
    gaps = list(missing)
    gaps.extend(requirement_sound_gaps(requirement))
    bound = dict(bindings)
    gaps.extend(reference_event_timing_gaps(plan, requirement.output_need))
    for need in plan.needs:
        if need.mechanism == "exact_time":
            # Current capability schema has endpoints/reference guidance only.
            # Count capacity cannot imply timestamp binding.
            gaps.append(f"TIMED_KEYFRAME_CONTROL_UNSUPPORTED:{need.need_id}")
        if (plan.structure == "multi_shot" and need.segment_id is not None
                and need.mechanism in {"first_frame", "last_frame"}):
            gaps.append(f"SEGMENT_ENDPOINT_CONTROL_UNSUPPORTED:{need.need_id}")
        if variant is not None and need.need_id in bound:
            if need.mechanism == "reference_video":
                if not any(c.kind == "video" and c.max_count > 0 for c in variant.media_capabilities):
                    gaps.append("CONTINUOUS_MOTION_REFERENCE_UNSUPPORTED")
            elif need.mechanism in {"reference", "first_frame", "last_frame"}:
                asset = next(a for a in requirement.asset_evidence if a.asset_id == bound[need.need_id])
                binding_role = native_role(asset)
                if binding_role not in variant.allowed_image_roles:
                    gaps.append(f"REFERENCE_ROLE_UNSUPPORTED:{binding_role}")
    gaps.extend(risk for risk in plan.risks if risk in {
        "COMPOSITION_HANDOFF_REQUIRED", "MULTI_SHOT_NATIVE_CONTROL_UNDECLARED",
        "STATE_TRANSITION_EVENTS_REQUIRED", "TRANSITION_ENDPOINT_STATES_REQUIRED",
        "SPATIAL_EVENT_STATES_REQUIRED", "PERFORMANCE_BEATS_REQUIRED"})
    return tuple(sorted(set(gaps)))


def reference_strategy_report(requirement, variant=None):
    selected, missing, bindings = _requirement_selection(requirement)
    report = reference_plan_report(requirement.generation_intent, bound_sha=_bound_sha(selected, bindings))
    bound = dict(bindings)
    plan = plan_shot_references(requirement.generation_intent)
    needs = plan.needs
    images = [n for n in needs if n.scope in {"persistent", "shot_view", "shot_state"}
              and n.mechanism in {"reference", "first_frame", "last_frame", "exact_time"}]
    unbound = [n for n in images if n.need_id not in bound]
    report.update(selected_inputs=[{"need_id": need, "asset_id": asset} for need, asset in bindings],
        planned_model_inputs=[{"asset_id": a.asset_id, "sha256": a.asset_sha256,
            "mime_type": a.mime_type, "native_role": native_role(a),
            "need_ids": [n for n, asset_id in bindings if asset_id == a.asset_id]}
            for a in requirement.asset_evidence],
        actual_model_inputs="NOT_EVALUATED",
        image_preparation={"review_only_state_ids": [n.need_id for n in needs if n.scope == "shot_state" and n.mechanism == "review_only"],
            "model_image_need_ids": [n.need_id for n in images],
            "unbound_model_image_need_ids": [n.need_id for n in unbound],
            "new_image_count_if_no_reuse": len(unbound),
            "count_basis": "One candidate per unbound model-image duty, not an order to generate. Reuse or a compatible shared anchor can reduce this count; review states need drawings only when visual uncertainty warrants them."},
        reusable_selected_asset_ids=list(dict.fromkeys(asset for _, asset in bindings)),
        reuse_quality="NOT_EVALUATED",
        missing_references=list(missing),
        unbound_reference_need_ids=[n.need_id for n in needs if n.need_id not in bound
            and n.mechanism in {"reference", "first_frame", "last_frame", "reference_video", "exact_time"}],
        execution_asset_count=len(requirement.asset_evidence),
        capability_id=variant.capability_id if variant is not None else None,
        capability_evaluation="evaluated" if variant is not None else "NOT_EVALUATED",
        selected_capability=variant.model_dump(mode="json") if variant is not None else "NOT_EVALUATED",
        capability_boundary="Semantic role/media checks only; Router owns full selected model/profile/mode/cardinality constraints. Multi-image guidance supplies no exact intermediate timestamps; native request must confirm actual bindings.",
        execution_gaps=list(reference_execution_gaps(requirement, variant)))
    report["dynamic_reference_strategy"] = dynamic_reference_advice(
        requirement.generation_intent, plan, performance=None, assets=requirement.asset_evidence,
        planned_roles=[row["native_role"] for row in report["planned_model_inputs"]],
        bindings=bindings, missing=missing, variant=variant, generation_mode=requirement.generation_mode,
    )
    observations = report.get("camera_reference", {}).get("observations", ())
    if any(isinstance(o["subject_view_coverage"], list) for o in observations):
        report["image_preparation"]["missing_subject_views"] = [
            {"segment_id": o["segment_id"], "anchor_id": row["anchor_id"], **suggestion}
            for o in observations if isinstance(o["subject_view_coverage"], list)
            for row in o["subject_view_coverage"] for suggestion in row["suggested_views"]]
    return report


def reference_prompt_issues(requirement, prompt):
    """Authored control duties must survive the selected native text compiler.

    Storyboard states remain creative intent even when their drawings are not
    uploaded. Control metadata is validated by planning/Router, not pasted into
    prose. This check does not claim that the Provider obeys the text.
    """
    authored = requirement.generation_intent.reference_planning
    if authored is None:
        return ()
    _, _, bindings = _requirement_selection(requirement)
    selected = {need for need, _ in bindings}
    issues = []
    for i, anchor in enumerate(authored.anchors):
        if anchor.anchor_id in selected and anchor.purpose not in prompt:
            issues.append(f"generation_intent.reference_planning.anchors.{i}.purpose")
    for i, event in enumerate(authored.events):
        if any(text not in prompt for text in (event.visual_state, event.purpose)):
            issues.append(f"generation_intent.reference_planning.events.{i}")
    for i, camera in enumerate(authored.camera_references):
        for _, kind, guide in camera.guides():
            if guide.purpose not in prompt:
                issues.append(f"generation_intent.reference_planning.camera_references.{i}.{kind}.purpose")
    for i, text in enumerate(authored.natural_generation):
        if text not in prompt:
            issues.append(f"generation_intent.reference_planning.natural_generation.{i}")
    return tuple(issues)


def camera_binding_issues(requirement, recipe):
    """Refuse a camera binding relabelled as subject motion or tied to other bytes."""
    authored = requirement.generation_intent.reference_planning
    if not authored or not authored.camera_references:
        return ()
    bound = dict(_requirement_selection(requirement)[2])
    duties = [duty for item in (recipe.expressions if recipe else ())
              if item.stage == "raw_generation" and item.level != "diagnostic" and item.input_control
              for duty in item.input_control.references]
    issues = []
    for i, camera in enumerate(authored.camera_references):
        for key, kind, guide in camera.guides():
            if key not in bound:
                continue
            asset = next(a for a in requirement.asset_evidence if a.asset_id == bound[key])
            if not any(d.purpose == "camera" and d.asset_id == asset.asset_id and d.asset_sha256 == asset.asset_sha256
                       and d.role == asset.role.value and d.scope_text == guide.purpose for d in duties):
                issues.append(f"generation_intent.reference_planning.camera_references.{i}.{kind}.binding")
    anchors = {a.anchor_id: a for a in authored.anchors}
    for i, selection in enumerate(authored.selections):
        if not selection.subject_view or selection.need_id not in bound:
            continue
        anchor = anchors[selection.need_id]
        asset = next(a for a in requirement.asset_evidence if a.asset_id == selection.asset_id)
        purposes = {"identity", "appearance"} if anchor.role is Role.IDENTITY else {"appearance"}
        if not any(d.purpose in purposes and d.asset_id == asset.asset_id
                   and d.asset_sha256 == asset.asset_sha256 and d.role == asset.role.value
                   and d.scope_text == anchor.purpose for d in duties):
            issues.append(f"generation_intent.reference_planning.selections.{i}.subject_view.binding")
    if "auto:motion" in bound and any(c.path for c in authored.camera_references):
        asset = next(a for a in requirement.asset_evidence if a.asset_id == bound["auto:motion"])
        if not any(d.purpose in {"motion", "whitebox"} and d.asset_id == asset.asset_id
                   and d.asset_sha256 == asset.asset_sha256 and d.role == asset.role.value for d in duties):
            issues.append("generation_intent.reference_planning.selections.auto:motion")
    return tuple(issues)


def compiled_reference_issues(requirement, variant, prompt, recipe):
    """Check selected media, final text and the duties attached to those exact bytes."""
    gaps = reference_execution_gaps(requirement, variant)
    paths = reference_prompt_issues(requirement, prompt) + camera_binding_issues(requirement, recipe)
    return paths or (("generation_intent.reference_planning",) if gaps else ())


def reference_revision_advice(diagnosis, expressions, intent):
    """Use diagnosed requirement paths, never infer an observed failure from prose."""
    if "UNKNOWN_OUTCOME" in diagnosis.failure_classes:
        return ("Resolve unknown outcome through the canonical recovery owner; do not resubmit.",)
    if set(diagnosis.failure_classes) & {"EVIDENCE_GAP", "RUBRIC_OR_STAGE_ERROR"}:
        return ("Repair exact-media/rubric evidence before changing the reference strategy.",)
    paths = {p for expression in expressions if expression.requirement_id in diagnosis.failed_requirements
             for p in expression.intent_paths}
    advice = []
    if diagnosis.failed_requirements:
        advice.append("Compare exact MP4 and QA spans against source reference bytes, actual native bindings/roles/order and prompt before attributing failure to reference quantity.")
        advice.append("Distinguish absent coverage, conflicting transferred attributes, unsupported mode/model control, omitted prompt intent, action/coverage design and source-trim/edit errors; change only the evidenced variable, not the image count by default.")
    for prefix, recommendation in (
        ("generation_intent.identity_continuity", "Revise the exact identity anchor selection and independent subject coverage."),
        ("generation_intent.performance_intent", "Review key performance beats; preserve successful expressions and gaze."),
        ("generation_intent.subject_action", "Evaluate continuous motion/video or physical previsualization; extra stills cannot prove causality."),
        ("generation_intent.motion_envelope", "Evaluate continuous motion/video or physical previsualization; extra stills cannot prove causality."),
        ("generation_intent.primary_camera_motion", "Review camera-motion reference and endpoint framing compatibility."),
        ("generation_intent.space_continuity", "Revise spatial blocking/occlusion event references."),
        ("generation_intent.reference_planning", "Review the failed reference duties and event states against exact media."),
        ("product_fidelity", "Review canonical product references and controlled product animation/composition."),
    ):
        if any(p == prefix or p.startswith(prefix + ".") for p in paths):
            advice.append(recommendation)
    if diagnosis.failed_requirements:
        advice.append("Preserve observed passing requirements: " + ", ".join(diagnosis.preserved_requirements))
        if intent.reference_planning is not None and intent.reference_planning.structure == "continuous":
            advice.append("Keep the continuous Shot intact; strategy changes require a new authored plan, not automatic splitting.")
    return tuple(dict.fromkeys(advice))
