import json

from ai_video.production.continuous_production_orchestrator import (
    ContinuousProductionPlan,
    append_continuation,
    claim_next_job,
    load_queue,
    record_job_result,
    requeue_running_jobs,
)
from ai_video.production.auto_production_control_plane import AutoProductionDecision


def test_append_continuation_persists_next_job(tmp_path):
    plan = ContinuousProductionPlan(
        job_id="city",
        direction="city-shoes",
        decision=AutoProductionDecision(
            decision="deterministic_fallback_required",
            can_submit_next=False,
            blockers=("state",),
            next_route="deterministic_pipeline",
        ),
        action="run_deterministic_pipeline",
        next_job_id="city:run-deterministic-pipeline:2",
        next_direction="city-shoes:deterministic",
        rationale="fallback",
    )
    path = tmp_path / "queue.json"
    state = append_continuation(path, plan)
    assert state.active_job_id == "city:run-deterministic-pipeline:2"
    reopened = load_queue(path)
    assert reopened.jobs[0]["parent_job_id"] == "city"
    assert reopened.jobs[0]["status"] == "queued"


def test_claim_and_record_are_atomic_and_idempotent(tmp_path):
    path = tmp_path / "queue.json"
    path.write_text(json.dumps({
        "active_job_id": "job-1",
        "jobs": [{"job_id": "job-1", "direction": "city", "action": "run_agent_repair", "status": "queued"}],
    }), encoding="utf-8")
    claimed_state, claimed = claim_next_job(path)
    assert claimed_state.active_job_id == "job-1"
    assert claimed["status"] == "running"
    assert load_queue(path).jobs[0]["status"] == "running"
    no_duplicate, nothing = claim_next_job(path)
    assert nothing is None
    assert no_duplicate.jobs[0]["status"] == "running"
    completed = record_job_result(path, "job-1", status="failed", error="test")
    assert completed.active_job_id is None
    assert completed.jobs[0]["error"] == "test"


def test_append_continuation_does_not_duplicate_job_id(tmp_path):
    plan = ContinuousProductionPlan(
        job_id="city",
        direction="city-shoes",
        decision=AutoProductionDecision(
            decision="repair_required",
            can_submit_next=False,
            blockers=("gmi:repeat",),
            next_route="agent_repair",
        ),
        action="run_agent_repair",
        next_job_id="city:run-agent-repair:2",
        next_direction="city-shoes:repair",
        rationale="repair",
    )
    path = tmp_path / "queue.json"
    first = append_continuation(path, plan)
    second = append_continuation(path, plan)
    assert len(first.jobs) == len(second.jobs) == 1


def test_running_job_requires_explicit_recovery(tmp_path):
    path = tmp_path / "queue.json"
    path.write_text(json.dumps({
        "active_job_id": "job-1",
        "jobs": [{"job_id": "job-1", "direction": "city", "action": "run_agent_repair", "status": "running"}],
    }), encoding="utf-8")
    unchanged, nothing = claim_next_job(path)
    assert nothing is None
    assert unchanged.jobs[0]["status"] == "running"
    recovered = requeue_running_jobs(path)
    assert recovered.jobs[0]["status"] == "queued"
    assert recovered.jobs[0]["recovered_from_running"] == 1


def test_load_queue_rejects_duplicate_job_ids(tmp_path):
    path = tmp_path / "queue.json"
    path.write_text(json.dumps({
        "active_job_id": "job-1",
        "jobs": [
            {"job_id": "job-1", "status": "queued"},
            {"job_id": "job-1", "status": "queued"},
        ],
    }), encoding="utf-8")
    import pytest
    with pytest.raises(ValueError, match="duplicate job_id"):
        load_queue(path)


def test_load_queue_rejects_unknown_active_job(tmp_path):
    path = tmp_path / "queue.json"
    path.write_text(json.dumps({
        "active_job_id": "missing",
        "jobs": [{"job_id": "job-1", "status": "queued"}],
    }), encoding="utf-8")
    import pytest
    with pytest.raises(ValueError, match="active_job_id"):
        load_queue(path)
