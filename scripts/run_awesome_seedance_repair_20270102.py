"""Prepare a fresh bounded repair root from the GMI failure inventory."""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import yaml

from ai_video.production._state_commit_common import prepare_dependency_graph_transition
from ai_video.production._state_commit_contracts import PreparedArtifact
from ai_video.production.awesome_seedance_adapter import compile_awesome_seedance_package
from ai_video.production._dependency_authoring import build_authoring_dependency_projection
from ai_video.production.dependency import build_dependency_graph, desired_fingerprints, resolve_dependency_state
from ai_video.production.models import SourceReference
from ai_video.production.hashing import seal_artifact, canonical_sha256
from ai_video.production.project import load_production_project
from ai_video.production.state_commit import ProductionStateCommitter

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = ROOT / "runs/imz-act1-canonical-flash-20261230h"
REPAIR_ROOT = ROOT / "runs/awesome-seedance-repair-20270102"

REPAIR_APPENDIX = """

REPAIR REQUIREMENTS FROM FAILED BLIND REVIEW

The first 4.8 seconds must contain visible human motion before the question is
finished. Show natural blinking, breathing, shoulder and jaw response while the
protagonist listens. Keep subtle torso and wrist movement during every answer.
The wrist punctuation must include a visible forearm, shoulder and upper-body
weight transfer. The chain impact must be dry and proportionate to the small
movement. Hold the post-impact reaction for a visible beat before a gradual
fade to black. Do not freeze any body region, use a static-photo lip-sync
effect, or add a sound stronger than the shown physical action.
"""


def _artifact(root: Path, path: Path, payload: bytes) -> PreparedArtifact:
    return PreparedArtifact(path, payload, hashlib.sha256(payload).hexdigest())


def build() -> dict[str, str]:
    if REPAIR_ROOT.exists():
        raise RuntimeError(f"repair root already exists: {REPAIR_ROOT}")
    source = load_production_project(SOURCE_ROOT / "project.yaml")
    old_shot = source.shots[0]
    repair_prompt = old_shot.intent.rstrip() + REPAIR_APPENDIX
    repair_source = SourceReference(
        kind="user_input",
        reference="awesome-seedance-gmi-repair-20270102",
        content_hash=canonical_sha256({"repair_prompt": repair_prompt}),
    )
    new_shot = seal_artifact(old_shot.model_copy(update={
        "revision": old_shot.revision + 1,
        "intent": repair_prompt,
        "creation_receipt_id": "awesome-seedance-repair-20270102",
        "source_provenance": (*old_shot.source_provenance, repair_source),
    }))
    shot_ref = source.project.artifacts.shots[0].model_copy(update={
        "revision": new_shot.revision,
        "content_hash": new_shot.content_hash,
    })
    new_project = seal_artifact(source.project.model_copy(update={
        "revision": source.project.revision + 1,
        "artifacts": source.project.artifacts.model_copy(update={"shots": (shot_ref,)}),
        "source_provenance": (*source.project.source_provenance, repair_source),
    }))
    REPAIR_ROOT.mkdir(parents=True)
    (REPAIR_ROOT / "state").mkdir()
    artifacts = []
    # Preserve every referenced immutable source byte and replace only the Shot
    # authoring bytes with the bounded repair.
    paths = {
        new_project.artifacts.brief.path,
        new_project.artifacts.story.path,
        new_project.artifacts.storyboard.path,
        *(item.path for item in new_project.artifacts.characters),
        *(item.path for item in new_project.artifacts.scenes),
        *(item.path for item in new_project.artifacts.shots),
        *(asset.artifact_path for asset in source.registry.assets),
    }
    for reference in new_project.source_provenance:
        if reference.reference.startswith("evidence/authoring-input/"):
            paths.add(Path(reference.reference))
    for path in sorted(paths, key=lambda item: item.as_posix()):
        if path in {new_project.artifacts.shots[0].path}:
            payload = yaml.safe_dump(new_shot.model_dump(mode="json"), sort_keys=False, allow_unicode=True).encode()
        else:
            payload = (SOURCE_ROOT / path).read_bytes()
        artifacts.append(_artifact(SOURCE_ROOT, path, payload))
        if path in {new_project.artifacts.shots[0].path}:
            artifacts[-1] = PreparedArtifact(path, payload, hashlib.sha256(payload).hexdigest())
    committer = ProductionStateCommitter(REPAIR_ROOT)
    committer.bootstrap_initial_state(
        attempt_id="awesome-seedance-repair-bootstrap-20270102",
        project=new_project,
        registry=source.registry,
        artifacts=tuple(artifacts),
    )
    # Rebuild the authoring graph from the repaired Project before any paid call.
    graph_loaded = load_production_project(REPAIR_ROOT / "project.yaml")
    projection = build_authoring_dependency_projection(graph_loaded)
    graph = build_dependency_graph(projection.nodes, projection.edges)
    states = resolve_dependency_state(graph, ()).states
    transition = prepare_dependency_graph_transition(
        expected_manifest_revision=1,
        base_dependency_graph=None,
        candidate_graph=graph,
        candidate_dependency_states=states,
        expected_desired_fingerprints=desired_fingerprints(graph),
    )
    committer.bootstrap_dependency_graph(
        attempt_id="awesome-seedance-repair-graph-20270102",
        graph=graph,
        transition=transition,
        expected_desired_fingerprints=desired_fingerprints(graph),
    )
    reopened = load_production_project(REPAIR_ROOT / "project.yaml")
    package = REPAIR_ROOT / "creative/awesome-seedance-package"
    package.mkdir(parents=True)
    source_prompt = repair_prompt
    # Keep the same exact Registry mapping and marker order while recording the
    # repair prompt. The live driver consumes the canonical Shot bytes.
    assets = {item.asset_id: item for item in reopened.registry.assets}
    marker_assets = {"image:0": "act1-wrist-anchor", "image:1": "act1-bowed-head", "image:2": "act1-response"}
    (package / "assets").mkdir()
    refs = []
    for position, (marker, asset_id) in enumerate(marker_assets.items()):
        asset = assets[asset_id]
        filename = marker.replace(":", "-") + ".png"
        shutil.copy2(REPAIR_ROOT / asset.artifact_path, package / "assets" / filename)
        refs.append({"stable_id": marker, "registry_asset_id": asset_id,
                     "source": f"canonical-registry:{asset_id}",
                     "rights": {"status": "NOT_EVALUATED", "source": "project-internal-pending-review"},
                     "role": "identity", "controls": ["identity", "pose", "composition"],
                     "must_not_control": ["unrelated-motion", "new-wardrobe"], "position": position,
                     "path": f"assets/{filename}", "sha256": asset.sha256})
    package_value = {
        "schema_version": "awesome-seedance-package/1",
        "brief": {"concept": "GMI bounded repair", "title": "我不是智神 Act1 repair",
                   "subject": "男主", "objective": "visible listening motion and proportional wrist punctuation",
                   "audience": "Project acceptance", "duration_seconds": 15, "format": "short video",
                   "language": "zh-CN", "look": "cold white interrogation room",
                   "characters": [{key: value for key, value in reopened.characters[0].model_dump(mode="json").items()
                                   if key in {"character_id", "name", "identity", "appearance_bible", "wardrobe",
                                              "voice_profile", "reference_asset_ids", "allowed_variations"}}],
                   "scenes": [{key: value for key, value in reopened.scenes[0].model_dump(mode="json").items()
                               if key in {"scene_id", "location", "time", "mood", "participant_ids",
                                          "continuity_constraints", "visual_reference_asset_ids"}}],
                   "canonical_shot": new_shot.model_dump(mode="json")},
        "reference_map": refs,
        "shot_plan": [{"shot_id": new_shot.shot_id, "scene_id": new_shot.scene_id,
                       "storyboard_beat_id": new_shot.storyboard_beat_id, "start_seconds": 0,
                       "end_seconds": 15, "action": "visible listening motion, embodied answer and proportional wrist punctuation",
                       "camera": "static medium close-up with visible upper body and wrists",
                       "audio": "interrogation-room ambience and matched dry chain impact",
                       "entry_state": "seated cuffed with head lowered", "exit_state": "impact, reaction hold and gradual fade",
                       "references": ["image:0", "image:1", "image:2"],
                       "provider_reference_ids": ["image:1", "image:2", "image:0"],
                       "prompt": source_prompt}],
        "deliverables": {"video_prompt": "repair prompt preserved", "qa": "exact MP4 review"},
        "qa_intent": {"checks": [{"dimension": "motion_physics", "status": "NOT_EVALUATED"},
                                   {"dimension": "audio", "status": "NOT_EVALUATED"},
                                   {"dimension": "output_hygiene", "status": "NOT_EVALUATED"}]},
    }
    (package / "package.json").write_text(json.dumps(package_value, ensure_ascii=False, indent=2) + "\n")
    (package / "authored-prompt.txt").write_text(source_prompt)
    plan = compile_awesome_seedance_package(package)
    if plan.shots[0].content_hash != new_shot.content_hash:
        raise RuntimeError("repair adapter Shot hash does not match the bootstrapped Shot")
    evidence = REPAIR_ROOT / "evidence/awesome-seedance-repair"
    evidence.mkdir(parents=True)
    (evidence / "mapping-receipt.json").write_text(json.dumps(plan.mapping_receipt.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n")
    return {"root": str(REPAIR_ROOT), "shot_hash": new_shot.content_hash, "prompt_sha256": hashlib.sha256(source_prompt.encode()).hexdigest()}


if __name__ == "__main__":
    print(json.dumps(build(), ensure_ascii=False))
