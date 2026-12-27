from ai_video.production.continuous_production_orchestrator import (
    ContinuousProductionPlan,
    append_continuation,
    load_queue,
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
