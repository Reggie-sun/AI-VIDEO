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
