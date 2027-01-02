"""L0/L1 tests for the full pinned awesome-seedance compatibility layer."""

from pathlib import Path

import pytest

from ai_video.production.awesome_seedance_compat import (
    build_case_catalog,
    build_skill_catalog,
    project_upstream_plan,
    require_case_media_rights,
    run_upstream_validate_plan,
    validate_plan_compat,
)
from ai_video.production.awesome_seedance_full_repo import (
    PINNED_COMMIT,
    build_full_repository_inventory,
    verify_full_repository_inventory,
)


ROOT = Path(__file__).resolve().parents[1]
PINNED_ROOT = ROOT / "third_party/awesome-seedance" / PINNED_COMMIT


def test_full_pinned_inventory_has_exact_tree_and_dispositions():
    inventory = build_full_repository_inventory(PINNED_ROOT)
    assert inventory.commit == PINNED_COMMIT
    assert len(inventory.files) == 197
    assert inventory.inventory_sha256 == "ac0766e83ae53c2ef1598b0294b095e2778fcfd9f1d167f199682ac7e982a322"
    assert any(item.disposition == "compatibility_wrapper" for item in inventory.files)
    assert any(item.disposition == "catalog_only" and item.rights_status == "NOT_EVALUATED" for item in inventory.files)
    assert all(item.sha256 and len(item.sha256) == 64 for item in inventory.files)


def test_full_inventory_reopens_exact_bytes():
    inventory = verify_full_repository_inventory(
        PINNED_ROOT, ROOT / "third_party/awesome-seedance/FULL_INVENTORY-67df3707a4f25f860088790fb0a74d8f99a50cbb.json"
    )
    assert inventory.inventory_sha256 == "ac0766e83ae53c2ef1598b0294b095e2778fcfd9f1d167f199682ac7e982a322"


def test_full_source_manifest_matches_inventory_membership_and_hash():
    import json

    manifest = json.loads((ROOT / "third_party/awesome-seedance/FULL_SOURCE-67df3707a4f25f860088790fb0a74d8f99a50cbb.json").read_text())
    inventory = build_full_repository_inventory(PINNED_ROOT)
    assert manifest["commit"] == PINNED_COMMIT
    assert manifest["inventory_sha256"] == inventory.inventory_sha256
    assert {item["path"] for item in manifest["files"]} == {item.path for item in inventory.files}


def test_upstream_plan_compat_matches_valid_and_invalid_contracts():
    valid = {
        "duration_seconds": 4,
        "references": [{"id": "Image1"}],
        "shots": [{
            "id": 1, "start": 0, "end": 4,
            "action": "walk", "camera": "wide", "audio": "steps",
            "entry_state": "outside", "exit_state": "door", "references": ["Image1"],
        }],
    }
    assert validate_plan_compat(valid).passed
    invalid = dict(valid)
    invalid["shots"] = [dict(valid["shots"][0], start=1)]
    diagnostic = validate_plan_compat(invalid)
    assert not diagnostic.passed
    assert any("contiguous" in item for item in diagnostic.errors)


def test_upstream_numeric_plan_projects_to_canonical_string_shots():
    rows = project_upstream_plan({
        "duration_seconds": 4,
        "references": [{"id": "Image1"}],
        "shots": [{
            "id": 1, "start": 0, "end": 4,
            "action": "walk", "camera": "wide", "audio": "steps",
            "entry_state": "outside", "exit_state": "door", "references": ["Image1"],
        }],
    })
    assert rows[0]["shot_id"] == "upstream-shot-1"
    assert rows[0]["source_numeric_id"] == 1
    assert rows[0]["start_seconds"] == 0


def test_upstream_validate_plan_runs_in_isolated_compatibility_lane():
    plan = {
        "duration_seconds": 4,
        "references": [{"id": "Image1"}],
        "shots": [{
            "id": 1, "start": 0, "end": 4,
            "action": "walk", "camera": "wide", "audio": "steps",
            "entry_state": "outside", "exit_state": "door", "references": ["Image1"],
        }],
    }
    diagnostic = run_upstream_validate_plan(plan, repository_root=PINNED_ROOT)
    assert diagnostic.passed
    assert diagnostic.source == "upstream_isolated"
    assert diagnostic.upstream_returncode == 0


def test_case_catalog_is_rights_blocked_and_never_production_selectable():
    catalog = build_case_catalog(PINNED_ROOT)
    assert catalog
    assert all(item["rights_status"] == "NOT_EVALUATED" for item in catalog)
    assert all(item["production_selectable"] is False for item in catalog)
    with pytest.raises(PermissionError):
        require_case_media_rights(catalog[0])


def test_full_skill_catalog_indexes_all_upstream_methods_without_runtime_ownership():
    catalog = build_skill_catalog(PINNED_ROOT)
    assert len(catalog) == 36
    assert any(item["skill_id"] == "seedance-production-workflow" for item in catalog)
    assert all(item["support_status"] == "COMPATIBILITY_ONLY" for item in catalog)
    assert all(item["execution_owner"] == "open-video canonical adapter" for item in catalog)


def test_missing_upstream_plan_script_fails_closed(tmp_path):
    diagnostic = run_upstream_validate_plan({}, repository_root=tmp_path)
    assert not diagnostic.passed
    assert "missing" in diagnostic.errors[0]
