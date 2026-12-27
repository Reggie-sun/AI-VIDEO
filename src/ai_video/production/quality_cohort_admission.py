"""Provider-free admission gate for real media quality cohorts.

This gate deliberately consumes receipts only. It never infers quality from a
file path, engineering PASS, or a queue status. A cohort can unlock later
automation discussion only after independent exact candidates have assembled
GMI PASS, state/motion/audio evidence, and a durable human GO.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


Verdict = Literal["PASS", "FAIL", "NOT_EVALUATED"]


class CohortCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    style: str = Field(min_length=1)
    artifact_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    gmi_verdict: Verdict
    gmi_scope: Literal["assembled"]
    gmi_context_provided: bool
    state_verdict: Verdict
    motion_verdict: Verdict
    audio_verdict: Verdict
    technical_media_pass: bool
    full_av_1x: bool
    human_go: bool


class QualityCohortDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    decision: Literal["admitted", "blocked"]
    required_candidates: int
    candidate_count: int
    distinct_styles: int
    blockers: tuple[str, ...] = ()


def evaluate_quality_cohort(
    payload: dict[str, Any],
    *,
    required_candidates: int = 3,
    required_styles: int = 3,
) -> QualityCohortDecision:
    raw_candidates = payload.get("candidates")
    if not isinstance(raw_candidates, list):
        return QualityCohortDecision(
            decision="blocked",
            required_candidates=required_candidates,
            candidate_count=0,
            distinct_styles=0,
            blockers=("candidates_missing",),
        )
    blockers: list[str] = []
    candidates: list[CohortCandidate] = []
    for index, raw in enumerate(raw_candidates):
        try:
            candidate = CohortCandidate.model_validate(raw)
        except Exception as exc:
            blockers.append(f"candidate:{index}:invalid:{type(exc).__name__}")
            continue
        candidates.append(candidate)
        if candidate.gmi_verdict != "PASS":
            blockers.append(f"candidate:{candidate.style}:gmi:{candidate.gmi_verdict}")
        if candidate.gmi_scope != "assembled":
            blockers.append(f"candidate:{candidate.style}:gmi_scope")
        if candidate.gmi_context_provided:
            blockers.append(f"candidate:{candidate.style}:gmi_context")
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
    styles = {candidate.style for candidate in candidates}
    if len(candidates) < required_candidates:
        blockers.append(f"cohort_count:{len(candidates)}<{required_candidates}")
    if len(styles) < required_styles:
        blockers.append(f"distinct_styles:{len(styles)}<{required_styles}")
    return QualityCohortDecision(
        decision="admitted" if not blockers else "blocked",
        required_candidates=required_candidates,
        candidate_count=len(candidates),
        distinct_styles=len(styles),
        blockers=tuple(dict.fromkeys(blockers)),
    )
