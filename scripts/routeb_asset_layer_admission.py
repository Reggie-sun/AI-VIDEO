#!/usr/bin/env python3
"""Route B v6 asset-layer admission. Offline, no Provider calls."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from ai_video.production.reference_planning_contracts import ReferenceAssetBinding
from ai_video.production.rights_ledger import RightsLedger, RightsRecord

ROOT = Path(__file__).resolve().parents[1]
V6 = ROOT / "runs/city-clean-two-routeB-spatial-v6"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bind(**values):
    return ReferenceAssetBinding.create(**values).model_dump(mode="json")


def rights_record(
    *,
    rights_record_id: str,
    asset_id: str,
    asset_sha256: str | None,
    source_path: str | None,
    origin_type: str,
    missing_fields: tuple[str, ...],
    allowed_scope: tuple[str, ...] = (),
    lineage_parent_sha256: str | None = None,
    evidence_references: tuple[str, ...] = (),
) -> dict:
    return RightsRecord.create(
        rights_record_id=rights_record_id,
        asset_id=asset_id,
        asset_sha256=asset_sha256,
        origin_type=origin_type,
        source_reference=source_path,
        lineage_parent_sha256=lineage_parent_sha256,
        evidence_references=evidence_references,
        allowed_scope=allowed_scope,
        missing_evidence=missing_fields,
        rights_evidence_status="MISSING",
    ).model_dump(mode="json")


def build_rights_ledger(plate: dict, calibration: dict) -> dict:
    refs = plate["source_reference_bindings"]
    outputs = plate["generated_plate_outputs"]
    records = [
        rights_record(
            rights_record_id="rights-rb01-open-v6",
            asset_id="rb_01_open_grounded_crouch",
            asset_sha256=refs["rb_01"]["sha256"],
            source_path=refs["rb_01"]["path"],
            origin_type="unknown",
            missing_fields=("source_origin", "rightsholder", "license", "consent_release"),
            allowed_scope=("offline_reference_review",),
            evidence_references=(
                "runs/city-clean-two-routeB-spatial-v6/plate-bindings.json#source_reference_bindings.rb_01",
                "runs/city-clean-two-routeB-spatial-v6/asset-layer-admission.json#reference_bindings.rb_01",
            ),
        ),
        rights_record(
            rights_record_id="rights-rb03-open-v6",
            asset_id="rb_03_shot1b_open_f24",
            asset_sha256=refs["rb_03"]["sha256"],
            source_path=refs["rb_03"]["path"],
            origin_type="unknown",
            missing_fields=("source_origin", "rightsholder", "license", "consent_release"),
            allowed_scope=("offline_reference_review",),
            evidence_references=(
                "runs/city-clean-two-routeB-spatial-v6/plate-bindings.json#source_reference_bindings.rb_03",
                "runs/city-clean-two-routeB-spatial-v6/asset-layer-admission.json#reference_bindings.rb_03",
            ),
        ),
        rights_record(
            rights_record_id="rights-plate-opening-v6",
            asset_id="true_scale_opening_plate",
            asset_sha256=outputs["true_scale_opening_plate"]["sha256"],
            source_path=outputs["true_scale_opening_plate"]["path"],
            origin_type="ai_edited",
            missing_fields=("input_rights", "tool_terms", "job_receipt", "distribution_scope"),
            allowed_scope=("offline_reference_review",),
            evidence_references=(
                "runs/city-clean-two-routeB-spatial-v6/plate-bindings.json#generated_plate_outputs.true_scale_opening_plate",
                "runs/city-clean-two-routeB-spatial-v6/plate-bindings.json#generation_provenance",
                "runs/city-clean-two-routeB-spatial-v6/true-scale-plate-admission.json",
            ),
            lineage_parent_sha256=refs["rb_01"]["sha256"],
        ),
        rights_record(
            rights_record_id="rights-plate-closing-v6",
            asset_id="true_scale_closing_plate",
            asset_sha256=outputs["true_scale_closing_plate"]["sha256"],
            source_path=outputs["true_scale_closing_plate"]["path"],
            origin_type="ai_edited",
            missing_fields=("input_rights", "tool_terms", "job_receipt", "distribution_scope"),
            allowed_scope=("offline_reference_review",),
            evidence_references=(
                "runs/city-clean-two-routeB-spatial-v6/plate-bindings.json#generated_plate_outputs.true_scale_closing_plate",
                "runs/city-clean-two-routeB-spatial-v6/plate-bindings.json#generation_provenance",
                "runs/city-clean-two-routeB-spatial-v6/true-scale-plate-admission.json",
            ),
            lineage_parent_sha256=outputs["true_scale_opening_plate"]["sha256"],
        ),
        rights_record(
            rights_record_id="rights-plate-generation-v6",
            asset_id="plate_generation_provenance",
            asset_sha256=None,
            source_path="runs/city-clean-two-routeB-spatial-v6/plate-bindings.json#generation_provenance",
            origin_type="ai_edited",
            missing_fields=("input_rights", "tool_terms", "job_receipt", "distribution_scope"),
            allowed_scope=("offline_reference_review",),
            evidence_references=(
                "runs/city-clean-two-routeB-spatial-v6/plate-bindings.json#generation_provenance",
                "runs/city-clean-two-routeB-spatial-v6/true-scale-plate-admission.json",
            ),
        ),
        rights_record(
            rights_record_id="rights-father-shoe-proxy-v6",
            asset_id="father_shoe_calibration_proxy",
            asset_sha256=(calibration.get("source") or {}).get("sha256"),
            source_path=(calibration.get("source") or {}).get("path"),
            origin_type="unknown",
            missing_fields=("source_origin", "rightsholder", "license", "distribution_scope"),
            allowed_scope=("offline_geometry_diagnostic",),
            evidence_references=(
                "runs/city-clean-two-routeB-spatial-v6/father-shoe-calibration.json",
                "runs/city-clean-two-routeB-spatial-v6/plate-bindings.json#father_shoe_bbox",
            ),
        ),
    ]
    for role in ("rain_bed", "slipper_contact", "footsteps"):
        records.append(
            rights_record(
                rights_record_id=f"rights-audio-{role.replace('_', '-')}-v6",
                asset_id=f"audio:{role}",
                asset_sha256=None,
                source_path=None,
                origin_type="unknown",
                missing_fields=("role_attribution", "source_origin", "license", "terms_snapshot"),
                allowed_scope=("offline_audio_planning",),
                evidence_references=(
                    "runs/city-clean-two-routeB-spatial-v5/assembled/assets/shot1-routeB-native-48k.wav#sha256=199021d8d0c1e79827d5644bfb5b0cfb286d37936085729176af6fac37c517f7",
                    "runs/city-clean-two-routeB-spatial-v5/assembled/assets/shot1b-native-48k.wav#sha256=6a135524d6808f166ce97cae4a164f24c5718649563fe00d61b9022a8b18756f",
                    "runs/city-clean-two-routeB-spatial-v5/assembled/resolved-timeline.json#audio_spans",
                ),
            )
        )
    ledger_model = RightsLedger.create([RightsRecord.model_validate(record) for record in records])
    body = {
        "schema_version": "routeB-v6-rights-ledger/2",
        "candidate_id": "city-clean-two-routeB-spatial-v6",
        "authority": "offline_diagnostic_only",
        "provider_submission": "FORBIDDEN",
        "ledger": ledger_model.model_dump(mode="json"),
        "rights_evidence_status": ledger_model.rights_evidence_status.value,
        "rights_gate": "BLOCKED",
    }
    body["content_hash"] = hashlib.sha256(
        json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return body


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=ROOT)
    args = parser.parse_args()
    root = args.repo_root.resolve()
    v6 = root / "runs/city-clean-two-routeB-spatial-v6"
    plate = json.loads((v6 / "plate-bindings.json").read_text())
    plate_gate = json.loads((v6 / "true-scale-plate-admission.json").read_text())
    calibration = json.loads((v6 / "father-shoe-calibration.json").read_text())
    refs = plate["source_reference_bindings"]
    outputs = plate["generated_plate_outputs"]
    prov = plate["generation_provenance"]
    rb01 = refs["rb_01"]
    rb03 = refs["rb_03"]
    open_out = outputs["true_scale_opening_plate"]
    close_out = outputs["true_scale_closing_plate"]
    ledger = build_rights_ledger(plate, calibration)
    ledger_path = v6 / "rights-ledger.json"
    ledger_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n")
    rights_by_asset = {
        record["asset_id"]: record for record in ledger["ledger"]["records"]
    }
    rights_by_id = {
        record["rights_record_id"]: record for record in ledger["ledger"]["records"]
    }
    plate["source_reference_bindings"]["rb_01"].update(
        rights_record_id=rights_by_asset["rb_01_open_grounded_crouch"]["rights_record_id"],
        rights_evidence_status=rights_by_asset["rb_01_open_grounded_crouch"]["rights_evidence_status"],
    )
    plate["source_reference_bindings"]["rb_03"].update(
        rights_record_id=rights_by_asset["rb_03_shot1b_open_f24"]["rights_record_id"],
        rights_evidence_status=rights_by_asset["rb_03_shot1b_open_f24"]["rights_evidence_status"],
    )
    plate["generation_provenance"].update(
        asset_id="plate_generation_provenance",
        rights_record_id="rights-plate-generation-v6",
        rights_evidence_status=rights_by_id["rights-plate-generation-v6"]["rights_evidence_status"],
    )
    for asset_name in ("true_scale_opening_plate", "true_scale_closing_plate"):
        plate["generated_plate_outputs"][asset_name].update(
            rights_record_id=rights_by_asset[asset_name]["rights_record_id"],
            rights_evidence_status=rights_by_asset[asset_name]["rights_evidence_status"],
        )
    plate["father_shoe_bbox"].update(
        rights_record_id="rights-father-shoe-proxy-v6",
        rights_evidence_status=rights_by_asset["father_shoe_calibration_proxy"]["rights_evidence_status"],
    )
    plate["rights_ledger_path"] = str(ledger_path.relative_to(root))
    plate["rights_ledger_content_hash"] = ledger["ledger"]["content_hash"]
    plate["rights_evidence_status"] = ledger["rights_evidence_status"]
    plate["rights_gate"] = ledger["rights_gate"]
    plate["audio_asset_policy"] = {
        "roles": ["rain_bed", "slipper_contact", "footsteps"],
        "rights_record_ids": {
            role: rights_by_asset[f"audio:{role}"]["rights_record_id"]
            for role in ("rain_bed", "slipper_contact", "footsteps")
        },
        "rights_evidence_status": ledger["rights_evidence_status"],
        "actual_audio_asset_status": "NOT_EVALUATED",
    }
    (v6 / "plate-bindings.json").write_text(
        json.dumps(plate, ensure_ascii=False, indent=2) + "\n"
    )
    bindings = []
    bindings.append(
        bind(
            asset_id="rb_01_open_grounded_crouch",
            asset_sha256=rb01["sha256"],
            role="temporal_keyframe",
            source_path=rb01["path"],
            source_sha=rb01["sha256"],
            native_role="first_frame",
            allowed_properties=(
                "doorway_geometry",
                "grounded_elder",
                "slipper_identity",
                "opening_state",
            ),
            forbidden_properties=("camera_reframe", "new_objects", "scale_change"),
            transfers=("doorway_geometry", "slipper_identity", "grounded_support"),
            must_not_transfer=("oversized_close_crop", "new_person"),
            rights_record_id=rights_by_asset["rb_01_open_grounded_crouch"]["rights_record_id"],
            rights_evidence_status=rights_by_asset["rb_01_open_grounded_crouch"]["rights_evidence_status"],
        )
    )
    bindings.append(
        bind(
            asset_id="true_scale_opening_plate",
            asset_sha256=open_out["sha256"],
            role="temporal_keyframe",
            source_path=prov["opening_source"],
            source_sha=prov["opening_source_sha256"],
            lineage_parent_sha=rb01["sha256"],
            native_role="first_frame",
            allowed_properties=(
                "doorway_geometry",
                "grounded_elder",
                "father_shoe_anchor",
                "slipper_scale",
            ),
            forbidden_properties=("rb_02_close_crop", "camera_reframe", "new_objects"),
            transfers=("slipper_scale", "father_shoe_anchor", "opening_state"),
            must_not_transfer=("rb_02", "oversized_close_crop"),
            rights_record_id=rights_by_asset["true_scale_opening_plate"]["rights_record_id"],
            rights_evidence_status=rights_by_asset["true_scale_opening_plate"]["rights_evidence_status"],
        )
    )
    bindings.append(
        bind(
            asset_id="true_scale_closing_plate",
            asset_sha256=close_out["sha256"],
            role="temporal_keyframe",
            source_path=prov["closing_source"],
            source_sha=prov["closing_source_sha256"],
            lineage_parent_sha=open_out["sha256"],
            native_role="last_frame",
            allowed_properties=("doorway_geometry", "slipper_scale", "settled_state"),
            forbidden_properties=(
                "elderly_man",
                "father_shoe_anchor",
                "camera_reframe",
                "rb_02_close_crop",
            ),
            transfers=("doorway_geometry", "slipper_scale", "settled_state"),
            must_not_transfer=("person", "rb_02", "oversized_close_crop"),
            rights_record_id=rights_by_asset["true_scale_closing_plate"]["rights_record_id"],
            rights_evidence_status=rights_by_asset["true_scale_closing_plate"]["rights_evidence_status"],
        )
    )
    bindings.append(
        bind(
            asset_id="rb_03_shot1b_open_f24",
            asset_sha256=rb03["sha256"],
            role="composition",
            source_path=rb03["path"],
            source_sha=rb03["sha256"],
            native_role="reference",
            allowed_properties=(
                "doorway_geometry",
                "shot1b_scale_authority",
                "daughter_opening_state",
            ),
            forbidden_properties=("father_identity", "rb_02_close_crop", "new_objects"),
            transfers=("doorway_geometry", "scale_authority"),
            must_not_transfer=("father_identity", "oversized_close_crop"),
            rights_record_id=rights_by_asset["rb_03_shot1b_open_f24"]["rights_record_id"],
            rights_evidence_status=rights_by_asset["rb_03_shot1b_open_f24"]["rights_evidence_status"],
        )
    )
    binding_hashes = [b["content_hash"] for b in bindings]
    excluded = "rb_02_close_settled_alone"
    excluded_sha = "fb15639bc06ffa7cc27c27b72269a49fabeb398d07b778586a16d99954c98a4c"
    result = {
        "schema_version": "routeB-v6-asset-layer-admission/1",
        "candidate_id": "city-clean-two-routeB-spatial-v6",
        "authority": "offline_diagnostic_only",
        "provider_submission": "FORBIDDEN",
        "reference_binding_status": "PASS",
        "binding_content_hashes": binding_hashes,
        "rights_ledger_path": str(ledger_path.relative_to(root)),
        "rights_ledger_schema_version": ledger["ledger"]["schema_version"],
        "rights_ledger_content_hash": ledger["ledger"]["content_hash"],
        "rights_evidence_status": ledger["rights_evidence_status"],
        "rights_gate": ledger["rights_gate"],
        "reference_bindings": bindings,
        "excluded_reference": {
            "id": excluded,
            "sha256": excluded_sha,
            "selected": False,
            "read": False,
            "status": "PASS",
        },
        "metric_evidence": {
            "plate_gate_verdict": plate_gate["verdict"],
            "cross_frame_bbox_gate": plate_gate["cross_frame_bbox_gate"],
            "father_shoe_calibration_status": calibration["status"],
            "father_shoe_calibration_content_hash": calibration["content_hash"],
            "physical_metric_scale_gate": plate_gate["physical_metric_scale_gate"],
        },
        "sound_asset_policy": {
            "dialogue_mode": "none",
            "voice_delivery_profile": "NOT_APPLICABLE",
            "native_sound_required": True,
            "ambience_and_mechanical_roles": (
                "rain_bed",
                "slipper_contact",
                "footsteps",
            ),
            "binding_status": "PASS",
            "actual_audio_asset_status": "NOT_EVALUATED",
            "rights_record_ids": {
                role: rights_by_asset[f"audio:{role}"]["rights_record_id"]
                for role in ("rain_bed", "slipper_contact", "footsteps")
            },
            "rights_bindings": {
                role: {
                    "rights_record_id": rights_by_asset[f"audio:{role}"]["rights_record_id"],
                    "rights_evidence_status": rights_by_asset[f"audio:{role}"]["rights_evidence_status"],
                }
                for role in ("rain_bed", "slipper_contact", "footsteps")
            },
            "rights_evidence_status": "MISSING",
        },
        "asset_layer_gate": "PASS",
        "offline_gate_verdict": "BLOCKED_RIGHTS_EVIDENCE",
        "next_gate": "resolve_rights_evidence_before_provider_preflight",
        "provider_ready": "FORBIDDEN",
    }
    body = dict(result)
    result["content_hash"] = hashlib.sha256(
        json.dumps(
            body, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()
    out = v6 / "asset-layer-admission.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(
        json.dumps(
            {
                "asset_layer_gate": result["asset_layer_gate"],
                "reference_binding_status": result["reference_binding_status"],
                "sound_asset_policy": result["sound_asset_policy"],
                "provider_submission": result["provider_submission"],
                "content_hash": result["content_hash"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
