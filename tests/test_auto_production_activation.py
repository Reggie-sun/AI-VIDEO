from ai_video.production.auto_production_activation import HumanReviewGo, validate_and_activate_with_auto_gate
from ai_video.production.auto_production_control_plane import AutoProductionInput, GmiBlindReview, MotionEvidence, StateTransitionEvidence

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
        technical_media_pass=True,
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
