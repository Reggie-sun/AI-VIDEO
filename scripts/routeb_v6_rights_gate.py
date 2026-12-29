#!/usr/bin/env python3
"""Validate Route B v6 rights evidence links without contacting a Provider."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from ai_video.production.rights_ledger import RightsLedger


def canonical_hash(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def verify(repo_root: Path) -> dict:
    root = repo_root / "runs/city-clean-two-routeB-spatial-v6"
    ledger = json.loads((root / "rights-ledger.json").read_text(encoding="utf-8"))
    admission = json.loads((root / "asset-layer-admission.json").read_text(encoding="utf-8"))
    plate = json.loads((root / "plate-bindings.json").read_text(encoding="utf-8"))
    calibration = json.loads((root / "father-shoe-calibration.json").read_text(encoding="utf-8"))

    wrapper_expected_hash = canonical_hash(
        {k: v for k, v in ledger.items() if k != "content_hash"}
    )
    wrapper_hash_status = (
        "PASS" if ledger.get("content_hash") == wrapper_expected_hash else "FAIL"
    )
    ledger_payload = ledger.get("ledger", {})
    expected_hash = canonical_hash(
        {k: v for k, v in ledger_payload.items() if k != "content_hash"}
    )
    ledger_model = None
    try:
        ledger_model = RightsLedger.reopen(ledger_payload)
        ledger_model_status = "PASS"
    except ValueError:
        ledger_model_status = "FAIL"
    ledger_hash_status = (
        "PASS"
        if ledger_payload.get("content_hash") == expected_hash and ledger_model_status == "PASS"
        else "FAIL"
    )
    records = ledger_payload.get("records", [])
    rights_ids = {
        row.get("rights_record_id") for row in records if isinstance(row, dict)
    }
    record_shape_status = (
        "PASS"
        if len(rights_ids) == len(records)
        and all(
            row.get("rights_evidence_status")
            in {"MISSING", "NOT_EVALUATED", "CONFLICT", "PASS"}
            for row in records
        )
        else "FAIL"
    )

    links = []
    for row in admission.get("reference_bindings", []):
        links.append(
            {
                "asset_id": row.get("asset_id"),
                "rights_record_id": row.get("rights_record_id"),
                "rights_evidence_status": row.get("rights_evidence_status"),
                "asset_sha256": row.get("asset_sha256"),
            }
        )
    source_asset_ids = {
        "rb_01": "rb_01_open_grounded_crouch",
        "rb_03": "rb_03_shot1b_open_f24",
    }
    for key, row in plate.get("source_reference_bindings", {}).items():
        if key not in source_asset_ids or not isinstance(row, dict):
            continue
        links.append(
            {
                "asset_id": source_asset_ids[key],
                "rights_record_id": row.get("rights_record_id"),
                "rights_evidence_status": row.get("rights_evidence_status"),
                "asset_sha256": row.get("sha256"),
            }
        )
    provenance = plate.get("generation_provenance", {})
    links.append(
        {
            "asset_id": provenance.get("asset_id"),
            "rights_record_id": provenance.get("rights_record_id"),
            "rights_evidence_status": provenance.get("rights_evidence_status"),
            "asset_sha256": None,
        }
    )
    father_bbox = plate.get("father_shoe_bbox", {})
    links.append(
        {
            "asset_id": "father_shoe_calibration_proxy",
            "rights_record_id": father_bbox.get("rights_record_id"),
            "rights_evidence_status": father_bbox.get("rights_evidence_status"),
            "asset_sha256": (calibration.get("source") or {}).get("sha256"),
        }
    )
    for key, row in plate.get("generated_plate_outputs", {}).items():
        links.append(
            {
                "asset_id": key,
                "rights_record_id": row.get("rights_record_id"),
                "rights_evidence_status": row.get("rights_evidence_status"),
            "asset_sha256": row.get("sha256"),
            }
        )
    audio_policy = plate.get("audio_asset_policy", {})
    for role, record_id in audio_policy.get("rights_record_ids", {}).items():
        links.append(
            {
                "asset_id": f"audio:{role}",
                "rights_record_id": record_id,
                "rights_evidence_status": audio_policy.get("rights_evidence_status"),
                "asset_sha256": None,
            }
        )
    link_status = "FAIL"
    if links and ledger_model is not None:
        try:
            for item in links:
                record = ledger_model.validate_binding(
                    rights_record_id=item["rights_record_id"],
                    rights_evidence_status=item["rights_evidence_status"],
                    asset_sha256=item["asset_sha256"],
                )
                if record.asset_id != item["asset_id"]:
                    raise ValueError("rights binding asset_id does not match ledger")
            link_status = "PASS"
        except ValueError:
            link_status = "FAIL"
    missing_count = sum(row.get("rights_evidence_status") == "MISSING" for row in records)
    ledger_status = ledger_payload.get("rights_evidence_status")
    status_consistency = (
        "PASS" if ledger.get("rights_evidence_status") == ledger_status else "FAIL"
    )
    gate_consistency = (
        "PASS"
        if ledger.get("rights_gate") == ("BLOCKED" if ledger_status == "MISSING" else "PASS")
        else "FAIL"
    )
    result = {
        "schema_version": "routeB-v6-rights-gate/1",
        "candidate_id": "city-clean-two-routeB-spatial-v6",
        "authority": "offline_diagnostic_only",
        "provider_submission": "FORBIDDEN",
        "wrapper_hash_status": wrapper_hash_status,
        "ledger_hash_status": ledger_hash_status,
        "ledger_record_shape_status": record_shape_status,
        "binding_link_status": link_status,
        "wrapper_ledger_status_consistency": status_consistency,
        "wrapper_gate_consistency": gate_consistency,
        "rights_evidence_status": "MISSING" if missing_count else "PASS",
        "missing_record_count": missing_count,
        "rights_gate": "BLOCKED" if missing_count else "PASS",
        "links_checked": links,
        "provider_ready": "FORBIDDEN",
    }
    result["content_hash"] = canonical_hash(result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    result = verify(args.repo_root.resolve())
    out = args.repo_root.resolve() / "runs/city-clean-two-routeB-spatial-v6/rights-gate.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if all(
        result[key] == "PASS"
        for key in (
            "wrapper_hash_status",
            "ledger_hash_status",
            "ledger_record_shape_status",
            "binding_link_status",
            "wrapper_ledger_status_consistency",
            "wrapper_gate_consistency",
        )
    ) else 1


if __name__ == "__main__":
    raise SystemExit(main())
