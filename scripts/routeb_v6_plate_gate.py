#!/usr/bin/env python3
"""Verify Route B v6 true-scale opening/closing plates offline only."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_hash(value: object) -> str:
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def verify(repo_root: Path) -> dict:
    root = repo_root / "runs/city-clean-two-routeB-spatial-v6"
    bindings = json.loads((root / "plate-bindings.json").read_text())
    measurements = json.loads((root / "plate-measurements.json").read_text())
    source_refs = bindings.get("source_reference_bindings", bindings.get("sources", {}))
    # Only compare source hashes already sealed in bindings. Do not open rb_02.
    source_identity = {
        "rb_01": (source_refs.get("rb_01", {}) or {}).get("sha256") or source_refs.get("rb_01_sha256"),
        "rb_03": (source_refs.get("rb_03", {}) or {}).get("sha256") or source_refs.get("rb_03_sha256"),
    }
    outputs = bindings.get("generated_plate_outputs", {})
    output_checks = {}
    for key in ("true_scale_opening_plate", "true_scale_closing_plate"):
        row = outputs.get(key)
        if not isinstance(row, dict):
            output_checks[key] = {"status": "NOT_EVALUATED", "reason": "missing_output_binding"}
            continue
        path = repo_root / row["path"]
        if not path.is_file():
            output_checks[key] = {"status": "NOT_EVALUATED", "reason": "missing_output_file"}
            continue
        actual_sha = sha(path)
        dims = list(Image.open(path).size)
        output_checks[key] = {
            "status": "PASS" if actual_sha == row["sha256"] and dims == row["dimensions_px"] else "FAIL",
            "actual_sha256": actual_sha,
            "expected_sha256": row["sha256"],
            "actual_dimensions_px": dims,
            "expected_dimensions_px": row["dimensions_px"],
        }
    records = measurements.get("records", {})
    opening = records.get("true_scale_opening_plate", {})
    cross = records.get("cross_frame", {})
    father = opening.get("father_shoe_pair_bbox_xyxy")
    identity_status = "PASS" if all(item.get("status") == "PASS" for item in output_checks.values()) else "FAIL"
    source_status = "PASS" if all(isinstance(v, str) and len(v) == 64 for v in source_identity.values()) else "NOT_EVALUATED"
    father_status = "PASS" if father and opening.get("father_shoe_bbox_status") == "PASS" else "NOT_EVALUATED"
    cross_status = cross.get("status", "NOT_EVALUATED")
    gate = "PASS" if identity_status == source_status == father_status == cross_status == "PASS" else "FAIL"
    result = {
        "schema_version": "routeB-v6-true-scale-plate-admission/1",
        "candidate_id": "city-clean-two-routeB-spatial-v6",
        "authority": "offline_diagnostic_only",
        "provider_submission": "FORBIDDEN",
        "offline_plate_gate": gate,
        "candidate_media_admission": "NOT_EVALUATED",
        "relative_slipper_to_father_shoe_gate": "NOT_EVALUATED",
        "verdict": gate,
        "checks": {
            "source_identity": {"status": source_status, "sources": source_identity},
            "plate_output_identity": {"status": identity_status, "outputs": output_checks},
            "father_shoe_bbox": {"status": father_status, "bbox_xyxy": father, "method": opening.get("father_shoe_bbox_method")},
            "cross_frame_scale": {"status": cross_status, "measurement": cross},
            "relative_slipper_to_father_shoe": {
                "status": "NOT_EVALUATED",
                "reason": "bbox anchor exists, but no calibrated physical ratio or expected length is sealed",
            },
        },
        "selected_reference_policy": {
            "rb_02": "FORBIDDEN",
            "note": "This gate never opens or reads rb_02 bytes. It verifies only v6 plate outputs and sealed source hashes.",
        },
        "next_gate": "provider_preflight_after_new_video_media_only",
    }
    result["content_hash"] = canonical_hash({k: v for k, v in result.items() if k != "content_hash"})
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    result = verify(args.repo_root.resolve())
    out = args.repo_root.resolve() / "runs/city-clean-two-routeB-spatial-v6/true-scale-plate-admission.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["offline_plate_gate"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
