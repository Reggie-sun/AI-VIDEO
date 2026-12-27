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
    return {
        "style": raw.get("style"),
        "artifact_sha256": raw.get("artifact_sha256"),
        "gmi_verdict": gmi.get("verdict"),
        "gmi_scope": gmi.get("review_scope"),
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
    observed_styles: set[str] = set()
    observed_count = 0
    required_keys = (
        "style", "artifact_sha256", "gmi_verdict", "gmi_scope",
        "gmi_context_provided", "state_verdict", "motion_verdict",
        "audio_verdict", "technical_media_pass", "full_av_1x", "human_go",
    )
    for index, raw in enumerate(raw_candidates):
        observed_count += 1
        normalized = _normalize_candidate(raw) if isinstance(raw, dict) else raw
        style = normalized.get("style") if isinstance(normalized, dict) else None
        if isinstance(style, str) and style:
            observed_styles.add(style)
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
    styles = observed_styles | {candidate.style for candidate in candidates}
    if observed_count < required_candidates:
        blockers.append(f"cohort_count:{observed_count}<{required_candidates}")
    if len(styles) < required_styles:
        blockers.append(f"distinct_styles:{len(styles)}<{required_styles}")
    return QualityCohortDecision(
        decision="admitted" if not blockers else "blocked",
        required_candidates=required_candidates,
        candidate_count=observed_count,
        distinct_styles=len(styles),
        blockers=tuple(dict.fromkeys(blockers)),
    )
