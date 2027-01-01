"""Create a fresh adapter-backed Flash smoke root from canonical source bytes.

This script only prepares a fresh local root and mapping evidence. The live
submit is performed separately by the existing Jimeng driver so the paid gate,
permit and VideoGenerationService remain the execution owners.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import yaml

from ai_video.production.awesome_seedance_adapter import compile_awesome_seedance_package
from ai_video.production.paid_provider import PaidProviderBudgetSnapshot
from ai_video.production.project import load_production_project
from ai_video.production.state_commit import ProductionStateCommitter
from ai_video.production._state_commit_contracts import PreparedArtifact


ROOT = Path(__file__).resolve().parents[1]
OLD_ROOT = ROOT / "runs/imz-act1-canonical-flash-20261230h"
NEW_ROOT = ROOT / "runs/awesome-seedance-p5-smoke-20270101"


def build_fresh_root() -> dict[str, str]:
    if NEW_ROOT.exists():
        shutil.rmtree(NEW_ROOT)
    NEW_ROOT.mkdir(parents=True)
    for name in ("project.yaml", "creative"):
        source = OLD_ROOT / name
        if source.is_dir():
            shutil.copytree(source, NEW_ROOT / name)
        else:
            shutil.copy2(source, NEW_ROOT / name)
    # The canonical project snapshot references these immutable authoring-input
    # bytes. Copy only that required source evidence, never prior review packets.
    shutil.copytree(OLD_ROOT / "evidence/authoring-input", NEW_ROOT / "evidence/authoring-input")
    shutil.copytree(OLD_ROOT / "assets", NEW_ROOT / "assets")

    state = NEW_ROOT / "state"
    for relative in (
        "projects", "reviews", "paid-provider/budgets", "paid-provider/gates",
        "paid-provider/submits", "video-generation/requests",
        "video-generation/decision-bindings", "video-generation/status",
        "video-generation/fetch/receipts", "video-generation/fetch/files",
    ):
        (state / relative).mkdir(parents=True)
    (state / "commit.lock").touch()

    old_manifest = json.loads((OLD_ROOT / "state/manifest.json").read_text())
    for key in ("active_project", "active_registry", "active_dependency_graph", "active_qa_policy"):
        pointer = old_manifest[key]
        source = OLD_ROOT / pointer["path"]
        target = NEW_ROOT / pointer["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)

    budget = PaidProviderBudgetSnapshot.create(
        revision=1,
        policy_id="awesome-seedance-p5-smoke-budget-20270101",
        currency="CRD",
        project_ceiling_microunits=30_000_000,
        reservations=(),
        blocked=False,
    )
    budget_bytes = json.dumps(
        budget.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()
    budget_file = state / "paid-provider/budgets" / f"{budget.content_hash}.json"
    committer = ProductionStateCommitter(NEW_ROOT)
    committer._write_immutable_artifact(
        PreparedArtifact(
            budget_file.relative_to(NEW_ROOT), budget_bytes, hashlib.sha256(budget_bytes).hexdigest()
        ),
        attempt_id="awesome-seedance-p5-bootstrap",
    )

    manifest = dict(old_manifest)
    manifest.update(
        {
            "attempts": [],
            "manifest_revision": 1,
            "active_paid_provider_budget": {
                "path": str(budget_file.relative_to(NEW_ROOT)),
                "content_hash": budget.content_hash,
                "file_sha256": hashlib.sha256(budget_bytes).hexdigest(),
                "revision": 1,
            },
            "repair_outcome_receipts": [],
            "review_states": [],
            "active_review_receipts": [],
        }
    )
    from ai_video.production.models import ProductionManifest
    committer._write_manifest_atomic(ProductionManifest.model_validate(manifest))

    brief = yaml.safe_load((OLD_ROOT / "creative/brief.yaml").read_text())
    character_raw = yaml.safe_load((OLD_ROOT / "creative/characters/protagonist.yaml").read_text())
    scene_raw = yaml.safe_load((OLD_ROOT / "creative/scenes/interrogation-room.yaml").read_text())
    shot = yaml.safe_load((OLD_ROOT / "creative/shots/act1-full-copy-flash.yaml").read_text())
    authored_prompt = shot["intent"]
    character = {key: value for key, value in character_raw.items() if key in {
        "character_id", "name", "identity", "appearance_bible", "wardrobe",
        "voice_profile", "reference_asset_ids", "allowed_variations",
    }}
    scene = {key: value for key, value in scene_raw.items() if key in {
        "scene_id", "location", "time", "mood", "participant_ids",
        "continuity_constraints", "visual_reference_asset_ids",
    }}
    registry_path = next((OLD_ROOT / "assets").glob("registry.*.json"))
    registry = json.loads(registry_path.read_text())
    assets = {item["asset_id"]: item for item in registry["assets"]}
    marker_assets = {
        "image:0": "act1-wrist-anchor",
        "image:1": "act1-bowed-head",
        "image:2": "act1-response",
    }
    package = NEW_ROOT / "creative/awesome-seedance-package"
    (package / "assets").mkdir(parents=True)
    references = []
    for position, (marker, asset_id) in enumerate(marker_assets.items()):
        asset = assets[asset_id]
        filename = marker.replace(":", "-") + ".png"
        shutil.copy2(OLD_ROOT / asset["artifact_path"], package / "assets" / filename)
        references.append(
            {
                "stable_id": marker,
                "registry_asset_id": asset_id,
                "source": f"canonical-registry:{asset_id}",
                "rights": {"status": "NOT_EVALUATED", "source": "project-internal-pending-review"},
                "role": "identity",
                "controls": ["identity", "pose", "composition"],
                "must_not_control": ["unrelated-motion", "new-wardrobe"],
                "position": position,
                "path": f"assets/{filename}",
                "sha256": asset["sha256"],
            }
        )

    package_value = {
        "schema_version": "awesome-seedance-package/1",
        "brief": {
            "concept": brief["title"],
            "title": brief["title"],
            "subject": "男主",
            "objective": brief["objective"],
            "audience": brief["audience"],
            "duration_seconds": 15,
            "format": brief["format"],
            "language": brief["language"],
            "look": "cold white interrogation room",
            "characters": [character],
            "scenes": [scene],
            "canonical_shot": shot,
        },
        "reference_map": references,
        "shot_plan": [
            {
                "shot_id": shot["shot_id"],
                "scene_id": shot["scene_id"],
                "storyboard_beat_id": shot["storyboard_beat_id"],
                "start_seconds": 0,
                "end_seconds": 15,
                "action": "question first, restrained answer, wrist punctuation",
                "camera": "static medium close-up with final wrist punctuation",
                "audio": "interrogation-room ambience and dialogue",
                "entry_state": "seated cuffed with head lowered",
                "exit_state": "one chain impact followed by hard black",
                "references": ["image:0", "image:1", "image:2"],
                "provider_reference_ids": ["image:1", "image:2", "image:0"],
                "prompt": authored_prompt,
            }
        ],
        "deliverables": {"video_prompt": "preserve authored prompt bytes", "qa": "exact MP4 review"},
        "qa_intent": {
            "checks": [
                {"dimension": "shot_sequence", "status": "NOT_EVALUATED"},
                {"dimension": "audio", "status": "NOT_EVALUATED"},
                {"dimension": "output_hygiene", "status": "NOT_EVALUATED"},
            ]
        },
    }
    (package / "package.json").write_text(json.dumps(package_value, ensure_ascii=False, indent=2) + "\n")
    (package / "authored-prompt.txt").write_text(authored_prompt)

    plan = compile_awesome_seedance_package(package)
    if plan.shots[0].intent != authored_prompt:
        raise RuntimeError("adapter did not preserve the authored prompt in canonical Shot.intent")
    evidence = NEW_ROOT / "evidence/awesome-seedance-adapter"
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / "mapping-receipt.json").write_text(
        json.dumps(plan.mapping_receipt.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n"
    )
    (evidence / "canonical-plan.json").write_text(
        json.dumps(
            {
                "package_provenance_sha256": plan.package.package_provenance_sha256,
                "shot_content_hash": plan.shots[0].content_hash,
                "authored_prompt_sha256": plan.mapping_receipt.authored_prompt_hashes[shot["shot_id"]],
                "authored_marker_order": plan.mapping_receipt.ordered_reference_mapping[shot["shot_id"]],
                "provider_marker_order": plan.mapping_receipt.provider_reference_mapping[shot["shot_id"]],
                "marker_to_registry_asset_id": plan.mapping_receipt.marker_to_registry_asset_id,
                "provider_registry_order": plan.mapping_receipt.provider_registry_order[shot["shot_id"]],
                "registry_asset_hashes": plan.mapping_receipt.registry_asset_hashes,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n"
    )
    loaded = load_production_project(NEW_ROOT / "project.yaml")
    return {
        "root": str(NEW_ROOT),
        "package_provenance": plan.package.package_provenance_sha256,
        "shot_hash": plan.shots[0].content_hash,
        "registry_revision": loaded.manifest.active_registry.revision_id,
        "budget": budget.content_hash,
    }


if __name__ == "__main__":
    print(json.dumps(build_fresh_root(), ensure_ascii=False))
