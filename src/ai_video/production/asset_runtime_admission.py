"""Canonical runtime seam for asset-layer admission.

The desktop audit remains a report producer. This module is the production-side
consumer that fail-closes before a provider intent is minted. The paid-provider
committer keeps an explicit ``legacy`` mode for existing non-asset callers. Any
asset caller must pass ``preview`` or ``production`` admission explicitly.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from scripts.asset_constraint_contract import require_submit_allowed

from .asset_payload_fidelity import PayloadFidelityReceipt
from .asset_semantic_review import (
    AssetSemanticReviewContract,
    AssetSemanticReviewReceipt,
    adjudicate_asset_semantic_review,
)


class AssetRuntimeAdmissionBlocked(ValueError):
    """Raised when asset evidence cannot authorize a provider lifecycle step."""


@dataclass(frozen=True)
class AssetRuntimeAdmission:
    audit_report: Mapping[str, Any]
    payload_receipt: PayloadFidelityReceipt
    semantic_contract: AssetSemanticReviewContract | None = None
    semantic_receipt: AssetSemanticReviewReceipt | None = None
    exact_output_sha256: str | None = None


def require_preview_admission(admission: AssetRuntimeAdmission) -> None:
    """Authorize only the preview-level provider call."""

    _require_report(admission.audit_report)
    receipt = admission.payload_receipt
    if receipt.status != "PASS" or receipt.binding_scope != "transport_wire":
        raise AssetRuntimeAdmissionBlocked("preview requires a transport_wire PASS payload receipt")
    if not receipt.wire_body_sha256:
        raise AssetRuntimeAdmissionBlocked("preview requires a wire body hash")
    _check_report_hashes(admission.audit_report, receipt)


def require_production_admission(admission: AssetRuntimeAdmission) -> None:
    """Authorize production only after preview evidence and exact-output review."""

    require_preview_admission(admission)
    if admission.semantic_contract is None or admission.semantic_receipt is None:
        raise AssetRuntimeAdmissionBlocked("production requires an exact-output semantic receipt")
    if not admission.exact_output_sha256:
        raise AssetRuntimeAdmissionBlocked("production requires an exact output hash")
    verdict = adjudicate_asset_semantic_review(
        admission.semantic_contract,
        admission.semantic_receipt,
        expected_output_sha256=admission.exact_output_sha256,
    )
    if verdict != "PASS":
        raise AssetRuntimeAdmissionBlocked(f"production semantic gate is {verdict}")
    if admission.semantic_receipt.request_hash != admission.payload_receipt.request_hash:
        raise AssetRuntimeAdmissionBlocked("semantic and payload request hashes differ")
    if admission.semantic_receipt.constraint_package_hash != admission.semantic_contract.constraint_package_hash:
        raise AssetRuntimeAdmissionBlocked("semantic receipt constraint package hash differs")
    if admission.payload_receipt.constraint_package_hash != admission.semantic_contract.constraint_package_hash:
        raise AssetRuntimeAdmissionBlocked("payload receipt constraint package hash differs")


def _require_report(report: Mapping[str, Any]) -> None:
    try:
        require_submit_allowed(report)
    except Exception as exc:
        raise AssetRuntimeAdmissionBlocked(str(exc)) from exc


def _check_report_hashes(report: Mapping[str, Any], receipt: PayloadFidelityReceipt) -> None:
    selected = report.get("selected_compile_audit")
    if not isinstance(selected, Mapping):
        raise AssetRuntimeAdmissionBlocked("selected compile audit is missing")
    report_request = selected.get("request_hash") or report.get("request_hash")
    if report_request and report_request != receipt.request_hash:
        raise AssetRuntimeAdmissionBlocked("payload request hash differs from audit report")
    report_package = selected.get("constraint_package_hash") or report.get("constraint_package_hash")
    if report_package and receipt.constraint_package_hash != report_package:
        raise AssetRuntimeAdmissionBlocked("payload constraint package hash differs from audit report")


__all__ = [
    "AssetRuntimeAdmission",
    "AssetRuntimeAdmissionBlocked",
    "require_preview_admission",
    "require_production_admission",
]
