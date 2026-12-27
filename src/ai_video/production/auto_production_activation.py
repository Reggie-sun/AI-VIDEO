"""Activation boundary for the Agent-led auto-production control plane."""

from __future__ import annotations

from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field

from ai_video.production.auto_production_control_plane import (
    AutoProductionDecision,
    AutoProductionInput,
    evaluate_auto_production,
)


class _VideoService(Protocol):
    def validate_once(self, *, attempt_id: str, **kwargs: Any) -> object: ...
    def activate_once(self, *, attempt_id: str) -> object: ...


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
) -> AutoProductionActivationResult:
    """Gate validation/activation after exact media and GMI review."""

    decision = evaluate_auto_production(candidate)
    if decision.decision != "ready_for_user_review":
        return AutoProductionActivationResult(
            decision=decision, activated=False, attempt_id=attempt_id
        )
    video_service.validate_once(attempt_id=attempt_id, **(validate_kwargs or {}))
    video_service.activate_once(attempt_id=attempt_id)
    return AutoProductionActivationResult(
        decision=decision, activated=True, attempt_id=attempt_id
    )
