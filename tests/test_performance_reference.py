"""Acting reference advice uses declarations, never claims media evidence."""

import json

import pytest

from ai_video.production.performance_reference import performance_reference_plan
from ai_video.production.performance_rehearsal import performance_rehearsal
from ai_video.production.video_requirement import GenerationIntent
from test_performance_rehearsal import _actor, _beat, _intent


def _plan(intent):
    return performance_reference_plan(intent, performance_rehearsal(intent))


def _shot(*actors, **planning):
    return GenerationIntent(
        performance_intent=_intent(*actors).performance_intent,
        reference_planning=planning,
    )


def _event(key, kind, **extra):
    return dict(
        event_id=key, kind=kind, visual_state="一手扶住琴盒", purpose="看支点", **extra
    )


@pytest.mark.parametrize(
    "intent",
    [
        None,
        GenerationIntent(),
        _intent(),
        _intent(_actor("guest", _beat("throughout"))),
        _intent(_actor("guest", _beat("opening"), _beat("response"), _beat("settle"))),
        _shot(
            events=[_event("intro", "performance", phase="start", control="endpoint")]
        ),
    ],
)
def test_simple_shots_and_held_reactions_do_not_request_video(intent):
    plan = _plan(intent)
    assert plan["video_suggestions"] == plan["missing_declared_candidates"] == []
    assert plan["actual_quality"] == "NOT_EVALUATED"


def test_endpoint_poses_do_not_cover_the_trigger_and_response():
    intent = _shot(
        _actor(
            "one",
            _beat("opening"),
            _beat("response", gaze_target="窗户", facial_expression="皱眉"),
            _beat("settle", trigger="风停了"),
        ),
        dict(
            character_id="two",
            screen_identity="门外来客",
            role="supporting",
            visibility="offscreen",
            offscreen_reason="门还关着",
        ),
        events=[
            _event("start", "performance", phase="start", control="endpoint"),
            _event("look", "performance"),
            _event("end", "performance", phase="end", control="endpoint"),
        ],
        selections=[
            dict(need_id=key, asset_id=f"still-{key}") for key in ("start", "end")
        ],
    )
    report = performance_rehearsal(intent)
    plan = performance_reference_plan(intent, report)
    (actor,) = plan["actor_plans"]
    assert actor["character_id"] == "one"
    assert set(actor["endpoint_states"]) == {"opening", "settle"}
    assert "trigger" not in actor["endpoint_states"]["settle"]
    reaction, transition = actor["intermediate_states"]
    assert reaction["trigger"] == "门铃响起"
    assert reaction["gaze_target"] == "窗户" and reaction["facial_expression"] == "皱眉"
    assert transition["phase"] == "settle" and transition["trigger"] == "风停了"
    assert plan["missing_declared_candidates"] == ["performance_video"]
    (suggestion,) = plan["video_suggestions"]
    assert suggestion["event_ids"] == ["look"]
    assert suggestion["character_ids"] == ["one"]
    assert suggestion["declared_asset_id"] is None
    snapshot = json.dumps(plan)
    reaction["changed_fields"].clear()
    assert json.dumps(performance_reference_plan(intent, report)) == snapshot


def test_transfers_use_only_visible_participants_and_preserve_each_object_event():
    intent = _shot(
        _actor("watcher", _beat("opening"), _beat("settle", body_behavior="侧身让路")),
        _actor("a", _beat("throughout")),
        _actor("b", _beat("throughout")),
        events=[_event("pass", "contact"), _event("place", "state_change")],
        asset_state=dict(
            initial={"case": {"held_by": "a"}},
            changes=[
                dict(
                    event_id="pass",
                    asset_id="case",
                    field="held_by",
                    before="a",
                    after="b",
                ),
                dict(
                    event_id="place",
                    asset_id="case",
                    field="held_by",
                    before="b",
                    after="table",
                ),
            ],
        ),
        asset_interaction=dict(object_id="case", giver_id="a", actor_id="b"),
        selections=[dict(need_id="auto:camera:path", asset_id="track")],
    )
    plan = _plan(intent)
    watcher, giver, receiver = plan["actor_plans"]
    assert not watcher["interactions"]
    assert [state["phase"] for state in watcher["intermediate_states"]] == ["settle"]
    (handoff,) = giver["interactions"]
    assert handoff["checkpoints"] == ["contact", "support_transfer", "release"]
    assert handoff["object_id"] == "case" and handoff["to"] == "b"
    catch, place = receiver["interactions"]
    assert catch["checkpoints"] == ["contact", "support_transfer", "stable_support"]
    assert catch["from"] == "a" and place["to"] == "table"
    (suggestion,) = plan["video_suggestions"]
    assert suggestion["character_ids"] == ["a", "b"]
    assert suggestion["event_ids"] == ["pass", "place"]
    assert plan["missing_declared_candidates"] == ["action_video"]


def test_declared_motion_is_only_a_candidate_and_does_not_confirm_either_role():
    intent = _shot(
        _actor("a", _beat("response")),
        _actor("b", _beat("throughout")),
        asset_interaction=dict(object_id="case", giver_id="b", actor_id="a"),
        selections=[dict(need_id="auto:motion", asset_id="take")],
    )
    plan = _plan(intent)
    assert not plan["missing_declared_candidates"]
    action, reaction = plan["video_suggestions"]
    assert action["character_ids"] == ["a", "b"]
    assert reaction["character_ids"] == ["a"]
    for suggestion in (action, reaction):
        assert suggestion["declared_asset_id"] == "take"
        assert suggestion["actual_binding"] == "NOT_EVALUATED"
        assert suggestion["reference_content"] == "NOT_EVALUATED"
    assert plan["actual_quality"] == "NOT_EVALUATED"


def test_unassigned_events_keep_their_identity_without_making_every_actor_a_giver():
    intent = _shot(
        _actor("guest", _beat("opening"), _beat("settle", body_behavior="后退")),
        facets=["support_transfer"],
        events=[
            _event("touch", "contact"),
            _event("load", "force", after_event_ids=["touch"]),
        ],
    )
    plan = _plan(intent)
    assert not plan["actor_plans"][0]["interactions"]
    (suggestion,) = plan["video_suggestions"]
    assert suggestion["event_ids"] == ["touch", "load"]
    assert suggestion["character_ids"] == []
    assert suggestion["declared_asset_id"] is None


def test_contact_without_an_authored_handoff_does_not_invent_a_release():
    plan = _plan(
        _shot(
            _actor("guest", _beat("throughout")),
            asset_interaction=dict(object_id="case", actor_id="guest"),
        )
    )
    (interaction,) = plan["actor_plans"][0]["interactions"]
    assert interaction["checkpoints"] == ["contact"]
    assert interaction["event_id"] is None
    assert plan["video_suggestions"][0]["character_ids"] == ["guest"]


def test_body_only_change_preserves_the_authored_cue_without_inventing_contact():
    plan = _plan(
        _intent(
            _actor(
                "guest",
                _beat("opening"),
                _beat("settle", trigger="听见广播", body_behavior="起身"),
            )
        )
    )
    (actor,) = plan["actor_plans"]
    (transition,) = actor["intermediate_states"]
    assert transition["trigger"] == "听见广播"
    assert transition["changed_fields"] == ["body_behavior"]
    assert not actor["interactions"]
    (suggestion,) = plan["video_suggestions"]
    assert suggestion["kind"] == "action_video"
    assert suggestion["character_ids"] == ["guest"]
    assert suggestion["event_ids"] == []
