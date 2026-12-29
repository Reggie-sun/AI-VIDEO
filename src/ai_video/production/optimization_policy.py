"""Provider-free machine policy for optimization evidence and adoption.

The policy is deliberately independent of any model provider. Models may emit
observations, but only these strict receipts can admit a capability cohort or
adopt a shared rule.
"""

from __future__ import annotations

import hashlib
import json
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


POLICY_VERSION = "optimization-policy-v1"
_POLICY_DESCRIPTOR = {
    "version": POLICY_VERSION,
    "required_pass_artifacts": 3,
    "required_shot_classes": 2,
    "required_held_out_passes": 1,
    "required_failure_baselines": 1,
    "requires_capability_binding": True,
    "requires_change_digest": True,
    "requires_exact_gmi_artifact": True,
    "requires_distinct_c2_receipts": True,
    "reason_codes": [
        "OVERFIT",
        "SHARED_INPUT",
        "CONFOUNDED",
        "N=1",
        "INVALID_PROVENANCE",
        "PROXY_METRIC",
        "NO_NEW_ARTIFACT",
        "NON_CONVERGED",
    ],
}
POLICY_DIGEST = hashlib.sha256(
    json.dumps(_POLICY_DESCRIPTOR, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
).hexdigest()

_SHA256 = r"^[0-9a-f]{64}$"


Verdict = Literal["PASS", "FAIL", "NOT_EVALUATED"]
Scope = Literal["GLOBAL", "LOCAL_ONLY"]
CandidateRole = Literal["pass", "failure_baseline", "negative_control"]


class OptimizationReasonCode(str, Enum):
    OVERFIT = "OVERFIT"
    SHARED_INPUT = "SHARED_INPUT"
    CONFOUNDED = "CONFOUNDED"
    N_1 = "N=1"
    INVALID_PROVENANCE = "INVALID_PROVENANCE"
    PROXY_METRIC = "PROXY_METRIC"
    NO_NEW_ARTIFACT = "NO_NEW_ARTIFACT"
    NON_CONVERGED = "NON_CONVERGED"


class OptimizationCandidate(BaseModel):
    """One exact artifact or an explicitly retained failure/negative control."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    role: CandidateRole = "pass"
    artifact_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    shot_class: str = Field(min_length=1, max_length=128)
    source_chain_id: str = Field(min_length=1, max_length=256)
    reference_chain_id: str = Field(min_length=1, max_length=256)
    state_chain_id: str = Field(min_length=1, max_length=256)
    rubric_id: str = Field(min_length=1, max_length=256)
    held_out: bool = False
    verdict: Verdict
    scope: Scope = "GLOBAL"
    reason_codes: tuple[OptimizationReasonCode, ...] = ()

    @field_validator(
        "shot_class", "source_chain_id", "reference_chain_id", "state_chain_id", "rubric_id",
        mode="before",
    )
    @classmethod
    def normalize_identity(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        normalized = value.strip()
        if normalized != value or not normalized:
            raise ValueError("optimization identity must be a non-empty normalized string")
        return normalized

    @model_validator(mode="after")
    def validate_role(self) -> "OptimizationCandidate":
        if self.role == "pass":
            if self.verdict != "PASS":
                raise ValueError("pass candidate requires PASS verdict")
            if self.scope != "GLOBAL":
                raise ValueError("pass candidate cannot be LOCAL_ONLY")
            if self.reason_codes:
                raise ValueError("pass candidate cannot carry failure reason codes")
        elif self.verdict == "PASS":
            raise ValueError("failure baseline or negative control cannot be PASS")
        return self


class C1Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    capability_id: str = Field(min_length=1, max_length=256)
    change_digest: str = Field(pattern=_SHA256)
    candidates: tuple[OptimizationCandidate, ...] = ()

    @field_validator("capability_id", mode="before")
    @classmethod
    def normalize_capability_id(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        normalized = value.strip()
        if normalized != value or not normalized:
            raise ValueError("capability_id must be a non-empty normalized string")
        return normalized


class C2AdoptionEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    capability_id: str = Field(min_length=1, max_length=256)
    change_digest: str = Field(pattern=_SHA256)
    policy_version: Literal["optimization-policy-v1"]
    policy_digest: str = Field(pattern=_SHA256)
    cohort_digest: str = Field(pattern=_SHA256)
    regression_tests_passed: bool
    regression_receipt_sha256: str = Field(pattern=_SHA256)
    spec_skill_updated: bool
    spec_skill_receipt_sha256: str = Field(pattern=_SHA256)
    independent_review_passed: bool
    independent_review_receipt_sha256: str = Field(pattern=_SHA256)
    user_confirmed: bool
    user_confirmation_receipt_sha256: str = Field(pattern=_SHA256)
    owner_verified: bool
    owner_receipt_sha256: str = Field(pattern=_SHA256)

    @field_validator("capability_id", mode="before")
    @classmethod
    def normalize_capability_id(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        normalized = value.strip()
        if normalized != value or not normalized:
            raise ValueError("capability_id must be a non-empty normalized string")
        return normalized

    @model_validator(mode="after")
    def require_distinct_receipts(self) -> "C2AdoptionEvidence":
        receipts = (
            self.regression_receipt_sha256,
            self.spec_skill_receipt_sha256,
            self.independent_review_receipt_sha256,
            self.user_confirmation_receipt_sha256,
            self.owner_receipt_sha256,
        )
        if len(set(receipts)) != len(receipts):
            raise ValueError("C2 receipt hashes must be distinct")
        return self


class OptimizationPolicyDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    policy_version: Literal["optimization-policy-v1"] = POLICY_VERSION
    policy_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    capability_id: str = Field(min_length=1, max_length=256)
    change_digest: str = Field(pattern=_SHA256)
    decision: Literal["admitted", "blocked"]
    verdict: Verdict
    scope: Scope
    can_adopt: bool
    blockers: tuple[str, ...] = ()
    next_route: str
    pass_count: int = 0
    distinct_artifacts: int = 0
    distinct_shot_classes: int = 0
    held_out_pass_count: int = 0
    failure_baseline_count: int = 0
    cohort_digest: str | None = Field(default=None, pattern=_SHA256)

    @model_validator(mode="after")
    def require_canonical_digest(self) -> "OptimizationPolicyDecision":
        if self.policy_version != POLICY_VERSION or self.policy_digest != POLICY_DIGEST:
            raise ValueError("optimization policy version or digest mismatch")
        if self.decision == "admitted":
            if self.verdict != "PASS" or self.scope != "GLOBAL":
                raise ValueError("admitted policy decision must be global PASS")
            if self.pass_count < 3 or self.distinct_artifacts < 3:
                raise ValueError("admitted policy decision lacks three pass artifacts")
            if self.distinct_shot_classes < 2 or self.held_out_pass_count < 1:
                raise ValueError("admitted policy decision lacks independent shot coverage")
            if self.failure_baseline_count < 1 or self.cohort_digest is None:
                raise ValueError("admitted policy decision lacks failure baseline or cohort binding")
            if self.can_adopt and self.next_route != "adopt":
                raise ValueError("adoptable decision must route to adopt")
            if not self.can_adopt and self.next_route != "c2_review":
                raise ValueError("C1 decision must route to c2_review")
        elif self.can_adopt:
            raise ValueError("blocked policy decision cannot be adoptable")
        return self


class OptimizationSingleCandidateEvidence(BaseModel):
    """Exact assembled evidence used by the single-shot control-plane route."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    artifact_sha256: str = Field(pattern=_SHA256)
    gmi_artifact_sha256: str = Field(pattern=_SHA256)
    gmi_scope: Literal["assembled"]
    gmi_context_provided: bool = False
    verdict: Verdict


class OptimizationSingleCandidateDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    policy_version: Literal["optimization-policy-v1"] = POLICY_VERSION
    policy_digest: str = Field(pattern=_SHA256)
    artifact_sha256: str = Field(pattern=_SHA256)
    decision: Literal["accepted", "blocked"]
    verdict: Verdict
    scope: Scope
    can_proceed: bool
    blockers: tuple[str, ...] = ()
    next_route: Literal["user_review", "agent_repair", "evidence_repair"]

    @model_validator(mode="after")
    def require_canonical_identity(self) -> "OptimizationSingleCandidateDecision":
        if self.policy_version != POLICY_VERSION or self.policy_digest != POLICY_DIGEST:
            raise ValueError("optimization policy version or digest mismatch")
        if self.decision == "accepted" and not self.can_proceed:
            raise ValueError("accepted single candidate must be proceedable")
        if self.decision == "blocked" and self.can_proceed:
            raise ValueError("blocked single candidate cannot be proceedable")
        return self


def evaluate_single_candidate(
    payload: OptimizationSingleCandidateEvidence | dict[str, Any],
) -> OptimizationSingleCandidateDecision:
    """Fail-closed exact evidence gate shared by assembled control-plane callers."""

    try:
        evidence = (
            payload
            if isinstance(payload, OptimizationSingleCandidateEvidence)
            else OptimizationSingleCandidateEvidence.model_validate(payload)
        )
    except Exception:
        return OptimizationSingleCandidateDecision(
            policy_digest=POLICY_DIGEST,
            artifact_sha256="0" * 64,
            decision="blocked",
            verdict="NOT_EVALUATED",
            scope="LOCAL_ONLY",
            can_proceed=False,
            blockers=("single_candidate_input_invalid",),
            next_route="evidence_repair",
        )

    blockers: list[str] = []
    if evidence.gmi_artifact_sha256 != evidence.artifact_sha256:
        blockers.append("gmi_artifact_identity_mismatch")
    if evidence.gmi_context_provided:
        blockers.append("gmi_context_provided")
    if evidence.verdict == "NOT_EVALUATED":
        blockers.append("gmi_not_evaluated")
    if evidence.verdict == "FAIL":
        blockers.append("gmi_fail")
    if blockers:
        evidence_gap = any(
            item in {
                "gmi_artifact_identity_mismatch",
                "gmi_context_provided",
                "gmi_not_evaluated",
                "single_candidate_input_invalid",
            }
            for item in blockers
        )
        return OptimizationSingleCandidateDecision(
            policy_digest=POLICY_DIGEST,
            artifact_sha256=evidence.artifact_sha256,
            decision="blocked",
            verdict="NOT_EVALUATED" if evidence_gap else "FAIL",
            scope="LOCAL_ONLY",
            can_proceed=False,
            blockers=tuple(dict.fromkeys(blockers)),
            next_route="evidence_repair" if evidence_gap else "agent_repair",
        )
    return OptimizationSingleCandidateDecision(
        policy_digest=POLICY_DIGEST,
        artifact_sha256=evidence.artifact_sha256,
        decision="accepted",
        verdict=evidence.verdict,
        scope="LOCAL_ONLY",
        can_proceed=True,
        blockers=(),
        next_route="user_review",
    )


def _decision(
    *,
    decision: Literal["admitted", "blocked"],
    verdict: Verdict,
    scope: Scope,
    can_adopt: bool,
    blockers: list[str],
    next_route: str,
    pass_count: int = 0,
    distinct_artifacts: int = 0,
    distinct_shot_classes: int = 0,
    held_out_pass_count: int = 0,
    failure_baseline_count: int = 0,
    cohort_digest: str | None = None,
    capability_id: str = "unknown-capability",
    change_digest: str = "0" * 64,
) -> OptimizationPolicyDecision:
    return OptimizationPolicyDecision(
        policy_digest=POLICY_DIGEST,
        capability_id=capability_id,
        change_digest=change_digest,
        decision=decision,
        verdict=verdict,
        scope=scope,
        can_adopt=can_adopt,
        blockers=tuple(dict.fromkeys(blockers)),
        next_route=next_route,
        pass_count=pass_count,
        distinct_artifacts=distinct_artifacts,
        distinct_shot_classes=distinct_shot_classes,
        held_out_pass_count=held_out_pass_count,
        failure_baseline_count=failure_baseline_count,
        cohort_digest=cohort_digest,
    )


def _cohort_digest(
    *, capability_id: str, change_digest: str, candidates: tuple[OptimizationCandidate, ...]
) -> str:
    payload = [
        candidate.model_dump(mode="json")
        for candidate in sorted(
            candidates,
            key=lambda item: (item.role, item.artifact_sha256),
        )
    ]
    return hashlib.sha256(
        json.dumps(
            {"capability_id": capability_id, "change_digest": change_digest, "candidates": payload},
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


def evaluate_c1(payload: C1Evidence | dict[str, Any]) -> OptimizationPolicyDecision:
    """Validate independent capability evidence and fail closed on any gap."""

    try:
        evidence = payload if isinstance(payload, C1Evidence) else C1Evidence.model_validate(payload)
    except Exception:
        return _decision(
            decision="blocked",
            verdict="NOT_EVALUATED",
            scope="LOCAL_ONLY",
            can_adopt=False,
            blockers=["c1_input_invalid"],
            next_route="evidence_repair",
        )

    cohort_digest = _cohort_digest(
        capability_id=evidence.capability_id,
        change_digest=evidence.change_digest,
        candidates=evidence.candidates,
    )
    passes = [candidate for candidate in evidence.candidates if candidate.role == "pass"]
    baselines = [candidate for candidate in evidence.candidates if candidate.role != "pass"]
    artifacts = {candidate.artifact_sha256 for candidate in passes}
    shot_classes = {candidate.shot_class for candidate in passes}
    held_out = sum(candidate.held_out for candidate in passes)
    blockers: list[str] = []

    if len(passes) < 3:
        blockers.append(f"pass_artifacts:{len(passes)}<3")
    if len(artifacts) != len(passes):
        blockers.append("pass_artifacts_not_distinct")
    if len(shot_classes) < 2:
        blockers.append(f"shot_classes:{len(shot_classes)}<2")
    if held_out < 1:
        blockers.append("held_out_pass_missing")
    if len({candidate.rubric_id for candidate in passes}) != 1:
        blockers.append("rubric_mismatch")
    if len({candidate.source_chain_id for candidate in passes}) != len(passes):
        blockers.append("source_chain_reused")
    if len({candidate.reference_chain_id for candidate in passes}) != len(passes):
        blockers.append("reference_chain_reused")
    if len({candidate.state_chain_id for candidate in passes}) != len(passes):
        blockers.append("state_chain_reused")
    if not baselines:
        blockers.append("failure_baseline_missing")
    else:
        pass_rubrics = {candidate.rubric_id for candidate in passes}
        if pass_rubrics and any(candidate.rubric_id not in pass_rubrics for candidate in baselines):
            blockers.append("failure_baseline_rubric_mismatch")
    if any(candidate.artifact_sha256 in artifacts for candidate in baselines):
        blockers.append("failure_baseline_artifact_reused")

    if blockers:
        return _decision(
            decision="blocked",
            verdict="NOT_EVALUATED" if any(
                blocker in {"held_out_pass_missing", "failure_baseline_missing", "rubric_mismatch"}
                for blocker in blockers
            ) else "FAIL",
            scope="LOCAL_ONLY",
            can_adopt=False,
            blockers=blockers,
            next_route="evidence_repair" if any(
                blocker in {"held_out_pass_missing", "failure_baseline_missing", "rubric_mismatch"}
                for blocker in blockers
            ) else "independent_replication",
            pass_count=len(passes),
            distinct_artifacts=len(artifacts),
            distinct_shot_classes=len(shot_classes),
            held_out_pass_count=held_out,
            failure_baseline_count=len(baselines),
            cohort_digest=cohort_digest,
            capability_id=evidence.capability_id,
            change_digest=evidence.change_digest,
        )
    return _decision(
        decision="admitted",
        verdict="PASS",
        scope="GLOBAL",
        can_adopt=False,
        blockers=[],
        next_route="c2_review",
        pass_count=len(passes),
        distinct_artifacts=len(artifacts),
        distinct_shot_classes=len(shot_classes),
        held_out_pass_count=held_out,
        failure_baseline_count=len(baselines),
        cohort_digest=cohort_digest,
        capability_id=evidence.capability_id,
        change_digest=evidence.change_digest,
    )


def evaluate_c2(
    c1: OptimizationPolicyDecision | dict[str, Any],
    evidence: C2AdoptionEvidence | dict[str, Any],
) -> OptimizationPolicyDecision:
    """Require every independent review and adoption confirmation before C2."""

    try:
        c1_decision = (
            c1 if isinstance(c1, OptimizationPolicyDecision)
            else OptimizationPolicyDecision.model_validate(c1)
        )
        c2_evidence = (
            evidence if isinstance(evidence, C2AdoptionEvidence)
            else C2AdoptionEvidence.model_validate(evidence)
        )
    except Exception:
        return _decision(
            decision="blocked",
            verdict="NOT_EVALUATED",
            scope="LOCAL_ONLY",
            can_adopt=False,
            blockers=["c2_input_invalid"],
            next_route="evidence_repair",
        )

    if c1_decision.decision != "admitted" or c1_decision.next_route != "c2_review":
        return _decision(
            decision="blocked",
            verdict="NOT_EVALUATED",
            scope="LOCAL_ONLY",
            can_adopt=False,
            blockers=["c1_not_admitted"],
            next_route="c1_repair",
            pass_count=c1_decision.pass_count,
            distinct_artifacts=c1_decision.distinct_artifacts,
            distinct_shot_classes=c1_decision.distinct_shot_classes,
            held_out_pass_count=c1_decision.held_out_pass_count,
            failure_baseline_count=c1_decision.failure_baseline_count,
            cohort_digest=c1_decision.cohort_digest,
            capability_id=c1_decision.capability_id,
            change_digest=c1_decision.change_digest,
        )
    if c1_decision.policy_version != c2_evidence.policy_version:
        return _decision(
            decision="blocked",
            verdict="NOT_EVALUATED",
            scope="LOCAL_ONLY",
            can_adopt=False,
            blockers=["policy_version_mismatch"],
            next_route="c1_repair",
            pass_count=c1_decision.pass_count,
            distinct_artifacts=c1_decision.distinct_artifacts,
            distinct_shot_classes=c1_decision.distinct_shot_classes,
            held_out_pass_count=c1_decision.held_out_pass_count,
            failure_baseline_count=c1_decision.failure_baseline_count,
            cohort_digest=c1_decision.cohort_digest,
            capability_id=c1_decision.capability_id,
            change_digest=c1_decision.change_digest,
        )
    if c1_decision.capability_id != c2_evidence.capability_id:
        return _decision(
            decision="blocked",
            verdict="NOT_EVALUATED",
            scope="LOCAL_ONLY",
            can_adopt=False,
            blockers=["capability_id_mismatch"],
            next_route="c1_repair",
            pass_count=c1_decision.pass_count,
            distinct_artifacts=c1_decision.distinct_artifacts,
            distinct_shot_classes=c1_decision.distinct_shot_classes,
            held_out_pass_count=c1_decision.held_out_pass_count,
            failure_baseline_count=c1_decision.failure_baseline_count,
            cohort_digest=c1_decision.cohort_digest,
            capability_id=c1_decision.capability_id,
            change_digest=c1_decision.change_digest,
        )
    if c1_decision.change_digest != c2_evidence.change_digest:
        return _decision(
            decision="blocked",
            verdict="NOT_EVALUATED",
            scope="LOCAL_ONLY",
            can_adopt=False,
            blockers=["change_digest_mismatch"],
            next_route="c1_repair",
            pass_count=c1_decision.pass_count,
            distinct_artifacts=c1_decision.distinct_artifacts,
            distinct_shot_classes=c1_decision.distinct_shot_classes,
            held_out_pass_count=c1_decision.held_out_pass_count,
            failure_baseline_count=c1_decision.failure_baseline_count,
            cohort_digest=c1_decision.cohort_digest,
            capability_id=c1_decision.capability_id,
            change_digest=c1_decision.change_digest,
        )
    if c1_decision.policy_digest != c2_evidence.policy_digest:
        return _decision(
            decision="blocked",
            verdict="NOT_EVALUATED",
            scope="LOCAL_ONLY",
            can_adopt=False,
            blockers=["policy_digest_mismatch"],
            next_route="c1_repair",
            pass_count=c1_decision.pass_count,
            distinct_artifacts=c1_decision.distinct_artifacts,
            distinct_shot_classes=c1_decision.distinct_shot_classes,
            held_out_pass_count=c1_decision.held_out_pass_count,
            failure_baseline_count=c1_decision.failure_baseline_count,
            cohort_digest=c1_decision.cohort_digest,
            capability_id=c1_decision.capability_id,
            change_digest=c1_decision.change_digest,
        )
    if not c1_decision.cohort_digest or c1_decision.cohort_digest != c2_evidence.cohort_digest:
        return _decision(
            decision="blocked",
            verdict="NOT_EVALUATED",
            scope="LOCAL_ONLY",
            can_adopt=False,
            blockers=["cohort_digest_mismatch"],
            next_route="c1_repair",
            pass_count=c1_decision.pass_count,
            distinct_artifacts=c1_decision.distinct_artifacts,
            distinct_shot_classes=c1_decision.distinct_shot_classes,
            held_out_pass_count=c1_decision.held_out_pass_count,
            failure_baseline_count=c1_decision.failure_baseline_count,
            cohort_digest=c1_decision.cohort_digest,
            capability_id=c1_decision.capability_id,
            change_digest=c1_decision.change_digest,
        )
    blockers = [
        f"c2:{field}_missing"
        for field, value in c2_evidence.model_dump().items()
        if field.endswith("_passed") or field.endswith("_updated") or field.endswith("_confirmed") or field.endswith("_verified")
        if not value
    ]
    if blockers:
        return _decision(
            decision="blocked",
            verdict="NOT_EVALUATED",
            scope="LOCAL_ONLY",
            can_adopt=False,
            blockers=blockers,
            next_route="c2_review",
            pass_count=c1_decision.pass_count,
            distinct_artifacts=c1_decision.distinct_artifacts,
            distinct_shot_classes=c1_decision.distinct_shot_classes,
            held_out_pass_count=c1_decision.held_out_pass_count,
            failure_baseline_count=c1_decision.failure_baseline_count,
            cohort_digest=c1_decision.cohort_digest,
            capability_id=c1_decision.capability_id,
            change_digest=c1_decision.change_digest,
        )
    return _decision(
        decision="admitted",
        verdict="PASS",
        scope="GLOBAL",
        can_adopt=True,
        blockers=[],
        next_route="adopt",
        pass_count=c1_decision.pass_count,
        distinct_artifacts=c1_decision.distinct_artifacts,
        distinct_shot_classes=c1_decision.distinct_shot_classes,
        held_out_pass_count=c1_decision.held_out_pass_count,
        failure_baseline_count=c1_decision.failure_baseline_count,
        cohort_digest=c1_decision.cohort_digest,
        capability_id=c1_decision.capability_id,
        change_digest=c1_decision.change_digest,
    )


evaluate_capability_c1 = evaluate_c1
evaluate_capability_c2 = evaluate_c2


__all__ = [
    "C1Evidence",
    "C2AdoptionEvidence",
    "OptimizationCandidate",
    "OptimizationPolicyDecision",
    "OptimizationSingleCandidateDecision",
    "OptimizationSingleCandidateEvidence",
    "OptimizationReasonCode",
    "POLICY_DIGEST",
    "POLICY_VERSION",
    "evaluate_c1",
    "evaluate_c2",
    "evaluate_single_candidate",
    "evaluate_capability_c1",
    "evaluate_capability_c2",
]
