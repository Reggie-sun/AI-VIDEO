"""Continuous Agent-led production queue routing.

The orchestrator never treats a failed candidate as the end of the project.
It schedules repair, evidence repair, deterministic fallback, or a new
direction. It is pure and provider-free.
"""

from __future__ import annotations

from typing import Literal
from pathlib import Path
import json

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


class ContinuousQueueState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    active_job_id: str | None = None
    jobs: tuple[dict, ...] = ()


def load_queue(path: str | Path) -> ContinuousQueueState:
    queue_path = Path(path)
    if not queue_path.exists():
        return ContinuousQueueState()
    return ContinuousQueueState.model_validate(json.loads(queue_path.read_text(encoding="utf-8")))


def append_continuation(path: str | Path, plan: ContinuousProductionPlan) -> ContinuousQueueState:
    queue_path = Path(path)
    state = load_queue(queue_path)
    jobs = list(state.jobs)
    jobs.append({
        "job_id": plan.next_job_id,
        "direction": plan.next_direction,
        "action": plan.action,
        "parent_job_id": plan.job_id,
        "status": "queued",
    })
    updated = ContinuousQueueState(active_job_id=plan.next_job_id, jobs=tuple(jobs))
    queue_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = queue_path.with_name(queue_path.name + ".tmp")
    temporary.write_text(json.dumps(updated.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(queue_path)
    return updated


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
