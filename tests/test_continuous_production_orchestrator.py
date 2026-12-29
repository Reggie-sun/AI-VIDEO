from ai_video.production.auto_production_control_plane import (
    AssemblyVerificationEvidence,
    AutoProductionInput,
    GmiBlindReview,
    MotionEvidence,
    StateTransitionEvidence,
)
from ai_video.production.continuous_production_orchestrator import (
    ProductionQueueItem,
    plan_continuation,
)


SHA = "c" * 64


def candidate(*, state="PASS", gmi="PASS", repeats=0):
    return AutoProductionInput(
        artifact_sha256=SHA,
        state_transitions=(StateTransitionEvidence(
            transition_id="state", object_id="prop", source_state="a",
            transition="move", destination_state="b", verdict=state,
        ),),
        gmi_review=GmiBlindReview(
            artifact_sha256=SHA,
            verdict=gmi,
            blocking_findings=("regression",) if gmi == "FAIL" else (),
            audience_observations=("viewer follows the action",) if gmi == "PASS" else (),
        ),
        motion_evidence=MotionEvidence(source_kind="dynamic_media", verdict="PASS"),
        assembly_verification=AssemblyVerificationEvidence(
            video_sha256=SHA,
            verdict="pass",
            timeline_sha256="1" * 64,
            render_report_sha256="2" * 64,
            answers_sha256="3" * 64,
        ),
        technical_media_pass=True,
        repeated_failure_count=repeats,
        require_optimization_evidence=False,
    )


def test_fail_keeps_queue_moving_to_repair():
    plan = plan_continuation(ProductionQueueItem(
        job_id="city", direction="city-shoes", candidate=candidate(gmi="FAIL")
    ))
    assert plan.action == "run_agent_repair"
    assert plan.next_job_id.startswith("city:run-agent-repair:")


def test_repeated_failure_switches_to_deterministic_pipeline():
    plan = plan_continuation(ProductionQueueItem(
        job_id="city", direction="city-shoes", candidate=candidate(state="FAIL", repeats=2)
    ))
    assert plan.action == "run_deterministic_pipeline"
    assert plan.next_direction.endswith(":deterministic")


def test_pass_queues_user_review_then_next_direction():
    plan = plan_continuation(ProductionQueueItem(
        job_id="realistic", direction="window-cinema", candidate=candidate()
    ))
    assert plan.action == "send_to_user_review"
    assert plan.next_direction == "next-direction-after-window-cinema"
