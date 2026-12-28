"""Activation boundary for the Agent-led auto-production control plane."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from ai_video.production.auto_production_control_plane import (
    AssemblyVerificationEvidence,
    AutoProductionDecision,
    AutoProductionInput,
    evaluate_auto_production,
)


class _VideoService(Protocol):
    def validate_once(self, *, attempt_id: str, **kwargs: Any) -> object: ...
    def activate_once(self, *, attempt_id: str) -> object: ...


class HumanReviewGo(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    artifact_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    review_scope: Literal["assembled"] = "assembled"
    reviewer: str = Field(min_length=1)
    viewed_at: str = Field(min_length=1)
    decision: Literal["GO"] = "GO"


class AutoProductionActivationResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    decision: AutoProductionDecision
    activated: bool
    attempt_id: str = Field(min_length=1)


def validate_and_activate_with_auto_gate(
    *,
    video_service: _VideoService,
    attempt_id: str,
    candidate: AutoProductionInput,
    validate_kwargs: dict[str, Any] | None = None,
    human_go: HumanReviewGo | None = None,
    assembly_verifier: Callable[[], AssemblyVerificationEvidence] | None = None,
) -> AutoProductionActivationResult:
    """Gate validation/activation after exact media, assembly, and GMI review."""

    if assembly_verifier is not None:
        live_evidence = assembly_verifier()
        candidate = candidate.model_copy(
            update={
                "assembly_verification": live_evidence,
                "require_assembly_verification": True,
            }
        )
    decision = evaluate_auto_production(candidate)
    if decision.decision != "ready_for_user_review":
        return AutoProductionActivationResult(
            decision=decision, activated=False, attempt_id=attempt_id
        )
    if human_go is None or human_go.artifact_sha256 != candidate.artifact_sha256:
        return AutoProductionActivationResult(
            decision=decision, activated=False, attempt_id=attempt_id
        )
    video_service.validate_once(attempt_id=attempt_id, **(validate_kwargs or {}))
    video_service.activate_once(attempt_id=attempt_id)
    return AutoProductionActivationResult(
        decision=decision, activated=True, attempt_id=attempt_id
    )
