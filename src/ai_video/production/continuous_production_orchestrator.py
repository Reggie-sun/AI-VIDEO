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

QueueStatus = Literal[
    "queued",
    "running",
    "completed",
    "awaiting_user_review",
    "failed",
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
    state = ContinuousQueueState.model_validate(json.loads(queue_path.read_text(encoding="utf-8")))
    _validate_queue_state(state)
    return state


def _validate_queue_state(state: ContinuousQueueState) -> None:
    job_ids = [job.get("job_id") for job in state.jobs]
    if any(not isinstance(job_id, str) or not job_id for job_id in job_ids):
        raise ValueError("queue jobs require non-empty string job_id values")
    if len(set(job_ids)) != len(job_ids):
        raise ValueError("queue contains duplicate job_id values")
    if state.active_job_id is not None and state.active_job_id not in set(job_ids):
        raise ValueError("queue active_job_id does not reference a known job")


def _write_queue(path: str | Path, state: ContinuousQueueState) -> ContinuousQueueState:
    """Persist queue state with a same-directory atomic replacement."""

    _validate_queue_state(state)
    queue_path = Path(path)
    queue_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = queue_path.with_name(queue_path.name + ".tmp")
    temporary.write_text(
        json.dumps(state.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(queue_path)
    return state


def _first_queued_job(state: ContinuousQueueState) -> dict | None:
    for job in state.jobs:
        if job.get("status") == "queued":
            return job
    return None


def claim_next_job(
    path: str | Path,
    *,
    job_id: str | None = None,
) -> tuple[ContinuousQueueState, dict | None]:
    """Atomically claim one queued job for a worker.

    A claimed job is changed to ``running`` before any media command starts.
    Re-running the worker with the same job id therefore cannot execute the
    same queued job twice.
    """

    state = load_queue(path)
    candidate = next(
        (job for job in state.jobs if job.get("job_id") == job_id),
        None,
    ) if job_id else _first_queued_job(state)
    if candidate is None:
        return state, None
    if candidate.get("status") != "queued":
        raise ValueError(
            f"job {candidate.get('job_id', job_id)!r} is not queued "
            f"(status={candidate.get('status')!r})"
        )
    jobs = []
    claimed: dict | None = None
    for job in state.jobs:
        if job.get("job_id") == candidate.get("job_id"):
            claimed = dict(job)
            claimed["status"] = "running"
            jobs.append(claimed)
        else:
            jobs.append(job)
    updated = ContinuousQueueState(
        active_job_id=str(candidate.get("job_id")),
        jobs=tuple(jobs),
    )
    return _write_queue(path, updated), claimed


def requeue_running_jobs(
    path: str | Path,
    *,
    job_id: str | None = None,
) -> ContinuousQueueState:
    """Explicitly recover jobs left running by an interrupted worker.

    Recovery is opt-in because an active process must never be duplicated
    automatically. The recovery marker remains in the job record for audit.
    """

    state = load_queue(path)
    jobs = []
    for job in state.jobs:
        if job.get("status") == "running" and (job_id is None or job.get("job_id") == job_id):
            recovered = dict(job)
            recovered["status"] = "queued"
            recovered["recovered_from_running"] = int(recovered.get("recovered_from_running", 0)) + 1
            jobs.append(recovered)
        else:
            jobs.append(job)
    active = next((job.get("job_id") for job in jobs if job.get("status") == "queued"), None)
    return _write_queue(path, ContinuousQueueState(active_job_id=active, jobs=tuple(jobs)))


def record_job_result(
    path: str | Path,
    job_id: str,
    *,
    status: QueueStatus,
    result: dict | None = None,
    error: str | None = None,
) -> ContinuousQueueState:
    """Atomically persist a terminal or user-review state for a job."""

    if status not in {"completed", "awaiting_user_review", "failed"}:
        raise ValueError(f"record_job_result requires a terminal status, got {status!r}")
    state = load_queue(path)
    jobs = []
    found = False
    for job in state.jobs:
        if job.get("job_id") == job_id:
            found = True
            updated = dict(job)
            updated["status"] = status
            if result is not None:
                updated["result"] = result
            if error is not None:
                updated["error"] = error
            jobs.append(updated)
        else:
            jobs.append(job)
    if not found:
        raise KeyError(f"unknown queue job {job_id!r}")
    next_queued = next(
        (job.get("job_id") for job in jobs if job.get("status") == "queued"),
        None,
    )
    active = job_id if status == "awaiting_user_review" else next_queued
    return _write_queue(path, ContinuousQueueState(active_job_id=active, jobs=tuple(jobs)))


def append_continuation(path: str | Path, plan: ContinuousProductionPlan) -> ContinuousQueueState:
    queue_path = Path(path)
    state = load_queue(queue_path)
    if any(job.get("job_id") == plan.next_job_id for job in state.jobs):
        return state
    jobs = list(state.jobs)
    next_attempt = plan.next_job_id.rsplit(":", 1)[-1]
    jobs.append({
        "job_id": plan.next_job_id,
        "direction": plan.next_direction,
        "action": plan.action,
        "parent_job_id": plan.job_id,
        "attempt": int(next_attempt) if next_attempt.isdigit() else 1,
        "status": "queued",
    })
    updated = ContinuousQueueState(active_job_id=plan.next_job_id, jobs=tuple(jobs))
    return _write_queue(path, updated)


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
