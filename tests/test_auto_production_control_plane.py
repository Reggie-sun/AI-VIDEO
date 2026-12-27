import pytest

from ai_video.production.auto_production_control_plane import (
    AutoProductionInput,
    GmiBlindReview,
    StateTransitionEvidence,
    MotionEvidence,
    evaluate_auto_production,
)


SHA = "a" * 64


def transition(verdict="PASS"):
    return StateTransitionEvidence(
        transition_id="shoe-source",
        object_id="yellow-shoes",
        source_state="on shoe rack",
        transition="father removes shoes and places them by white shoes",
        destination_state="on threshold floor",
        verdict=verdict,
    )


def review(verdict="PASS", **kwargs):
    return GmiBlindReview(
        artifact_sha256=SHA,
        verdict=verdict,
        blocking_findings=kwargs.get("blocking_findings", ()),
        time_ranges=kwargs.get("time_ranges", ()),
        audience_observations=kwargs.get("audience_observations", ("viewer follows the action",)),
    )


def candidate(*, state="PASS", gmi="PASS", technical=True, repeats=0, **kwargs):
    return AutoProductionInput(
        artifact_sha256=SHA,
        state_transitions=(transition(state),),
        gmi_review=review(gmi, **kwargs),
        motion_evidence=MotionEvidence(source_kind="dynamic_media", verdict="PASS"),
        technical_media_pass=technical,
        repeated_failure_count=repeats,
    )


def test_ready_candidate_only_moves_to_user_review():
    result = evaluate_auto_production(candidate())
    assert result.decision == "ready_for_user_review"
    assert not result.can_submit_next
    assert result.next_route == "user_review"


def test_gmi_fail_routes_to_agent_repair():
    result = evaluate_auto_production(candidate(
        gmi="FAIL", blocking_findings=("shoe state moves backward",), time_ranges=("00:20",)
    ))
    assert result.decision == "repair_required"
    assert result.next_route == "agent_repair"
    assert not result.can_submit_next


def test_repeated_state_failure_routes_to_deterministic_pipeline():
    result = evaluate_auto_production(candidate(state="FAIL", repeats=2))
    assert result.decision == "deterministic_fallback_required"
    assert result.next_route == "deterministic_pipeline"


def test_missing_technical_evidence_requires_evidence_repair():
    result = evaluate_auto_production(candidate(technical=False))
    assert result.decision == "repair_required"
    assert result.next_route == "agent_repair"
    assert "technical_media_not_passed" in result.blockers


def test_gmi_context_is_rejected():
    with pytest.raises(ValueError, match="blind"):
        GmiBlindReview(artifact_sha256=SHA, verdict="PASS", context_provided=True)


def test_assembled_review_is_required_by_default():
    result = evaluate_auto_production(candidate())
    assert result.decision == "ready_for_user_review"
    shot = candidate().model_copy(update={"required_review_scope": "shot"})
    result = evaluate_auto_production(shot)
    assert result.decision == "not_evaluated"
    assert result.next_route == "evidence_repair"
    assert "required_review_scope_not_assembled" in result.blockers


def test_gmi_fail_requires_finding():
    with pytest.raises(ValueError, match="blocking_findings"):
        review("FAIL")


def test_gmi_pass_with_blocking_finding_is_rejected():
    with pytest.raises(ValueError, match="PASS cannot contain"):
        review("PASS", blocking_findings=("bad",))


def test_auto_production_cannot_disable_motion_evidence():
    disabled = candidate().model_copy(update={"require_motion_evidence": False})
    result = evaluate_auto_production(disabled)
    assert result.decision == "repair_required"
    assert "motion_evidence_requirement_disabled" in result.blockers


def test_motion_evidence_is_required_for_dynamic_route():
    missing = candidate().model_copy(update={"motion_evidence": None})
    result = evaluate_auto_production(missing)
    assert result.decision == "not_evaluated"
    assert result.next_route == "evidence_repair"
    assert "motion_evidence_missing" in result.blockers
    failed = candidate().model_copy(update={
        "require_motion_evidence": True,
        "motion_evidence": MotionEvidence(
            source_kind="dynamic_media",
            verdict="FAIL",
            blocking_findings=("wheel slip",),
        ),
    })
    result = evaluate_auto_production(failed)
    assert result.decision == "repair_required"
    assert "motion:wheel slip" in result.blockers


def test_gmi_not_evaluated_precedes_deterministic_fallback():
    result = evaluate_auto_production(candidate(gmi="NOT_EVALUATED", state="FAIL", repeats=2))
    assert result.decision == "not_evaluated"
    assert result.next_route == "evidence_repair"
