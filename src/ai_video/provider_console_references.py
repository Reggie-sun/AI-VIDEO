"""Read-only Shot and request references. Project selected fields, never runtime objects."""

from hashlib import sha256

from ai_video.errors import AiVideoError
from ai_video.production._generation_feedback_reader import load_generation_execution_binding
from ai_video.production.video_reference_controls import video_reference_control_report


def _pinned_choices(shot, loaded, cache):
    """Load exact edition pins once per selected Project/Registry pair in this response."""
    from ai_video.production.reference_editions import CHOICES, reference_index

    if not any(r.reference == CHOICES for r in getattr(shot, "source_provenance", ())):
        return ()
    key = loaded.project.content_hash, loaded.registry.content_hash
    if key not in cache:
        try:
            _, choices = reference_index(loaded)
            by_shot = {}
            for choice in choices:
                by_shot.setdefault((choice.shot_id, choice.revision), []).append(choice)
            cache[key] = by_shot
        except (AiVideoError, OSError, ValueError, KeyError, StopIteration, TypeError):
            # Keep independently verified role references, never infer pins from them.
            cache[key] = {}
    return cache[key].get((shot.shot_id, shot.revision))


def authored_references(shot, loaded, media_for, edition_cache):
    """Retain every role and owner, including multiple duties for the same bytes."""
    if shot is None:
        return {"authored_references": [], "authored_references_truncated": False}
    choices = _pinned_choices(shot, loaded, edition_cache)
    sources = [
        ("character", c, c.character_id, "character_reference", c.reference_asset_ids)
        for c in getattr(loaded, "characters", ()) if c.character_id in getattr(shot, "character_ids", ())
    ] + [
        ("scene", s, s.scene_id, "scene_reference", s.visual_reference_asset_ids)
        for s in getattr(loaded, "scenes", ()) if s.scene_id == getattr(shot, "scene_id", None)
    ] + [
        ("shot", shot, shot.shot_id, r.role, r.asset_ids)
        for r in getattr(shot, "required_asset_roles", ())
    ]
    assets = {a.asset_id: a for a in getattr(loaded.registry, "assets", ())}
    references = []
    for choice in choices or ():
        asset = assets[choice.asset_id]
        references.append({
            "source_kind": "edition", "source_id": choice.entry_id, "role": choice.purpose,
            "edition": choice.model_dump(mode="json", include={
                "series_id", "version", "form", "view", "edition_hash",
            }),
            "binding_status": "authored", "asset_id": choice.asset_id,
            "asset_sha256": choice.sha256, "size_bytes": asset.size_bytes,
            "media": media_for(loaded, asset),
        })
    for kind, owner, source_id, role, asset_ids in sources:
        for asset_id in asset_ids:
            asset = assets.get(asset_id)
            references.append({
                "source_kind": kind, "source_id": source_id, "role": role,
                "source_revision": getattr(owner, "revision", None),
                "source_name": getattr(owner, "name", None),
                "asset_id": asset_id, "binding_status": "authored",
                "asset_sha256": getattr(asset, "sha256", None),
                "size_bytes": getattr(asset, "size_bytes", None),
                "media": media_for(loaded, asset),
            })
    result = {"authored_references": references, "authored_references_truncated": False}
    if choices is None:
        result["reference_choices_unavailable"] = True
    return result


def _preview_evidence(project, requirement, request, media_for):
    """Verify the exact selected v2 record without projecting private text or proof payloads."""
    from ai_video.production.jimeng_preview_content import is_strict, preview_content
    from ai_video.production.reference_authoring import require_reference_authoring

    if requirement is None or not getattr(getattr(project, "manifest", None), "active_project", None):
        return {}
    try:
        if not is_strict(project, requirement.target_shot.shot_id):
            return {}
        require_reference_authoring(requirement, project=project,
                                    commercial_binding=request.commercial_binding, resolved_request=request)
        content = preview_content(project=project, requirement=requirement, request=request)
    except (AiVideoError, OSError, ValueError, StopIteration):
        return {}
    assets = {asset.asset_id: asset for asset in project.registry.assets}
    supplemental = []
    for item in content["authored"]["context"].get("preview_context") or ():
        asset = assets.get(item["asset_id"])
        if not asset or asset.sha256 != item["sha256"]:
            return {}
        supplemental.append({
            "source_kind": item["stage"], "source_id": content["shot_id"],
            "asset_id": asset.asset_id, "asset_sha256": asset.sha256, "size_bytes": asset.size_bytes,
            "role": item["purpose"], "position": item["position"], "media": media_for(project, asset),
        })
    return {"approval_evidence": "sealed_v2", "template": content["provider"]["template"],
            "supplemental_references": supplemental}


def _public_performance(report):
    """Keep the acting evidence without exposing compiled prose or QA payloads."""
    if not isinstance(report, dict):
        return "NOT_EVALUATED"
    public = {key: report[key] for key in (
        "mandatory_for_new_generation", "authoring_status", "issues", "input_expression",
        "mechanism", "final_text_mapping_issues", "missing_final_text_paths",
        "acceptance_mapping", "actual_quality",
    ) if key in report}
    public["characters"] = []
    for actor in report.get("characters", ()):
        source = actor["direction"]
        direction = {key: source[key] for key in (
            "character_id", "screen_identity", "role", "visibility", "offscreen_reason",
        ) if key in source}
        direction["beats"] = [{key: beat[key] for key in (
            "phase", "trigger", "emotion", "intensity", "facial_expression",
            "gaze_target", "breathing", "body_behavior",
        )} for beat in source.get("beats", ())]
        public["characters"].append({
            "direction": direction, "intent_path": actor["intent_path"],
            "final_text_paths": actor["final_text_paths"],
            "acceptance_requirement_ids": actor["acceptance_requirement_ids"],
        })
    return public


def _controls(request, state, root, strict_project, media_for):
    """A historical receipt may lack its execution evidence. Never infer a role from a name."""
    jimeng = (request.provider_name == "jimeng" and request.mode.value == "reference_to_video"
              and request.commercial_binding is None)
    info = {"performance_control": "NOT_EVALUATED"}
    requirement = None
    report_options = {}
    if pointer := getattr(state, "execution_binding", None):
        try:
            binding = load_generation_execution_binding(root, pointer)
            if binding.compiled_request == request:
                requirement = binding.projection.requirement
                bound = getattr(binding.decision.routing, "provider_bound_request", None)
                recipe = getattr(bound, "generation_recipe", None)
                if recipe is not None:
                    report_options["expressions"] = recipe.expressions
        except (AiVideoError, ValueError):
            # Retain the strict request itself, with author data explicitly unknown.
            pass
    if requirement is None and not jimeng:
        return None, info
    try:
        report = video_reference_control_report(request=request, requirement=requirement, **report_options)
    except (AiVideoError, ValueError):
        return None, info
    if requirement is not None:
        info["performance_control"] = _public_performance(report["performance_control"])
        intent = requirement.generation_intent.reference_planning
        info.update(
            unit_id=intent.director_coverage.unit_id if intent and intent.director_coverage else None,
            events=[e.model_dump(mode="json", include={
                "event_id", "kind", "visual_state", "purpose", "phase", "at_seconds", "control", "priority",
            }) for e in intent.events] if intent else [],
        )
    # Native slots and approval evidence belong only to the Jimeng reference view.
    if not jimeng:
        return None, info
    planning = report["reference_planning"]
    info.update(scope="jimeng_multimodal", mixed_media=bool(request.media_bindings))
    if isinstance(planning, dict) and requirement is not None:
        needs = planning["needs"]
        selected = {s["need_id"]: s["asset_id"] for s in planning["selected_inputs"]}
        info.update(
            identity_waivers=[{"character_id": w.character_id, "reason": w.reason} for w in intent.identity_waivers] if intent else [],
            needs=[{**n, "asset_id": selected.get(n["need_id"])} for n in needs],
            gaps=planning["missing_references"],
        )
    info.update(_preview_evidence(strict_project, requirement, request, media_for))
    return report["references"], info


def request_references(*, request, state, root, selected, media_for, strict_project=None, attempt=None):
    """Read bytes only from the selected registry, matching the sealed binding identity."""
    native, details = _controls(request, state, root, strict_project, media_for)
    if details.get("approval_evidence") == "sealed_v2" and attempt is not None:
        from ai_video.production._jimeng_submission_review import read_dispatch_mapping
        details["dispatch_mapping"] = read_dispatch_mapping(root, attempt, request)
    if native is None:
        # Legacy / unsupported modes keep their receipt order, without claiming native indices.
        native = [dict(kind=getattr(item, "kind", "image"), role=item.role,
                       asset_id=item.asset_id, asset_sha256=getattr(item, "asset_sha256", None),
                       mime_type=item.mime_type,
                       size_bytes=getattr(item, "size_bytes", None))
                  for item in (*request.image_bindings, *getattr(request, "media_bindings", ()))]
    assets = {a.asset_id: a for a in getattr(getattr(selected, "registry", None), "assets", ())}
    rows = []
    for binding in native:
        item = {key: binding[key] for key in (
            "asset_id", "asset_sha256", "role", "kind", "mime_type", "size_bytes",
            "native_index", "native_path", "native_role", "markers",
        ) if key in binding}
        if "semantic_evidence" in binding:
            item["semantic_evidence"] = [
                {key: e.get(key) for key in ("role", "canonical_owner_id", "canonical_owner_content_hash")}
                for e in binding["semantic_evidence"]]
        asset = assets.get(item["asset_id"])
        if (asset is not None and asset.sha256 == item["asset_sha256"]
                and asset.mime_type == item["mime_type"] and item["size_bytes"] in (None, asset.size_bytes)):
            item["media"] = media_for(selected, asset)
        rows.append(item)
    details.update(prompt_sha256=sha256(request.prompt_text.encode()).hexdigest(),
                   seed=getattr(request, "effective_seed", None),
                   compiler_id=getattr(request, "adapter_compiler_id", None),
                   compiler_version=getattr(request, "adapter_compiler_version", None))
    return {
        "input_bindings": rows, "input_bindings_truncated": False,
        "first_frame_media": next((r.get("media") for r in rows if r["role"] == "first_frame"), None),
        "reference_controls": details,
    }
