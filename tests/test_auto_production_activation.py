from ai_video.production.auto_production_activation import HumanReviewGo, validate_and_activate_with_auto_gate
from ai_video.production.auto_production_control_plane import (
    AssemblyVerificationEvidence,
    AutoProductionInput,
    GmiBlindReview,
    MotionEvidence,
    StateTransitionEvidence,
)

SHA = "d" * 64


class FakeVideoService:
    def __init__(self): self.calls = []
    def validate_once(self, *, attempt_id, **kwargs): self.calls.append(("validate", attempt_id, kwargs))
    def activate_once(self, *, attempt_id): self.calls.append(("activate", attempt_id))


def candidate(verdict="PASS"):
    return AutoProductionInput(
        artifact_sha256=SHA,
        state_transitions=(StateTransitionEvidence(
            transition_id="state", object_id="prop", source_state="a",
            transition="move", destination_state="b", verdict=verdict,
        ),),
        gmi_review=GmiBlindReview(
            artifact_sha256=SHA, verdict=verdict,
            blocking_findings=("blocking",) if verdict == "FAIL" else (),
            audience_observations=("viewer follows the action",) if verdict == "PASS" else (),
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
        require_optimization_evidence=False,
    )


def test_fail_keeps_candidate_inactive():
    service = FakeVideoService()
    result = validate_and_activate_with_auto_gate(
        video_service=service, attempt_id="attempt-fail", candidate=candidate("FAIL")
    )
    assert result.activated is False
    assert result.decision.decision == "repair_required"
    assert service.calls == []


def test_pass_without_human_go_stops_at_user_review():
    service = FakeVideoService()
    result = validate_and_activate_with_auto_gate(
        video_service=service, attempt_id="attempt-pass", candidate=candidate(),
        validate_kwargs={"probe": "exact-probe"},
    )
    assert result.activated is False
    assert service.calls == []


def test_pass_releases_validation_and_activation_after_human_go():
    service = FakeVideoService()
    result = validate_and_activate_with_auto_gate(
        video_service=service, attempt_id="attempt-pass", candidate=candidate(),
        validate_kwargs={"probe": "exact-probe"},
        human_go=HumanReviewGo(
            artifact_sha256=SHA, reviewer="human-1", viewed_at="2026-12-27T00:00:00Z"
        ),
    )
    assert result.activated is True
    assert service.calls == [
        ("validate", "attempt-pass", {"probe": "exact-probe"}),
        ("activate", "attempt-pass"),
    ]


def test_live_assembly_verifier_overrides_stale_pass_and_blocks_activation():
    service = FakeVideoService()
    human_go = HumanReviewGo(
        artifact_sha256=SHA, reviewer="human-1", viewed_at="2026-12-27T00:00:00Z"
    )
    failed = validate_and_activate_with_auto_gate(
        video_service=service,
        attempt_id="attempt-stale",
        candidate=candidate(),
        human_go=human_go,
        assembly_verifier=lambda: AssemblyVerificationEvidence(
            video_sha256=SHA, verdict="fail", evidence_gaps=("spatial_facing_flip",)
        ),
    )
    assert failed.activated is False
    assert failed.decision.decision == "repair_required"
    assert "assembly:spatial_facing_flip" in failed.decision.blockers
    assert service.calls == []

    mismatched = validate_and_activate_with_auto_gate(
        video_service=service,
        attempt_id="attempt-mismatch",
        candidate=candidate(),
        human_go=human_go,
        assembly_verifier=lambda: AssemblyVerificationEvidence(
            video_sha256="e" * 64,
            verdict="pass",
            timeline_sha256="1" * 64,
            render_report_sha256="2" * 64,
            answers_sha256="3" * 64,
        ),
    )
    assert mismatched.activated is False
    assert mismatched.decision.decision == "not_evaluated"
    assert "assembly_verification_artifact_identity_mismatch" in mismatched.decision.blockers
    assert service.calls == []
