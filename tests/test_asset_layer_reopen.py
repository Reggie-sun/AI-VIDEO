"""Sanitized Production bundles exercise the offline historical diagnostics."""
import json

import pytest

from ai_video.production.paths import (
    canonical_execution_stack_identity_path, canonical_p0_qualification_input_path,
)
from ai_video.production.shot_continuity_source_operator import _production_tree_hash
from scripts import asset_layer_reopen as pilot
from test_production_p0_qualification import _bundle


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    version = pilot._RAINY[0]
    root = tmp_path / "runs" / f"shot-continuity-rainy-station-p0-{version}" / "production"
    root.mkdir(parents=True)
    writer, loaded, m0, m1, policies, validation_set, inputs, receipt = _bundle(root)
    writer.record_p0_qualification_prepared(
        receipt, candidate_stacks=(m0, m1), policies=policies, validation_set=validation_set,
        qualification_inputs=inputs, expected_manifest_revision=loaded.manifest.manifest_revision,
        attempt_id="pilot-test")
    monkeypatch.setattr(pilot, "_ROOT", tmp_path)
    return root, version, receipt


def test_original_is_never_recovered_in_place_and_inventory_has_no_authority(prepared):
    root, version, receipt = prepared
    original = _production_tree_hash(root)
    row = pilot._rainy_station(version)
    assert _production_tree_hash(root) == original == row["tree_sha256"]
    assert row["before"] == row["after"] and row["read_unchanged"] and row["copy_unchanged"]
    assert row["source_unchanged"] and row["source_times_unchanged"]
    assert row["reader"] == row["prepared"] == row["recovery"] == "PASS"
    audit = row["evidence"]
    assert audit["checked"] == 1 + 1 + len(receipt.policy_hashes) + 2 + 5
    assert audit["verified"] == audit["checked"] and audit["issues"] == []
    assert audit["status"] == "PASS" and pilot._complete(row)
    for name in ("source_times_unchanged", "read_unchanged", "copy_unchanged", "source_unchanged"):
        assert not pilot._complete(dict(row, **{name: False}))
    for name in ("reader", "prepared", "recovery"):
        assert not pilot._complete(dict(row, **{name: "NOT_EVALUATED"}))
    assert not pilot._complete(dict(row, after=row["before"] + 1))


def test_inventory_reports_multiple_independent_defects_even_after_first_rejection(prepared):
    root, version, receipt = prepared
    stack = root / canonical_execution_stack_identity_path(receipt.candidate_stacks[0].execution_stack_hash)
    values = json.loads(stack.read_bytes())
    values.pop("materialization_status")
    stack.write_text(json.dumps(values, sort_keys=True, separators=(",", ":")) + "\n")
    missing = root / canonical_p0_qualification_input_path("rubric", receipt.rubric_hash)
    missing.unlink()
    original = _production_tree_hash(root)
    row = pilot._rainy_station(version)
    assert row["prepared"] != "PASS" and not pilot._complete(row)
    issues = row["evidence"]["issues"]
    assert {(i["kind"], i["reason"]) for i in issues} == {
        ("candidate_m0", "digest_mismatch"), ("rubric", "missing")}
    assert str(root) not in json.dumps(row)
    assert _production_tree_hash(root) == original == row["tree_sha256"]


def test_changed_prepared_pointer_stops_address_traversal(prepared):
    root, _, _ = prepared
    owner = pilot.ProductionStateCommitter(root)
    pointer = owner._read_manifest().active_p0_qualification_prepared
    receipt = root / pointer.path
    receipt.write_bytes(receipt.read_bytes() + b" ")
    audit = pilot._inspect_evidence(root, pointer)
    assert audit["status"] == "FAIL" and audit["checked"] == 1 and audit["verified"] == 0
    assert audit["issues"][0]["reason"] == "file_mismatch"
