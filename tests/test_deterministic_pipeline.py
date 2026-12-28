import pytest

from ai_video.production.deterministic_pipeline import (
    DeterministicPipelineInput,
    DeterministicSegment,
    SpatialEndpoint,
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


def _spatial(space_id="doorway", side="right", facing=(0.0, 1.0, 0.0), zone="threshold_right", phase="place"):
    return SpatialEndpoint(
        space_id=space_id,
        axis_side=side,
        actor_facing=facing,
        prop_zone=zone,
        action_phase=phase,
    )


def _spatial_segment(segment_id, opening, closing, open_sp=None, close_sp=None):
    return DeterministicSegment(
        segment_id=segment_id,
        source_kind="dynamic_media",
        source_path=f"assets/{segment_id}.mp4",
        source_sha256=("a" if segment_id == "s1" else "b") * 64,
        start_frame=0,
        end_frame=24,
        open_state=opening,
        close_state=closing,
        open_spatial=open_sp,
        close_spatial=close_sp,
    )


def test_accepts_coaxial_spatial_endpoints():
    req = DeterministicPipelineInput(
        project_id="city",
        target_duration_frames=48,
        require_spatial_continuity=True,
        segments=(
            _spatial_segment("s1", "rack", "floor", _spatial(phase="lift"), _spatial(phase="lower")),
            _spatial_segment("s2", "floor", "inside", _spatial(phase="lower"), _spatial(phase="settled")),
        ),
        required_final_state="inside",
    )
    assert build_deterministic_pipeline_plan(req).strategy == "deterministic_timeline"


@pytest.mark.parametrize(("open_sp", "close_sp", "match"), [
    (_spatial(facing=(1.0, 0.0, 0.0)), _spatial(facing=(-1.0, 0.0, 0.0)), "actor facing flip"),
    (_spatial(side="left"), _spatial(side="right"), "axis crossing"),
    (_spatial(space_id="room_a"), _spatial(space_id="room_b"), "space_id mismatch"),
    (_spatial(zone="rack"), _spatial(zone="wet_exterior"), "prop_zone mismatch"),
    (_spatial(phase="lift"), _spatial(phase="settled"), "action_phase mismatch"),
])
def test_rejects_spatially_incompatible_deterministic_splice(open_sp, close_sp, match):
    req = DeterministicPipelineInput(
        project_id="city",
        target_duration_frames=48,
        segments=(
            _spatial_segment("s1", "rack", "floor", open_sp, open_sp),
            _spatial_segment("s2", "floor", "inside", close_sp, close_sp),
        ),
        required_final_state="inside",
    )
    with pytest.raises(ValueError, match=match):
        build_deterministic_pipeline_plan(req)


def test_requires_complete_spatial_endpoints_when_enforced():
    with pytest.raises(ValueError, match="both open_spatial and close_spatial"):
        _spatial_segment("s1", "rack", "floor", open_sp=_spatial(), close_sp=None)
    with pytest.raises(ValueError, match="unit vector"):
        _spatial(facing=(2.0, 0.0, 0.0))
    req = DeterministicPipelineInput(
        project_id="city",
        target_duration_frames=24,
        require_spatial_continuity=True,
        segments=(segment("source", 0, 24, "rack", "inside"),),
        required_final_state="inside",
    )
    with pytest.raises(ValueError, match="NOT_EVALUATED"):
        build_deterministic_pipeline_plan(req)


def test_rejects_intra_segment_spatial_teleport_and_blank_action_phase():
    with pytest.raises(ValueError, match="cannot change space_id inside one segment"):
        _spatial_segment(
            "s1", "rack", "floor",
            open_sp=_spatial(space_id="room_a"),
            close_sp=_spatial(space_id="room_b"),
        )
    with pytest.raises(ValueError, match="cannot cross axis inside one segment"):
        _spatial_segment(
            "s1", "rack", "floor",
            open_sp=_spatial(side="left"),
            close_sp=_spatial(side="right"),
        )
    with pytest.raises(ValueError, match="action_phase must not be blank"):
        _spatial(phase="   ")
    with pytest.raises(ValueError):
        SpatialEndpoint(
            space_id="doorway",
            axis_side="right",
            actor_facing=(0.0, 1.0, 0.0),
            prop_zone="threshold_right",
        )
