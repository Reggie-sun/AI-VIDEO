import hashlib
import json

from scripts.asset_layer_handoff_gate import validate_handoff


def _manifest(tmp_path):
    files = []
    for index in range(14):
        path = tmp_path / f"image-{index}.png"
        path.write_bytes(f"image-{index}".encode())
        files.append({
            "index": index + 1,
            "path": path.name,
            "target": "subject",
            "asset_id": f"img-{index + 1}",
            "asset_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "faces": ["front"],
            "confidence": 0.9,
        })
    return {
        "schema_version": "asset-layer-director-handoff/1",
        "handoff_status": "READY_FOR_DIRECTOR_LAYER_WITH_EXPLICIT_EXCLUSIONS",
        "full_asset_layer_status": "NOT_FULLY_CLOSED",
        "historical_qualifications": {
            "eligible": [
                {"version": f"v{i}", "status": "RECOVERABLE", "tree_sha256": f"{i + 1}" * 64}
                for i in range(3)
            ],
            "excluded": [
                {"version": f"v{i}", "status": "BLOCKED", "reason": "blocked"}
                for i in range(6)
            ],
        },
        "images": {
            "eligible": files,
            "excluded": [
                {"index": 20 + i, "path": f"excluded-{i}.png", "status": "UNUSABLE", "reason_code": "NO_USABLE_VIEW_EVIDENCE"}
                for i in range(5)
            ],
        },
    }


def test_handoff_gate_accepts_pinned_eligible_subset(tmp_path):
    manifest = tmp_path / "handoff.json"
    manifest.write_text(json.dumps(_manifest(tmp_path)), encoding="utf-8")
    references = tmp_path / "references.json"
    references.write_text(json.dumps([{
        "asset_id": "img-1",
        "asset_sha256": json.loads(manifest.read_text())["images"]["eligible"][0]["asset_sha256"],
    }]), encoding="utf-8")
    result = validate_handoff(manifest, media_root=tmp_path, references_path=references)
    assert result["status"] == "PASS"
    assert result["eligible_image_count"] == 14


def test_handoff_gate_rejects_excluded_reference_and_sha_drift(tmp_path):
    payload = _manifest(tmp_path)
    manifest = tmp_path / "handoff.json"
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    payload["images"]["eligible"][0]["asset_sha256"] = "0" * 64
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    references = tmp_path / "references.json"
    references.write_text(json.dumps([{"path": "excluded-0.png"}]), encoding="utf-8")
    result = validate_handoff(manifest, media_root=tmp_path, references_path=references)
    assert result["status"] == "FAIL"
    assert "image_eligible:img-1:sha_mismatch" in result["blockers"]
    assert "reference:0:excluded_asset" in result["blockers"]


def test_handoff_gate_preserves_not_evaluated_exclusion_state(tmp_path):
    payload = _manifest(tmp_path)
    payload["images"]["excluded"][0]["status"] = "NOT_EVALUATED"
    manifest = tmp_path / "handoff.json"
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    result = validate_handoff(manifest, media_root=tmp_path)
    assert result["status"] == "PASS"


def test_handoff_gate_rejects_unusable_and_not_evaluated_references(tmp_path):
    payload = _manifest(tmp_path)
    payload["images"]["excluded"][0]["status"] = "NOT_EVALUATED"
    manifest = tmp_path / "handoff.json"
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    references = tmp_path / "references.json"
    references.write_text(json.dumps([
        {"kind": "image", "path": "excluded-0.png"},
        {"kind": "image", "path": "excluded-1.png"},
    ]), encoding="utf-8")
    result = validate_handoff(manifest, media_root=tmp_path, references_path=references)
    assert result["status"] == "FAIL"
    assert "reference:0:excluded_asset" in result["blockers"]
    assert "reference:1:excluded_asset" in result["blockers"]


def test_handoff_gate_rejects_blocked_and_unknown_historical_references(tmp_path):
    payload = _manifest(tmp_path)
    manifest = tmp_path / "handoff.json"
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    references = tmp_path / "references.json"
    references.write_text(json.dumps([
        {"kind": "historical", "version": "v9", "tree_sha256": "1" * 64},
        {"kind": "historical", "version": "v1", "tree_sha256": "1" * 64},
    ]), encoding="utf-8")
    result = validate_handoff(manifest, media_root=tmp_path, references_path=references)
    assert result["status"] == "FAIL"
    assert "reference:0:historical_not_eligible" in result["blockers"]
    assert "reference:1:excluded_historical" in result["blockers"]


def test_handoff_gate_rejects_path_escape_and_symlink_escape(tmp_path):
    payload = _manifest(tmp_path)
    payload["images"]["eligible"][0]["path"] = "../outside.png"
    manifest = tmp_path / "handoff.json"
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    result = validate_handoff(manifest, media_root=tmp_path)
    assert result["status"] == "FAIL"
    assert "image_eligible:img-1:identity_invalid" in result["blockers"]

    outside = tmp_path.parent / "outside.png"
    outside.write_bytes(b"outside")
    link = tmp_path / "escape.png"
    link.symlink_to(outside)
    payload = _manifest(tmp_path)
    payload["images"]["eligible"][0]["path"] = link.name
    payload["images"]["eligible"][0]["asset_sha256"] = hashlib.sha256(outside.read_bytes()).hexdigest()
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    result = validate_handoff(manifest, media_root=tmp_path)
    assert result["status"] == "FAIL"
    assert "image_eligible:img-1:file_missing" in result["blockers"]
