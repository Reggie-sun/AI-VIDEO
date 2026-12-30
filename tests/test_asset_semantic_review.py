from __future__ import annotations

import pytest

from ai_video.production.asset_semantic_review import (
    AssetSemanticReviewContract,
    AssetSemanticReviewReceipt,
    SemanticReviewFinding,
    SemanticReviewRequirement,
    adjudicate_asset_semantic_review,
)


HASHES = {
    "request": "1" * 64,
    "package": "2" * 64,
    "output": "3" * 64,
    "evidence": "4" * 64,
}


def _requirements() -> tuple[SemanticReviewRequirement, ...]:
    return (
        SemanticReviewRequirement(
            requirement_id="spatial-axis",
            dimension="spatial",
            observable="Both developers remain on their declared screen sides and the split axis remains readable.",
            proof_kind="evaluator",
        ),
        SemanticReviewRequirement(
            requirement_id="performance-beats",
            dimension="performance",
            observable="The two performers show the authored trigger, reaction, and settle beats.",
            proof_kind="human",
            requires_audio_review=True,
        ),
        SemanticReviewRequirement(
            requirement_id="audio-delivery",
            dimension="audio",
            observable="Dialogue, failure alert, keyboard bed, and delivery timing are audible and ordered.",
            proof_kind="human",
            requires_audio_review=True,
        ),
        SemanticReviewRequirement(
            requirement_id="audience-understanding",
            dimension="audience",
            observable="A viewer can explain the same task, the failure, and the correction without director context.",
            proof_kind="human",
            requires_audio_review=True,
        ),
    )


def _contract() -> AssetSemanticReviewContract:
    return AssetSemanticReviewContract.create(
        shot_id="act2-split",
        request_hash=HASHES["request"],
        constraint_package_hash=HASHES["package"],
        requirements=_requirements(),
    )


def _receipt(contract: AssetSemanticReviewContract, *, verdict="pass", output=None):
    findings = tuple(
        SemanticReviewFinding(
            requirement_id=item.requirement_id,
            verdict=verdict,
            proof_kind=item.proof_kind,
            observation=f"Observed {item.requirement_id}",
            evidence_sha256=(HASHES["evidence"],),
        )
        for item in contract.requirements
    )
    return AssetSemanticReviewReceipt.create(
        contract=contract,
        output_sha256=output or HASHES["output"],
        reviewer_id="reviewer-1",
        reviewer_kind="human",
        viewing_mode="full_playback",
        viewing_speed_milli=1000,
        audio_reviewed=True,
        findings=findings,
    )


def test_contract_requires_all_four_semantic_dimensions() -> None:
    contract = _contract()
    assert contract.contract_hash != "0" * 64
    assert {item.dimension for item in contract.requirements} == {
        "spatial", "performance", "audio", "audience"
    }


def test_receipt_binds_exact_request_and_output_identity() -> None:
    contract = _contract()
    receipt = _receipt(contract)
    assert receipt.contract_hash == contract.contract_hash
    assert adjudicate_asset_semantic_review(contract, receipt) == "PASS"
    assert adjudicate_asset_semantic_review(
        contract, receipt, expected_output_sha256=HASHES["output"]
    ) == "PASS"
    assert adjudicate_asset_semantic_review(
        contract, receipt, expected_output_sha256="9" * 64
    ) == "NOT_EVALUATED"


def test_missing_finding_is_not_evaluated() -> None:
    contract = _contract()
    receipt = _receipt(contract)
    partial = receipt.model_copy(update={"findings": receipt.findings[:-1]})
    assert adjudicate_asset_semantic_review(contract, partial) == "NOT_EVALUATED"


def test_failed_finding_fails_exact_output_review() -> None:
    contract = _contract()
    receipt = _receipt(contract, verdict="fail")
    assert adjudicate_asset_semantic_review(contract, receipt) == "FAIL"


def test_sampled_frames_cannot_pass_full_playback_requirements() -> None:
    contract = _contract()
    receipt = _receipt(contract).model_copy(update={"viewing_mode": "sampled_frames"})
    assert adjudicate_asset_semantic_review(contract, receipt) == "NOT_EVALUATED"


def test_wrong_request_identity_is_not_evaluated() -> None:
    contract = _contract()
    receipt = _receipt(contract).model_copy(update={"request_hash": "9" * 64})
    assert adjudicate_asset_semantic_review(contract, receipt) == "NOT_EVALUATED"


def test_audience_requirement_cannot_use_evaluator_proof() -> None:
    with pytest.raises(ValueError, match="audience understanding"):
        SemanticReviewRequirement(
            requirement_id="audience",
            dimension="audience",
            observable="Understand the scene",
            proof_kind="evaluator",
        )
