"""Fail-closed validation for the asset-layer director handoff manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
from typing import Any


SCHEMA_VERSION = "asset-layer-director-handoff/1"
HANDOFF_STATUS = "READY_FOR_DIRECTOR_LAYER_WITH_EXPLICIT_EXCLUSIONS"
_SHA256 = set("0123456789abcdef")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _clean_relative_path(value: object) -> Path | None:
    if not isinstance(value, str) or not value:
        return None
    path = Path(value)
    if path.is_absolute() or ".." in path.parts or "\\" in value or str(path) != value:
        return None
    return path


def _valid_sha(value: object) -> bool:
    return isinstance(value, str) and len(value) == 64 and set(value) <= _SHA256


def _read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("handoff manifest must be an object")
    return payload


def _validate_reference_rows(
    rows: object,
    *,
    eligible_by_id: dict[str, dict[str, Any]],
    excluded_by_path: set[str],
    eligible_historical: dict[str, dict[str, Any]],
    excluded_historical: set[str],
) -> list[str]:
    if not isinstance(rows, list):
        return ["references_not_a_list"]
    blockers: list[str] = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            blockers.append(f"reference:{index}:not_object")
            continue
        kind = row.get("kind", "image")
        if kind == "historical":
            version = row.get("version")
            tree_sha256 = row.get("tree_sha256")
            if version in excluded_historical:
                blockers.append(f"reference:{index}:excluded_historical")
            elif not isinstance(version, str) or version not in eligible_historical:
                blockers.append(f"reference:{index}:historical_not_eligible")
            elif tree_sha256 != eligible_historical[version].get("tree_sha256"):
                blockers.append(f"reference:{index}:historical_tree_sha_mismatch")
            continue
        if kind != "image":
            blockers.append(f"reference:{index}:unknown_kind")
            continue
        asset_id = row.get("asset_id")
        path = row.get("path")
        expected = row.get("asset_sha256", row.get("sha256"))
        match = eligible_by_id.get(asset_id) if isinstance(asset_id, str) else None
        if match is None and isinstance(path, str):
            match = next((item for item in eligible_by_id.values() if item.get("path") == path), None)
        if match is None:
            if isinstance(path, str) and path in excluded_by_path:
                blockers.append(f"reference:{index}:excluded_asset")
            else:
                blockers.append(f"reference:{index}:not_eligible")
            continue
        if not _valid_sha(expected) or expected != match.get("asset_sha256"):
            blockers.append(f"reference:{index}:sha_mismatch")
    return blockers


def validate_handoff(
    manifest_path: Path,
    *,
    media_root: Path,
    references_path: Path | None = None,
) -> dict[str, Any]:
    blockers: list[str] = []
    try:
        manifest = _read_json(manifest_path)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        return {"status": "FAIL", "blockers": [f"manifest_invalid:{type(exc).__name__}"]}

    if manifest.get("schema_version") != SCHEMA_VERSION:
        blockers.append("schema_version_mismatch")
    if manifest.get("handoff_status") != HANDOFF_STATUS:
        blockers.append("handoff_status_not_ready")
    if manifest.get("full_asset_layer_status") != "NOT_FULLY_CLOSED":
        blockers.append("full_layer_status_mismatch")

    historical = manifest.get("historical_qualifications")
    images = manifest.get("images")
    if not isinstance(historical, dict) or not isinstance(images, dict):
        blockers.append("handoff_sections_missing")
        historical = historical if isinstance(historical, dict) else {}
        images = images if isinstance(images, dict) else {}

    eligible_historical_rows = historical.get("eligible")
    excluded_historical_rows = historical.get("excluded")
    if not isinstance(eligible_historical_rows, list) or len(eligible_historical_rows) != 3:
        blockers.append("eligible_historical_count_mismatch")
    if not isinstance(excluded_historical_rows, list) or len(excluded_historical_rows) != 6:
        blockers.append("excluded_historical_count_mismatch")
    eligible_historical = {
        item.get("version"): item
        for item in (eligible_historical_rows if isinstance(eligible_historical_rows, list) else ())
        if isinstance(item, dict) and isinstance(item.get("version"), str)
    }
    excluded_historical = {
        item.get("version")
        for item in (excluded_historical_rows if isinstance(excluded_historical_rows, list) else ())
        if isinstance(item, dict)
    }
    for index, item in enumerate(eligible_historical_rows if isinstance(eligible_historical_rows, list) else ()):
        if (
            not isinstance(item, dict)
            or item.get("status") != "RECOVERABLE"
            or not isinstance(item.get("tree_sha256"), str)
            or not _valid_sha(item.get("tree_sha256"))
        ):
            blockers.append(f"historical_eligible:{index}:not_recoverable")
    for index, item in enumerate(excluded_historical_rows if isinstance(excluded_historical_rows, list) else ()):
        if not isinstance(item, dict) or item.get("status") not in {"BLOCKED", "NOT_EVALUATED"}:
            blockers.append(f"historical_excluded:{index}:invalid_status")

    eligible = images.get("eligible")
    excluded = images.get("excluded")
    if not isinstance(eligible, list) or len(eligible) != 14:
        blockers.append("eligible_image_count_mismatch")
    if not isinstance(excluded, list) or len(excluded) != 5:
        blockers.append("excluded_image_count_mismatch")
    media_root = media_root.resolve()
    eligible_by_id: dict[str, dict[str, Any]] = {}
    eligible_paths: set[str] = set()
    for index, item in enumerate(eligible if isinstance(eligible, list) else ()):
        if not isinstance(item, dict):
            blockers.append(f"image_eligible:{index}:not_object")
            continue
        asset_id = item.get("asset_id")
        relative = _clean_relative_path(item.get("path"))
        expected = item.get("asset_sha256")
        if not isinstance(asset_id, str) or not asset_id:
            blockers.append(f"image_eligible:{index}:asset_id_missing")
            continue
        eligible_by_id[asset_id] = item
        if relative is not None:
            if str(relative) in eligible_paths:
                blockers.append(f"image_eligible:{asset_id}:duplicate_path")
            eligible_paths.add(str(relative))
        if relative is None or not _valid_sha(expected):
            blockers.append(f"image_eligible:{asset_id}:identity_invalid")
            continue
        path = (media_root / relative).resolve()
        if not path.is_file() or not path.is_relative_to(media_root):
            blockers.append(f"image_eligible:{asset_id}:file_missing")
            continue
        if _sha256(path) != expected:
            blockers.append(f"image_eligible:{asset_id}:sha_mismatch")
        faces = item.get("faces")
        if not isinstance(faces, list) or not faces:
            blockers.append(f"image_eligible:{asset_id}:faces_missing")
        confidence = item.get("confidence")
        if not isinstance(confidence, (int, float)) or not 0 < confidence <= 1:
            blockers.append(f"image_eligible:{asset_id}:confidence_invalid")
    excluded_by_path: set[str] = set()
    excluded_ids: set[str] = set()
    for index, item in enumerate(excluded if isinstance(excluded, list) else ()):
        if not isinstance(item, dict):
            blockers.append(f"image_excluded:{index}:not_object")
            continue
        path = item.get("path")
        if isinstance(path, str):
            excluded_by_path.add(path)
        if isinstance(item.get("asset_id"), str):
            excluded_ids.add(item["asset_id"])
        status = item.get("status")
        if status not in {"UNUSABLE", "NOT_EVALUATED"}:
            blockers.append(f"image_excluded:{index}:invalid_status")
        if item.get("reason_code") in {None, ""}:
            blockers.append(f"image_excluded:{index}:reason_missing")
    if set(eligible_by_id) & excluded_ids:
        blockers.append("eligible_excluded_asset_id_overlap")
    if eligible_paths & excluded_by_path:
        blockers.append("eligible_excluded_path_overlap")

    if references_path is not None:
        try:
            references = json.loads(references_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            blockers.append(f"references_invalid:{type(exc).__name__}")
        else:
            blockers.extend(
                _validate_reference_rows(
                    references,
                    eligible_by_id=eligible_by_id,
                    excluded_by_path=excluded_by_path,
                    eligible_historical=eligible_historical,
                    excluded_historical=excluded_historical,
                )
            )

    return {
        "status": "PASS" if not blockers else "FAIL",
        "blockers": list(dict.fromkeys(blockers)),
        "manifest_sha256": _sha256(manifest_path) if manifest_path.is_file() else None,
        "eligible_historical_count": len(eligible_historical_rows) if isinstance(eligible_historical_rows, list) else 0,
        "excluded_historical_count": len(excluded_historical_rows) if isinstance(excluded_historical_rows, list) else 0,
        "eligible_image_count": len(eligible) if isinstance(eligible, list) else 0,
        "excluded_image_count": len(excluded) if isinstance(excluded, list) else 0,
        "eligible_asset_ids": sorted(eligible_by_id),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--media-root", type=Path, required=True)
    parser.add_argument("--references", type=Path, required=True)
    parser.add_argument("--expected-manifest-sha256", required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    result = validate_handoff(
        args.manifest,
        media_root=args.media_root,
        references_path=args.references,
    )
    if result.get("manifest_sha256") != args.expected_manifest_sha256:
        result["status"] = "FAIL"
        result.setdefault("blockers", []).append("manifest_sha256_mismatch")
    rendered = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
