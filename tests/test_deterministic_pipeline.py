import pytest

from ai_video.production.deterministic_pipeline import (
    DeterministicPipelineInput,
    DeterministicSegment,
    build_deterministic_pipeline_plan,
)


def segment(segment_id, start, end, opening, closing):
    return DeterministicSegment(
        segment_id=segment_id,
        source_kind="dynamic_media",
        source_path=f"assets/{segment_id}.mp4",
        source_sha256=("a" if segment_id == "source" else "b") * 64,
        start_frame=start,
        end_frame=end,
        open_state=opening,
        close_state=closing,
    )


def test_builds_exact_deterministic_plan():
    request = DeterministicPipelineInput(
        project_id="city",
        target_duration_frames=48,
        segments=(
            segment("source", 0, 24, "rack", "floor"),
            segment("wear", 0, 24, "floor", "inside"),
        ),
        required_final_state="inside",
    )
    plan = build_deterministic_pipeline_plan(request)
    assert plan.strategy == "deterministic_timeline"
    assert plan.requires_user_review is True
    assert plan.final_state == "inside"


def test_rejects_state_handoff_mismatch():
    request = DeterministicPipelineInput(
        project_id="city",
        target_duration_frames=48,
        segments=(
            segment("source", 0, 24, "rack", "floor"),
            segment("wear", 0, 24, "already-worn", "inside"),
        ),
        required_final_state="inside",
    )
    with pytest.raises(ValueError, match="handoff mismatch"):
        build_deterministic_pipeline_plan(request)


def test_rejects_duration_mismatch():
    request = DeterministicPipelineInput(
        project_id="city",
        target_duration_frames=47,
        segments=(segment("source", 0, 24, "rack", "floor"), segment("wear", 0, 24, "floor", "inside")),
        required_final_state="inside",
    )
    with pytest.raises(ValueError, match="duration mismatch"):
        build_deterministic_pipeline_plan(request)


def test_rejects_static_hold_as_motion_source():
    with pytest.raises(ValueError, match="still_hold"):
        DeterministicSegment(
            segment_id="still",
            source_kind="still_hold",
            source_path="assets/still.mp4",
            source_sha256="a" * 64,
            start_frame=0,
            end_frame=24,
            open_state="floor",
            close_state="worn",
        )
