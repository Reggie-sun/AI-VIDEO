"""Exact-output semantic review contract for asset-layer acceptance.

This module records review identity and findings. It does not inspect media,
choose a reviewer, or grant lifecycle authority.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from ai_video.production.artifact_contracts import StrictModel
from ai_video.production.hashing import canonical_sha256

_SHA256 = r"^[0-9a-f]{64}$"
_DIMENSIONS = {"spatial", "performance", "audio", "audience"}


class SemanticReviewRequirement(StrictModel):
    requirement_id: str = Field(min_length=1)
    dimension: Literal["spatial", "performance", "audio", "audience"]
    observable: str = Field(min_length=1)
    proof_kind: Literal["human", "evaluator"]
    requires_full_playback: bool = True
    requires_audio_review: bool = False

    @model_validator(mode="after")
    def _validate_requirement(self) -> "SemanticReviewRequirement":
        if not self.observable.strip():
            raise ValueError("semantic review observable must not be blank")
        if self.dimension == "audience" and self.proof_kind != "human":
            raise ValueError("audience understanding requires human proof")
        if self.requires_audio_review and self.dimension not in {"audio", "performance", "audience"}:
            raise ValueError("audio review is only applicable to audio, performance, or audience checks")
        return self


class AssetSemanticReviewContract(StrictModel):
    schema_version: Literal["asset-semantic-review/1"] = "asset-semantic-review/1"
    shot_id: str = Field(min_length=1)
    request_hash: str = Field(pattern=_SHA256)
    constraint_package_hash: str = Field(pattern=_SHA256)
    requirements: tuple[SemanticReviewRequirement, ...] = Field(min_length=4)
    contract_hash: str = Field(pattern=_SHA256)

    @model_validator(mode="after")
    def _validate_contract(self) -> "AssetSemanticReviewContract":
        ids = [item.requirement_id for item in self.requirements]
        if len(ids) != len(set(ids)):
            raise ValueError("semantic review requirement IDs must be unique")
        dimensions = {item.dimension for item in self.requirements}
        if dimensions != _DIMENSIONS:
            raise ValueError("semantic review contract must cover spatial, performance, audio, and audience dimensions")
        expected = canonical_sha256(self.model_dump(mode="json", exclude={"contract_hash"}))
        if self.contract_hash != expected:
            raise ValueError("semantic review contract_hash does not match contract content")
        return self

    @classmethod
    def create(
        cls,
        *,
        shot_id: str,
        request_hash: str,
        constraint_package_hash: str,
        requirements: tuple[SemanticReviewRequirement, ...],
    ) -> "AssetSemanticReviewContract":
        draft = cls.model_construct(
            schema_version="asset-semantic-review/1",
            shot_id=shot_id,
            request_hash=request_hash,
            constraint_package_hash=constraint_package_hash,
            requirements=requirements,
            contract_hash="0" * 64,
        )
        body = draft.model_dump(mode="json", exclude={"contract_hash"})
        return cls.model_validate({**body, "contract_hash": canonical_sha256(body)})


class SemanticReviewFinding(StrictModel):
    requirement_id: str = Field(min_length=1)
    verdict: Literal["pass", "fail", "not_evaluated"]
    proof_kind: Literal["human", "evaluator"]
    observation: str = Field(min_length=1)
    evidence_sha256: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_finding(self) -> "SemanticReviewFinding":
        if not self.observation.strip():
            raise ValueError("semantic review observation must not be blank")
        if any(len(item) != 64 or any(char not in "0123456789abcdef" for char in item) for item in self.evidence_sha256):
            raise ValueError("semantic review evidence hashes must be lowercase SHA-256")
        return self


class AssetSemanticReviewReceipt(StrictModel):
    schema_version: Literal["asset-semantic-review-receipt/1"] = "asset-semantic-review-receipt/1"
    contract_hash: str = Field(pattern=_SHA256)
    request_hash: str = Field(pattern=_SHA256)
    constraint_package_hash: str | None = Field(default=None, pattern=_SHA256)
    output_sha256: str = Field(pattern=_SHA256)
    reviewer_id: str = Field(min_length=1)
    reviewer_kind: Literal["human", "evaluator"]
    viewing_mode: Literal["full_playback", "sampled_frames"]
    viewing_speed_milli: int = Field(strict=True, gt=0)
    audio_reviewed: bool
    findings: tuple[SemanticReviewFinding, ...] = Field(min_length=4)
    receipt_hash: str = Field(pattern=_SHA256)

    @model_validator(mode="after")
    def _validate_receipt(self) -> "AssetSemanticReviewReceipt":
        ids = [item.requirement_id for item in self.findings]
        if len(ids) != len(set(ids)):
            raise ValueError("semantic review finding IDs must be unique")
        expected = canonical_sha256(self.model_dump(mode="json", exclude={"receipt_hash"}))
        if self.receipt_hash != expected:
            raise ValueError("semantic review receipt_hash does not match receipt content")
        return self

    @classmethod
    def create(
        cls,
        *,
        contract: AssetSemanticReviewContract,
        output_sha256: str,
        reviewer_id: str,
        reviewer_kind: Literal["human", "evaluator"],
        viewing_mode: Literal["full_playback", "sampled_frames"],
        viewing_speed_milli: int,
        audio_reviewed: bool,
        findings: tuple[SemanticReviewFinding, ...],
    ) -> "AssetSemanticReviewReceipt":
        draft = cls.model_construct(
            schema_version="asset-semantic-review-receipt/1",
            contract_hash=contract.contract_hash,
            request_hash=contract.request_hash,
            constraint_package_hash=contract.constraint_package_hash,
            output_sha256=output_sha256,
            reviewer_id=reviewer_id,
            reviewer_kind=reviewer_kind,
            viewing_mode=viewing_mode,
            viewing_speed_milli=viewing_speed_milli,
            audio_reviewed=audio_reviewed,
            findings=findings,
            receipt_hash="0" * 64,
        )
        body = draft.model_dump(mode="json", exclude={"receipt_hash"})
        return cls.model_validate({**body, "receipt_hash": canonical_sha256(body)})


def adjudicate_asset_semantic_review(
    contract: AssetSemanticReviewContract,
    receipt: AssetSemanticReviewReceipt,
    *,
    expected_output_sha256: str | None = None,
) -> Literal["PASS", "FAIL", "NOT_EVALUATED"]:
    """Return a verdict only when the receipt covers this exact contract and output."""

    if (
        receipt.contract_hash != contract.contract_hash
        or receipt.request_hash != contract.request_hash
        or receipt.constraint_package_hash not in {None, contract.constraint_package_hash}
        or (expected_output_sha256 is not None and receipt.output_sha256 != expected_output_sha256)
    ):
        return "NOT_EVALUATED"
    by_id = {item.requirement_id: item for item in contract.requirements}
    if set(by_id) != {item.requirement_id for item in receipt.findings}:
        return "NOT_EVALUATED"
    for finding in receipt.findings:
        requirement = by_id[finding.requirement_id]
        if finding.proof_kind != requirement.proof_kind:
            return "NOT_EVALUATED"
        if requirement.requires_full_playback and (
            receipt.viewing_mode != "full_playback" or receipt.viewing_speed_milli != 1000
        ):
            return "NOT_EVALUATED"
        if requirement.requires_audio_review and not receipt.audio_reviewed:
            return "NOT_EVALUATED"
    if any(item.verdict == "fail" for item in receipt.findings):
        return "FAIL"
    if any(item.verdict != "pass" for item in receipt.findings):
        return "NOT_EVALUATED"
    return "PASS"


__all__ = [
    "AssetSemanticReviewContract",
    "AssetSemanticReviewReceipt",
    "SemanticReviewFinding",
    "SemanticReviewRequirement",
    "adjudicate_asset_semantic_review",
]
