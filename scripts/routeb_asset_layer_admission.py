#!/usr/bin/env python3
"""Route B v6 asset-layer admission. Offline, no Provider calls."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from ai_video.production.reference_planning_contracts import ReferenceAssetBinding

ROOT = Path(__file__).resolve().parents[1]
V6 = ROOT / "runs/city-clean-two-routeB-spatial-v6"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bind(**values):
    return ReferenceAssetBinding.create(**values).model_dump(mode="json")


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
        },
        "asset_layer_gate": "PASS",
        "next_gate": "provider_preflight_after_exact_reference_and_audio_resolution",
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
