"""Cross-Shot asset plans, including inheritance and rejected transitions."""

import pytest
from pydantic import ValidationError

from ai_video.production.asset_state import AssetState, state_report
from ai_video.production.video_requirement import GenerationIntent


def effect(event_id, field="glow", before="off", after="on", asset_id="lamp"):
    return {
        "event_id": event_id,
        "asset_id": asset_id,
        "field": field,
        "before": before,
        "after": after,
    }


def opening():
    return AssetState(
        initial={
            "mei": {"costume": "蓝衫", "pose": "站立"},
            "lamp": {"glow": "off", "held_by": "mei"},
            "spare": {"glow": "off"},
        }
    )


def test_composition_order_and_offscreen_inheritance_preserve_every_other_field():
    first = opening()
    changes = AssetState(
        changes=[
            effect("light"),
            effect("pass", "held_by", "mei", "lin"),
            effect("pass", "pose", "站立", "坐下", "mei"),
            effect("dark", "glow", "on", "off"),
        ]
    )
    costume = AssetState(changes=[effect("dress", "costume", "蓝衫", "雨衣", "mei")])
    rows = [("z", first), ("b", changes), ("cutaway", None), ("a", costume)]
    report = state_report(rows)
    shots = report["shots"]
    assert report["gaps"] == []
    assert list(shots) == ["z", "b", "cutaway", "a"]
    assert shots["z"]["end"] == shots["b"]["start"] == opening().initial
    assert shots["b"]["applied_event_ids"] == ["light", "pass", "dark"]
    assert shots["b"]["end"] == shots["cutaway"]["end"] == shots["a"]["start"]
    assert shots["a"]["end"] == {
        "mei": {"costume": "雨衣", "pose": "坐下"},
        "lamp": {"glow": "off", "held_by": "lin"},
        "spare": {"glow": "off"},
    }
    shots["b"]["end"]["lamp"]["glow"] = "edited"
    assert shots["cutaway"]["end"]["lamp"]["glow"] == "off"
    assert first == opening()
    assert state_report(rows)["gaps"] == []


def test_restatement_can_add_facts_but_cannot_reset_state_without_an_event():
    next_shot = AssetState(
        initial={
            "lamp": {"held_by": "lin", "glow": "off", "condition": "cracked"},
            "lin": {"pose": "坐下"},
        }
    )
    report = state_report([("a", opening()), ("b", next_shot), ("c", None)])
    assert report["gaps"] == ["ASSET_STATE_UNEXPLAINED_CHANGE:b:lamp:held_by"]
    assert report["shots"]["c"]["end"]["lamp"] == {
        "glow": "off",
        "held_by": "mei",
        "condition": "cracked",
    }
    assert report["shots"]["b"]["start"]["lin"] == {"pose": "坐下"}
    assert "lin" not in report["shots"]["a"]["end"]


def test_invalid_handoff_rejects_all_effects_then_uses_last_consistent_state():
    state = AssetState(
        changes=[
            effect("pass"),
            effect("pass", "held_by", "lin", "mei"),
            effect("check"),
        ]
    )
    report = state_report([("a", opening()), ("b", state), ("c", None)])
    assert report["gaps"] == ["ASSET_STATE_BEFORE_MISMATCH:b:lamp:held_by:pass"]
    assert report["shots"]["b"]["applied_event_ids"] == ["check"]
    assert report["shots"]["c"]["start"]["lamp"] == {"glow": "on", "held_by": "mei"}


@pytest.mark.parametrize(
    ("changes", "issue"),
    [
        ([effect("e", "color")], "ASSET_STATE_MISSING_INITIAL:b:lamp:color:e"),
        ([effect("e", asset_id="new")], "ASSET_STATE_MISSING_INITIAL:b:new:glow:e"),
        ([effect("e", after="off")], "ASSET_STATE_UNCHANGED:b:lamp:glow:e"),
        (
            [effect("e"), effect("e", after="dim")],
            "ASSET_STATE_DUPLICATE_EFFECT:b:lamp:glow:e",
        ),
    ],
)
def test_missing_evidence_and_invalid_effects_do_not_propagate(changes, issue):
    report = state_report(
        [("a", opening()), ("b", AssetState(changes=changes)), ("c", None)]
    )
    assert report["gaps"] == [issue]
    assert report["shots"]["b"]["applied_event_ids"] == []
    assert report["shots"]["c"]["start"] == opening().initial


def test_no_earlier_facts_are_inferred_from_later_occurrences():
    assert state_report([]) == {"gaps": [], "shots": {}}
    report = state_report([("a", None), ("b", opening())])
    assert report["shots"]["a"]["end"] == {}
    with pytest.raises(ValueError, match="duplicate.*a"):
        state_report([("a", None), ("a", opening())])


@pytest.mark.parametrize(
    "payload",
    [
        {"initial": {"lamp": {}}},
        {"initial": {"lamp": {"glow": "  "}}},
        {"changes": [effect("")]},
        {"changes": [effect("e", before=" ")]},
        {"changes": [effect("e", after=None)]},
        {"changes": [effect("e"), effect("other"), effect("e")]},
        {"changes": [{**effect("e"), "at_seconds": 1}]},
        {"initial": {}, "occurrence_id": "owner-defined"},
    ],
)
def test_declarations_require_explicit_values_and_cannot_own_timing(payload):
    with pytest.raises(ValidationError):
        AssetState.model_validate(payload)


def shot(*changes):
    return GenerationIntent.model_validate(
        {
            "reference_planning": {
                "events": [
                    {
                        "event_id": "light",
                        "kind": "state_change",
                        "visual_state": "灯亮起",
                        "purpose": "照亮交接处",
                    },
                    {
                        "event_id": "pass",
                        "kind": "contact",
                        "visual_state": "林接过灯",
                        "purpose": "道具转手",
                    },
                ],
                "asset_state": {"changes": changes},
            }
        }
    )


def test_shot_contract_reopens_event_effects_and_keeps_legacy_payloads_stable():
    legacy = GenerationIntent.model_validate({"reference_planning": {}})
    assert "asset_state" not in legacy.model_dump(mode="json")["reference_planning"]
    authored = shot(
        effect("light"),
        effect("pass", "held_by", "mei", "lin"),
        effect("pass", "pose", "站立", "坐下", "mei"),
    )
    reopened = GenerationIntent.model_validate_json(authored.model_dump_json())
    assert reopened == authored
    report = state_report(
        [("a", opening()), ("b", reopened.reference_planning.asset_state)]
    )
    assert report["gaps"] == []
    assert report["shots"]["b"]["end"]["lamp"] == {"glow": "on", "held_by": "lin"}


@pytest.mark.parametrize("events", [("missing",), ("pass", "light")])
def test_shot_contract_rejects_missing_or_reversed_event_bindings(events):
    with pytest.raises(ValidationError) as error:
        shot(*(effect(event) for event in events))
    assert error.value.errors()[0]["type"] == "value_error"
