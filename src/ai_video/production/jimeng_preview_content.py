"""One immutable, non-executable creative view of a Jimeng narrative image request."""
from __future__ import annotations

from hashlib import sha256

from ai_video.errors import AiVideoError, ErrorCode
from ai_video.production.authoring_input import authoring_input_reference, reopen_authoring_input
from ai_video.production.hashing import canonical_sha256
from ai_video.production.paths import _read_regular_file_nofollow
from ai_video.production.reference_planning import plan_shot_references
from ai_video.production.reference_strategy import select_reference_inputs
from ai_video.production.video_reference_controls import video_reference_control_report

CONTRACT = "user-preview-approval/2"
CONTENT_KIND = "jimeng-reference-content/1"


def scope(project_id, shot_id):
    """A distinct immutable input, retained by the authoring owner across revisions."""
    return {"kind": "required-preview-contract/1", "project_id": project_id,
            "shot_id": shot_id, "contract": CONTRACT}


def is_strict(project, shot_id):
    if project is None or not hasattr(project.project, "project_id"):
        return False
    shot = next((s for s in project.shots if s.shot_id == shot_id), None)
    lineage = getattr(shot, "production_lineage", None)
    for key in {shot_id, lineage.parent_shot_id if lineage else shot_id}:
        ref = authoring_input_reference(scope(project.project.project_id, key))
        if ref in project.project.source_provenance:
            reopen_authoring_input(project.root, ref)
            return True
    return False


def _context(project, shot):
    """Read the current sealed Canvas direction only, never neighboring mutable files."""
    from ai_video.production.authoring_input import reopen_canvas_direction

    value = reopen_canvas_direction(project)
    rows = [r for r in value["direction"]["shots"] if r["shot"]["shot_id"] == shot.shot_id]
    if len(rows) != 1:
        raise ValueError("missing exact shot for preview")
    return {key: rows[0].get(key) for key in ("boundary", "state_reference", "reference_choices",
                                            "preview_context", "visual_style")}


def _display(project, asset_id, expected, role, index, *, native=None):
    from ai_video.production.preview_approval import measure_display_image

    record = next((a for a in project.registry.assets if a.asset_id == asset_id), None)
    if record is None or record.sha256 != expected or not record.mime_type.startswith("image/"):
        raise ValueError(f"missing registered preview image {asset_id}")
    payload = _read_regular_file_nofollow(project.asset_paths[asset_id], contained_by=project.root).data
    digest = sha256(payload).hexdigest()
    if digest != expected or len(payload) != record.size_bytes:
        raise ValueError(f"reference bytes changed for {asset_id}")
    mime, dimensions = measure_display_image(payload, index, mime_type=record.mime_type,
                                             width=record.width, height=record.height)
    if native is not None and (native["mime_type"], native["size_bytes"], native["width"], native["height"]) != (
            mime, len(payload), *dimensions):
        raise ValueError(f"request differs from original at display[{index}]")
    return {"asset_id": asset_id, "source_sha256": expected, "display_sha256": digest,
            "path": record.artifact_path.as_posix(), "role": role}


def display_snapshots(project, preview):
    """Freeze verified originals once for the renderer and explicit confirmation entry."""
    from ai_video.production.preview_approval import validated_display_artifacts

    if preview["content"]["project_id"] != project.project.project_id:
        raise ValueError("preview belongs to another project")
    display = tuple((item["asset_id"], _read_regular_file_nofollow(
        project.asset_paths[item["asset_id"]], contained_by=project.root).data)
        for item in preview["content"]["display"])
    validated_display_artifacts(preview, display)
    return display


def preview_content(*, project, requirement, request):
    """Only positive-field projections. No reverse edge from approval, permit or request identity."""
    shot = requirement.target_shot
    intent = requirement.generation_intent
    planning = intent.reference_planning
    if (request is None or request.provider_name != "jimeng" or request.mode.value != "reference_to_video"
            or request.commercial_binding is not None or request.media_bindings or not request.image_bindings
            or planning is None or planning.director_coverage is None or request.activation_scope is None):
        raise ValueError("preview/2 supports Jimeng narrative image-only R2V with Director evidence")
    current = request.activation_scope.request
    from ai_video.production.project import _verify_manifest_snapshot_identity
    _verify_manifest_snapshot_identity(project, current.base_project, current.base_registry)
    if current.target_shot_content_hash != shot.content_hash or shot not in project.shots:
        raise ValueError("preview must use the selected active shot and registry revision")
    from ai_video.production.reference_authoring import (
        director_coverage_evidence_issues, reference_authoring_issues, shot_identity_issues,
    )

    issues = tuple(i for i in reference_authoring_issues(intent) if not i.endswith(".preview_approval"))
    issues += shot_identity_issues(requirement)
    issues += director_coverage_evidence_issues(planning.director_coverage, project, target=shot)
    from ai_video.production.reference_editions import verify_selected_inputs
    verify_selected_inputs(project, requirement, request)
    selected, gaps, links = select_reference_inputs(intent, requirement.asset_evidence)
    if issues or gaps:
        raise ValueError("unresolved preview responsibilities " + ", ".join((*issues, *gaps)))
    refs = video_reference_control_report(request=request, requirement=requirement)["references"]
    if not selected or sorted(a.asset_id for a in selected) != sorted(r["asset_id"] for r in refs):
        raise ValueError("missing required or unexpected preview materials")
    plan = plan_shot_references(intent)
    needs = {n.need_id: n.model_dump(mode="json") for n in plan.needs}
    display, materials = [], []
    owners = {}
    for row in refs:
        index, key = row["native_index"], row["asset_id"]
        if not row["markers"] or not row["semantic_evidence"]:
            raise ValueError(f"missing semantic or text evidence at materials[{index}]")
        roles = []
        for item in row["semantic_evidence"]:
            owner = item["canonical_owner_id"]
            if not owner:
                raise ValueError(f"missing owner at materials[{index}]")
            if owners.setdefault(row["asset_sha256"], owner) != owner:
                raise ValueError(f"conflicting owners at materials[{index}]")
            roles.append({"owner_id": owner, "role": item["role"]})
        display.append(_display(project, key, row["asset_sha256"], row["native_role"], index, native=row))
        materials.append({**{k: row[k] for k in ("native_index", "kind", "native_path", "native_role",
            "asset_id", "asset_sha256", "role", "markers", "size_bytes", "mime_type", "width", "height")},
            "owners": roles, "duties": [needs[n] for n, aid in links if aid == key]})
    context = _context(project, shot)
    for item in context["preview_context"] or ():
        if (not isinstance(item, dict) or set(item) != {"asset_id", "sha256", "stage", "purpose", "position"}
                or item["stage"] not in ("preparation", "review_only", "not_selected")
                or not all(isinstance(v, str) and v.strip() for v in item.values())):
            raise ValueError("invalid supplemental preview image or missing purpose")
        if item["stage"] in {"review_only", "not_selected"} and any(
                item["sha256"] == r["asset_sha256"] or item["asset_id"] == r["asset_id"] for r in refs):
            raise ValueError("review-only or unselected image cannot be a submitted material")
        display.append(_display(project, item["asset_id"], item["sha256"], item["stage"], len(display)))
    creative = intent.model_dump(mode="json")
    creative["reference_planning"].pop("preview_approval", None)
    return {"kind": CONTENT_KIND, "project_id": project.project.project_id, "shot_id": shot.shot_id,
        "shot_revision": shot.revision, "coverage": planning.director_coverage.model_dump(mode="json"),
        "authored": {"text": shot.intent, "character_ids": list(shot.character_ids),
                     "characters": [dict(id=c.character_id, revision=c.revision, sha256=c.content_hash)
                                    for c in requirement.characters],
                     "scene": {"id": requirement.scene.scene_id, "revision": requirement.scene.revision,
                               "sha256": requirement.scene.content_hash},
                     "intent": creative, "needs": list(needs.values()), "context": context},
        "display": display, "materials": materials,
        "provider": {"name": request.provider_name, "model": request.model_id,
            "profile_version": request.provider_profile.profile_version, "mode": request.mode.value,
            "compiler": request.adapter_compiler_id, "version": request.adapter_compiler_version,
            "compiler_hash": request.adapter_compiler_hash, "template": "NOT_APPLICABLE",
            "output": request.effective_output.model_dump(mode="json"), "seed": request.effective_seed},
        "prompt": request.prompt_text, "prompt_sha256": sha256(request.prompt_text.encode()).hexdigest()}


def prepared_preview(prepared, project):
    requirement = prepared.requirement
    if prepared.execution_binding is not None:
        requirement = prepared.execution_binding.projection.requirement
    if requirement is None or prepared.resolved_request is None:
        raise ValueError("no resolved candidate to review")
    content = preview_content(project=project, requirement=requirement, request=prepared.resolved_request)
    return {"content": content, "content_sha256": canonical_sha256(content)}


def first_difference(expected, actual, path=""):
    """Report the first structural difference without logging creative text or URLs."""
    if type(expected) is type(actual):
        if isinstance(expected, dict):
            for key in sorted(expected.keys() | actual.keys(), key=lambda k: (k != "materials", k)):
                name = f"{path}.{key}" if path else key
                if key not in expected or key not in actual:
                    return f"{name} missing"
                finding = first_difference(expected[key], actual[key], name)
                if finding:
                    return finding
            return None
        if isinstance(expected, list):
            for i, (a, b) in enumerate(zip(expected, actual)):
                finding = first_difference(a, b, f"{path}[{i}]")
                if finding:
                    return finding
            return first_difference(len(expected), len(actual), f"{path}.length")
        if expected == actual:
            return None
    if path.endswith(("asset_id", "owner_id", "native_role", "role", "index", ".length")):
        return f"{path} expected {expected!r} actual {actual!r}"
    return f"{path} expected {canonical_sha256({'v': expected})} actual {canonical_sha256({'v': actual})}"


def verify_unit(approval, project, requirement, request):
    shot = getattr(requirement, "target_shot", None)
    strict = is_strict(project, getattr(shot, "shot_id", None))
    if not strict and approval["kind"] != CONTRACT:
        return
    if not strict or approval["kind"] != CONTRACT:
        raise ValueError("preview_approval requires sealed user-preview-approval/2 scope and evidence")
    current = preview_content(project=project, requirement=requirement, request=request)
    unit = current["coverage"]["unit_id"]
    sealed = next(p for p in approval["unit_previews"] if p["content"]["coverage"]["unit_id"] == unit)
    difference = first_difference(sealed["content"], current)
    if difference or sealed["content_sha256"] != canonical_sha256(current):
        raise ValueError(f"preview_approval differs at {difference or 'content_sha256'}")


def require_persisted_preview(project, binding, request):
    """Called on the exact persisted decision, including inside the paid owner's lock."""
    from ai_video.production.reference_authoring import require_reference_authoring

    if binding is None:
        return
    requirement = binding.projection.requirement
    from ai_video.production.reference_editions import CHOICES
    strict = is_strict(project, requirement.target_shot.shot_id)
    if strict or any(s.reference == CHOICES for s in requirement.target_shot.source_provenance):
        if strict and request.commercial_binding is not None:
            raise AiVideoError(code=ErrorCode.VIDEO_REQUEST_INVALID,
                              user_message="Strict preview cannot switch to commercial generation.")
        require_reference_authoring(requirement, project=project, resolved_request=request,
                                    commercial_binding=request.commercial_binding)
