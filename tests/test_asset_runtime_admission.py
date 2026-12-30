from __future__ import annotations

import pytest

from ai_video.production.asset_payload_fidelity import create_payload_fidelity_receipt
from ai_video.production.asset_runtime_admission import (
    AssetRuntimeAdmission,
    AssetRuntimeAdmissionBlocked,
    require_preview_admission,
    require_production_admission,
)
from ai_video.production.asset_semantic_review import (
    AssetSemanticReviewContract,
    AssetSemanticReviewReceipt,
    SemanticReviewFinding,
    SemanticReviewRequirement,
)


HASH = "a" * 64
OUTPUT = "b" * 64


def _contract() -> AssetSemanticReviewContract:
    requirements = tuple(
        SemanticReviewRequirement(
            requirement_id=name,
            dimension=dimension,
            observable=f"observe {name}",
            proof_kind="human" if dimension != "spatial" else "evaluator",
            requires_audio_review=dimension in {"audio", "performance", "audience"},
        )
        for name, dimension in (
            ("space", "spatial"),
            ("performance", "performance"),
            ("audio", "audio"),
            ("audience", "audience"),
        )
    )
    return AssetSemanticReviewContract.create(
        shot_id="shot-1", request_hash=HASH, constraint_package_hash=HASH,
        requirements=requirements,
    )


def _payload():
    return create_payload_fidelity_receipt(
        request_hash=HASH,
        constraint_package_hash=HASH,
        expected_prompt="keep the authored constraint",
        binding_scope="transport_wire",
        wire_body_sha256=HASH,
        actual_payload={"native_prompt": "keep the authored constraint", "reference_order": []},
    )


def _report():
    return {
        "schema_version": "asset-constraint-audit/1",
        "source_hashes": {key: HASH for key in ("draft", "preflight", "typed_package", "selected_compile", "asset_manifest")},
        "selected_compile_audit": {"decision": "pass", "can_submit": True, "request_hash": HASH, "constraint_package_hash": HASH},
        "constraint_coverage": [{"status": "EXPRESSED"}],
        "blockers": [],
        "can_submit": True,
        "decision": "pass",
    }


def _receipt(contract: AssetSemanticReviewContract, output: str = OUTPUT):
    findings = tuple(
        SemanticReviewFinding(
            requirement_id=item.requirement_id,
            verdict="pass",
            proof_kind=item.proof_kind,
            observation="observed",
            evidence_sha256=(HASH,),
        )
        for item in contract.requirements
    )
    return AssetSemanticReviewReceipt.create(
        contract=contract, output_sha256=output, reviewer_id="human-1",
        reviewer_kind="human", viewing_mode="full_playback",
        viewing_speed_milli=1000, audio_reviewed=True, findings=findings,
    )


def test_preview_requires_wire_payload(monkeypatch) -> None:
    monkeypatch.setattr(
        "ai_video.production.asset_runtime_admission.require_submit_allowed", lambda report: None
    )
    require_preview_admission(AssetRuntimeAdmission(_report(), _payload()))
    offline = _payload().model_copy(update={"binding_scope": "offline_pre_transport", "status": "DIAGNOSTIC_ONLY", "wire_body_sha256": None})
    with pytest.raises(AssetRuntimeAdmissionBlocked, match="transport_wire"):
        require_preview_admission(AssetRuntimeAdmission(_report(), offline))


def test_production_requires_exact_output_hash(monkeypatch) -> None:
    monkeypatch.setattr(
        "ai_video.production.asset_runtime_admission.require_submit_allowed", lambda report: None
    )
    contract = _contract()
    admission = AssetRuntimeAdmission(_report(), _payload(), contract, _receipt(contract), OUTPUT)
    require_production_admission(admission)
    with pytest.raises(AssetRuntimeAdmissionBlocked, match="semantic gate"):
        require_production_admission(
            AssetRuntimeAdmission(_report(), _payload(), contract, _receipt(contract), "c" * 64)
        )


def test_production_rejects_missing_package_binding(monkeypatch) -> None:
    monkeypatch.setattr(
        "ai_video.production.asset_runtime_admission.require_submit_allowed", lambda report: None
    )
    contract = _contract()
    payload = _payload().model_copy(update={"constraint_package_hash": None})
    with pytest.raises(AssetRuntimeAdmissionBlocked, match="constraint package hash"):
        require_production_admission(
            AssetRuntimeAdmission(_report(), payload, contract, _receipt(contract), OUTPUT)
        )
