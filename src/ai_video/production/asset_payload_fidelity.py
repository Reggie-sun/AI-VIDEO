"""Final-adapter payload fidelity receipts for asset-layer constraints."""
from __future__ import annotations
import hashlib
import json
import re
from collections.abc import Mapping
from typing import Any
from pydantic import Field, model_validator
from ai_video.production.artifact_contracts import StrictModel

_SHA256 = r"^[0-9a-f]{64}$"

def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")

def _sha(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()

def _text_sha(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()

def _units(value: str) -> int:
    return len(value.encode("utf-16-le")) // 2

class PayloadFidelityReceipt(StrictModel):
    schema_version: str = "asset-payload-fidelity/1"
    request_hash: str = Field(pattern=_SHA256)
    constraint_package_hash: str | None = Field(default=None, pattern=_SHA256)
    binding_scope: str = "offline_pre_transport"
    expected_prompt_sha256: str = Field(pattern=_SHA256)
    actual_prompt_sha256: str = Field(pattern=_SHA256)
    payload_sha256: str = Field(pattern=_SHA256)
    wire_body_sha256: str | None = Field(default=None, pattern=_SHA256)
    expected_prompt_utf16_units: int = Field(strict=True, ge=0)
    actual_prompt_utf16_units: int = Field(strict=True, ge=0)
    expected_reference_order: tuple[str, ...] = ()
    actual_reference_order: tuple[str, ...] = ()
    missing_constraint_ids: tuple[str, ...] = ()
    reordered_references: bool = False
    truncated_prompt: bool = False
    conflict_paths: tuple[str, ...] = ()
    status: str = "FAIL"
    receipt_hash: str = Field(pattern=_SHA256)

    @model_validator(mode="after")
    def _validate(self) -> "PayloadFidelityReceipt":
        expected = not (
            self.missing_constraint_ids
            or self.reordered_references
            or self.truncated_prompt
            or self.conflict_paths
            or self.expected_prompt_sha256 != self.actual_prompt_sha256
            or self.expected_reference_order != self.actual_reference_order
        )
        if self.binding_scope not in {"offline_pre_transport", "transport_wire"}:
            raise ValueError("invalid payload fidelity binding_scope")
        if self.status not in {"PASS", "FAIL", "DIAGNOSTIC_ONLY"}:
            raise ValueError("payload fidelity status must be PASS, FAIL, or DIAGNOSTIC_ONLY")
        if self.binding_scope == "transport_wire" and self.wire_body_sha256 is None:
            raise ValueError("transport_wire receipts require wire_body_sha256")
        if self.binding_scope == "offline_pre_transport" and self.status == "PASS":
            raise ValueError("offline_pre_transport cannot report PASS")
        if self.status == "PASS" and not expected:
            raise ValueError("PASS payload fidelity receipt contains a mismatch")
        if self.status == "FAIL" and expected:
            raise ValueError("FAIL payload fidelity receipt has no mismatch")
        body = self.model_dump(mode="json", exclude={"receipt_hash"})
        if self.receipt_hash != _sha(body):
            raise ValueError("payload fidelity receipt_hash does not match receipt")
        return self

    @classmethod
    def create(cls, **values: Any) -> "PayloadFidelityReceipt":
        values = dict(values)
        values.setdefault("schema_version", "asset-payload-fidelity/1")
        values.setdefault("status", "FAIL")
        provisional = cls.model_construct(**values, receipt_hash="0" * 64)
        body = provisional.model_dump(mode="json", exclude={"receipt_hash"})
        return cls.model_validate({**body, "receipt_hash": _sha(body)})

def _reference_ids(payload: Mapping[str, Any]) -> tuple[str, ...]:
    refs = payload.get("reference_order")
    if not isinstance(refs, list):
        return ()
    return tuple(
        item.get("asset_id")
        for item in refs
        if isinstance(item, Mapping) and isinstance(item.get("asset_id"), str)
    )

def create_payload_fidelity_receipt(
    *,
    request_hash: str,
    constraint_package_hash: str | None = None,
    expected_prompt: str,
    binding_scope: str = "offline_pre_transport",
    wire_body_sha256: str | None = None,
    actual_payload: Mapping[str, Any],
    expected_reference_order: tuple[str, ...] = (),
    expected_constraints: Mapping[str, str] | None = None,
) -> PayloadFidelityReceipt:
    """Compare authored expectations with the final serialized adapter payload."""
    actual_prompt = actual_payload.get("native_prompt", actual_payload.get("prompt", ""))
    if not isinstance(actual_prompt, str):
        actual_prompt = ""
    expected_constraints = expected_constraints or {}
    normalized = re.sub(r"\s+", " ", actual_prompt).strip().casefold()
    missing = tuple(
        key for key, text in expected_constraints.items()
        if re.sub(r"\s+", " ", text).strip().casefold() not in normalized
    )
    actual_refs = _reference_ids(actual_payload)
    conflicts = actual_payload.get("conflict_paths", ())
    if not isinstance(conflicts, (list, tuple)):
        conflicts = ("payload.conflict_paths",)
    truncated = _units(actual_prompt) < _units(expected_prompt)
    reordered = actual_refs != tuple(expected_reference_order)
    status = "PASS" if not (missing or conflicts or truncated or reordered or _text_sha(expected_prompt) != _text_sha(actual_prompt)) else "FAIL"
    if binding_scope == "offline_pre_transport" and status == "PASS":
        status = "DIAGNOSTIC_ONLY"
    return PayloadFidelityReceipt.create(
        request_hash=request_hash,
        constraint_package_hash=constraint_package_hash,
        binding_scope=binding_scope,
        expected_prompt_sha256=_text_sha(expected_prompt),
        actual_prompt_sha256=_text_sha(actual_prompt),
        payload_sha256=_sha(actual_payload),
        wire_body_sha256=wire_body_sha256,
        expected_prompt_utf16_units=_units(expected_prompt),
        actual_prompt_utf16_units=_units(actual_prompt),
        expected_reference_order=tuple(expected_reference_order),
        actual_reference_order=actual_refs,
        missing_constraint_ids=missing,
        reordered_references=reordered,
        truncated_prompt=truncated,
        conflict_paths=tuple(str(item) for item in conflicts),
        status=status,
    )

__all__ = ["PayloadFidelityReceipt", "create_payload_fidelity_receipt"]
