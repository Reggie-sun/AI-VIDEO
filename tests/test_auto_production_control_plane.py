import pytest

from ai_video.production.auto_production_control_plane import (
    AssemblyVerificationEvidence,
    AutoProductionInput,
    GmiBlindReview,
    StateTransitionEvidence,
    MotionEvidence,
    evaluate_auto_production,
)
from ai_video.production.optimization_policy import OptimizationSingleCandidateEvidence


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


def passing_assembly(sha=SHA):
    return AssemblyVerificationEvidence(
        video_sha256=sha,
        verdict="pass",
        timeline_sha256="1" * 64,
        render_report_sha256="2" * 64,
        answers_sha256="3" * 64,
    )


def candidate(*, state="PASS", gmi="PASS", technical=True, repeats=0, **kwargs):
    return AutoProductionInput(
        artifact_sha256=SHA,
        state_transitions=(transition(state),),
        gmi_review=review(gmi, **kwargs),
        motion_evidence=MotionEvidence(source_kind="dynamic_media", verdict="PASS"),
        assembly_verification=passing_assembly(),
        technical_media_pass=technical,
        repeated_failure_count=repeats,
        require_optimization_evidence=False,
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


def test_assembled_route_requires_shared_single_candidate_policy_gate():
    evidence = OptimizationSingleCandidateEvidence(
        artifact_sha256=SHA,
        gmi_artifact_sha256=SHA,
        gmi_scope="assembled",
        gmi_context_provided=False,
        verdict="PASS",
    )
    gated = candidate().model_copy(update={
        "require_optimization_evidence": True,
        "optimization_evidence": evidence,
    })
    result = evaluate_auto_production(gated)
    assert result.decision == "ready_for_user_review"

    missing = candidate().model_copy(update={"require_optimization_evidence": True})
    result = evaluate_auto_production(missing)
    assert result.decision == "not_evaluated"
    assert result.next_route == "evidence_repair"
    assert "optimization_policy:single_candidate_input_missing" in result.blockers

    mismatch = candidate().model_copy(update={
        "require_optimization_evidence": True,
        "optimization_evidence": evidence.model_copy(update={"gmi_artifact_sha256": "b" * 64}),
    })
    result = evaluate_auto_production(mismatch)
    assert result.decision == "not_evaluated"
    assert "optimization_policy:gmi_artifact_identity_mismatch" in result.blockers


def test_auto_production_input_defaults_to_strict_policy_gate():
    payload = candidate().model_dump()
    payload.pop("require_optimization_evidence")
    strict = AutoProductionInput.model_validate(payload)
    assert strict.require_optimization_evidence is True
    result = evaluate_auto_production(strict)
    assert result.decision == "not_evaluated"
    assert result.next_route == "evidence_repair"
    assert "optimization_policy:single_candidate_input_missing" in result.blockers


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


def test_assembly_verification_blocks_until_pass_with_matching_sha():
    with pytest.raises(ValueError, match="cannot be disabled"):
        AutoProductionInput(
            artifact_sha256=SHA,
            state_transitions=(transition(),),
            gmi_review=review(),
            motion_evidence=MotionEvidence(source_kind="dynamic_media", verdict="PASS"),
            require_assembly_verification=False,
            technical_media_pass=True,
        )
    disabled = candidate().model_copy(update={"require_assembly_verification": False})
    res_disabled = evaluate_auto_production(disabled)
    assert res_disabled.decision == "repair_required"
    assert "assembly_verification_requirement_disabled" in res_disabled.blockers

    with pytest.raises(ValueError, match="timeline_sha256"):
        AssemblyVerificationEvidence(video_sha256=SHA, verdict="pass")

    with pytest.raises(ValueError, match="cannot contain evidence_gaps"):
        AssemblyVerificationEvidence(
            video_sha256=SHA,
            verdict="pass",
            timeline_sha256="1" * 64,
            render_report_sha256="2" * 64,
            answers_sha256="3" * 64,
            evidence_gaps=("stale_gap",),
        )

    missing = candidate().model_copy(update={"assembly_verification": None})
    res = evaluate_auto_production(missing)
    assert res.decision == "not_evaluated"
    assert res.next_route == "evidence_repair"
    assert "assembly_verification_missing" in res.blockers

    mismatch = candidate().model_copy(update={
        "assembly_verification": passing_assembly("b" * 64),
    })
    res = evaluate_auto_production(mismatch)
    assert res.decision == "not_evaluated"
    assert "assembly_verification_artifact_identity_mismatch" in res.blockers

    not_eval = candidate().model_copy(update={
        "assembly_verification": AssemblyVerificationEvidence(
            video_sha256=SHA, verdict="not_evaluated", evidence_gaps=("missing_answers",)
        ),
    })
    res = evaluate_auto_production(not_eval)
    assert res.decision == "not_evaluated"
    assert "assembly_verification_not_evaluated" in res.blockers

    failed = candidate(repeats=2).model_copy(update={
        "assembly_verification": AssemblyVerificationEvidence(
            video_sha256=SHA, verdict="fail", evidence_gaps=("spatial_facing_flip",)
        ),
    })
    res = evaluate_auto_production(failed)
    assert res.decision == "deterministic_fallback_required"
    assert res.next_route == "deterministic_pipeline"
    assert "assembly:spatial_facing_flip" in res.blockers

    res = evaluate_auto_production(candidate())
    assert res.decision == "ready_for_user_review"
    assert res.next_route == "user_review"
