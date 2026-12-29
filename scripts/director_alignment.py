"""Bind optional image measurements to the exact offline director rehearsal."""

from collections import defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from ai_video.production.paths import _open_regular_file_nofollow
from ai_video.production.prop_scale_contract import (
    AssetMetricSpec,
    evaluate_pixel_scale_compatibility,
)
from ai_video.production.reference_alignment import compare_reference_alignment
from scripts.reference_landmarks import match_reference_landmarks

_Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
_Name = Annotated[str, Field(min_length=1, max_length=256, pattern=r"^\S(?:.*\S)?$")]
_Region = Annotated[list[int], Field(min_length=4, max_length=4)]


class _File(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    path: str = Field(min_length=1, max_length=1024)
    sha256: _Digest


class _Target(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    occurrence_id: _Name
    role: Literal["first_frame", "last_frame"]
    image: _File
    template_source: _File
    rois: dict[_Name, _Region] = Field(min_length=1, max_length=16)


class _Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["director-alignment/1"]
    draft_sha256: _Digest
    tolerance_x: float = Field(ge=0, le=1, allow_inf_nan=False)
    targets: list[_Target] = Field(min_length=1, max_length=32)
    prop_scale_specs: list[AssetMetricSpec] = Field(default_factory=list, max_length=32)


def _read(root: Path, relative: str, limit: int, digest: str | None = None) -> bytes:
    if Path(relative).is_absolute() or ".." in Path(relative).parts:
        raise ValueError("alignment input outside plan directory")
    with _open_regular_file_nofollow(root / relative, contained_by=root) as (fd, info):
        if not 0 < info.st_size <= limit:
            raise ValueError("invalid alignment input size")
        with os.fdopen(fd, "rb", closefd=False) as file:
            raw = file.read(info.st_size + 1)
        if len(raw) != info.st_size or (digest and sha256(raw).hexdigest() != digest):
            raise ValueError("alignment input changed")
    return raw


def _measure(target, inventory, root):
    entries = [
        item for item in inventory
        if item.get("shot") == target.occurrence_id and item.get("role") == target.role
    ]
    if len(entries) != 1 or entries[0].get("sha256") != target.image.sha256:
        raise ValueError("expected a unique matching draft image for shot and role")

    def pixels(item):
        return _read(root, item.path, 32 * 1024 * 1024, item.sha256)

    match = match_reference_landmarks(
        pixels(target.image), source=pixels(target.template_source), rois=target.rois
    )
    if (
        match["image_sha256"] != target.image.sha256
        or match["source_sha256"] != target.template_source.sha256
        or set(match["matches"]) != set(target.rois)
    ):
        raise ValueError("unaligned landmark evidence")
    for dim in ("width", "height"):
        if dim in entries[0] and entries[0][dim] != match[dim + "_px"]:
            raise ValueError("draft image dimensions differ")
    identity = {"role": target.role, "sha256": target.image.sha256}
    image = {**identity, "width_px": match["width_px"]}
    progress = 0.0 if target.role == "first_frame" else 1.0
    observations = [
        {**identity, "progress": progress, "mark": mark,
         "status": point["status"], "x": point.get("x")}
        for mark, point in match["matches"].items()
    ]
    return image, observations, {**match, "role": target.role, "rois": target.rois}


def _different_digest(expected: str, candidates) -> str:
    """Return an observed non-matching digest for fail-closed scale binding."""
    for candidate in candidates:
        if candidate != expected:
            return candidate
    return "0" * 64 if expected != "0" * 64 else "f" * 64


def _prop_scale_compatibility(specs, matches):
    """Evaluate explicitly declared scale specs against measured frame identities."""
    assets = {item["image_sha256"] for item in matches}
    references = {item["source_sha256"] for item in matches}
    results = []
    for metric in specs:
        asset_sha = (
            metric.asset_sha256
            if metric.asset_sha256 in assets
            else _different_digest(metric.asset_sha256, assets)
        )
        reference_sha = (
            metric.reference_sha256
            if metric.reference_sha256 in references
            else _different_digest(metric.reference_sha256, references)
        )
        results.append(
            evaluate_pixel_scale_compatibility(
                metric, asset_sha256=asset_sha, reference_sha256=reference_sha
            )
        )
    return results


def check_frames(report, data, raw: bytes, path: Path, *, object_pairs_hook):
    """Only an explicit CLI option may cause local reference files to be read."""
    root = path.absolute().parent
    spec = _read(root, path.name, 1024 * 1024)
    plan = _Plan.model_validate(
        json.loads(spec.decode("utf-8"), object_pairs_hook=object_pairs_hook)
    )
    if sha256(raw).hexdigest() != plan.draft_sha256:
        raise ValueError("alignment belongs to a different draft")
    inventory = data.get("native_inputs")
    if not isinstance(inventory, list) or not all(isinstance(item, dict) for item in inventory):
        raise ValueError("expected a draft native_inputs list")
    groups = defaultdict(dict)
    for target in plan.targets:
        key = target.occurrence_id
        if key not in report["shots"] or target.role in groups[key]:
            raise ValueError("unknown shot or duplicate frame role")
        groups[key][target.role] = target
    scale_specs = defaultdict(list)
    for metric in plan.prop_scale_specs:
        if metric.shot_id not in report["shots"]:
            raise ValueError("unknown prop scale shot")
        scale_specs[metric.shot_id].append(metric)
        # Keep an explicit scale-only shot fail-closed if no frame target was
        # declared for it. The metric evaluator will report missing identity
        # evidence instead of silently dropping the requirement.
        groups.setdefault(metric.shot_id, {})

    for key, targets in groups.items():
        shot = report["shots"][key]
        references, observations, matches = [], [], []
        for target in targets.values():
            image, points, detected = _measure(target, inventory, root)
            references.append(image)
            observations.extend(points)
            matches.append(detected)
        # Missing stage marks can filter out all segments but one. A frame of
        # the whole shot cannot be attributed to the remaining segment.
        if shot.get("camera_reference_count", 0) > 1:
            result = {"status": "NOT_EVALUATED", "reason": "ambiguous_camera",
                      "can_submit": False, "tolerance_x": plan.tolerance_x, "comparisons": []}
        else:
            result = compare_reference_alignment(
                shot.get("blocking"), references, observations, tolerance_x=plan.tolerance_x
            )
        result.update(scope="horizontal_points_only", measurements=matches,
                      draft_sha256=plan.draft_sha256, plan_sha256=sha256(spec).hexdigest())
        if scale_specs[key]:
            scale_results = _prop_scale_compatibility(scale_specs[key], matches)
            result["prop_scale_compatibility"] = [
                item.model_dump(mode="json") for item in scale_results
            ]
            result["scope"] = "horizontal_points_and_prop_scale"
            for item in scale_results:
                if item.status != "PASS":
                    code = f"reference_alignment.prop_scale_compatibility.{item.reason}"
                    shot["design_gaps"].append(code)
                    report["design_gaps"].append(f"{key}:{code}")
        shot["reference_alignment"] = result
        if result["status"] != "PASS":
            code = "reference_alignment." + result["reason"]
            shot["design_gaps"].append(code)
            report["design_gaps"].append(f"{key}:{code}")
