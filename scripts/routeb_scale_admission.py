#!/usr/bin/env python3
"""Offline Route B v6 prop-scale admission.

This tool only reads exact Route B v5 reference bytes and writes a new
``runs/city-clean-two-routeB-spatial-v6/`` evidence packet. It never calls a
Provider, spends credits, or mutates Project/Registry/Manifest state.

The v6 packet deliberately excludes the historical close-up ``rb_02``. The
existing shot1b frame is used as a scale authority. Since no new v6 plate is
materialized by this offline task, candidate-media admission remains
NOT_EVALUATED. The deterministic prop-scale gate still evaluates the available
open plate against the authority and fails closed when the measured normalized
bbox drifts beyond the sealed requirement.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

SRC_ROOT = Path(__file__).resolve().parents[1] / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from ai_video.production.prop_scale_contract import (  # noqa: E402
    AssetMetricSpec,
    evaluate_pixel_scale_compatibility,
    evaluate_prop_scale_evidence,
)

try:
    from PIL import Image
except ImportError as exc:  # pragma: no cover - environment guard
    raise SystemExit("Pillow is required for exact image dimension checks") from exc


SCHEMA_VERSION = "routeB-v6-scale-admission/1"
REQUIREMENTS_SCHEMA = "routeB-v6-prop-scale-requirements/1"
MEASUREMENTS_SCHEMA = "routeB-v6-bbox-measurements/1"
BINDINGS_SCHEMA = "routeB-v6-reference-bindings/1"
METRIC_SCHEMA = "routeB-v6-metric-spec/1"

# These are the fixed, read-only boxes established during the v5 visual audit.
# They are intentionally stored as [x0, y0, x1, y1) in source image pixels.
# rb_01/rb_02 use the fixed manual annotation from the v5 pixel measurement
# pass. rb_03 uses a deterministic warm-yellow RGB proxy component and is the
# shot1b scale authority, not a generated v6 plate.
FIXED_MEASUREMENTS: dict[str, dict[str, Any]] = {
    "rb_01_open_grounded_crouch": {
        "path_rel": "runs/city-clean-two-routeB-spatial-v5/refs/rb_01_open_grounded_crouch.jpg",
        "role": "open_plate_source",
        "expected_sha256": "dc0bf912971fc87f807542d3bf6ffe76c24a02f4fdf133f39f5602eebfaa6a64",
        "measurement_method": "manual_bbox_v1",
        "slipper_pair_bbox_xyxy": [580, 370, 914, 549],
        "subject_bbox_xyxy": [690, 0, 1262, 584],
        "measurement_note": "Fixed manual shoe-pair and visible elder subject boxes from the read-only v5 pixel measurement pass.",
    },
    "rb_02_close_settled_alone": {
        "path_rel": "runs/city-clean-two-routeB-spatial-v5/refs/rb_02_close_settled_alone.jpg",
        "role": "excluded_oversized_close_reference",
        "expected_sha256": "fb15639bc06ffa7cc27c27b72269a49fabeb398d07b778586a16d99954c98a4c",
        "measurement_method": "manual_bbox_v1",
        "slipper_pair_bbox_xyxy": [571, 362, 931, 554],
        "subject_bbox_xyxy": None,
        "measurement_note": "Historical v5 close-up. Explicitly excluded after Gate 5 human NO-GO and never selected by v6.",
    },
    "rb_03_shot1b_open_f24": {
        "path_rel": "runs/city-clean-two-routeB-spatial-v5/refs/rb_03_shot1b_open_f24.png",
        "role": "true_scale_authority",
        "expected_sha256": "0a6bd5d3c86cd7cd02008e19b09e7d3c15615743a6f4d93ce8879bfda26355af",
        "measurement_method": "rgb_proxy_component_v1",
        "rgb_proxy": {
            "roi_xyxy": [500, 150, 840, 340],
            "threshold": {
                "R_minus_B_gte": 90,
                "R_minus_G_gte": 20,
                "G_minus_B_gte": 30,
            },
            "selection": "largest_connected_component",
        },
        "slipper_pair_bbox_xyxy": [572, 204, 776, 284],
        "subject_bbox_xyxy": None,
        "measurement_note": "Exact shot1b f24 frame. The warm-yellow proxy's largest component is the two-slipper pair.",
    },
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def canonical_sha256(value: Any) -> str:
    return sha256_bytes(canonical_json_bytes(value))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def rel_repo_path(path: Path, repo_root: Path) -> str:
    return path.resolve().relative_to(repo_root.resolve()).as_posix()


def bbox_metrics(box: list[int], width: int, height: int) -> dict[str, Any]:
    if len(box) != 4:
        raise ValueError(f"bbox must have four coordinates: {box!r}")
    x0, y0, x1, y1 = (int(v) for v in box)
    if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
        raise ValueError(f"bbox {box!r} is outside {width}x{height}")
    w = x1 - x0
    h = y1 - y0
    area = w * h
    frame_area = width * height
    return {
        "xyxy": [x0, y0, x1, y1],
        "width_px": w,
        "height_px": h,
        "area_px": area,
        "width_pct_of_frame": round(100.0 * w / width, 8),
        "height_pct_of_frame": round(100.0 * h / height, 8),
        "area_pct_of_frame": round(100.0 * area / frame_area, 8),
    }


def verify_rgb_proxy(path: Path, expected_box: list[int]) -> dict[str, Any]:
    """Verify rb_03's stored component box without writing a derived image."""
    import numpy as np
    import cv2

    rgb = np.asarray(Image.open(path).convert("RGB"))
    height, width = rgb.shape[:2]
    x0, y0, x1, y1 = (int(v) for v in FIXED_MEASUREMENTS["rb_03_shot1b_open_f24"]["rgb_proxy"]["roi_xyxy"])
    r, g, b = rgb.transpose(2, 0, 1).astype(np.int16)
    roi = (
        (r[y0:y1, x0:x1] - b[y0:y1, x0:x1] >= 90)
        & (r[y0:y1, x0:x1] - g[y0:y1, x0:x1] >= 20)
        & (g[y0:y1, x0:x1] - b[y0:y1, x0:x1] >= 30)
    ).astype(np.uint8)
    count, _labels, stats, _centroids = cv2.connectedComponentsWithStats(roi, 8)
    if count <= 1:
        return {"status": "NOT_EVALUATED", "reason": "rgb_proxy_has_no_component"}
    largest_index = 1 + int(np.argmax(stats[1:, 4]))
    sx, sy, sw, sh, area = (int(v) for v in stats[largest_index])
    actual = [sx + x0, sy + y0, sx + x0 + sw, sy + y0 + sh]
    return {
        "status": "PASS" if actual == expected_box else "FAIL",
        "actual_largest_component_bbox_xyxy": actual,
        "expected_bbox_xyxy": expected_box,
        "largest_component_area_px": area,
        "frame_size_px": [width, height],
        "component_count": count - 1,
    }


def load_image_info(path: Path) -> tuple[int, int]:
    with Image.open(path) as image:
        image.load()
        return int(image.width), int(image.height)


def build_measurements(repo_root: Path) -> dict[str, Any]:
    records: dict[str, Any] = {}
    for key, item in FIXED_MEASUREMENTS.items():
        path = repo_root / item["path_rel"]
        if not path.is_file():
            raise FileNotFoundError(path)
        width, height = load_image_info(path)
        actual_sha = sha256_file(path)
        expected_sha = item["expected_sha256"]
        record = {
            "id": key,
            "path": item["path_rel"],
            "role": item["role"],
            "sha256": actual_sha,
            "expected_sha256": expected_sha,
            "identity_status": "PASS" if actual_sha == expected_sha else "FAIL",
            "dimensions_px": [width, height],
            "measurement_method": item["measurement_method"],
            "slipper_pair": bbox_metrics(item["slipper_pair_bbox_xyxy"], width, height),
            "subject": (
                bbox_metrics(item["subject_bbox_xyxy"], width, height)
                if item.get("subject_bbox_xyxy") is not None
                else {"status": "NOT_EVALUATED", "reason": "no visible complete subject bbox in plate"}
            ),
            "measurement_note": item["measurement_note"],
        }
        if key == "rb_03_shot1b_open_f24":
            record["rgb_proxy_verification"] = verify_rgb_proxy(path, item["slipper_pair_bbox_xyxy"])
        records[key] = record
    return {
        "schema_version": MEASUREMENTS_SCHEMA,
        "authority": "offline_diagnostic_only",
        "bbox_coordinate_convention": "source pixels, xyxy half-open",
        "records": records,
    }


def build_bindings(repo_root: Path, measurements: dict[str, Any]) -> dict[str, Any]:
    rb01 = measurements["records"]["rb_01_open_grounded_crouch"]
    rb02 = measurements["records"]["rb_02_close_settled_alone"]
    rb03 = measurements["records"]["rb_03_shot1b_open_f24"]
    return {
        "schema_version": BINDINGS_SCHEMA,
        "candidate_id": "city-clean-two-routeB-spatial-v6",
        "selected_references": [
            {
                "id": rb01["id"],
                "path": rb01["path"],
                "sha256": rb01["sha256"],
                "role": "open_plate_source",
                "selected": True,
            },
            {
                "id": rb03["id"],
                "path": rb03["path"],
                "sha256": rb03["sha256"],
                "role": "true_scale_authority",
                "selected": True,
            },
        ],
        "excluded_references": [
            {
                "id": rb02["id"],
                "path": rb02["path"],
                "sha256": rb02["sha256"],
                "role": rb02["role"],
                "selected": False,
                "exclusion_reason": "v5 Gate 5 human NO-GO recorded slipper scale mismatch; v6 must not reuse this close-up.",
            }
        ],
        "provider_submission": "FORBIDDEN",
        "provider_submission_reason": "This packet is offline admission only. No Provider submit/fetch/retry is permitted.",
    }


def build_metric_spec(repo_root: Path) -> dict[str, Any]:
    source = repo_root / "runs/city-clean-two-spatial-v5-blockout/measurement_pack.json"
    source_hash = sha256_file(source) if source.is_file() else None
    metric_values: dict[str, Any] = {}
    source_status = "NOT_EVALUATED"
    source_reason = "measurement_pack.json is missing"
    if source.is_file():
        payload = json.loads(source.read_text(encoding="utf-8"))
        assumptions = payload.get("metric_assumptions")
        if isinstance(assumptions, dict):
            metric_values = {
                key: assumptions[key]
                for key in (
                    "door_width_m",
                    "door_thickness_m",
                    "door_height_m",
                    "door_open_angle_deg",
                    "slipper_center_xy_m",
                    "father_height_m",
                    "daughter_height_m",
                    "cam_shot1b_pos_m",
                    "cam_shot1b_target_m",
                    "cam_lens_mm",
                )
                if key in assumptions
            }
            source_status = "BOUND"
            source_reason = "metric_values loaded from exact measurement_pack.json metric_assumptions"
        else:
            source_reason = "metric_assumptions is absent or not an object"
    return {
        "schema_version": METRIC_SCHEMA,
        "authority": "diagnostic_only_not_calibrated_lidar",
        "source": {
            "path": rel_repo_path(source, repo_root),
            "sha256": source_hash,
            "status": source_status,
            "reason": source_reason,
        },
        "metric_values": metric_values,
        "relative_ratio_requirements": {
            "slipper_to_father_shoe_length_max": 1.05,
            "observed_slipper_to_father_shoe_length": None,
            "status": "NOT_EVALUATED",
            "reason": "Exact refs contain no calibrated father-shoe length or father-shoe bbox. Historical v5 visual estimate (~1.5x) is retained as non-authoritative context only.",
            "historical_context": {
                "v5_gate5_visual_estimate": 1.5,
                "source": "runs/city-clean-two-routeB-spatial-v5/assembled/receipts/gate5-user-rejection.json",
                "authority": "human_review_context_not_pixel_measurement",
            },
        },
    }


def build_requirements(metric_spec: dict[str, Any]) -> tuple[dict[str, Any], str]:
    payload = {
        "schema_version": REQUIREMENTS_SCHEMA,
        "candidate_id": "city-clean-two-routeB-spatial-v6",
        "provider_submission": "FORBIDDEN",
        "hard_requirements": {
            "excluded_reference_sha256_must_not_be_selected": True,
            "open_close_normalized_bbox_drift_max_pct": 3.0,
            "relative_slipper_to_father_shoe_length_max": 1.05,
            "missing_relative_ratio_evidence": "NOT_EVALUATED",
            "missing_candidate_plate_bytes": "NOT_EVALUATED",
        },
        "metric_spec_schema": metric_spec["schema_version"],
    }
    requirement_hash = canonical_sha256(payload)
    requirements = dict(payload)
    requirements["requirement_hash"] = requirement_hash
    return requirements, requirement_hash


def relative_drift(open_value: float, authority_value: float) -> float:
    """Return source/open deviation relative to the true-scale authority."""
    if authority_value == 0:
        return float("inf")
    return 100.0 * (open_value - authority_value) / authority_value


def normalized_bbox(record: dict[str, Any]) -> dict[str, float]:
    width, height = record["dimensions_px"]
    x0, y0, x1, y1 = record["slipper_pair"]["xyxy"]
    return {
        "x_min": x0 / width,
        "y_min": y0 / height,
        "x_max": x1 / width,
        "y_max": y1 / height,
    }


def build_prop_scale_contract(
    measurements: dict[str, Any],
    requirement_hash: str,
) -> dict[str, Any]:
    """Run the typed prop-scale contract for the exact rb01 -> rb03 pair."""
    asset = measurements["records"]["rb_01_open_grounded_crouch"]
    reference = measurements["records"]["rb_03_shot1b_open_f24"]
    common_payload = {
        "candidate_id": "city-clean-two-routeB-spatial-v6",
        "relationship": "relative_same_view",
        "asset_sha256": asset["sha256"],
        "reference_sha256": reference["sha256"],
        "asset_dimensions_px": asset["dimensions_px"],
        "reference_dimensions_px": reference["dimensions_px"],
        "asset_bbox": normalized_bbox(asset),
        "reference_bbox": normalized_bbox(reference),
        "requirement_hash": requirement_hash,
    }
    shot_content_hash = canonical_sha256(common_payload)
    specs: list[dict[str, Any]] = []
    evaluations: list[dict[str, Any]] = []
    try:
        for axis in ("width", "height"):
            spec = AssetMetricSpec.create(
                shot_id="city-clean-two-routeB-spatial-v6",
                shot_content_hash=shot_content_hash,
                asset_sha256=asset["sha256"],
                reference_sha256=reference["sha256"],
                asset_bbox=common_payload["asset_bbox"],
                reference_bbox=common_payload["reference_bbox"],
                asset_width_px=asset["dimensions_px"][0],
                asset_height_px=asset["dimensions_px"][1],
                reference_width_px=reference["dimensions_px"][0],
                reference_height_px=reference["dimensions_px"][1],
                axis=axis,
                mode="relative_ratio",
                expected_ratio=1.0,
                tolerance=0.03,
            )
            pixel = evaluate_pixel_scale_compatibility(spec)
            evidence = evaluate_prop_scale_evidence(spec)
            spec_payload = spec.model_dump(mode="json")
            pixel_payload = pixel.model_dump(mode="json")
            evidence_payload = evidence.model_dump(mode="json")
            specs.append(spec_payload)
            evaluations.append({
                "axis": axis,
                "pixel_scale_compatibility": pixel_payload,
                "prop_scale_evidence": evidence_payload,
                "status": "FAIL" if "FAIL" in (pixel.status, evidence.status) else (
                    "NOT_EVALUATED" if "NOT_EVALUATED" in (pixel.status, evidence.status) else "PASS"
                ),
            })
        statuses = [row["status"] for row in evaluations]
        status = "FAIL" if "FAIL" in statuses else (
            "NOT_EVALUATED" if "NOT_EVALUATED" in statuses else "PASS"
        )
        return {
            "status": status,
            "relationship": "relative_same_view",
            "mode": "relative_ratio",
            "tolerance": 0.03,
            "shot_content_hash": shot_content_hash,
            "metric_specs": specs,
            "evaluations": evaluations,
            "note": "Contract uses exact source pixel dimensions. Existing normalized bbox drift remains the primary v6 prop gate.",
        }
    except Exception as exc:
        return {
            "status": "NOT_EVALUATED",
            "relationship": "relative_same_view",
            "mode": "relative_ratio",
            "tolerance": 0.03,
            "shot_content_hash": shot_content_hash,
            "metric_specs": specs,
            "evaluations": evaluations,
            "reason": f"contract_evaluation_error:{type(exc).__name__}:{exc}",
        }


def build_gate(
    measurements: dict[str, Any],
    bindings: dict[str, Any],
    metric_spec: dict[str, Any],
    requirements: dict[str, Any],
    requirement_hash: str,
    contract_result: dict[str, Any],
) -> dict[str, Any]:
    rec = measurements["records"]
    open_box = rec["rb_01_open_grounded_crouch"]["slipper_pair"]
    authority_box = rec["rb_03_shot1b_open_f24"]["slipper_pair"]
    excluded = rec["rb_02_close_settled_alone"]["sha256"]
    selected_shas = {entry["sha256"] for entry in bindings["selected_references"]}
    max_drift_pct = float(requirements["hard_requirements"]["open_close_normalized_bbox_drift_max_pct"])
    width_drift = relative_drift(open_box["width_pct_of_frame"], authority_box["width_pct_of_frame"])
    height_drift = relative_drift(open_box["height_pct_of_frame"], authority_box["height_pct_of_frame"])
    area_drift = relative_drift(open_box["area_pct_of_frame"], authority_box["area_pct_of_frame"])
    exclusion_status = "PASS" if excluded not in selected_shas else "FAIL"
    width_status = "PASS" if abs(width_drift) <= max_drift_pct else "FAIL"
    height_status = "PASS" if abs(height_drift) <= max_drift_pct else "FAIL"
    area_status = "PASS" if abs(area_drift) <= max_drift_pct else "FAIL"
    identity_statuses = [
        rec["rb_01_open_grounded_crouch"]["identity_status"],
        rec["rb_02_close_settled_alone"]["identity_status"],
        rec["rb_03_shot1b_open_f24"]["identity_status"],
    ]
    identity_status = "PASS" if all(status == "PASS" for status in identity_statuses) else "FAIL"
    proxy_record = rec["rb_03_shot1b_open_f24"].get("rgb_proxy_verification") or {}
    rgb_proxy_status = proxy_record.get("status", "NOT_EVALUATED")
    relative_status = metric_spec["relative_ratio_requirements"]["status"]
    hard_statuses = [exclusion_status, identity_status, rgb_proxy_status, width_status, height_status, area_status]
    prop_gate = "PASS" if all(status == "PASS" for status in hard_statuses) else "FAIL"
    candidate_media_status = "NOT_EVALUATED"
    overall = "FAIL" if prop_gate == "FAIL" else "NOT_EVALUATED"
    return {
        "schema_version": SCHEMA_VERSION,
        "candidate_id": "city-clean-two-routeB-spatial-v6",
        "authority": "offline_diagnostic_only",
        "provider_submission": "FORBIDDEN",
        "requirement_hash": requirement_hash,
        "reference_bindings_status": "PASS" if exclusion_status == "PASS" and identity_status == "PASS" else "FAIL",
        "prop_scale_gate": prop_gate,
        "relative_ratio_gate": relative_status,
        "candidate_media_admission": candidate_media_status,
        "prop_scale_contract_status": contract_result["status"],
        "prop_scale_contract_content_hashes": {
            "shot_content_hash": contract_result.get("shot_content_hash"),
            "metric_spec_content_hashes": [
                spec.get("content_hash")
                for spec in contract_result.get("metric_specs", [])
            ],
            "pixel_scale_content_hashes": [
                row.get("pixel_scale_compatibility", {}).get("content_hash")
                for row in contract_result.get("evaluations", [])
            ],
            "prop_scale_evidence_content_hashes": [
                row.get("prop_scale_evidence", {}).get("content_hash")
                for row in contract_result.get("evaluations", [])
            ],
        },
        "prop_scale_contract": contract_result,
        "verdict": overall,
        "checks": {
            "excluded_rb02_not_selected": {
                "status": exclusion_status,
                "excluded_sha256": excluded,
                "selected_sha256": sorted(selected_shas),
            },
            "reference_identity": {
                "status": identity_status,
                "records": {
                    key: rec[key]["identity_status"]
                    for key in (
                        "rb_01_open_grounded_crouch",
                        "rb_02_close_settled_alone",
                        "rb_03_shot1b_open_f24",
                    )
                },
            },
            "true_scale_authority_proxy": {
                "status": rgb_proxy_status,
                "verification": proxy_record,
            },
            "normalized_bbox_drift": {
                "status": "PASS" if width_status == "PASS" and height_status == "PASS" and area_status == "PASS" else "FAIL",
                "threshold_abs_pct": max_drift_pct,
                "open_plate": rec["rb_01_open_grounded_crouch"]["id"],
                "authority_plate": rec["rb_03_shot1b_open_f24"]["id"],
                "width_drift_pct": round(width_drift, 8),
                "height_drift_pct": round(height_drift, 8),
                "area_drift_pct": round(area_drift, 8),
                "width_status": width_status,
                "height_status": height_status,
                "area_status": area_status,
            },
            "relative_slipper_to_father_shoe_length": {
                "status": relative_status,
                "threshold": metric_spec["relative_ratio_requirements"]["slipper_to_father_shoe_length_max"],
                "observed": metric_spec["relative_ratio_requirements"]["observed_slipper_to_father_shoe_length"],
                "reason": metric_spec["relative_ratio_requirements"]["reason"],
            },
            "candidate_plate_bytes": {
                "status": candidate_media_status,
                "reason": "No new v6 open/close plate bytes were generated in this offline task.",
            },
        },
        "historical_v5_gate5_context": {
            "path": "runs/city-clean-two-routeB-spatial-v5/assembled/receipts/gate5-user-rejection.json",
            "human_verdict": "FAIL",
            "feedback": "鞋子变大了",
            "note": "Historical receipt is context and is not promoted to a new v6 PASS.",
        },
    }


def build_readme(gate: dict[str, Any], requirement_hash: str) -> str:
    return f"""# Route B v6 Offline Scale Admission\n\nThis directory is an offline, diagnostic-only admission packet. It binds exact\nRoute B v5 reference bytes, excludes the rejected `rb_02` close-up, and uses the\nshot1b f24 frame as the available true-scale authority.\n\n- Requirement hash: `{requirement_hash}`\n- Prop-scale gate: **{gate['prop_scale_gate']}**\n- Relative slipper/father-shoe ratio gate: **{gate['relative_ratio_gate']}**\n- Candidate media admission: **{gate['candidate_media_admission']}**\n- Overall offline verdict: **{gate['verdict']}**\n- Provider submission: **FORBIDDEN**\n\nThe overall FAIL is intentional. The available `rb_01` open plate and `rb_03`\nshot1b authority do not satisfy the sealed normalized bbox drift limit. No new\nv6 plate bytes were produced, so candidate-media admission remains\n`NOT_EVALUATED`. This packet does not authorize generation, fetch, activation,\nor user acceptance.\n\nFiles\n\n- `reference-bindings.json` exact selected/excluded SHA bindings\n- `bbox-measurements.json` fixed source-pixel boxes and normalized measurements\n- `metric-spec.json` diagnostic metric context and relative-ratio boundary\n- `requirements.json` hashed prop-scale requirements\n- `prop-scale-admission.json` gate result\n"""


def run(repo_root: Path, output_root: Path) -> dict[str, Any]:
    expected_root = (repo_root / "runs/city-clean-two-routeB-spatial-v6").resolve()
    if output_root.resolve() != expected_root:
        raise ValueError(f"output_root must be exactly {expected_root}")
    output_root.mkdir(parents=True, exist_ok=True)

    measurements = build_measurements(repo_root)
    bindings = build_bindings(repo_root, measurements)
    metric_spec = build_metric_spec(repo_root)
    requirements, requirement_hash = build_requirements(metric_spec)
    contract_result = build_prop_scale_contract(measurements, requirement_hash)
    gate = build_gate(measurements, bindings, metric_spec, requirements, requirement_hash, contract_result)

    write_json(output_root / "bbox-measurements.json", measurements)
    write_json(output_root / "reference-bindings.json", bindings)
    write_json(output_root / "metric-spec.json", metric_spec)
    write_json(output_root / "requirements.json", requirements)
    write_json(output_root / "prop-scale-admission.json", gate)
    (output_root / "README.md").write_text(build_readme(gate, requirement_hash), encoding="utf-8")

    # Re-open the packet and make the hash binding explicit in the emitted result.
    reopened = json.loads((output_root / "requirements.json").read_text(encoding="utf-8"))
    check_payload = dict(reopened)
    emitted_hash = check_payload.pop("requirement_hash", None)
    if canonical_sha256(check_payload) != emitted_hash or emitted_hash != requirement_hash:
        raise RuntimeError("requirement_hash re-open verification failed")
    gate["artifact_paths"] = {
        "reference_bindings": "runs/city-clean-two-routeB-spatial-v6/reference-bindings.json",
        "bbox_measurements": "runs/city-clean-two-routeB-spatial-v6/bbox-measurements.json",
        "metric_spec": "runs/city-clean-two-routeB-spatial-v6/metric-spec.json",
        "requirements": "runs/city-clean-two-routeB-spatial-v6/requirements.json",
        "admission": "runs/city-clean-two-routeB-spatial-v6/prop-scale-admission.json",
    }
    write_json(output_root / "prop-scale-admission.json", gate)
    return gate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output-root", type=Path, default=None)
    args = parser.parse_args(argv)
    repo_root = args.repo_root.resolve()
    output_root = (args.output_root or (repo_root / "runs/city-clean-two-routeB-spatial-v6")).resolve()
    gate = run(repo_root, output_root)
    print(json.dumps({
        "verdict": gate["verdict"],
        "prop_scale_gate": gate["prop_scale_gate"],
        "relative_ratio_gate": gate["relative_ratio_gate"],
        "candidate_media_admission": gate["candidate_media_admission"],
        "requirement_hash": gate["requirement_hash"],
        "provider_submission": gate["provider_submission"],
        "artifact_root": str(output_root),
    }, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
