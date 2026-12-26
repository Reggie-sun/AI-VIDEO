"""Pure canvas authoring adapter; existing Production artifacts remain authoritative.

Director data is ordinary input, not a lifecycle store. A reopened workflow must
present the same data bound by the Project's provenance. Approval and bootstrap
are explicit operations on the sole canonical committer.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import difflib
import hashlib
import json
from pathlib import Path
import re

from ai_video.production.hashing import seal_artifact
from ai_video.production.models import (
    ArtifactReference, AssetRegistrySnapshot, Character, DeliveryProfile,
    ProductionBrief, ProductionProject, ProjectArtifactRefs, RendererPolicy,
    Scene, Shot, SourceReference, Story, Storyboard,
    StoryboardBeat,
)
from ai_video.production.registry import registry_semantic_sha256
from ai_video.production.state_commit import PreparedArtifact, _canonical_yaml_bytes


def input_hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _safe_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", value):
        raise ValueError("authoring IDs must be safe filename components")
    return value


def direction_reference(packet, direction):
    return SourceReference(kind="user_input", reference="canvas-director-data",
        content_hash=input_hash({"packet": packet, "direction": direction}))


def _delivery_profile(packet, direction):
    if "delivery_profile" in direction:
        return DeliveryProfile.model_validate(direction["delivery_profile"])
    ratios = {u.get("observed_parameters", {}).get("aspectRatio") for u in packet["units"]}
    ratios.discard(None)
    if len(ratios) > 1:
        raise ValueError("mixed source aspect ratios require an explicit delivery_profile")
    if not ratios:
        return DeliveryProfile(width=640, height=480, fps=24)
    ratio = ratios.pop()
    if not isinstance(ratio, str) or not re.fullmatch(r"[1-9][0-9]?:[1-9][0-9]?", ratio):
        raise ValueError("unsupported source aspect ratio requires an explicit delivery_profile")
    width, height = map(int, ratio.split(":"))
    scale = 480 / min(width, height)
    # Keep the observed framing at a 480-pixel short edge, with even codec
    # dimensions. The selected Provider still decides exact capability.
    return DeliveryProfile(width=2 * round(width * scale / 2),
        height=2 * round(height * scale / 2), fps=24)


@dataclass(frozen=True)
class CanvasAuthoringBundle:
    project: ProductionProject
    registry: AssetRegistrySnapshot
    creative_artifacts: tuple
    artifacts: tuple[PreparedArtifact, ...]
    adaptations: tuple[dict, ...]

    def bootstrap(self, *, committer, attempt_id):
        """Caller approves the reviewable bundle; no Provider/media side effects."""
        return committer.bootstrap_initial_state(attempt_id=attempt_id,
            project=self.project, registry=self.registry, artifacts=self.artifacts)


def author_canvas_project(*, packet, direction, registry=None, asset_artifacts=(), previous=None):
    """Map explicit director decisions into existing types and compute identities.

    Asset admission stays with the existing Registry/import owner. This adapter
    does not turn remote URLs or a canvas resourceId into verified local bytes.
    """
    packet, direction = deepcopy(packet), deepcopy(direction)
    allowed = {"project_id", "title", "language", "brief", "story", "characters", "scenes",
               "storyboard", "shots", "delivery_profile", "composition_order", "cut_requirements",
               "director_coverages", "preview_approvals", "reference_editions"}
    if set(direction) - allowed:
        raise ValueError("unknown director input fields")
    if packet.get("authority") != "development_preparation_only_not_production_state":
        raise ValueError("authoring requires an inspected canvas sequence packet")
    units = packet["units"]
    rows = direction["shots"]
    occurrences = [u["occurrence_id"] for u in units]
    if not units or len(set(occurrences)) != len(occurrences) or (
            [r["occurrence_id"] for r in rows] != occurrences):
        raise ValueError("director Shots must bind every occurrence once, in selected order")
    pid = _safe_id(direction["project_id"])
    if previous is not None and previous.project.project_id != pid:
        raise ValueError("authoring revision cannot cross Project identity")
    if registry is None and previous is not None:
        registry = previous.registry
    source = direction_reference(packet, direction)
    from ai_video.production.authoring_input import authoring_input_reference, authoring_input_payload
    director_data = {"packet": packet, "direction": direction}
    director_reference = authoring_input_reference(director_data)
    director_bytes = authoring_input_payload(director_data)
    from ai_video.production.authoring_input import PREFIX, prepared_authoring_input_references
    asset_sources = [] if previous is None else [r for r in previous.project.source_provenance
                                               if r.reference.startswith(PREFIX)]
    # Drama Director coverage is sealed as its own content-addressed input so a
    # Shot's reference_planning.director_coverage can bind its exact bytes.
    from ai_video.production.reference_authoring import director_coverage_authoring_input
    from ai_video.production.preview_approval import preview_approval_authoring_input
    from ai_video.production.jimeng_preview_content import CONTRACT, is_strict, scope
    strict_artifacts = []
    from ai_video.production.authoring_input import reopen_canvas_direction
    prior_direction = reopen_canvas_direction(previous, required=False) if previous else None
    prior_strict = {r["occurrence_id"] for r in prior_direction["direction"]["shots"]
                    if r.get("preview_contract") == CONTRACT} if prior_direction else set()
    for row in rows:
        shot_id = row["shot"]["shot_id"]
        if "preview_contract" in row:
            if row["preview_contract"] != CONTRACT:
                raise ValueError("unknown required preview contract")
            policy = scope(pid, shot_id)
            payload = authoring_input_payload(policy)
            strict_artifacts.append(PreparedArtifact(Path(authoring_input_reference(policy).reference),
                                                     payload, hashlib.sha256(payload).hexdigest()))
        elif row["occurrence_id"] in prior_strict or previous is not None and is_strict(previous, shot_id):
            raise ValueError("cannot remove the required preview contract")
    # The user's preview approval is sealed the same way so reference_planning.preview_approval binds it.
    coverage_artifacts = tuple({a.relative_path: a for a in (
        *strict_artifacts,
        *(director_coverage_authoring_input(coverage)[1] for coverage in direction.get("director_coverages", ())),
        *(preview_approval_authoring_input(approval)[1] for approval in direction.get("preview_approvals", ())))}.values())
    asset_artifacts = (*asset_artifacts, *(a for a in coverage_artifacts if a.relative_path not in
                                             {item.relative_path for item in asset_artifacts}))
    for reference in prepared_authoring_input_references(asset_artifacts):
        if reference not in asset_sources:
            asset_sources.append(reference)
    provenance = (SourceReference(kind="imported", reference="canvas-source-snapshot",
        content_hash=packet["source_snapshot_sha256"]), source, director_reference, *asset_sources)
    artifacts = [PreparedArtifact(Path(director_reference.reference),
        director_bytes, hashlib.sha256(director_bytes).hexdigest())]
    models, adaptations = [], []
    previous_models = {} if previous is None else {m.artifact_id: m for m in (
        previous.brief, previous.story, *previous.characters, *previous.scenes,
        previous.storyboard, *previous.shots)}
    previous_refs = {} if previous is None else {r.artifact_id: r for r in (
        previous.project.artifacts.brief, previous.project.artifacts.story,
        *previous.project.artifacts.characters, *previous.project.artifacts.scenes,
        previous.project.artifacts.storyboard, *previous.project.artifacts.shots)}
    if previous is not None and previous.production_parents:
        from ai_video.production.production_strategy_reader import production_parent_context

        retained_parent_ids = {shot.production_lineage.parent_shot_id for shot in previous.shots
            if shot.production_lineage is not None}
        for parent_shot_id in retained_parent_ids:
            parent, _, reference, _ = production_parent_context(previous, parent_shot_id)
            previous_models.setdefault(parent.artifact_id, parent)
            previous_refs.setdefault(parent.artifact_id, reference)

    def creative(model, data, name, source_unit=None):
        if set(data) & {"artifact_id", "revision", "content_hash", "creation_receipt_id",
                        "source_provenance", "schema_version"}:
            raise ValueError("internal artifact identities are computed by the authoring owner")
        # Project binds all director inputs; each creative artifact binds its
        # own input, so an unrelated edit does not invalidate every Shot.
        local_hash = input_hash({"type": model.__name__, "data": data, "source": source_unit})
        local_provenance = (SourceReference(kind="user_input", reference=f"canvas-authoring:{name}",
            content_hash=local_hash),)
        if model is Shot and source_unit["decisions"].get("reference_choices"):
            from ai_video.production.reference_editions import CHOICES, choice_hash
            local_provenance += (SourceReference(kind="user_input", reference=CHOICES,
                content_hash=choice_hash(source_unit["decisions"]["reference_choices"])),)
        prior = previous_models.get(f"{pid}-{name}")
        if prior is not None and local_provenance[0] in prior.source_provenance:
            # P5 rewrites Storyboard beat membership while preserving its
            # authoring provenance. Reuse only if its author-owned beats still
            # match this direction; ordinary Shot adoption remains reusable.
            authored_storyboard_matches = (
                not isinstance(prior, Storyboard)
                or prior.beats == tuple(StoryboardBeat.model_validate(beat) for beat in data["beats"])
            )
            if authored_storyboard_matches:
                # Canonical adoption may add roles/provenance after authoring. An
                # unrelated director edit must not erase those accepted outputs.
                models.append(prior)
                return prior, previous_refs[prior.artifact_id]
        value = seal_artifact(model(artifact_id=f"{pid}-{name}", revision=prior.revision if prior else 1,
            content_hash="0" * 64, creation_receipt_id=f"canvas-author-{local_hash}",
            source_provenance=local_provenance, **data))
        if prior is not None and value == prior:
            models.append(prior)
            return prior, previous_refs[prior.artifact_id]
        if prior is not None:
            value = seal_artifact(value.model_copy(update={"revision": prior.revision + 1}))
        path = Path(f"creative/{name}/{value.content_hash}.yaml")
        payload = _canonical_yaml_bytes(value)
        artifacts.append(PreparedArtifact(path, payload, hashlib.sha256(payload).hexdigest()))
        models.append(value)
        return value, ArtifactReference(artifact_id=value.artifact_id, revision=value.revision,
            content_hash=value.content_hash, path=path)

    _, brief = creative(ProductionBrief, {"title": direction["title"],
        "language": direction["language"], **direction["brief"]}, "brief")
    _, story = creative(Story, {"language": direction["language"], **direction["story"]}, "story")
    characters = tuple(creative(Character, c, f"characters/{_safe_id(c['character_id'])}")[1]
                       for c in direction["characters"])
    scenes = tuple(creative(Scene, s, f"scenes/{_safe_id(s['scene_id'])}")[1]
                   for s in direction["scenes"])
    _, storyboard = creative(Storyboard, direction["storyboard"], "storyboard")
    shot_ids = [r["shot"]["shot_id"] for r in rows]
    order = [s for b in direction["storyboard"]["beats"] for s in b["shot_ids"]]
    if len(set(shot_ids)) != len(shot_ids) or order != shot_ids:
        raise ValueError("Storyboard must retain exact selected occurrence order and distinct Shot IDs")
    composition_order = direction.get("composition_order", occurrences)
    if (not isinstance(composition_order, list) or len(composition_order) != len(occurrences)
            or set(composition_order) != set(occurrences)):
        raise ValueError("composition_order must contain every selected occurrence exactly once")
    from ai_video.production.asset_sequence import asset_sequence_report
    registered = {a.asset_id: a for a in registry.assets} if registry is not None else {}
    issues = asset_sequence_report(rows, composition_order, assets=registered).get("gaps", ())
    if issues:
        raise ValueError("asset sequence conflicts: " + ", ".join(issues))
    shots = []
    for index, (unit, row) in enumerate(zip(units, rows, strict=True)):
        if set(row) - {"occurrence_id", "shot", "adaptation_reason", "source_dialogue",
                       "generation", "composition", "boundary", "reference_replacements", "state_reference",
                       "source_revision", "visual_style", "preview_contract", "preview_context", "reference_choices"}:
            raise ValueError("unknown Shot director fields")
        from ai_video.canvas_source_revision import require_canvas_source_revision
        from ai_video.canvas_visual_style import require_canvas_visual_style

        require_canvas_source_revision(packet=packet, unit=unit, row=row, previous=previous)
        require_canvas_visual_style(row, registry)
        state_plan = row.get("state_reference")
        if state_plan is not None:
            from ai_video.canvas_review import DIMENSIONS
            state_fields = {"source_shot_id", "frame_index", "replace_asset_id", "checks", "usage_license"}
            conditioning = state_plan.get("conditioning", "extracted_frame") if isinstance(state_plan, dict) else None
            if (not isinstance(state_plan, dict) or set(state_plan) != {"source_shot_id", "frame_index",
                    "replace_asset_id", "checks", "usage_license"}
                    and set(state_plan) != state_fields | {"conditioning"}
                    or state_plan["source_shot_id"] not in [r["shot"]["shot_id"] for r in rows[:index]]
                    or type(state_plan["frame_index"]) is not int or state_plan["frame_index"] < 0
                    or not isinstance(state_plan["checks"], dict) or not state_plan["checks"]
                    or set(state_plan["checks"]) - DIMENSIONS
                    or any(not isinstance(v, str) or not v.strip() for v in state_plan["checks"].values())
                    or conditioning not in {"extracted_frame", "source_video"}):
                raise ValueError("state_reference needs an earlier selected source, exact frame and observable checks")
        edge = row.get("boundary")
        if index == 0 and edge is not None:
            raise ValueError("first occurrence cannot have a predecessor boundary")
        if index:
            source_edge = packet["boundaries"][index - 1]
            if source_edge["status"] in {"BLOCKED_SOURCE_CONFLICT", "BLOCKED_SOURCE_GAPS"}:
                raise ValueError("selected source boundary has unresolved conflicts or gaps")
            if not isinstance(edge, dict):
                raise ValueError("each later occurrence needs an explicit boundary decision")
            if edge.get("independent") is True:
                if set(edge) != {"independent", "reason"} or not str(edge["reason"]).strip():
                    raise ValueError("independent Shot requires an explicit director reason")
                if "planning_arguments" in source_edge:
                    raise ValueError("declared continuity cannot be downgraded to independent")
            elif "planning_arguments" in source_edge:
                if {k: edge.get(k) for k in source_edge["planning_arguments"]} != source_edge["planning_arguments"]:
                    raise ValueError("director boundary differs from the source authoring")
        original = unit["source_text"]
        from ai_video.canvas_source_expression import require_canvas_source_expression

        require_canvas_source_expression(packet=packet, unit=unit, row=row, registry=registry,
                                         previous=previous, asset_artifacts=asset_artifacts)
        adapted = row["shot"]["intent"]
        reason = row.get("adaptation_reason", "")
        if original != adapted and (not isinstance(reason, str) or not reason.strip()):
            raise ValueError("changed source prose requires an explicit adaptation reason")
        if "source_dialogue" in row and row["source_dialogue"] != row["shot"].get("dialogue", ""):
            raise ValueError("source dialogue changed; return to explicit director authoring")
        adaptations.append({"occurrence_id": unit["occurrence_id"], "original": original,
            "adapted": adapted, "reason": reason,
            "diff": "\n".join(difflib.unified_diff(original.splitlines(), adapted.splitlines(),
                        fromfile="source", tofile="authored", lineterm=""))})
        decisions = deepcopy({k: v for k, v in row.items() if k != "shot"})
        if row.get("preview_contract") == CONTRACT:
            # The sealed direction and execution intent still include the approval.
            # Adding that reference alone must not manufacture another Shot revision.
            planning = decisions.get("generation", {}).get("generation_intent", {}).get("reference_planning")
            if isinstance(planning, dict):
                planning.pop("preview_approval", None)
        _, reference = creative(Shot, row["shot"], f"shots/{_safe_id(row['shot']['shot_id'])}",
            {"unit": unit, "decisions": decisions})
        shots.append(reference)
    if ("reference_editions" in direction or any("reference_choices" in r for r in rows)
            or previous is not None and any(s.reference == "canvas-reference-choices/1"
                for shot in previous.shots for s in shot.source_provenance)
            or previous is not None and any(s.reference == "canvas-reference-editions/1"
                for s in previous.project.source_provenance)):
        from ai_video.canvas_reference_editions import prepare_edition_evidence
        extra = prepare_edition_evidence(direction, registry, previous, shots, asset_artifacts)
        asset_artifacts = (*asset_artifacts, *extra)
        provenance += (*prepared_authoring_input_references(extra),
            SourceReference(kind="user_input", reference="canvas-reference-editions/1",
                content_hash=input_hash({"records": direction.get("reference_editions", [])})))
    profile = _delivery_profile(packet, direction)
    project = seal_artifact(ProductionProject(artifact_id=f"{pid}-project",
        revision=previous.project.revision + 1 if previous else 1,
        content_hash="0" * 64, creation_receipt_id=f"canvas-author-{source.content_hash}",
        source_provenance=provenance, project_id=pid, title=direction["title"],
        default_language=direction["language"], delivery_profile=profile,
        renderer_policy=RendererPolicy(), artifacts=ProjectArtifactRefs(brief=brief, story=story,
            characters=characters, scenes=scenes, storyboard=storyboard, shots=tuple(shots))))
    if registry is None:
        registry = AssetRegistrySnapshot(revision_id="0" * 64, content_hash="0" * 64, assets=())
        identity = registry_semantic_sha256(registry)
        registry = registry.model_copy(update={"revision_id": identity, "content_hash": identity})
    return CanvasAuthoringBundle(project, registry, tuple(models),
        tuple(sorted((*artifacts, *asset_artifacts), key=lambda a: a.relative_path.as_posix())),
        tuple(adaptations))
