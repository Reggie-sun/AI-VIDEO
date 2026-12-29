"""Provider-free admission gate for real media quality cohorts.

This gate deliberately consumes receipts only. It never infers quality from a
file path, engineering PASS, or a queue status. A cohort can unlock later
automation discussion only after independent exact candidates have assembled
GMI PASS, state/motion/audio evidence, and a durable human GO.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ai_video.production.optimization_policy import (
    C1Evidence,
    C2AdoptionEvidence,
    OptimizationCandidate,
    OptimizationPolicyDecision,
    POLICY_DIGEST,
    POLICY_VERSION,
    evaluate_c1,
    evaluate_c2,
)


Verdict = Literal["PASS", "FAIL", "NOT_EVALUATED"]


class CohortCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    style: str = Field(min_length=1)
    artifact_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    shot_class: str = Field(min_length=1, max_length=128)
    source_chain_id: str = Field(min_length=1, max_length=256)
    reference_chain_id: str = Field(min_length=1, max_length=256)
    state_chain_id: str = Field(min_length=1, max_length=256)
    rubric_id: str = Field(min_length=1, max_length=256)
    held_out: bool = False
    role: Literal["pass", "failure_baseline", "negative_control"] = "pass"
    reason_codes: tuple[str, ...] = ()
    gmi_verdict: Verdict
    gmi_scope: Literal["assembled"]
    gmi_artifact_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    gmi_context_provided: bool
    state_verdict: Verdict
    motion_verdict: Verdict
    audio_verdict: Verdict
    technical_media_pass: bool
    full_av_1x: bool
    human_go: bool


def _normalize_candidate(raw: dict[str, Any]) -> dict[str, Any]:
    """Accept the receipt-template shape without inferring missing evidence."""

    if not all(key in raw for key in ("gmi", "state", "motion", "audio", "technical", "human_review")):
        return raw
    gmi = raw["gmi"]
    state = raw["state"]
    motion = raw["motion"]
    audio = raw["audio"]
    technical = raw["technical"]
    human = raw["human_review"]
    if not all(
        isinstance(value, dict)
        for value in (gmi, state, motion, audio, technical, human)
    ):
        raise ValueError("nested receipt sections must be objects")
    return {
        "style": raw.get("style"),
        "artifact_sha256": raw.get("artifact_sha256"),
        "shot_class": raw.get("shot_class"),
        "source_chain_id": raw.get("source_chain_id"),
        "reference_chain_id": raw.get("reference_chain_id"),
        "state_chain_id": raw.get("state_chain_id"),
        "rubric_id": raw.get("rubric_id"),
        "held_out": raw.get("held_out"),
        "role": raw.get("role"),
        "reason_codes": raw.get("reason_codes", ()),
        "gmi_verdict": gmi.get("verdict"),
        "gmi_scope": gmi.get("review_scope"),
        "gmi_artifact_sha256": gmi.get("artifact_sha256"),
        "gmi_context_provided": gmi.get("context_provided"),
        "state_verdict": state.get("verdict"),
        "motion_verdict": motion.get("verdict"),
        "audio_verdict": audio.get("verdict"),
        "technical_media_pass": technical.get("pass"),
        "full_av_1x": human.get("full_av_1x"),
        "human_go": human.get("decision") == "GO",
    }


class QualityCohortDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    decision: Literal["admitted", "blocked"]
    required_candidates: int
    candidate_count: int
    distinct_styles: int
    capability_id: str = ""
    change_digest: str | None = None
    distinct_shot_classes: int = 0
    policy_version: str = POLICY_VERSION
    policy_digest: str = POLICY_DIGEST
    cohort_digest: str | None = None
    policy_decision: Literal["admitted", "blocked"] = "blocked"
    can_adopt: bool = False
    next_route: str = "c2_review"
    held_out_pass_count: int = 0
    failure_baseline_count: int = 0
    blockers: tuple[str, ...] = ()


def evaluate_quality_cohort(
    payload: dict[str, Any],
    *,
    required_candidates: int = 3,
    required_styles: int = 3,
    required_shot_classes: int = 2,
    c2_evidence: dict[str, Any] | C2AdoptionEvidence | None = None,
) -> QualityCohortDecision:
    capability_id = payload.get("capability_id")
    change_digest = payload.get("change_digest")
    if (
        not isinstance(capability_id, str)
        or not capability_id.strip()
        or not isinstance(change_digest, str)
        or not re.fullmatch(r"[0-9a-f]{64}", change_digest)
    ):
        return QualityCohortDecision(
            decision="blocked",
            required_candidates=required_candidates,
            candidate_count=0,
            distinct_styles=0,
            capability_id="",
            change_digest=None,
            policy_decision="blocked",
            can_adopt=False,
            next_route="evidence_repair",
            blockers=("capability_identity_missing",),
        )
    raw_candidates = payload.get("candidates")
    if not isinstance(raw_candidates, list):
        return QualityCohortDecision(
            decision="blocked",
            required_candidates=required_candidates,
            candidate_count=0,
            distinct_styles=0,
            distinct_shot_classes=0,
            policy_decision="blocked",
            can_adopt=False,
            next_route="evidence_repair",
            capability_id=capability_id,
            change_digest=change_digest,
            blockers=("candidates_missing",),
        )
    blockers: list[str] = []
    candidates: list[CohortCandidate] = []
    observed_styles: set[str] = set()
    observed_shot_classes: set[str] = set()
    observed_count = 0
    required_keys = (
        "style", "artifact_sha256", "shot_class", "source_chain_id",
        "reference_chain_id", "state_chain_id", "rubric_id", "held_out",
        "role", "reason_codes", "gmi_verdict", "gmi_scope", "gmi_artifact_sha256",
        "gmi_context_provided", "state_verdict", "motion_verdict",
        "audio_verdict", "technical_media_pass", "full_av_1x", "human_go",
    )
    for index, raw in enumerate(raw_candidates):
        observed_count += 1
        if not isinstance(raw, dict):
            blockers.append(f"candidate:{index}:invalid:non_object")
            continue
        try:
            normalized = _normalize_candidate(raw)
        except (TypeError, ValueError) as exc:
            blockers.append(f"candidate:{index}:invalid:{type(exc).__name__}")
            continue
        style = normalized.get("style") if isinstance(normalized, dict) else None
        if isinstance(style, str) and style:
            observed_styles.add(style)
        shot_class = normalized.get("shot_class") if isinstance(normalized, dict) else None
        if isinstance(shot_class, str) and shot_class:
            observed_shot_classes.add(shot_class)
        missing_keys = [key for key in required_keys if not isinstance(normalized, dict) or normalized.get(key) is None]
        if missing_keys:
            label = style if isinstance(style, str) and style else str(index)
            blockers.extend(f"candidate:{label}:{key}_missing" for key in missing_keys)
            continue
        try:
            candidate = CohortCandidate.model_validate(normalized)
        except Exception as exc:
            blockers.append(f"candidate:{index}:invalid:{type(exc).__name__}")
            continue
        candidates.append(candidate)
        if candidate.gmi_scope != "assembled":
            blockers.append(f"candidate:{candidate.style}:gmi_scope")
        if candidate.gmi_artifact_sha256 != candidate.artifact_sha256:
            blockers.append(f"candidate:{candidate.style}:gmi_artifact_identity_mismatch")
        if candidate.gmi_context_provided:
            blockers.append(f"candidate:{candidate.style}:gmi_context")
        if candidate.role == "pass" and candidate.gmi_verdict != "PASS":
            blockers.append(f"candidate:{candidate.style}:gmi:{candidate.gmi_verdict}")
        if candidate.role == "pass":
            for name, verdict in (
                ("state", candidate.state_verdict),
                ("motion", candidate.motion_verdict),
                ("audio", candidate.audio_verdict),
            ):
                if verdict != "PASS":
                    blockers.append(f"candidate:{candidate.style}:{name}:{verdict}")
            if not candidate.technical_media_pass:
                blockers.append(f"candidate:{candidate.style}:technical_media")
            if not candidate.full_av_1x:
                blockers.append(f"candidate:{candidate.style}:full_av_1x_missing")
            if not candidate.human_go:
                blockers.append(f"candidate:{candidate.style}:human_go_missing")
    styles = observed_styles | {candidate.style for candidate in candidates}
    if observed_count < required_candidates:
        blockers.append(f"cohort_count:{observed_count}<{required_candidates}")
    if len(styles) < required_styles:
        blockers.append(f"distinct_styles:{len(styles)}<{required_styles}")
    pass_shot_classes = {candidate.shot_class for candidate in candidates if candidate.role == "pass"}
    if len(pass_shot_classes) < required_shot_classes:
        blockers.append(f"shot_classes:{len(pass_shot_classes)}<{required_shot_classes}")
    policy_candidates: list[OptimizationCandidate] = []
    for candidate in candidates:
        try:
            policy_candidates.append(
                OptimizationCandidate(
                    role=candidate.role,
                    artifact_sha256=candidate.artifact_sha256,
                    shot_class=candidate.shot_class,
                    source_chain_id=candidate.source_chain_id,
                    reference_chain_id=candidate.reference_chain_id,
                    state_chain_id=candidate.state_chain_id,
                    rubric_id=candidate.rubric_id,
                    held_out=candidate.held_out,
                    verdict=("PASS" if candidate.role == "pass" and all((
                        candidate.gmi_verdict == "PASS",
                        candidate.gmi_scope == "assembled",
                        not candidate.gmi_context_provided,
                        candidate.state_verdict == "PASS",
                        candidate.motion_verdict == "PASS",
                        candidate.audio_verdict == "PASS",
                        candidate.technical_media_pass,
                        candidate.full_av_1x,
                        candidate.human_go,
                    )) else "FAIL"),
                    scope="GLOBAL" if candidate.role == "pass" else "LOCAL_ONLY",
                    reason_codes=tuple(candidate.reason_codes),
                )
            )
        except Exception:
            blockers.append(f"candidate:{candidate.style}:policy_invalid")
    policy_decision: OptimizationPolicyDecision = evaluate_c1(
        C1Evidence(
            capability_id=capability_id,
            change_digest=change_digest,
            candidates=tuple(policy_candidates),
        )
    )
    if c2_evidence is not None:
        policy_decision = evaluate_c2(policy_decision, c2_evidence)
    blockers.extend(f"policy:{blocker}" for blocker in policy_decision.blockers)
    return QualityCohortDecision(
        decision="admitted" if not blockers and policy_decision.decision == "admitted" else "blocked",
        required_candidates=required_candidates,
        candidate_count=observed_count,
        distinct_styles=len(styles),
        distinct_shot_classes=policy_decision.distinct_shot_classes,
        policy_version=policy_decision.policy_version,
        policy_digest=policy_decision.policy_digest,
        cohort_digest=policy_decision.cohort_digest,
        capability_id=policy_decision.capability_id,
        change_digest=policy_decision.change_digest,
        policy_decision=policy_decision.decision,
        can_adopt=policy_decision.can_adopt and not blockers,
        next_route=policy_decision.next_route,
        held_out_pass_count=policy_decision.held_out_pass_count,
        failure_baseline_count=policy_decision.failure_baseline_count,
        blockers=tuple(dict.fromkeys(blockers)),
    )
