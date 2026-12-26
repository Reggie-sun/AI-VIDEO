"""Deterministic semantic reference planning. No Provider selection or timeline."""

from ai_video.production.hashing import canonical_sha256
from ai_video.production.asset_interaction import interaction_report
from ai_video.production.shot_camera_reference import camera_checks
from ai_video.production.reference_planning_contracts import (
    ReferenceNeed, ReferencePlanningIntent, ReferenceRole as Role,
    ShotFacet as Facet, ShotReferencePlan,
)

_MOTION = {Facet.HIGH_SPEED, Facet.PHYSICS, Facet.COMPLEX_CAMERA,
           Facet.SUSTAINED_CONTACT, Facet.SUPPORT_TRANSFER}
_SPATIAL = {Facet.BLOCKING, Facet.OCCLUSION, Facet.SPATIAL}
_TRANSITIONS = {Facet.TRANSFORMATION, Facet.DISAPPEARANCE, Facet.ENVIRONMENT_CHANGE}


def _motion_decision(facets, authored):
    """Classify coupled controls, not clip duration or an isolated contact label."""
    if authored.motion_reference_policy == "required":
        return "required", ("Director explicitly requires a continuous guide for this Shot; model capacity or isolated states cannot waive the declared control.",)
    ancestors, kinds = {}, {e.event_id: e.kind for e in authored.events}
    causal_contact = False
    for event in authored.events:
        prior = set(event.after_event_ids)
        for predecessor in event.after_event_ids:
            prior.update(ancestors[predecessor])
        ancestors[event.event_id] = prior
        if event.kind in {"force", "impact"} and any(kinds[p] == "contact" for p in prior):
            causal_contact = True
    coupled_space = {Facet.BLOCKING, Facet.OCCLUSION}.issubset(facets)
    support = {Facet.SUSTAINED_CONTACT, Facet.SUPPORT_TRANSFER}.issubset(facets)
    if support or (causal_contact and Facet.PHYSICS in facets
                   and (coupled_space or Facet.HIGH_SPEED in facets)):
        return "required", ("Continuous contact/force must remain coherent through support transfer, occlusion or high-speed impact; isolated poses leave the trajectory unconstrained.",)
    if ((Facet.COMPLEX_CAMERA in facets and facets & _SPATIAL)
            or (Facet.PHYSICS in facets and facets & {Facet.SUSTAINED_CONTACT, Facet.SUPPORT_TRANSFER})):
        return "previs_priority", ("Coupled camera/subject geometry or sustained force merits continuous rehearsal; this recommendation alone is not a missing-input blocker.",)
    if any(s.need_id == "auto:motion" for s in authored.selections):
        return "recommended", ("Director selected an explicit motion duty; validate its source and selected mode without treating selection as a quality verdict.",)
    if facets & _MOTION:
        return "recommended", ("Review a suitable continuous guide if trajectory is uncertain; a single risk dimension does not make it mandatory.",)
    return "none", ("Ordinary dialogue, isolated contact or static state changes can use existing anchors and state review without an additional motion clip.",)


def plan_shot_references(intent) -> ShotReferencePlan:
    """Use typed facts only; duration never determines image count.

    Legacy intent gets bounded advice. Authored reference_planning opts into
    execution requirements, without inventing semantics from free-form prose.
    """
    authored = intent.reference_planning or ReferencePlanningIntent()
    facets = set(authored.facets)
    camera = intent.primary_camera_motion
    if camera and camera.movement_kind.value != "locked":
        if camera.speed_class.value in {"very_slow", "slow"}:
            facets.add(Facet.SLOW_CAMERA)
        if camera.movement_kind.value.startswith(("orbit", "crane")):
            facets.add(Facet.COMPLEX_CAMERA)
    if intent.dialogue_intent and intent.dialogue_intent.mode != "none":
        facets.add(Facet.DIALOGUE)
    if intent.identity_continuity.character_ids:
        facets.add(Facet.IDENTITY)
    for event in authored.events:
        facets.update({"contact": {Facet.CONTACT}, "impact": {Facet.PHYSICS},
            "force": {Facet.PHYSICS}, "blocking": {Facet.BLOCKING},
            "occlusion": {Facet.OCCLUSION}, "disappearance": {Facet.DISAPPEARANCE},
            "state_change": {Facet.TRANSFORMATION}, "graphic": {Facet.EXACT_GRAPHICS},
            "performance": {Facet.EMOTIONAL_CHANGE}}.get(event.kind, set()))
    needs, omitted, risks, alternatives = [], [], [], []

    def add(need_id, role, scope, purpose, mechanism="reference", priority="preferred", **kw):
        needs.append(ReferenceNeed(need_id=need_id, role=role, scope=scope,
            purpose=purpose, mechanism=mechanism, priority=priority, **kw))

    for anchor in authored.anchors:
        # An optional anchor cannot downgrade the independently declared identity duty.
        priority = ("required" if anchor.role is Role.IDENTITY
                    and anchor.owner_id in intent.identity_continuity.character_ids else anchor.priority)
        add(anchor.anchor_id, anchor.role, "persistent", anchor.purpose,
            priority=priority, owner_id=anchor.owner_id)
    anchored = {(n.role, n.owner_id) for n in needs}
    for character_id in intent.identity_continuity.character_ids:
        if (Role.IDENTITY, character_id) not in anchored:
            add(f"auto:identity:{character_id}", Role.IDENTITY, "persistent",
                "Preserve the selected character identity, not an action timestamp.",
                priority="required", owner_id=character_id)
    if intent.scene_continuity and (Role.SCENE, intent.scene_continuity.scene_id) not in anchored:
        add("auto:scene", Role.SCENE, "persistent", "Preserve environment and spatial continuity.",
            owner_id=intent.scene_continuity.scene_id)
    if facets & {Facet.PRODUCT, Facet.PRODUCT_ROTATION} and not any(n.role is Role.PRODUCT for n in needs):
        add("auto:product", Role.PRODUCT, "persistent",
            "Anchor exact product shape, materials and visible structure.", priority="required")
    if facets & {Facet.PRODUCT_ROTATION, Facet.SPATIAL}:
        alternatives.append("Prepare a 3D object/blocking reference when unseen surfaces or exact geometry matter.")

    for reference in authored.camera_references:
        for key, kind, guide in reference.guides():
            view = kind == "view"
            mechanism = "reference" if view else "reference_video"
            add(key, Role.CAMERA_VIEW if view else Role.CAMERA_PATH,
                "shot_view" if view else "continuous_motion", guide.purpose,
                "review_only" if guide.control == "review_only" else mechanism,
                "required" if guide.control == "required" else "preferred",
                segment_id=reference.segment_id)

    # Preserve authored event order, including recurrence of the same state.
    # Only adjacent equivalent review states can be coalesced; causal events cannot.
    previous = None
    causal_targets = {predecessor for event in authored.events for predecessor in event.after_event_ids}
    for event in authored.events:
        signature = (event.segment_id, event.phase, event.kind, event.visual_state, event.purpose)
        if (signature == previous and event.control == "review_only"
                and event.kind in {"composition", "performance"}
                and not event.after_event_ids and event.event_id not in causal_targets
                and event.priority == "preferred"):
            omitted.append(f"{event.event_id}: redundant adjacent review state")
            continue
        previous = signature
        mechanism = {"review_only": "review_only", "model_guidance": "reference",
            "endpoint": "first_frame" if event.phase == "start" else "last_frame",
            "exact_time": "exact_time"}[event.control]
        if event.kind == "graphic":
            add(event.event_id, Role.GRAPHICS, "postproduction", event.purpose,
                "composition", "required", event_id=event.event_id)
            continue
        add(event.event_id, Role.POSE if event.kind in {"contact", "force", "impact"} else Role.KEYFRAME,
            "shot_state", f"{event.visual_state} — {event.purpose}", mechanism, event.priority,
            event_id=event.event_id, segment_id=event.segment_id, phase=event.phase,
            at_seconds=event.at_seconds, after_event_ids=event.after_event_ids)

    event_kinds = {event.kind for event in authored.events}
    endpoint = intent.camera_endpoint
    composition_phases = {e.phase for e in authored.events if e.kind == "composition"}
    if (Facet.SLOW_CAMERA in facets
            and endpoint.start_framing != "unspecified" and endpoint.end_framing != "unspecified"
            and endpoint.start_framing != endpoint.end_framing):
        for phase, text in (("start", endpoint.start_framing), ("end", endpoint.end_framing)):
            if phase in composition_phases:
                continue
            add(f"auto:camera:{phase}", Role.KEYFRAME, "shot_state", text,
                "first_frame" if phase == "start" else "last_frame", phase=phase)
    performance_count = sum(e.kind == "performance" for e in authored.events)
    performance = intent.performance_intent
    if performance_count == 0 and performance:
        for direction in performance.character_directions:
            if direction.visibility != "visible" or len(direction.beats) < 2:
                continue
            facets.add(Facet.EMOTIONAL_CHANGE)
            for beat in direction.beats:
                add(f"auto:performance:{direction.character_id}:{beat.phase}", Role.KEYFRAME,
                    "shot_state", f"{beat.trigger}: {beat.emotion}; {beat.gaze_target}; {beat.body_behavior}",
                    "review_only", owner_id=direction.character_id,
                    phase={"opening": "start", "response": "interior", "settle": "end"}[beat.phase])
                performance_count += 1
    if Facet.EMOTIONAL_CHANGE in facets and performance_count < 2:
        risks.append("PERFORMANCE_BEATS_REQUIRED")
    if facets & _TRANSITIONS:
        transitions = [e for e in authored.events if e.kind in {"state_change", "appearance", "disappearance"}]
        phases = {e.phase for e in transitions}
        if "start" not in phases and intent.subject_action.start_state != "unspecified":
            add("auto:state:start", Role.KEYFRAME, "shot_state", intent.subject_action.start_state,
                "review_only", phase="start")
            phases.add("start")
        if "end" not in phases and intent.subject_action.endpoint.state_text:
            add("auto:state:end", Role.KEYFRAME, "shot_state", intent.subject_action.endpoint.state_text,
                "review_only", phase="end")
            phases.add("end")
        if not {"start", "end"}.issubset(phases):
            risks.append("TRANSITION_ENDPOINT_STATES_REQUIRED" if transitions else "STATE_TRANSITION_EVENTS_REQUIRED")
    spatial_coverage = {Facet.BLOCKING: {"blocking"}, Facet.OCCLUSION: {"occlusion"},
                        Facet.SPATIAL: {"blocking", "occlusion", "composition"}}
    if any(facet in facets and not event_kinds.intersection(kinds)
           for facet, kinds in spatial_coverage.items()):
        risks.append("SPATIAL_EVENT_STATES_REQUIRED")

    # When camera control is explicit, auto:motion is reserved for subject action.
    # A camera path cannot satisfy an independently required physical trajectory.
    has_path = any(c.path for c in authored.camera_references)
    motion_facets = facets - {Facet.COMPLEX_CAMERA} if has_path else facets
    motion_level, motion_reasons = _motion_decision(motion_facets, authored)
    if any(c.path and c.path.control != "review_only" for c in authored.camera_references):
        risks.append("CAMERA_PATH_IS_GUIDANCE_NOT_POSE_CONTROL")
    if motion_level != "none":
        add("auto:motion", Role.MOTION, "continuous_motion",
            motion_reasons[0], "reference_video",
            "required" if motion_level == "required" else "preferred")
        risks.append("MOTION_REFERENCE_IS_GUIDANCE_NOT_PHYSICS_PROOF")
        alternatives.extend(("Use an authorized motion video or rendered physical/camera previsualization.",
                             "Consider the existing video-edit or controlled animation path; retain continuous Shot intent."))
    camera_previs = has_path and Facet.COMPLEX_CAMERA in facets and facets & _SPATIAL
    if camera_previs and motion_level not in {"previs_priority", "required"}:
        whitebox, whitebox_reasons = "reuse_motion_first", (
            "Check the camera path against subject blocking and occlusion before preparing a new guide.",)
        add("auto:previs", Role.BLOCKING, "preparation", whitebox_reasons[0], "previsualization")
    elif motion_level in {"previs_priority", "required"}:
        whitebox, whitebox_reasons = "reuse_motion_first", (
            "First review existing footage for the same action, axis, contact, camera and accepted source timing; availability or selection alone does not qualify it.",
            "If no suitable guide survives review, build only the editable proxy geometry and continuous playblast needed to expose the coupled constraint; retain separate identity references.")
        add("auto:previs", Role.BLOCKING, "preparation", whitebox_reasons[1], "previsualization")
    elif facets & (_SPATIAL | {Facet.PRODUCT_ROTATION}):
        whitebox, whitebox_reasons = "optional_static", (
            "Static layout/pose or product views may resolve geometry without animation; reuse verified scene/product assets before building a minimal blockout.",)
        add("auto:blocking", Role.BLOCKING, "preparation",
            "Review crossings, relative positions and occlusions before selecting reference inputs.",
            "previsualization")
        alternatives.append("Evaluate a blocking video when static spatial states do not constrain the trajectory.")
    else:
        whitebox, whitebox_reasons = "not_needed", (
            "No coupled geometry/trajectory constraint establishes a benefit over current anchors, state review and the selected model; do not build whitebox solely for a contact, speed or camera label.",)
    if Facet.EXACT_GRAPHICS in facets:
        if not any(n.role is Role.GRAPHICS for n in needs):
            add("auto:graphics", Role.GRAPHICS, "postproduction",
                "Render exact text, logo and graphic animation through the existing composition owner.",
                "composition", "required")
        risks.append("COMPOSITION_HANDOFF_REQUIRED")
        alternatives.append("Use existing CompositionSpec/HyperFrames and authored graphic assets.")
    if authored.structure == "multi_shot":
        risks.append("MULTI_SHOT_NATIVE_CONTROL_UNDECLARED")
        alternatives.append("Keep the authored segment order for Director review; use explicit Storyboard Shots if native cuts are unsupported.")
    if not any(n.scope == "shot_state" for n in needs):
        omitted.append("No visual event requires an additional temporal image; duration alone adds none.")
    omitted.extend(("Persistent identity/environment/style assets are excluded from keyframe density.",
                    "Provider input maxima are not recommended reference counts."))
    natural = authored.natural_generation or (
        ("Interpolate between authored visual states; no strict time or physical guarantee is inferred.",)
        if any(n.scope == "shot_state" for n in needs) else
        ("Allow ordinary micro-expression, ambience and noncritical motion within the authored intent.",))
    return ShotReferencePlan(source_intent_hash=canonical_sha256(intent.model_dump(mode="json")),
        facets=tuple(sorted(facets, key=lambda f: f.value)), structure=authored.structure,
        needs=tuple(needs), natural_generation=natural, omitted=tuple(omitted),
        risks=tuple(sorted(set(risks))), alternatives=tuple(dict.fromkeys(alternatives)),
        motion_reference_level=motion_level, motion_reference_reasons=motion_reasons,
        whitebox_decision=whitebox, whitebox_reasons=whitebox_reasons)


def reference_plan_report(intent, *, bound_sha=None):
    plan = plan_shot_references(intent)
    details = {}
    if intent.reference_planning and intent.reference_planning.asset_interaction:
        details["asset_interaction"] = interaction_report(intent.reference_planning.asset_interaction)
    if intent.reference_planning and intent.reference_planning.camera_references:
        observations, gaps = camera_checks(intent, bound_sha=bound_sha)
        selected = {s.need_id: s.asset_id for s in intent.reference_planning.selections}
        details["camera_reference"] = {
            "status": "declared",
            "guides": [{"need_id": key, "segment_id": camera.segment_id, "kind": kind,
                        "control": guide.control, "purpose": guide.purpose,
                        "declared_asset_id": selected.get(key)}
                       for camera in intent.reference_planning.camera_references
                       for key, kind, guide in camera.guides()],
            "observations": observations, "conflicts": gaps,
            "crossing_policy": intent.axis_continuity.crossing_policy,
            "camera_endpoint": intent.camera_endpoint.model_dump(mode="json"),
            "primary_motion": (intent.primary_camera_motion.model_dump(mode="json")
                               if intent.primary_camera_motion else None),
            "output_camera_match": "NOT_EVALUATED",
        }
    elif (intent.primary_camera_motion or intent.axis_continuity.camera_axis != "unspecified"
          or set(plan.facets) & (_SPATIAL | {Facet.SLOW_CAMERA, Facet.COMPLEX_CAMERA})):
        # Advisory only: do not create a media duty or change a legacy intent hash.
        moving = (intent.primary_camera_motion.movement_kind.value != "locked"
                  if intent.primary_camera_motion else
                  bool(set(plan.facets) & {Facet.SLOW_CAMERA, Facet.COMPLEX_CAMERA}))
        details["camera_reference"] = {
            "status": "not_declared",
            "review": ["view", "path"] if moving else ["view"],
            "output_camera_match": "NOT_EVALUATED",
        }
    return {**plan.model_dump(mode="json"), **details, "keyframe_count": len(plan.keyframes),
            "image_reference_needed": plan.image_reference_needed,
            "minimum_viable_plan": {"need_ids": [n.need_id for n in plan.needs if n.priority == "required"
                and n.scope not in {"preparation", "postproduction"}],
                "rationale": "Reuse suitable current assets; prepare only unbound mandatory inputs. Review states remain intent, not an image-generation order."},
            "higher_control_plan": {"need_ids": [n.need_id for n in plan.needs if n.priority == "preferred"],
                "rationale": "Add a preferred input only for a named unresolved control risk, after checking selected mode compatibility and preparation cost."},
            "enforcement": "authored" if intent.reference_planning is not None else "legacy_advisory"}
