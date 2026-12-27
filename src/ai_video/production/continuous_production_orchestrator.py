"""Continuous Agent-led production queue routing.

The orchestrator never treats a failed candidate as the end of the project.
It schedules repair, evidence repair, deterministic fallback, or a new
direction. It is pure and provider-free.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ai_video.production.auto_production_control_plane import (
    AutoProductionDecision,
    AutoProductionInput,
    evaluate_auto_production,
)


QueueAction = Literal[
    "run_agent_repair",
    "repair_evidence",
    "run_deterministic_pipeline",
    "send_to_user_review",
    "start_next_direction",
]


class ProductionQueueItem(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    job_id: str = Field(min_length=1)
    direction: str = Field(min_length=1)
    attempt: int = Field(default=1, ge=1)
    candidate: AutoProductionInput


class ContinuousProductionPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    job_id: str
    direction: str
    decision: AutoProductionDecision
    action: QueueAction
    next_job_id: str
    next_direction: str
    rationale: str


def plan_continuation(item: ProductionQueueItem) -> ContinuousProductionPlan:
    """Choose the next owned unit of work, keeping the queue moving."""

    decision = evaluate_auto_production(item.candidate)
    if decision.decision == "deterministic_fallback_required":
        action: QueueAction = "run_deterministic_pipeline"
        next_direction = f"{item.direction}:deterministic"
        rationale = "Repeated state failure reached the fallback threshold."
    elif decision.decision == "repair_required":
        action = "run_agent_repair"
        next_direction = f"{item.direction}:repair"
        rationale = "The candidate has a bounded repairable failure."
    elif decision.decision == "not_evaluated":
        action = "repair_evidence"
        next_direction = item.direction
        rationale = "Evidence is incomplete. Repair evidence before changing the media."
    else:
        action = "send_to_user_review"
        next_direction = f"next-direction-after-{item.direction}"
        rationale = "The candidate is ready for user review. Queue the next direction after review."

    suffix = action.replace("_", "-")
    return ContinuousProductionPlan(
        job_id=item.job_id,
        direction=item.direction,
        decision=decision,
        action=action,
        next_job_id=f"{item.job_id}:{suffix}:{item.attempt + 1}",
        next_direction=next_direction,
        rationale=rationale,
    )
