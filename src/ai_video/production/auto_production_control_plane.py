"""Agent-led production control decision for exact video candidates.

This module is a pure, provider-free control-plane projection.  It combines
state-transition evidence, the isolated GMI blind-audience review, and the
technical media receipt before a candidate can move to user review.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ai_video.production.optimization_policy import (
    OptimizationSingleCandidateEvidence,
    evaluate_single_candidate,
)


Verdict = Literal["PASS", "FAIL", "NOT_EVALUATED"]
ReviewScope = Literal["shot", "assembled"]
MotionSourceKind = Literal["dynamic_media", "deterministic_animation"]
Decision = Literal[
    "ready_for_user_review",
    "repair_required",
    "deterministic_fallback_required",
    "not_evaluated",
]


class StateTransitionEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    transition_id: str = Field(min_length=1)
    object_id: str = Field(min_length=1)
    source_state: str = Field(min_length=1)
    transition: str = Field(min_length=1)
    destination_state: str = Field(min_length=1)
    verdict: Verdict


class GmiBlindReview(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    artifact_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    review_scope: ReviewScope = "assembled"
    verdict: Verdict
    blocking_findings: tuple[str, ...] = ()
    time_ranges: tuple[str, ...] = ()
    audience_observations: tuple[str, ...] = ()
    context_provided: bool = False

    @model_validator(mode="after")
    def require_blind_context(self) -> "GmiBlindReview":
        if self.context_provided:
            raise ValueError("GMI review must be blind to production context")
        if self.verdict == "FAIL" and not self.blocking_findings:
            raise ValueError("GMI FAIL requires blocking_findings")
        if self.verdict == "PASS" and self.blocking_findings:
            raise ValueError("GMI PASS cannot contain blocking_findings")
        if self.verdict == "PASS" and not self.audience_observations:
            raise ValueError("GMI PASS requires audience_observations")
        return self


class MotionEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    source_kind: MotionSourceKind
    verdict: Verdict
    blocking_findings: tuple[str, ...] = ()
    time_ranges: tuple[str, ...] = ()


class AssemblyVerificationEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    video_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    verdict: Literal["pass", "fail", "not_evaluated"]
    timeline_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    render_report_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    answers_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    deterministic_plan_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    evidence_gaps: tuple[str, ...] = ()

    @model_validator(mode="after")
    def require_bound_pass(self) -> "AssemblyVerificationEvidence":
        if self.verdict == "pass":
            if self.evidence_gaps:
                raise ValueError("assembly verification PASS cannot contain evidence_gaps")
            if (
                self.timeline_sha256 is None
                or self.render_report_sha256 is None
                or self.answers_sha256 is None
            ):
                raise ValueError(
                    "assembly verification PASS requires timeline_sha256, render_report_sha256, and answers_sha256"
                )
        return self


class AutoProductionInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    artifact_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    required_review_scope: ReviewScope = "assembled"
    state_transitions: tuple[StateTransitionEvidence, ...] = Field(min_length=1)
    gmi_review: GmiBlindReview
    motion_evidence: MotionEvidence | None = None
    require_motion_evidence: bool = True
    assembly_verification: AssemblyVerificationEvidence | None = None
    require_assembly_verification: bool = True
    technical_media_pass: bool
    repeated_failure_count: int = Field(default=0, ge=0)
    optimization_evidence: OptimizationSingleCandidateEvidence | None = None
    require_optimization_evidence: bool = True

    @model_validator(mode="after")
    def require_canonical_assembled_motion(self) -> "AutoProductionInput":
        if self.required_review_scope != "assembled":
            raise ValueError("auto production requires assembled GMI review")
        if not self.require_motion_evidence:
            raise ValueError("motion evidence cannot be disabled for auto production")
        if not self.require_assembly_verification:
            raise ValueError("assembly verification cannot be disabled for auto production")
        return self


class AutoProductionDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    decision: Decision
    can_submit_next: bool
    blockers: tuple[str, ...] = ()
    next_route: Literal["agent_repair", "deterministic_pipeline", "user_review", "evidence_repair"]


def evaluate_auto_production(candidate: AutoProductionInput) -> AutoProductionDecision:
    """Return the next owned route without invoking a provider or writing state."""

    blockers: list[str] = []
    if candidate.require_optimization_evidence and candidate.optimization_evidence is None:
        blockers.append("optimization_policy:single_candidate_input_missing")
        optimization_policy_evidence_gap = True
    else:
        policy_evidence = candidate.optimization_evidence or OptimizationSingleCandidateEvidence(
            artifact_sha256=candidate.artifact_sha256,
            gmi_artifact_sha256=candidate.gmi_review.artifact_sha256,
            gmi_scope=candidate.gmi_review.review_scope,
            gmi_context_provided=candidate.gmi_review.context_provided,
            verdict=candidate.gmi_review.verdict,
        )
        policy_decision = evaluate_single_candidate(policy_evidence)
        blockers.extend(
            f"optimization_policy:{blocker}"
            for blocker in policy_decision.blockers
        )
        optimization_policy_evidence_gap = policy_decision.next_route == "evidence_repair"
    if candidate.required_review_scope != "assembled":
        blockers.append("required_review_scope_not_assembled")
    if not candidate.require_motion_evidence:
        blockers.append("motion_evidence_requirement_disabled")
    if not candidate.require_assembly_verification:
        blockers.append("assembly_verification_requirement_disabled")
    if candidate.gmi_review.verdict == "PASS" and candidate.gmi_review.blocking_findings:
        blockers.append("gmi_pass_has_blocking_findings")
    if candidate.gmi_review.verdict == "PASS" and not candidate.gmi_review.audience_observations:
        blockers.append("gmi_pass_missing_audience_observations")
    if candidate.gmi_review.artifact_sha256 != candidate.artifact_sha256:
        blockers.append("gmi_artifact_identity_mismatch")
    if candidate.gmi_review.review_scope != candidate.required_review_scope:
        blockers.append(
            f"gmi_review_scope_mismatch:{candidate.gmi_review.review_scope}"
        )
    if candidate.require_motion_evidence and candidate.motion_evidence is None:
        blockers.append("motion_evidence_missing")
    if candidate.motion_evidence is not None and candidate.motion_evidence.verdict != "PASS":
        blockers.extend(
            f"motion:{finding}"
            for finding in candidate.motion_evidence.blocking_findings
        )
        if not candidate.motion_evidence.blocking_findings:
            blockers.append(f"motion:{candidate.motion_evidence.verdict}")
    if not candidate.technical_media_pass:
        blockers.append("technical_media_not_passed")

    if candidate.require_assembly_verification and candidate.assembly_verification is None:
        blockers.append("assembly_verification_missing")
    if candidate.assembly_verification is not None:
        assembly = candidate.assembly_verification
        if assembly.video_sha256 != candidate.artifact_sha256:
            blockers.append("assembly_verification_artifact_identity_mismatch")
        if assembly.verdict == "not_evaluated":
            blockers.append("assembly_verification_not_evaluated")
            blockers.extend(f"assembly:{gap}" for gap in assembly.evidence_gaps)
        elif assembly.verdict == "fail":
            if assembly.evidence_gaps:
                blockers.extend(f"assembly:{gap}" for gap in assembly.evidence_gaps)
            else:
                blockers.append("assembly:fail")

    for evidence in candidate.state_transitions:
        if evidence.verdict != "PASS":
            blockers.append(f"state_transition:{evidence.transition_id}:{evidence.verdict}")

    if candidate.gmi_review.verdict == "FAIL":
        blockers.extend(f"gmi:{finding}" for finding in candidate.gmi_review.blocking_findings)
    elif candidate.gmi_review.verdict == "NOT_EVALUATED":
        blockers.append("gmi_not_evaluated")

    if blockers:
        evidence_gap = (
            optimization_policy_evidence_gap
            or candidate.gmi_review.verdict == "NOT_EVALUATED"
            or candidate.motion_evidence is None
            or candidate.motion_evidence.verdict == "NOT_EVALUATED"
            or any(
                item.startswith((
                    "gmi_not_evaluated",
                    "gmi_artifact_identity_mismatch",
                    "gmi_review_scope_mismatch",
                    "motion_evidence_missing",
                    "motion:NOT_EVALUATED",
                    "assembly_verification_missing",
                    "assembly_verification_artifact_identity_mismatch",
                    "assembly_verification_not_evaluated",
                ))
                for item in blockers
            )
        )
        if evidence_gap:
            return AutoProductionDecision(
                decision="not_evaluated",
                can_submit_next=False,
                blockers=tuple(dict.fromkeys(blockers)),
                next_route="evidence_repair",
            )
        if candidate.repeated_failure_count >= 2 and any(
            item.startswith(("gmi:", "state_transition:", "assembly:")) for item in blockers
        ):
            return AutoProductionDecision(
                decision="deterministic_fallback_required",
                can_submit_next=False,
                blockers=tuple(dict.fromkeys(blockers)),
                next_route="deterministic_pipeline",
            )
        route = "evidence_repair" if "gmi_not_evaluated" in blockers else "agent_repair"
        decision = "not_evaluated" if route == "evidence_repair" else "repair_required"
        return AutoProductionDecision(
            decision=decision,
            can_submit_next=False,
            blockers=tuple(dict.fromkeys(blockers)),
            next_route=route,
        )

    return AutoProductionDecision(
        decision="ready_for_user_review",
        can_submit_next=False,
        blockers=(),
        next_route="user_review",
    )
