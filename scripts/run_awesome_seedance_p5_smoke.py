"""Prepare a fresh awesome-seedance smoke root through ProductionStateCommitter."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path

import yaml

from ai_video.production._state_commit_contracts import PreparedArtifact
from ai_video.production.awesome_seedance_adapter import compile_awesome_seedance_package
from ai_video.production.project import load_production_project
from ai_video.production.state_commit import ProductionStateCommitter

ROOT = Path(__file__).resolve().parents[1]
OLD_ROOT = ROOT / "runs/imz-act1-canonical-flash-20261230h"
NEW_ROOT = Path(os.environ.get(
    "AWESOME_SEEDANCE_SMOKE_ROOT",
    str(ROOT / "runs/awesome-seedance-p5-smoke-20270101"),
)).resolve()


def _artifact(source_root: Path, relative: Path) -> PreparedArtifact:
    payload = (source_root / relative).read_bytes()
    return PreparedArtifact(relative, payload, hashlib.sha256(payload).hexdigest())


def _source_artifacts(loaded) -> tuple[PreparedArtifact, ...]:
    paths = {
        loaded.project.artifacts.brief.path,
        loaded.project.artifacts.story.path,
        loaded.project.artifacts.storyboard.path,
        *(item.path for item in loaded.project.artifacts.characters),
        *(item.path for item in loaded.project.artifacts.scenes),
        *(item.path for item in loaded.project.artifacts.shots),
        *(asset.artifact_path for asset in loaded.registry.assets),
    }
    for reference in loaded.project.source_provenance:
        if reference.reference.startswith("evidence/authoring-input/"):
            paths.add(Path(reference.reference))
    return tuple(_artifact(OLD_ROOT, path) for path in sorted(paths, key=lambda item: item.as_posix()))


def _write_package(loaded) -> object:
    brief = yaml.safe_load((OLD_ROOT / "creative/brief.yaml").read_text())
    character_raw = yaml.safe_load((OLD_ROOT / "creative/characters/protagonist.yaml").read_text())
    scene_raw = yaml.safe_load((OLD_ROOT / "creative/scenes/interrogation-room.yaml").read_text())
    shot = yaml.safe_load((OLD_ROOT / "creative/shots/act1-full-copy-flash.yaml").read_text())
    character = {key: value for key, value in character_raw.items() if key in {
        "character_id", "name", "identity", "appearance_bible", "wardrobe",
        "voice_profile", "reference_asset_ids", "allowed_variations",
    }}
    scene = {key: value for key, value in scene_raw.items() if key in {
        "scene_id", "location", "time", "mood", "participant_ids",
        "continuity_constraints", "visual_reference_asset_ids",
    }}
    assets = {item.asset_id: item for item in loaded.registry.assets}
    marker_assets = {"image:0": "act1-wrist-anchor", "image:1": "act1-bowed-head", "image:2": "act1-response"}
    package = NEW_ROOT / "creative/awesome-seedance-package"
    (package / "assets").mkdir(parents=True)
    references = []
    for position, (marker, asset_id) in enumerate(marker_assets.items()):
        asset = assets[asset_id]
        filename = marker.replace(":", "-") + ".png"
        shutil.copy2(OLD_ROOT / asset.artifact_path, package / "assets" / filename)
        references.append({
            "stable_id": marker, "registry_asset_id": asset_id,
            "source": f"canonical-registry:{asset_id}",
            "rights": {"status": "NOT_EVALUATED", "source": "project-internal-pending-review"},
            "role": "identity", "controls": ["identity", "pose", "composition"],
            "must_not_control": ["unrelated-motion", "new-wardrobe"], "position": position,
            "path": f"assets/{filename}", "sha256": asset.sha256,
        })
    package_value = {
        "schema_version": "awesome-seedance-package/1",
        "brief": {
            "concept": brief["title"], "title": brief["title"], "subject": "男主",
            "objective": brief["objective"], "audience": brief["audience"],
            "duration_seconds": 15, "format": brief["format"], "language": brief["language"],
            "look": "cold white interrogation room", "characters": [character], "scenes": [scene],
            "canonical_shot": shot,
        },
        "reference_map": references,
        "shot_plan": [{
            "shot_id": shot["shot_id"], "scene_id": shot["scene_id"],
            "storyboard_beat_id": shot["storyboard_beat_id"], "start_seconds": 0,
            "end_seconds": 15, "action": "question first, restrained answer, wrist punctuation",
            "camera": "static medium close-up with final wrist punctuation",
            "audio": "interrogation-room ambience and dialogue",
            "entry_state": "seated cuffed with head lowered", "exit_state": "one chain impact followed by hard black",
            "references": ["image:0", "image:1", "image:2"],
            "provider_reference_ids": ["image:1", "image:2", "image:0"], "prompt": shot["intent"],
        }],
        "deliverables": {"video_prompt": "preserve authored prompt bytes", "qa": "exact MP4 review"},
        "qa_intent": {"checks": [
            {"dimension": "shot_sequence", "status": "NOT_EVALUATED"},
            {"dimension": "audio", "status": "NOT_EVALUATED"},
            {"dimension": "output_hygiene", "status": "NOT_EVALUATED"},
        ]},
    }
    (package / "package.json").write_text(json.dumps(package_value, ensure_ascii=False, indent=2) + "\n")
    (package / "authored-prompt.txt").write_text(shot["intent"])
    return compile_awesome_seedance_package(package)


def build_fresh_root() -> dict[str, str]:
    if NEW_ROOT.exists():
        raise RuntimeError(f"fresh root already exists: {NEW_ROOT}")
    NEW_ROOT.mkdir(parents=True)
    (NEW_ROOT / "state").mkdir()
    loaded = load_production_project(OLD_ROOT / "project.yaml")
    committer = ProductionStateCommitter(NEW_ROOT)
    committer.bootstrap_initial_state(
        attempt_id="awesome-seedance-p5-bootstrap",
        project=loaded.project,
        registry=loaded.registry,
        artifacts=_source_artifacts(loaded),
    )
    reopened = load_production_project(NEW_ROOT / "project.yaml")
    plan = _write_package(reopened)
    if plan.shots[0].content_hash != reopened.shots[0].content_hash:
        raise RuntimeError("adapter canonical Shot hash differs from bootstrapped Shot")
    evidence = NEW_ROOT / "evidence/awesome-seedance-adapter"
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / "mapping-receipt.json").write_text(json.dumps(plan.mapping_receipt.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n")
    (evidence / "canonical-plan.json").write_text(json.dumps({
        "package_provenance_sha256": plan.package.package_provenance_sha256,
        "shot_content_hash": plan.shots[0].content_hash,
        "authored_prompt_sha256": plan.mapping_receipt.authored_prompt_hashes["act1-full-copy-flash"],
        "authored_marker_order": plan.mapping_receipt.ordered_reference_mapping["act1-full-copy-flash"],
        "provider_marker_order": plan.mapping_receipt.provider_reference_mapping["act1-full-copy-flash"],
        "marker_to_registry_asset_id": plan.mapping_receipt.marker_to_registry_asset_id,
        "provider_registry_order": plan.mapping_receipt.provider_registry_order["act1-full-copy-flash"],
        "registry_asset_hashes": plan.mapping_receipt.registry_asset_hashes,
    }, ensure_ascii=False, indent=2) + "\n")
    return {"root": str(NEW_ROOT), "package_provenance": plan.package.package_provenance_sha256, "shot_hash": plan.shots[0].content_hash}


if __name__ == "__main__":
    print(json.dumps(build_fresh_root(), ensure_ascii=False))
