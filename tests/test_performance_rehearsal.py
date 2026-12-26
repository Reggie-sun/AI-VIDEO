"""The rehearsal view preserves authored directions and adds advisory comparisons."""

import pytest

from ai_video.production.performance_rehearsal import performance_rehearsal
from ai_video.production.video_requirement import GenerationIntent


def _beat(phase, **changes):
    return {
        "phase": phase,
        "trigger": "门铃响起",
        "emotion": "警觉",
        "intensity": "subtle",
        "facial_expression": "嘴角收紧",
        "gaze_target": "门把手",
        "breathing": "吸气变浅",
        "body_behavior": "肩膀略微抬起",
        **changes,
    }


def _actor(identifier, *beats):
    return {
        "character_id": identifier,
        "screen_identity": f"座位 {identifier} 上的客人",
        "role": "supporting",
        "visibility": "visible",
        "beats": beats,
    }


def _intent(*actors):
    return GenerationIntent(
        performance_intent={
            "trigger": "门铃响起",
            "visible_response": "客人留意门口",
            "gaze_target": "门口",
            "body_behavior": "保持坐姿",
            "hand_behavior": "双手搭在桌边",
            "terminal_performance_state": "等候访客进来",
            "character_directions": actors,
        }
    )


@pytest.mark.parametrize("intent", [None, GenerationIntent(), _intent()])
def test_no_directed_cast_creates_no_beats_or_notes(intent):
    assert performance_rehearsal(intent) == {"beats": [], "offscreen": [], "notes": []}


def test_rehearsal_preserves_cast_order_and_separates_whole_shot_and_offscreen():
    caller = {
        "character_id": "caller",
        "screen_identity": "门外的访客",
        "role": "principal",
        "visibility": "offscreen",
        "offscreen_reason": "只听得见声音，门仍关着",
    }
    intent = _intent(
        _actor("B", _beat("response")),
        caller,
        _actor("A", _beat("opening"), _beat("response", gaze_target="窗边")),
        _actor("C", _beat("throughout", intensity="none")),
        _actor("D", _beat("settle")),
    )
    before = intent.model_dump(mode="json")
    view = performance_rehearsal(intent)
    assert [
        (row["phase"], [actor["character_id"] for actor in row["characters"]])
        for row in view["beats"]
    ] == [
        ("throughout", ["C"]),
        ("opening", ["A"]),
        ("response", ["B", "A"]),
        ("settle", ["D"]),
    ]
    assert view["offscreen"] == [
        {key: value for key, value in caller.items() if key != "visibility"}
    ]
    assert view["notes"] == []
    assert [row["character_id"] for row in view["actor_tracks"]] == ["B", "A", "C", "D"]
    assert view["actor_tracks"][2]["beats"] == [_beat("throughout", intensity="none")]
    assert view["shared_changes"] == []
    assert view["beats"][0]["characters"] == [
        {
            "character_id": "C",
            "screen_identity": "座位 C 上的客人",
            "role": "supporting",
            "trigger": "门铃响起",
            "emotion": "警觉",
            "intensity": "none",
            "facial_expression": "嘴角收紧",
            "gaze_target": "门把手",
            "breathing": "吸气变浅",
            "body_behavior": "肩膀略微抬起",
        }
    ]
    view["beats"][0]["characters"][0]["trigger"] = "edited"
    assert intent.model_dump(mode="json") == before
    assert (
        performance_rehearsal(intent)["beats"][0]["characters"][0]["trigger"]
        == "门铃响起"
    )


def test_only_adjacent_authored_beats_are_compared_for_each_actor():
    intent = _intent(
        _actor(
            "A",
            _beat("opening"),
            _beat("response", breathing="缓慢吐气"),
            _beat("settle"),
        ),
        _actor(
            "B",
            _beat("opening", gaze_target="窗边"),
            _beat("settle", gaze_target="窗边", trigger="门铃停下", emotion="疑惑"),
        ),
    )
    assert performance_rehearsal(intent)["notes"] == [
        {
            "code": "REPEATED_VISIBLE_RESPONSE",
            "character_ids": ["B"],
            "phase": "settle",
            "previous_phase": "opening",
        }
    ]


def test_shared_wording_is_grouped_once_per_phase_even_with_different_cues_or_intensities():
    intent = _intent(
        _actor("B", _beat("throughout")),
        _actor("A", _beat("throughout", trigger="听见脚步")),
        _actor("C", _beat("throughout", intensity="strong")),
        _actor("D", _beat("response")),
    )
    assert performance_rehearsal(intent)["notes"] == [
        {
            "code": "SHARED_VISIBLE_RESPONSE",
            "character_ids": ["B", "A", "C"],
            "phase": "throughout",
        }
    ]


@pytest.mark.parametrize(
    "field", ["facial_expression", "gaze_target", "breathing", "body_behavior"]
)
def test_one_visible_difference_prevents_both_notes(field):
    changed = _beat("response")
    changed[field] += "。"
    intent = _intent(
        _actor("A", _beat("opening"), changed), _actor("B", _beat("response"))
    )
    assert performance_rehearsal(intent)["notes"] == []


def test_actor_track_preserves_cues_and_separates_changed_and_held_wording():
    opening = _beat("opening", trigger="传来脚步声")
    response = _beat("response", gaze_target="门缝", breathing="屏住气")
    settle = _beat(
        "settle",
        trigger="脚步走远",
        emotion="放松",
        facial_expression="松开嘴角",
        gaze_target="门缝",
        breathing="缓慢吐气",
        body_behavior="肩膀回落",
    )
    intent = _intent(_actor("A", opening, response, settle))
    original = intent.model_dump_json()
    view = performance_rehearsal(intent)
    assert view["actor_tracks"][0]["beats"] == [
        opening,
        {
            **response,
            "changed_fields": ["gaze_target", "breathing"],
            "unchanged_fields": ["facial_expression", "body_behavior"],
        },
        {
            **settle,
            "changed_fields": ["facial_expression", "breathing", "body_behavior"],
            "unchanged_fields": ["gaze_target"],
        },
    ]
    assert view["notes"] == []
    view["actor_tracks"][0]["beats"][0]["trigger"] = "edited"
    assert view["beats"][0]["characters"][0]["trigger"] == opening["trigger"]
    assert intent.model_dump_json() == original


def test_missing_phase_is_not_invented_and_a_new_cue_can_lead_to_a_hold():
    intent = _intent(
        _actor(
            "A", _beat("opening"), _beat("settle", trigger="门铃停下", intensity="none")
        )
    )
    view = performance_rehearsal(intent)
    steps = view["actor_tracks"][0]["beats"]
    assert [step["phase"] for step in steps] == ["opening", "settle"]
    assert steps[1]["changed_fields"] == []
    assert steps[1]["unchanged_fields"] == [
        "facial_expression",
        "gaze_target",
        "breathing",
        "body_behavior",
    ]
    assert [note["code"] for note in view["notes"]] == ["REPEATED_VISIBLE_RESPONSE"]
    assert not view["shared_changes"]


def test_same_two_changes_are_grouped_once_even_if_other_responses_differ():
    def guest(key, *, previous="opening", gaze="门把手", breath="屏住气"):
        return _actor(
            key,
            _beat(previous, gaze_target=gaze, body_behavior=f"握着 {key} 号牌"),
            _beat(
                "settle",
                gaze_target="门缝",
                breathing=breath,
                body_behavior=f"放下 {key} 号牌",
            ),
        )

    view = performance_rehearsal(
        _intent(
            guest("B"),
            guest("A"),
            guest("C"),
            guest("D", previous="response"),
            guest("E", gaze="窗边"),
            guest("F", breath="屏住气。"),
        )
    )
    assert view["notes"] == []
    assert view["shared_changes"] == [
        {
            "character_ids": ["B", "A", "C"],
            "previous_phase": "opening",
            "phase": "settle",
            "fields": ["gaze_target", "breathing"],
        }
    ]


def test_entire_shared_response_keeps_its_original_note_without_an_extra_group():
    end = _beat("response", facial_expression="眉头松开", breathing="慢慢吐气")
    intent = _intent(
        _actor("A", _beat("opening"), end),
        _actor("B", _beat("opening", gaze_target="窗边"), end),
    )
    view = performance_rehearsal(intent)
    assert [note["code"] for note in view["notes"]] == ["SHARED_VISIBLE_RESPONSE"]
    assert not view["shared_changes"]


def test_canvas_and_prepared_request_rehearse_the_same_authored_changes(
    tmp_path, monkeypatch
):
    import performance_fixture
    from ai_video.canvas_preflight import canvas_reference_preflight
    from ai_video.production.video_reference_controls import prepared_generation_report
    from ai_video.production.video_requirement import PerformanceIntent
    from test_canvas_source_expression import subject_service

    # Supply two authored beats before building the Canvas source and Shot.
    fixture = performance_fixture.fixture_performance_intent

    def two_beats(*args, **kwargs):
        source = fixture(*args, **kwargs).model_dump(mode="json")
        actor = source["character_directions"][0]
        opening = dict(actor["beats"][0], phase="opening")
        actor["beats"] = [
            opening,
            dict(opening, phase="settle", trigger="a click", gaze_target="the door"),
        ]
        return PerformanceIntent.model_validate(source)

    monkeypatch.setattr(performance_fixture, "fixture_performance_intent", two_beats)
    service, limits = subject_service(tmp_path)
    project = service._load()
    preview = canvas_reference_preflight(
        packet=service.packet,
        direction=service.direction,
        registry=project.registry,
        authored_shots=project.shots,
    )
    draft = preview["shots"][0]["director_control"]
    prepared = prepared_generation_report(service.prepare(limits=limits))
    compiled = prepared["reference_control"]["director_control"]
    assert (draft["text_source"], compiled["text_source"]) == (
        "draft",
        "compiled_request",
    )
    assert draft["performance"] == compiled["performance"]
    final = compiled["performance"]["actor_tracks"][0]["beats"][-1]
    assert final["trigger"] == "a click"
    assert final["changed_fields"] == ["gaze_target"]
    assert compiled["actual_quality"] == "NOT_EVALUATED"
