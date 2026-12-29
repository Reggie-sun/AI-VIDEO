"""Shot-scoped prop scale contracts and fail-closed evidence evaluation.

The Registry owns media bytes and pixel dimensions. This module owns the
shot-scoped relationship between an asset bounding box and a reference box.
Physical scale is evidence, so every result is bound to exact asset/reference
SHA-256 identities and a sealed metric specification.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated, Literal

from pydantic import Field, model_validator

from ai_video.production.artifact_contracts import StrictModel
from ai_video.production.hashing import canonical_sha256

_SHA256 = r"^[0-9a-f]{64}$"
_SAFE_ID = r"^[A-Za-z0-9._:/-]{1,256}$"
_Number = Annotated[float, Field(strict=True, allow_inf_nan=False)]
_Positive = Annotated[_Number, Field(gt=0)]
_Normalized = Annotated[_Number, Field(ge=0, le=1)]


class NormalizedBoundingBox(StrictModel):
    """A non-empty bounding box in normalized image coordinates."""

    x_min: _Normalized
    y_min: _Normalized
    x_max: _Normalized
    y_max: _Normalized

    @model_validator(mode="after")
    def _ordered(self) -> "NormalizedBoundingBox":
        if self.x_max <= self.x_min or self.y_max <= self.y_min:
            raise ValueError("normalized bounding box must have positive width and height")
        return self

    @property
    def width(self) -> float:
        return self.x_max - self.x_min

    @property
    def height(self) -> float:
        return self.y_max - self.y_min


class AssetMetricSpec(StrictModel):
    """Immutable metric policy for one prop/reference pair in one Shot."""

    schema_version: Literal["prop-scale-asset-metric/1"] = "prop-scale-asset-metric/1"
    shot_id: str = Field(pattern=_SAFE_ID)
    shot_content_hash: str = Field(pattern=_SHA256)
    asset_sha256: str = Field(pattern=_SHA256)
    reference_sha256: str = Field(pattern=_SHA256)
    asset_bbox: NormalizedBoundingBox
    reference_bbox: NormalizedBoundingBox
    asset_width_px: int | None = Field(default=None, strict=True, gt=0)
    asset_height_px: int | None = Field(default=None, strict=True, gt=0)
    reference_width_px: int | None = Field(default=None, strict=True, gt=0)
    reference_height_px: int | None = Field(default=None, strict=True, gt=0)
    axis: Literal["width", "height"] = "width"
    mode: Literal["relative_ratio", "known_length"]
    expected_ratio: _Positive | None = None
    known_reference_length_m: _Positive | None = None
    expected_asset_length_m: _Positive | None = None
    tolerance: _Number = Field(strict=True, ge=0, allow_inf_nan=False)
    content_hash: str = Field(pattern=_SHA256)

    @model_validator(mode="after")
    def _mode_fields(self) -> "AssetMetricSpec":
        if self.mode == "relative_ratio":
            if self.expected_ratio is None:
                raise ValueError("relative_ratio requires expected_ratio")
            if self.known_reference_length_m is not None or self.expected_asset_length_m is not None:
                raise ValueError("relative_ratio cannot contain known-length calibration")
        elif self.expected_ratio is not None:
            raise ValueError("known_length cannot contain expected_ratio")
        if self.mode == "known_length" and (
            self.known_reference_length_m is None or self.expected_asset_length_m is None
        ):
            raise ValueError("known_length requires reference and expected asset lengths")
        dimensions = (
            self.asset_width_px,
            self.asset_height_px,
            self.reference_width_px,
            self.reference_height_px,
        )
        if any(value is not None for value in dimensions) and any(value is None for value in dimensions):
            raise ValueError("pixel dimensions must be supplied for both asset and reference")
        expected = canonical_sha256(self.model_dump(mode="json", exclude={"content_hash"}))
        if self.content_hash != expected:
            raise ValueError("asset metric spec content hash is invalid")
        return self

    @classmethod
    def create(cls, **values: object) -> "AssetMetricSpec":
        normalized = dict(values)
        for field in ("asset_bbox", "reference_bbox"):
            if isinstance(normalized.get(field), Mapping):
                normalized[field] = NormalizedBoundingBox.model_validate(normalized[field])
        provisional = cls.model_construct(**normalized, content_hash="0" * 64)
        data = provisional.model_dump(mode="json", exclude={"content_hash"})
        return cls.model_validate({**data, "content_hash": canonical_sha256(data)})

    @classmethod
    def reopen(cls, payload: bytes | str | Mapping[str, object]) -> "AssetMetricSpec":
        if isinstance(payload, Mapping):
            return cls.model_validate(payload)
        return cls.model_validate_json(payload)


class PixelScaleCompatibility(StrictModel):
    """Measured pixel-space ratio and compatibility status."""

    schema_version: Literal["prop-scale-pixel-compatibility/1"] = (
        "prop-scale-pixel-compatibility/1"
    )
    asset_sha256: str = Field(pattern=_SHA256)
    reference_sha256: str = Field(pattern=_SHA256)
    axis: Literal["width", "height"]
    asset_span_normalized: _Positive
    reference_span_normalized: _Positive
    measured_ratio: _Positive | None = None
    expected_ratio: _Positive | None = None
    tolerance: _Number = Field(strict=True, ge=0, allow_inf_nan=False)
    status: Literal["PASS", "FAIL", "NOT_EVALUATED"]
    reason: str = Field(min_length=1)
    content_hash: str = Field(pattern=_SHA256)

    @model_validator(mode="after")
    def _sealed(self) -> "PixelScaleCompatibility":
        expected = canonical_sha256(self.model_dump(mode="json", exclude={"content_hash"}))
        if self.content_hash != expected:
            raise ValueError("pixel compatibility content hash is invalid")
        return self

    @classmethod
    def create(cls, **values: object) -> "PixelScaleCompatibility":
        provisional = cls.model_construct(**values, content_hash="0" * 64)
        data = provisional.model_dump(mode="json", exclude={"content_hash"})
        return cls.model_validate({**data, "content_hash": canonical_sha256(data)})

    @classmethod
    def reopen(cls, payload: bytes | str | Mapping[str, object]) -> "PixelScaleCompatibility":
        if isinstance(payload, Mapping):
            return cls.model_validate(payload)
        return cls.model_validate_json(payload)


class PropScaleEvidence(StrictModel):
    """Shot-bound scale evidence with a sealed evaluator outcome."""

    schema_version: Literal["prop-scale-evidence/1"] = "prop-scale-evidence/1"
    shot_id: str = Field(pattern=_SAFE_ID)
    shot_content_hash: str = Field(pattern=_SHA256)
    asset_sha256: str = Field(pattern=_SHA256)
    reference_sha256: str = Field(pattern=_SHA256)
    metric_spec_content_hash: str = Field(pattern=_SHA256)
    mode: Literal["relative_ratio", "known_length"]
    axis: Literal["width", "height"]
    measured_ratio: _Positive | None = None
    measured_asset_length_m: _Positive | None = None
    expected_ratio: _Positive | None = None
    expected_asset_length_m: _Positive | None = None
    tolerance: _Number = Field(strict=True, ge=0, allow_inf_nan=False)
    status: Literal["PASS", "FAIL", "NOT_EVALUATED"]
    reason: str = Field(min_length=1)
    content_hash: str = Field(pattern=_SHA256)

    @model_validator(mode="after")
    def _sealed(self) -> "PropScaleEvidence":
        expected = canonical_sha256(self.model_dump(mode="json", exclude={"content_hash"}))
        if self.content_hash != expected:
            raise ValueError("prop scale evidence content hash is invalid")
        return self

    @classmethod
    def create(cls, **values: object) -> "PropScaleEvidence":
        provisional = cls.model_construct(**values, content_hash="0" * 64)
        data = provisional.model_dump(mode="json", exclude={"content_hash"})
        return cls.model_validate({**data, "content_hash": canonical_sha256(data)})

    @classmethod
    def reopen(cls, payload: bytes | str | Mapping[str, object]) -> "PropScaleEvidence":
        if isinstance(payload, Mapping):
            return cls.model_validate(payload)
        return cls.model_validate_json(payload)


def _span(box: NormalizedBoundingBox, axis: str) -> float:
    return box.width if axis == "width" else box.height


def _pixel_span(spec: AssetMetricSpec, *, reference: bool) -> float:
    box = spec.reference_bbox if reference else spec.asset_bbox
    span = _span(box, spec.axis)
    if spec.axis == "width":
        pixels = spec.reference_width_px if reference else spec.asset_width_px
    else:
        pixels = spec.reference_height_px if reference else spec.asset_height_px
    return span * pixels if pixels is not None else span


def evaluate_pixel_scale_compatibility(
    spec: AssetMetricSpec,
    *,
    asset_sha256: str | None = None,
    reference_sha256: str | None = None,
) -> PixelScaleCompatibility:
    """Compare normalized asset/reference spans under a strict metric spec."""
    asset_sha = spec.asset_sha256 if asset_sha256 is None else asset_sha256
    reference_sha = spec.reference_sha256 if reference_sha256 is None else reference_sha256
    asset_normalized = _span(spec.asset_bbox, spec.axis)
    reference_normalized = _span(spec.reference_bbox, spec.axis)
    asset_span = _pixel_span(spec, reference=False)
    reference_span = _pixel_span(spec, reference=True)
    if asset_sha != spec.asset_sha256 or reference_sha != spec.reference_sha256:
        return PixelScaleCompatibility.create(
            asset_sha256=asset_sha,
            reference_sha256=reference_sha,
            axis=spec.axis,
            asset_span_normalized=asset_normalized,
            reference_span_normalized=reference_normalized,
            measured_ratio=None,
            expected_ratio=spec.expected_ratio,
            tolerance=spec.tolerance,
            status="NOT_EVALUATED",
            reason="asset_or_reference_sha_mismatch",
        )
    ratio = asset_span / reference_span
    expected = spec.expected_ratio if spec.mode == "relative_ratio" else None
    if expected is None:
        return PixelScaleCompatibility.create(
            asset_sha256=asset_sha,
            reference_sha256=reference_sha,
            axis=spec.axis,
            asset_span_normalized=asset_normalized,
            reference_span_normalized=reference_normalized,
            measured_ratio=ratio,
            expected_ratio=None,
            tolerance=spec.tolerance,
            status="NOT_EVALUATED",
            reason="known_length_requires_physical_calibration",
        )
    status = "PASS" if abs(ratio - expected) <= spec.tolerance else "FAIL"
    return PixelScaleCompatibility.create(
        asset_sha256=asset_sha,
        reference_sha256=reference_sha,
        axis=spec.axis,
        asset_span_normalized=asset_normalized,
        reference_span_normalized=reference_normalized,
        measured_ratio=ratio,
        expected_ratio=expected,
        tolerance=spec.tolerance,
        status=status,
        reason="within_tolerance" if status == "PASS" else "ratio_out_of_tolerance",
    )


def evaluate_prop_scale_evidence(
    spec: AssetMetricSpec,
    *,
    asset_sha256: str | None = None,
    reference_sha256: str | None = None,
) -> PropScaleEvidence:
    """Evaluate relative or known-length prop scale without guessing missing proof."""
    asset_sha = spec.asset_sha256 if asset_sha256 is None else asset_sha256
    reference_sha = spec.reference_sha256 if reference_sha256 is None else reference_sha256
    asset_span = _pixel_span(spec, reference=False)
    reference_span = _pixel_span(spec, reference=True)
    ratio = asset_span / reference_span
    common = dict(
        shot_id=spec.shot_id,
        shot_content_hash=spec.shot_content_hash,
        asset_sha256=asset_sha,
        reference_sha256=reference_sha,
        metric_spec_content_hash=spec.content_hash,
        mode=spec.mode,
        axis=spec.axis,
        measured_ratio=ratio,
        measured_asset_length_m=None,
        expected_ratio=spec.expected_ratio,
        expected_asset_length_m=spec.expected_asset_length_m,
        tolerance=spec.tolerance,
    )
    if asset_sha != spec.asset_sha256 or reference_sha != spec.reference_sha256:
        return PropScaleEvidence.create(**common, status="NOT_EVALUATED", reason="asset_or_reference_sha_mismatch")
    if spec.mode == "relative_ratio":
        status = "PASS" if abs(ratio - spec.expected_ratio) <= spec.tolerance else "FAIL"
        reason = "within_tolerance" if status == "PASS" else "ratio_out_of_tolerance"
        return PropScaleEvidence.create(**common, status=status, reason=reason)
    measured_length = ratio * spec.known_reference_length_m
    common["measured_asset_length_m"] = measured_length
    status = "PASS" if abs(measured_length - spec.expected_asset_length_m) <= spec.tolerance else "FAIL"
    reason = "within_tolerance" if status == "PASS" else "length_out_of_tolerance"
    return PropScaleEvidence.create(**common, status=status, reason=reason)


def reopen_prop_scale_evidence(payload: bytes | str | Mapping[str, object]) -> PropScaleEvidence:
    return PropScaleEvidence.reopen(payload)


# Short aliases for callers that use the contract name as the operation.
evaluate_pixel_scale = evaluate_pixel_scale_compatibility
evaluate_prop_scale = evaluate_prop_scale_evidence
