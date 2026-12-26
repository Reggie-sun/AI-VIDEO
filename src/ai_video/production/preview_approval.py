"""User approval of a cheap visual preview before paid drama generation.

The Director shows the user the decisive keyframes (the same reference package
the generation will use) and records the user's exact words, including any performer
the user agreed to generate without an identity sheet. This module only
checks that such evidence is well formed and sealed; it cannot prove the quote
was spoken, judge the preview or replace the user's normal-speed review.
"""
from __future__ import annotations

import re
from copy import deepcopy
from hashlib import sha256

from ai_video.production.hashing import canonical_sha256

KIND = "user-preview-approval/1"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_FIELDS = {"kind", "coverage_hash", "unit_ids", "preview_artifacts", "user_quote"}
_ARTIFACT_FIELDS = {"path", "sha256", "role"}


class PreviewApprovalError(ValueError):
    pass


def validate_preview_approval(payload) -> None:
    from ai_video.production.jimeng_preview_content import CONTRACT
    strict = isinstance(payload, dict) and payload.get("kind") == CONTRACT
    fields = _FIELDS | {"unit_previews"} if strict else _FIELDS
    if (not isinstance(payload, dict) or not fields <= set(payload) <= fields | {"identity_waivers"}
            or not strict and payload["kind"] != KIND):
        raise PreviewApprovalError("preview approval must use the exact user-preview-approval/1 or /2 fields")
    if not isinstance(payload["coverage_hash"], str) or not _SHA256.fullmatch(payload["coverage_hash"]):
        raise PreviewApprovalError("coverage_hash must bind exact Director coverage")
    units = payload["unit_ids"]
    if (not isinstance(units, list) or not units
            or not all(isinstance(unit, str) and unit.strip() for unit in units)
            or len(set(units)) != len(units)):
        raise PreviewApprovalError("unit_ids must list the approved coverage units once each")
    artifacts = payload["preview_artifacts"]
    if not isinstance(artifacts, list) or not artifacts:
        raise PreviewApprovalError("preview_artifacts must list the images the user actually saw")
    for artifact in artifacts:
        if (not isinstance(artifact, dict) or set(artifact) != _ARTIFACT_FIELDS
                or not all(isinstance(artifact[key], str) and artifact[key].strip() for key in _ARTIFACT_FIELDS)
                or not _SHA256.fullmatch(artifact["sha256"])):
            raise PreviewApprovalError("each preview artifact needs path, exact sha256 and its role")
    waivers = payload.get("identity_waivers", [])
    if (not isinstance(waivers, list)
            or not all(isinstance(w, str) and w.strip() for w in waivers)
            or len(set(waivers)) != len(waivers)):
        raise PreviewApprovalError("identity_waivers must list each performer the user agreed to generate without a sheet")
    quote = payload["user_quote"]
    if not isinstance(quote, str) or not quote.strip():
        raise PreviewApprovalError("user_quote must be the user's exact approval words")

    if strict:
        try:
            previews = payload["unit_previews"]
            if (not isinstance(previews, list) or len(previews) != len(units)
                    or [p["content"]["coverage"]["unit_id"] for p in previews] != units
                    or any(p["content"]["coverage"]["coverage_hash"] != payload["coverage_hash"]
                           for p in previews)
                    or [row for p in previews for row in _artifacts(p)] != artifacts
                    or _waivers(previews) != waivers):
                raise PreviewApprovalError("preview /2 unit or displayed media mismatch")
        except (KeyError, TypeError, AttributeError, IndexError) as exc:
            raise PreviewApprovalError("invalid preview /2 unit") from exc


def _waivers(previews):
    return list(dict.fromkeys(w["character_id"] for p in previews
        for w in p["content"]["authored"]["intent"]["reference_planning"].get("identity_waivers", ())))


def _artifacts(preview):
    from ai_video.production.jimeng_preview_content import CONTENT_KIND

    content = preview["content"]
    if (set(preview) != {"content", "content_sha256"} or preview["content_sha256"] != canonical_sha256(content)
            or set(content) != {"kind", "project_id", "shot_id", "shot_revision", "coverage", "authored",
                                "display", "materials", "provider", "prompt", "prompt_sha256"}
            or content["kind"] != CONTENT_KIND or not content["materials"]
            or len(content["display"]) < len(content["materials"])
            or sha256(content["prompt"].encode()).hexdigest() != content["prompt_sha256"]
            or "preview_approval" in content["authored"]["intent"]["reference_planning"]):
        raise PreviewApprovalError("preview /2 content digest or contract mismatch")
    additional = content["authored"]["context"].get("preview_context") or []
    if len(content["display"]) != len(content["materials"]) + len(additional):
        raise PreviewApprovalError("preview /2 display length mismatch")
    artifacts = []
    for index, item in enumerate(content["display"]):
        if item["source_sha256"] != item["display_sha256"]:
            raise PreviewApprovalError(f"preview /2 image mismatch at display[{index}]")
        if index < len(content["materials"]):
            binding = content["materials"][index]
            if (binding["native_index"] != index or binding["asset_id"] != item["asset_id"]
                    or binding["asset_sha256"] != item["source_sha256"]
                    or binding["native_role"] != item["role"]):
                raise PreviewApprovalError(f"preview /2 input mismatch at materials[{index}]")
        else:
            context = additional[index - len(content["materials"])]
            if (context["stage"] != item["role"] or context["asset_id"] != item["asset_id"]
                    or context["sha256"] != item["source_sha256"]):
                raise PreviewApprovalError(f"preview /2 supplemental image mismatch at display[{index}]")
        artifacts.append({"path": item["path"], "sha256": item["display_sha256"], "role": item["role"]})
    return artifacts


def measure_display_image(data, index, *, mime_type=None, width=None, height=None, size_bytes=None):
    """Decode the exact still used for review, including originals outside the native slots."""
    from io import BytesIO
    from PIL import Image

    if not isinstance(data, bytes):
        raise PreviewApprovalError(f"Expected immutable bytes at display[{index}]")
    try:
        with Image.open(BytesIO(data), formats=("PNG", "JPEG", "WEBP")) as image:
            if getattr(image, "is_animated", False):
                raise PreviewApprovalError(f"Still image required at display[{index}]")
            image.load()
            mime, size = Image.MIME[image.format], image.size
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise PreviewApprovalError(f"Cannot decode display[{index}]") from exc
    if (mime_type is not None and mime_type != mime or width is not None and width != size[0]
            or height is not None and height != size[1] or size_bytes is not None and size_bytes != len(data)):
        raise PreviewApprovalError(f"Image format or dimensions differ at display[{index}]")
    return mime, size


def validated_display_images(preview, displayed):
    """Validate once so the renderer and confirmation consume the same measured snapshots."""
    artifacts = _artifacts(preview)
    content = preview["content"]
    originals = tuple(displayed)
    if len(originals) != len(artifacts):
        raise PreviewApprovalError("missing, reordered or changed display bytes")
    measurements = []
    for i, ((key, data), expected) in enumerate(zip(originals, content["display"], strict=True)):
        if (not isinstance(data, bytes) or key != expected["asset_id"]
                or sha256(data).hexdigest() != expected["display_sha256"]):
            raise PreviewApprovalError(f"missing, reordered or changed display bytes at display[{i}]")
        fields = {}
        if i < len(content["materials"]):
            row = content["materials"][i]
            fields = {k: row.get(k) for k in ("mime_type", "width", "height", "size_bytes")}
            if row.get("kind") != "image" or any(v is None for v in fields.values()):
                raise PreviewApprovalError(f"Missing image evidence at display[{i}]")
        measurements.append(measure_display_image(data, i, **fields))
    return artifacts, tuple(measurements)


def validated_display_artifacts(preview, displayed):
    """Check rendered bytes in native and supplementary order without recording approval."""
    return validated_display_images(preview, displayed)[0]


def approval_from_preview(preview, *, displayed, user_quote):
    """Explicit author input only. The view supplies every successfully displayed original in order."""
    from ai_video.production.jimeng_preview_content import CONTRACT

    preview = deepcopy(preview)
    artifacts = validated_display_artifacts(preview, displayed)
    content = preview["content"]
    coverage = content["coverage"]
    payload = {"kind": CONTRACT, "coverage_hash": coverage["coverage_hash"],
               "unit_ids": [coverage["unit_id"]], "unit_previews": [preview],
               "preview_artifacts": artifacts, "identity_waivers": _waivers([preview]), "user_quote": user_quote}
    validate_preview_approval(payload)
    return payload


def preview_approval_authoring_input(payload):
    """Validate and return (approval_hash, sealable artifact) for an authoring owner."""

    import hashlib
    from pathlib import Path

    from ai_video.production.authoring_input import authoring_input_payload, authoring_input_reference
    from ai_video.production.state_commit import PreparedArtifact

    validate_preview_approval(payload)
    reference = authoring_input_reference(payload)
    data = authoring_input_payload(payload)
    return reference.content_hash, PreparedArtifact(Path(reference.reference), data, hashlib.sha256(data).hexdigest())


__all__ = ["KIND", "approval_from_preview", "validated_display_artifacts", "PreviewApprovalError", "preview_approval_authoring_input", "validate_preview_approval"]
