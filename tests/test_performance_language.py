"""Exact performance prose and fresh-generation obligations across languages."""

import hashlib
from types import SimpleNamespace

import pytest

from ai_video.errors import AiVideoError
from ai_video.production.performance_authoring import (
    performance_acceptance_issues,
    performance_authoring_report,
    require_performance_authoring,
)
from ai_video.production.performance_direction import (
    performance_direction_issues,
    render_performance_direction,
)
from ai_video.production.seedance_native_prompt import (
    SeedanceNativePromptBinding,
    compile_seedance_request,
)
from ai_video.production.seedance_source_expression import _source_native_prompt
from ai_video.production.video_compiler import CompiledProviderVideoRequest, ProviderRequirementUnsupported
from ai_video.production.video_requirement import GenerationIntent


_ROOT = "generation_intent.performance_intent"
_DIRECTIONS = f"{_ROOT}.character_directions"
_BEAT = f"{_DIRECTIONS}.0.beats.0"
_SUMMARY = {
    "trigger": "广播响起",
    "visible_response": "乘客抬眼",
    "gaze_target": "列车门边",
    "body_behavior": "乘客仍坐着",
    "hand_behavior": "左手扶稳背包",
    "terminal_performance_state": "视线停在门上",
}
_ZH = (
    "人物表演指导：蓝衣乘客（主要角色，在画内）：反应阶段，在听见广播之后，表现警觉，"
    "强度轻微；面部表情：眉头收紧；视线目标：车门；呼吸：短暂屏息；身体动作：肩膀微抬。"
)
_OFFSCREEN = "列车员（配角，在画外）：保持在画外，原因是声音来自车顶扬声器。"


def _intent(*, offscreen=False):
    actors = [{
        "character_id": "lead", "screen_identity": "蓝衣乘客", "role": "principal",
        "visibility": "visible", "beats": [{
            "phase": "response", "trigger": "听见广播", "emotion": "警觉", "intensity": "subtle",
            "facial_expression": "眉头收紧", "gaze_target": "车门", "breathing": "短暂屏息",
            "body_behavior": "肩膀微抬",
        }],
    }]
    if offscreen:
        actors.append({
            "character_id": "staff", "screen_identity": "列车员", "role": "supporting",
            "visibility": "offscreen", "offscreen_reason": "声音来自车顶扬声器",
        })
    return GenerationIntent(performance_intent={**_SUMMARY, "character_directions": actors})


@pytest.mark.parametrize("language", ["zh", "en"])
def test_report_and_preserved_source_keep_the_complete_original_block(language):
    intent = _intent(offscreen=True)
    block = _ZH + _OFFSCREEN if language == "zh" else render_performance_direction(intent)
    text = "，".join(_SUMMARY.values()) + "。\n" + block
    report = performance_authoring_report(intent=intent, characters=("lead", "staff"), prompt_text=text)
    assert report["input_expression"] == "LEXICALLY_EXPRESSED"
    assert report["native_text_required"] == block
    assert report["missing_final_text_paths"] == []
    assert report["actual_quality"] == "NOT_EVALUATED"
    native = _source_native_prompt(SimpleNamespace(output_requirement=None),
                                   SimpleNamespace(generation_intent=intent), text, ())
    assert native.prompt_text == text
    assert native.prompt_sha256 == hashlib.sha256(text.encode()).hexdigest()
    assert _DIRECTIONS in native.expressed_control_paths


def test_chinese_source_requires_all_actors_phases_and_summary_verbatim():
    intent = _intent(offscreen=True)
    bound, requirement = SimpleNamespace(output_requirement=None), SimpleNamespace(generation_intent=intent)
    summary = "，".join(_SUMMARY.values())
    for block in (_ZH, _ZH.replace("短暂屏息", "放松呼吸") + _OFFSCREEN,
                  _ZH.replace("反应阶段，", "") + _OFFSCREEN):
        text = summary + block
        report = performance_authoring_report(intent=intent, characters=("lead", "staff"), prompt_text=text)
        assert report["input_expression"] == "UNEXPRESSED"
        assert report["missing_final_text_paths"].count(f"{_BEAT}.phase") == 1
        with pytest.raises(ValueError, match="direction block verbatim"):
            _source_native_prompt(bound, requirement, text, ())
    with pytest.raises(ValueError, match="every authored legacy performance value"):
        _source_native_prompt(bound, requirement, summary.replace("左手扶稳背包", "") + _ZH + _OFFSCREEN, ())


def _compile_authored(block, *, keep_mapping=False):
    from test_production_generation_decision import recipe_with_rules
    from test_seedance_prompt_fidelity import _performance_fixture

    performance = _intent().performance_intent
    provider, bound, requirement, *_ = _performance_fixture(
        performance_intent_override=performance, qa_performance_override=performance,
    )
    if not keep_mapping:
        recipe = bound.generation_recipe
        rule = recipe.expressions[0].model_copy(update={
            "intent_paths": (_DIRECTIONS,), "native_text": (), "native_text_mapping": None,
        })
        bound = type(bound).create(**{
            **{name: getattr(bound, name) for name in type(bound).model_fields
               if name != "provider_bound_request_hash"},
            "generation_recipe": recipe_with_rules(recipe, (rule,)),
        })
    text = requirement.generation_intent.subject_action.progression + "，".join(_SUMMARY.values()) + block
    digest = hashlib.sha256(text.encode()).hexdigest()
    binding = SeedanceNativePromptBinding(
        provider_bound_request_hash=bound.provider_bound_request_hash, prompt_text=text,
        prompt_sha256=digest, source_evidence_sha256=digest,
    )
    return compile_seedance_request(bound, requirement, capabilities=provider.capabilities(), binding=binding)


def test_authored_v4_accepts_exact_chinese_without_skipping_selected_qa_fragments():
    result = _compile_authored(_ZH)
    assert isinstance(result, CompiledProviderVideoRequest)
    assert result.request.prompt_text.endswith(_ZH)
    partial = _compile_authored(_ZH.replace("肩膀微抬", ""))
    assert isinstance(partial, ProviderRequirementUnsupported)
    assert f"{_BEAT}.body_behavior" in partial.unsupported_field_paths
    mapped = _compile_authored(_ZH, keep_mapping=True)
    assert isinstance(mapped, ProviderRequirementUnsupported)
    assert f"{_BEAT}.phase" in mapped.unsupported_field_paths


def test_leaf_acceptance_requires_phase_and_still_admits_the_full_parent_path():
    from test_performance_authoring import rule

    intent = _intent()
    beat = intent.performance_intent.character_directions[0].beats[0]
    paths = [f"{_BEAT}.{field}" for field in beat.model_dump() if field != "phase"]
    assert performance_acceptance_issues(intent, [rule(intent_paths=paths)], ("acting",)) == (
        f"{_DIRECTIONS}.lead.acceptance",
    )
    for covered in (paths + [f"{_BEAT}.phase"], [_DIRECTIONS], [_ROOT]):
        assert not performance_acceptance_issues(intent, [rule(intent_paths=covered)], ("acting",))


@pytest.mark.parametrize("field,value", [
    ("trigger", "待定"), ("visible_response", "  ToDo  "), ("gaze_target", "  "),
    ("body_behavior", "未填写"), ("hand_behavior", "TBD"), ("terminal_performance_state", "待补充"),
])
def test_placeholder_summary_is_readable_but_rejected_for_new_generation(field, value):
    from test_performance_authoring import rule

    payload = _intent().model_dump(mode="json")
    payload["performance_intent"][field] = value
    historical = GenerationIntent.model_validate(payload)
    assert historical.model_dump(mode="json") == payload
    assert performance_direction_issues(historical, ("lead",)) == (f"{_ROOT}.{field}",)
    acceptance = SimpleNamespace(
        profile_payload={"generation_requirements": [rule()]}, required_requirement_ids=("acting",),
    )
    requirement = SimpleNamespace(generation_intent=historical, characters=("lead",))
    with pytest.raises(AiVideoError, match=field):
        require_performance_authoring(requirement, acceptance)


def test_fresh_beat_rejects_placeholder_but_preserves_neutral_intensity_and_authored_stillness():
    payload = _intent().model_dump(mode="json")
    beat = payload["performance_intent"]["character_directions"][0]["beats"][0]
    beat.update(intensity="none", body_behavior="双肩保持不动", facial_expression="待定")
    historical = GenerationIntent.model_validate(payload)
    assert historical.model_dump(mode="json") == payload
    assert performance_direction_issues(historical, ("lead",)) == (f"{_BEAT}.facial_expression",)
    beat["facial_expression"] = "面部被车门遮挡"
    assert not performance_direction_issues(GenerationIntent.model_validate(payload), ("lead",))
