from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from ai_video.production.awesome_seedance_adapter import (
    AwesomeSeedanceAdapterError,
    compile_awesome_seedance_package,
    verify_pinned_awesome_seedance_source,
)


def _write_package(root: Path, *, prompt: str = "[Image1] walk", **overrides: object) -> Path:
    (root / "assets").mkdir(parents=True, exist_ok=True)
    payload = b"exact-reference-bytes"
    (root / "assets" / "Image1.bin").write_bytes(payload)
    package = {
        "schema_version": "awesome-seedance-package/1",
        "brief": {
            "concept": "A person walks",
            "subject": "A person",
            "objective": "Show one walk",
            "audience": "viewer",
            "duration_seconds": 5,
            "ratio": "16:9",
            "look": "neutral daylight",
        },
        "reference_map": [
            {
                "stable_id": "Image1",
                "source": "user-owned",
                "rights": "owned",
                "role": "identity",
                "controls": ["identity"],
                "must_not_control": ["motion"],
                "position": 0,
                "path": "assets/Image1.bin",
                "sha256": hashlib.sha256(payload).hexdigest(),
            }
        ],
        "shot_plan": [
            {
                "shot_id": "shot-1",
                "scene_id": "scene-1",
                "storyboard_beat_id": "beat-1",
                "start_seconds": 0,
                "end_seconds": 5,
                "action": "walk",
                "camera": "wide locked-off",
                "audio": "silent",
                "entry_state": "outside",
                "exit_state": "inside",
                "references": ["Image1"],
                "prompt": prompt,
            }
        ],
        "deliverables": {"video_prompt": True},
        "qa_intent": {"checks": [{"dimension": "audio", "status": "NOT_EVALUATED"}]},
    }
    package.update(overrides)
    (root / "package.json").write_text(json.dumps(package, ensure_ascii=False), encoding="utf-8")
    return root


def test_pinned_source_verifies_manifest_hashes_and_mit_license() -> None:
    pin = verify_pinned_awesome_seedance_source()
    assert pin.repository == "https://github.com/LearnPrompt/awesome-seedance"
    assert pin.commit == "67df3707a4f25f860088790fb0a74d8f99a50cbb"
    assert pin.license == "MIT"
    assert set(pin.file_hashes) == {
        "UPSTREAM.md",
        "LICENSE",
        "references/editable-template.md",
        "references/deliverables.md",
        "references/provider-capabilities.md",
        "references/qa-rubric.md",
    }


def test_adapter_projects_canonical_owners_and_preserves_hashes(tmp_path: Path) -> None:
    plan = compile_awesome_seedance_package(_write_package(tmp_path))

    assert plan.brief.title == "A person walks"
    assert plan.storyboard.beats[0].shot_ids == ("shot-1",)
    assert plan.shots[0].shot_id == "shot-1"
    assert plan.reference_planning["shot-1"].provider_marker_order == ("Image1",)
    assert plan.reference_planning["shot-1"].selections[0].binding.rights_evidence_status == "NOT_EVALUATED"
    assert plan.generation_intents["shot-1"].reference_planning == plan.reference_planning["shot-1"]
    assert plan.generation_intents["shot-1"].subject_action.progression == "walk"
    assert plan.registry_bindings[0].exact_bytes_sha256 == plan.mapping_receipt.registry_asset_hashes["Image1"]
    assert plan.mapping_receipt.authored_prompt_hashes["shot-1"] == hashlib.sha256(
        b"[Image1] walk"
    ).hexdigest()
    assert plan.mapping_receipt.package_provenance_sha256 == plan.package.package_provenance_sha256
    assert plan.provider_bound_video_request is None


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"schema_version": "wrong"}, "schema_version"),
        ({"reference_map": [{"stable_id": "Image1"}]}, "reference"),
        ({"shot_plan": [{"shot_id": "shot-1", "start": 0, "end": 5, "action": "walk", "audio": "silent", "entry_state": "a", "exit_state": "b", "references": ["Image1"], "prompt": "[Image1] walk"}]}, "camera"),
    ],
)
def test_malformed_package_fails_closed(tmp_path: Path, changes: dict[str, object], message: str) -> None:
    with pytest.raises(AwesomeSeedanceAdapterError, match=message):
        compile_awesome_seedance_package(_write_package(tmp_path, **changes))


def test_reference_hash_and_prompt_marker_order_fail_closed(tmp_path: Path) -> None:
    package = _write_package(tmp_path)
    data = json.loads((package / "package.json").read_text(encoding="utf-8"))
    data["reference_map"][0]["sha256"] = "0" * 64
    (package / "package.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(AwesomeSeedanceAdapterError, match="hash mismatch"):
        compile_awesome_seedance_package(package)

    package = tmp_path / "markers"
    _write_package(package, prompt="[Other] [Image1] walk")
    with pytest.raises(AwesomeSeedanceAdapterError, match="marker order"):
        compile_awesome_seedance_package(package)

    package = tmp_path / "missing-markers"
    _write_package(package, prompt="The courier walks without a reference token.")
    with pytest.raises(AwesomeSeedanceAdapterError, match="missing required reference markers"):
        compile_awesome_seedance_package(package)


def test_marker_ids_can_map_to_distinct_registry_ids_and_provider_order(tmp_path: Path) -> None:
    package = _write_package(tmp_path, reference_map=[{
        "stable_id": "image:0", "registry_asset_id": "asset-bowed",
        "source": "user-owned", "rights": "owned", "role": "identity",
        "controls": ["identity"], "must_not_control": ["motion"],
        "position": 0, "path": "assets/Image1.bin",
        "sha256": hashlib.sha256(b"exact-reference-bytes").hexdigest(),
    }], shot_plan=[{
        "shot_id": "shot-1", "scene_id": "scene-1", "storyboard_beat_id": "beat-1",
        "start_seconds": 0, "end_seconds": 5, "action": "walk", "camera": "wide",
        "audio": "silent", "entry_state": "outside", "exit_state": "inside",
        "references": ["image:0"], "provider_reference_ids": ["image:0"],
        "prompt": "[image:0] walk",
    }])
    plan = compile_awesome_seedance_package(package)
    assert plan.registry_bindings[0].registry_asset_id == "asset-bowed"
    assert plan.reference_planning["shot-1"].selections[0].asset_id == "asset-bowed"
    assert plan.mapping_receipt.registry_asset_hashes == {
        "asset-bowed": hashlib.sha256(b"exact-reference-bytes").hexdigest()
    }


def test_provider_marker_order_is_explicitly_distinct_from_authored_order(tmp_path: Path) -> None:
    package = _write_package(tmp_path)
    data = json.loads((package / "package.json").read_text(encoding="utf-8"))
    data["reference_map"][0]["stable_id"] = "image:0"
    data["reference_map"][0]["registry_asset_id"] = "asset-zero"
    data["reference_map"].append({**data["reference_map"][0], "stable_id": "image:1", "registry_asset_id": "asset-one", "position": 1})
    data["shot_plan"][0]["references"] = ["image:0", "image:1"]
    data["shot_plan"][0]["provider_reference_ids"] = ["image:1", "image:0"]
    data["shot_plan"][0]["prompt"] = "[image:0] [image:1] walk"
    (package / "package.json").write_text(json.dumps(data), encoding="utf-8")
    plan = compile_awesome_seedance_package(package)
    assert plan.reference_planning["shot-1"].provider_marker_order == ("image:1", "image:0")
    assert plan.mapping_receipt.ordered_reference_mapping["shot-1"] == ("image:0", "image:1")
    assert plan.mapping_receipt.provider_reference_mapping["shot-1"] == ("image:1", "image:0")


def test_runtime_files_symlinks_and_unsupported_fields_are_rejected(tmp_path: Path) -> None:
    package = _write_package(tmp_path)
    (package / "scripts.py").write_text("raise SystemExit", encoding="utf-8")
    with pytest.raises(AwesomeSeedanceAdapterError, match="forbidden runtime"):
        compile_awesome_seedance_package(package)

    package = tmp_path / "unsupported"
    _write_package(package, unsupported_field=True)
    with pytest.raises(AwesomeSeedanceAdapterError, match="unsupported fields"):
        compile_awesome_seedance_package(package)

    package = tmp_path / "nested-unsupported"
    _write_package(package, brief={"concept": "x", "objective": "y", "unsupported": True})
    with pytest.raises(AwesomeSeedanceAdapterError, match="brief contains unsupported"):
        compile_awesome_seedance_package(package)
