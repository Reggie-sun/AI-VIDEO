"""Exact QA-owned Chinese prose reaches Jimeng without a template fallback."""

import hashlib
import re
from types import SimpleNamespace

import pytest

from ai_video.errors import AiVideoError, ErrorCode
from ai_video.production._sequence_source import causal_state_column_hash, compile_with_sequence_expression
from ai_video.production.generation_recipe import GenerationRecipe, RequirementExpression, SeedPolicy
from ai_video.production.hashing import canonical_sha256
from ai_video.production.jimeng import JimengVideoProvider
from ai_video.production.jimeng_contracts import JimengProfile
from ai_video.production.video import VideoProviderCapabilities
from ai_video.production.video_requirement import AudioNeed, OutputNeed, TypedStateReference
from ai_video.production.video_transition import CausalDimension, CausalStateChange
from tests.reference_authoring_fixture import fixture_reference_planning
from test_generation_input_control import _sealed_acceptance
from test_production_jimeng import FakeBrowser, FakeCommitter, NOW, setup
from test_production_shot_router import (
    AdapterCompilerContract, ContinuityMode, VideoGenerationResolver,
    _context, _identity_reference_projection, _lifecycle, _policy, _reseal_projection,
)
from test_production_video_intent_validation import _complete_intent


TEXT = "真人雨夜便利店，人物目光和持物保持连续。林序低声求证，骑手普通回应。先看饭团再抬左手短指，完整收回身侧。参考{{image:0}}只保人物身份。"
CAMERA_REVEAL = {"event_id": "authored-camera-reveal", "kind": "composition", "phase": "end",
                 "visual_state": "先看饭团再抬左手短指，完整收回身侧", "purpose": "人物目光和持物保持连续"}
FINAL_TEXT_PATH = "generation_recipe.expressions.native_text_mapping"
# dimension: (opening fact from the accepted cut, this Shot's own closing fact)
CAUSAL_FACTS = {
    CausalDimension.CHARACTER_PRESENCE: ("只有林序在画面里", "林序与骑手都在画面里"),
    CausalDimension.PROP_IDENTITY: ("货架上那只海苔饭团", "林序选中的海苔饭团"),
    CausalDimension.PROP_HOLDER: ("饭团还没有人拿", "饭团由林序右手拿着"),
    CausalDimension.HAND_CONTACT: ("左手扶着柜台边", "左手离开柜台"),
    CausalDimension.PROP_FUNCTIONAL_STATE: ("饭团包装平整", "饭团包装仍未拆开"),
    CausalDimension.ACTION_PHASE: ("林序正要转身", "林序已经站定"),
    CausalDimension.GAZE_TARGET: ("林序看着饭团", "林序看着骑手的脸"),
    CausalDimension.DIALOGUE_TURN: ("还没有人开口", "骑手已经答完"),
    CausalDimension.SCREEN_MOTION_AXIS: ("林序面向画面右侧", "林序在左骑手在右"),
    CausalDimension.AUDIO_BRIDGE: ("雨声从上一镜延续", "冰柜低鸣延续到切点"),
}
CAUSAL_TEXT = (TEXT + "\n开场：" + "；".join(opening for opening, _ in CAUSAL_FACTS.values())
               + "。\n收尾：" + "；".join(closing for _, closing in CAUSAL_FACTS.values()) + "。")


def _leaf_paths(value, prefix="generation_intent"):
    if isinstance(value, dict):
        return [path for key, child in value.items()
                for path in _leaf_paths(child, prefix + "." + key)]
    if isinstance(value, list):
        return [path for index, child in enumerate(value)
                for path in _leaf_paths(child, prefix + "." + str(index))]
    return [prefix] if value is not None and value != "unspecified" else []


def _typed_hash(facts):
    return TypedStateReference(kind="typed_hash",
        state_hash=canonical_sha256({dimension.value: fact for dimension, fact in facts.items()}))


def _causal_states(endpoints):
    states = {}
    if "open" in endpoints:
        states["open_state"] = _typed_hash({d: opening for d, (opening, _) in CAUSAL_FACTS.items()})
    if "close" in endpoints:
        closing = {d: fact for d, (_, fact) in CAUSAL_FACTS.items()}
        states.update(close_state=_typed_hash(closing), close_causal_facts=closing)
    return states


def _issued_opening(bound, requirement):
    """The sequence owner's own issuer; its project reopen is covered separately."""
    from ai_video.production._causal_prompt_context import _issue_causal_opening_expression

    changes = tuple(CausalStateChange(dimension=dimension, source_close=opening, target_open=opening,
        transition_mode="carry") for dimension, (opening, _) in CAUSAL_FACTS.items())
    return _issue_causal_opening_expression(requirement=requirement, provider_bound=bound,
        routing=SimpleNamespace(binding_hash="b" * 64, transition_policy=SimpleNamespace(
            policy_hash="a" * 64, schema_version="2", causal_state_changes=changes)),
        source_intent=SimpleNamespace(close_state=SimpleNamespace(
            state_hash=causal_state_column_hash(changes, endpoint="source_close"))))


def _compile_across_cut(monkeypatch, provider, bound, requirement, **kwargs):
    """Enter through the shared sequence seam, exactly as fresh preparation does."""
    from ai_video.production import _sequence_source

    monkeypatch.setattr(_sequence_source, "build_verified_causal_opening_expression",
        lambda **_: _issued_opening(bound, requirement))
    return compile_with_sequence_expression(provider, bound, requirement,
        loaded=object(), routing=object(), **kwargs)


def _fixture(monkeypatch, *, missing_path=None, stale_hash=False, fragment=None, text=TEXT,
             compiler_version="1", duration_seconds=6, causal=()):
    original = setup()[0]._profile
    profile = JimengProfile.model_validate({**original.model_dump(),
        "duration_seconds": duration_seconds, "benefit_amount": duration_seconds})
    provider = JimengVideoProvider(profile=profile, transport=FakeBrowser(),
        reference_resolver=lambda _: pytest.fail("offline compile must not upload or read media"),
        committer=FakeCommitter(), now=lambda: NOW)
    context = _context(continuity=ContinuityMode.NONE, shot_intent=text)
    intent = _complete_intent()
    intent = intent.model_copy(update={"pacing": intent.pacing.model_copy(
        update={"shot_duration_seconds": duration_seconds}), **_causal_states(causal),
        # The dolly-in names what it reveals in the QA-owned Chinese text itself.
        "reference_planning": fixture_reference_planning(intent=intent, events=(CAMERA_REVEAL,))})
    projection = _reseal_projection(_identity_reference_projection(context),
        contract_version="provider-neutral-video-requirement/4", continuity_mode="none",
        generation_intent=intent, audio_need=AudioNeed.REQUIRED,
        output_need=OutputNeed(timing_mode="content_driven", duration_seconds=duration_seconds,
            geometry_policy="adaptive", aspect_ratio="16:9", container_mime="video/mp4"))
    declared = provider.capabilities()
    monkeypatch.setattr(provider, "capabilities", lambda: VideoProviderCapabilities.create(
        provider_name=declared.provider_name,
        variants=tuple(variant.model_copy(update={"production_qualification": "QUALIFIED"})
                       for variant in declared.variants)))
    routed = VideoGenerationResolver()._bind_requirement(
        projection=projection, context=context,
        policy=_policy(remote_authorized=True, budget_authorized=True),
        provider_profile=profile.pointer(), capabilities=provider.capabilities(),
        selected_capability_id=profile.capability_id, output_requirement=profile.output(),
        lifecycle=_lifecycle(context).model_copy(update={"input_artifact_ids": (context.target_shot_id, *(a.asset_id for a in context.canonical_character_references))}), compiler_contract=AdapterCompilerContract.create(
            compiler_id=profile.compiler_id, compiler_version=compiler_version))
    assert routed.provider_bound_request is not None, routed.decision.model_dump_json()
    bound = routed.provider_bound_request
    paths = tuple(_leaf_paths(intent.model_dump(mode="json")))
    rule = RequirementExpression(requirement_id="authored-expression", level="acceptance",
        stage="raw_generation", dimension="input_expression", observable="核对精简正文的封存表达",
        tolerance="按批准内容", measurement="核对实际输入与映射", proof="technical",
        production_owner="qa_acceptance", intent_paths=paths, native_text=(fragment or text,),
        native_text_mapping={"intent_sha256": "f" * 64 if stale_hash else canonical_sha256(intent.model_dump(mode="json")),
            "bindings": [{"intent_path": path, "fragment_indices": [0]}
                         for path in paths if path != missing_path]})
    rules = (rule,)
    if "close" in causal:
        # The ordinary close-state QA item: its derived fragment is the hash itself.
        close_hash = intent.close_state.state_hash
        rules += (RequirementExpression(requirement_id="causal-close", level="acceptance",
            stage="raw_generation", dimension="causal_state", observable=close_hash, tolerance="exact",
            measurement="Inspect every dimension at the raw Shot close", proof="analyzer",
            production_owner="qa_acceptance", intent_paths=("generation_intent.close_state.state_hash",),
            native_text=(close_hash,)),)
    acceptance = _sealed_acceptance(rules)
    recipe = GenerationRecipe(seed=SeedPolicy(kind="uncontrolled"),
        profile_sha256=profile.pointer().profile_sha256, compiler_hash=bound.compiler_contract.compiler_hash,
        requirement_hash=projection.requirement.requirement_hash,
        rubric_hash=acceptance.profile_content_hash, acceptance_policy=acceptance, expressions=rules)
    bound = type(bound).create(**{name: getattr(bound, name) for name in type(bound).model_fields
        if name not in {"provider_bound_request_hash", "generation_recipe"}}, generation_recipe=recipe)
    return provider, bound, projection.requirement


def test_final_chinese_shot_text_is_the_exact_native_request(monkeypatch):
    provider, bound, requirement = _fixture(monkeypatch)
    result = provider.compile_request(bound, requirement)
    assert result.outcome == "compiled", result.model_dump_json()
    assert result.request.prompt_text == TEXT
    assert not re.search(r"[A-Za-z]", result.request.prompt_text.replace("{{image:0}}", ""))
    assert result.request.prompt_text.count("{{image:0}}") == 1
    assert result.request.image_bindings[0].asset_sha256 == requirement.asset_evidence[0].asset_sha256
    assert provider.resolve(result.request).prompt_text == TEXT
    assert provider._transport.uploads == []


@pytest.mark.parametrize("header", [
    "镜头 16 | 第二单元·计划00:17.6–00:20.5 | S3 室内客厅 | 近景",
    "## Shot 16 (17.6–20.5s) | close-up",
    "Shot 16, [17.6-20.5 seconds]: Close-up.",
    "镜头十六｜房间篇·第五单元·计划00：17.6至00：20.5｜近景",
    "镜头 16 | 00:20.5–00:17.6 | 近景",
])
def test_authored_shot_schedule_cannot_exceed_requested_duration(monkeypatch, header):
    provider, bound, requirement = _fixture(monkeypatch, text=f"{TEXT}\n{header}",
        duration_seconds=18, compiler_version="2")
    result = provider.compile_request(bound, requirement)
    assert result.outcome == "unsupported"
    assert result.unsupported_field_paths == (
        "native_prompt.shot_timing[line=2,timecode_seconds=20.5,requested_seconds=18]",
    )
    assert provider._transport.uploads == []


def test_authored_shot_schedule_allows_boundary_and_ignores_other_times(monkeypatch):
    text = (
        f"{TEXT}\n镜头 01 | 第一单元·计划00:00–00:10 | 给出角色反应。"
        "\n镜头 02 | 第一单元·计划00:10–00:18 | 收束动作。"
        "\nShot 3, [16-18 seconds]: Close-up."
        f"\n镜头 03{' ' * 64}| 参考原视频 00:18–00:20.5 的站位，焦距 50–85mm。"
        "\n台词：‘现在是00:20’，钟面的时间从00:18–00:20.5变化。"
    )
    provider, bound, requirement = _fixture(monkeypatch, text=text,
        duration_seconds=18, compiler_version="2")
    result = provider.compile_request(bound, requirement)
    assert result.outcome == "compiled", result
    assert result.request.prompt_text == text


def test_out_of_bounds_historical_prompt_can_reopen_but_cannot_preview_or_submit(monkeypatch):
    from ai_video.production.jimeng_prompt import compile_jimeng_native_prompt
    from ai_video.production.video_compiler import compile_provider_video_request

    text = f"{TEXT}\n镜头 16 | 第二单元·计划00:17.6–00:20.5 | 近景"
    provider, bound, requirement = _fixture(monkeypatch, text=text,
        duration_seconds=18, compiler_version="2")
    contract = bound.compiler_contract
    native = compile_jimeng_native_prompt(compiler_id=contract.compiler_id,
        compiler_version=contract.compiler_version, requirement=requirement, provider_bound=bound)
    historical = compile_provider_video_request(provider_bound=bound, requirement=requirement,
        compiler_id=contract.compiler_id, compiler_version=contract.compiler_version,
        capabilities=provider.capabilities(), native_prompt=native)
    assert historical.outcome == "compiled"
    resolved = provider.resolve(historical.request)
    assert resolved.prompt_text == text
    with pytest.raises(AiVideoError) as preview_error:
        provider.preview(resolved)
    with pytest.raises(AiVideoError) as submit_error:
        provider.submit(resolved, None, None, None, None)
    for error in (preview_error.value, submit_error.value):
        assert error.code is ErrorCode.VIDEO_REQUEST_INVALID
        assert error.retryable is False
        assert "line 2" in error.user_message
        assert "20.5s" in error.user_message and "18s" in error.user_message
    assert provider._transport.uploads == []


def test_legacy_compiler_keeps_historical_terminal_newline_bytes(monkeypatch):
    text = TEXT + "\n"
    provider, bound, requirement = _fixture(monkeypatch, text=text)
    result = provider.compile_request(bound, requirement)
    assert result.outcome == "compiled"
    assert result.request.adapter_compiler_version == "1"
    assert result.request.prompt_text == text


@pytest.mark.parametrize("outer", ["\n", "\r\n", " \t", "\ufeff", "\u3000",
    "\u0085", "\u200b", "\u180e", "\u001c"])
def test_v2_seals_ecmascript_trimmed_bytes_before_preview(monkeypatch, outer):
    import json
    import subprocess

    text = outer + TEXT + outer
    expected = json.loads(subprocess.check_output(["node", "-e",
        "let s='';process.stdin.on('data',c=>s+=c);process.stdin.on('end',()=>process.stdout.write(JSON.stringify(JSON.parse(s).trim())))"],
        input=json.dumps(text).encode()))
    # QA still owns literal fragments. Boundary whitespace is not a required
    # fragment in the real S05 recipe; the compiler must not rewrite QA.
    provider, bound, requirement = _fixture(monkeypatch, text=text, fragment=TEXT,
        compiler_version="2")
    result = provider.compile_request(bound, requirement)
    assert result.outcome == "compiled", result.model_dump_json()
    assert result.request.adapter_compiler_version == "2"
    assert result.request.prompt_text == expected
    assert provider.resolve(result.request).prompt_text == expected
    assert requirement.target_shot.intent == text
    assert result.request.image_bindings[0].asset_sha256 == requirement.asset_evidence[0].asset_sha256
    assert result.request.prompt_text.count("{{image:0}}") == 1
    assert provider._transport.uploads == []


def test_v2_does_not_weaken_a_qa_fragment_requiring_terminal_whitespace(monkeypatch):
    provider, bound, requirement = _fixture(monkeypatch, text=TEXT + "\n",
        compiler_version="2")
    result = provider.compile_request(bound, requirement)
    assert result.outcome == "unsupported"
    assert "authored-expression" in result.unsupported_field_paths
    assert provider._transport.uploads == []


@pytest.mark.parametrize("change", ["stale", "fragment", "performance"])
def test_incomplete_final_text_evidence_never_falls_back_to_long_template(monkeypatch, change):
    provider, bound, requirement = _fixture(monkeypatch,
        stale_hash=change == "stale", fragment="未出现在最终正文里的必需片段" if change == "fragment" else None,
        missing_path="generation_intent.performance_intent.visible_response" if change == "performance" else None)
    result = provider.compile_request(bound, requirement)
    assert result.outcome == "unsupported", result
    assert result.input_expression_report is not None
    assert result.input_expression_report.prompt_text == TEXT
    assert result.input_expression_report.actual_quality == "NOT_EVALUATED"
    assert provider._transport.uploads == []


def test_unbound_marker_still_fails_selected_material_admission(monkeypatch):
    provider, bound, requirement = _fixture(monkeypatch, text=TEXT.replace("{{image:0}}", "{{image:9}}"))
    assert provider.compile_request(bound, requirement).outcome == "unsupported"
    assert provider._transport.uploads == []


def test_causal_legacy_recipe_keeps_its_exact_automatic_grammar(monkeypatch):
    from ai_video.production.jimeng_prompt import compile_jimeng_native_prompt
    from test_jimeng_causal_compilation import _causal_reference

    provider, bound, requirement = _causal_reference(monkeypatch)
    native = compile_jimeng_native_prompt(compiler_id=provider._profile.compiler_id,
        compiler_version="1", provider_bound=bound, requirement=requirement)
    result = provider.compile_request(bound, requirement)
    assert result.outcome == "compiled", result.model_dump_json()
    assert result.request.prompt_text == native.prompt_text
    assert result.request.prompt_text.startswith("Opening state:")
    assert result.request.prompt_text.count("{{image:0}}") == 1
    assert hashlib.sha256(native.prompt_text.encode()).hexdigest() == native.prompt_sha256


@pytest.mark.parametrize("recipe", ["absent", "without_mapping"])
def test_new_request_without_authored_text_is_unsupported(monkeypatch, recipe):
    from test_jimeng_causal_compilation import _causal_reference, _with_reference_duty

    provider, bound, requirement = _causal_reference(monkeypatch)
    if recipe == "without_mapping":
        bound, _ = _with_reference_duty(bound, requirement)
    result = compile_with_sequence_expression(provider, bound, requirement)
    assert result.outcome == "unsupported", result.request.prompt_text[:120]
    assert result.reason.value == "PROMPT_EXPRESSION_UNSUPPORTED"
    assert result.unsupported_field_paths == (FINAL_TEXT_PATH,)
    assert provider._transport.uploads == []


def test_automatic_listing_pasted_as_the_shot_text_is_not_authored_text(monkeypatch):
    from test_jimeng_causal_compilation import _causal_reference

    provider, bound, requirement = _causal_reference(monkeypatch)
    listing = provider.compile_request(bound, requirement).request.prompt_text
    provider, bound, requirement = _fixture(monkeypatch, text=listing + "\n" + TEXT)
    result = compile_with_sequence_expression(provider, bound, requirement)
    assert result.outcome == "unsupported"
    assert result.unsupported_field_paths == (FINAL_TEXT_PATH,)


def test_historical_automatic_request_replays_but_cannot_preview_or_submit(monkeypatch):
    from test_jimeng_causal_compilation import _causal_reference

    provider, bound, requirement = _causal_reference(monkeypatch)
    historical = provider.compile_request(bound, requirement).request
    replay = compile_with_sequence_expression(provider, bound, requirement, expected_request=historical)
    assert replay.outcome == "compiled" and replay.request == historical
    resolved = provider.resolve(historical)
    for call in (lambda: provider.preview(resolved),
                 lambda: provider.submit(resolved, None, None, None, None)):
        with pytest.raises(AiVideoError) as refused:
            call()
        assert refused.value.code is ErrorCode.VIDEO_REQUEST_INVALID
        assert refused.value.retryable is False
        assert "native_text_mapping" in refused.value.user_message
    assert provider._transport.uploads == []


def test_stray_english_label_in_authored_text_is_still_authored(monkeypatch):
    text = TEXT + "\nGaze target: 门口的骑手。Visual palette: 冷青色夜景。"
    provider, bound, requirement = _fixture(monkeypatch, text=text)
    result = compile_with_sequence_expression(provider, bound, requirement)
    assert result.outcome == "compiled", result
    assert provider.preview(provider.resolve(result.request)) is not None


@pytest.mark.parametrize("compiler_version", ["1", "2"])
def test_authored_text_quoting_every_owner_fact_carries_a_causal_shot(monkeypatch, compiler_version):
    provider, bound, requirement = _fixture(monkeypatch, text=CAUSAL_TEXT, causal=("open", "close"),
        compiler_version=compiler_version)
    result = _compile_across_cut(monkeypatch, provider, bound, requirement)
    assert result.outcome == "compiled", result
    assert result.request.prompt_text == CAUSAL_TEXT
    intent = requirement.generation_intent
    assert intent.open_state.state_hash not in CAUSAL_TEXT and intent.close_state.state_hash not in CAUSAL_TEXT
    assert _compile_across_cut(monkeypatch, provider, bound, requirement,
        expected_request=result.request).request == result.request
    assert provider.preview(provider.resolve(result.request)) is not None


def test_authored_close_needs_no_opening_evidence(monkeypatch):
    provider, bound, requirement = _fixture(monkeypatch, text=CAUSAL_TEXT, causal=("close",))
    result = compile_with_sequence_expression(provider, bound, requirement)
    assert result.outcome == "compiled", result


@pytest.mark.parametrize("dimension", [CausalDimension.GAZE_TARGET, CausalDimension.AUDIO_BRIDGE])
@pytest.mark.parametrize("column,path", [
    (0, "continuity_transition_policy.causal_state_changes.{}.target_open"),
    (1, "generation_intent.close_causal_facts.{}")])
def test_unquoted_causal_fact_names_its_dimension(monkeypatch, dimension, column, path):
    # QA still maps every leaf, so a mapping claim must not stand in for the fact.
    fact = CAUSAL_FACTS[dimension][column]
    provider, bound, requirement = _fixture(monkeypatch, causal=("open", "close"),
        text=CAUSAL_TEXT.replace(fact, fact[:-1]))
    result = _compile_across_cut(monkeypatch, provider, bound, requirement)
    assert result.outcome == "unsupported"
    assert result.reason.value == "PROMPT_EXPRESSION_UNSUPPORTED"
    assert result.unsupported_field_paths == (path.format(dimension.value),)
    assert result.input_expression_report.missing_requirement_paths == result.unsupported_field_paths


def test_authored_opening_without_owner_evidence_stays_unsupported(monkeypatch):
    provider, bound, requirement = _fixture(monkeypatch, text=CAUSAL_TEXT, causal=("open",))
    for expression in (None, SimpleNamespace(opening_facts=lambda *_: ())):
        result = provider.compile_new_request(bound, requirement, continuity_expression=expression)
        assert result.outcome == "unsupported"
        assert result.unsupported_field_paths == ("generation_intent.open_state",)


def test_common_compiler_rejects_authored_grammar_missing_a_causal_fact(monkeypatch):
    from ai_video.production.jimeng_prompt import compile_jimeng_native_prompt
    from ai_video.production.video_compiler import compile_provider_video_request

    provider, bound, requirement = _fixture(monkeypatch, text=CAUSAL_TEXT, causal=("close",))
    contract = bound.compiler_contract
    native = compile_jimeng_native_prompt(compiler_id=contract.compiler_id,
        compiler_version=contract.compiler_version, requirement=requirement, provider_bound=bound)
    text = CAUSAL_TEXT.replace("骑手已经答完", "骑手沉默")
    forged = native.model_copy(update={"prompt_text": text,
        "prompt_sha256": hashlib.sha256(text.encode()).hexdigest()})
    for candidate, outcome in ((native, "compiled"), (forged, "unsupported")):
        assert compile_provider_video_request(provider_bound=bound, requirement=requirement,
            compiler_id=contract.compiler_id, compiler_version=contract.compiler_version,
            capabilities=provider.capabilities(), native_prompt=candidate).outcome == outcome


@pytest.mark.parametrize("forged_grammar", [
    "metaso-authored-v2",
    "jimeng-explicit-reference-authored-v2",
])
def test_forged_authored_grammar_cannot_bypass_non_jimeng_causal_check(tmp_path, monkeypatch, forged_grammar):
    import test_typed_causal_native_expression as tc
    from ai_video.production._causal_state_expression import states_causal_facts
    from ai_video.production.video_compiler import ProviderNativePrompt, compile_provider_video_request

    provider, fixture = tc.metaso_canonical_fixture(tmp_path, monkeypatch)
    bound, requirement = fixture["provider_bound"], fixture["requirement"]
    evidence = tc.expression_context(fixture)
    changes = fixture["routing"].transition_policy.causal_state_changes
    facts = tuple((change.dimension, change.target_open) for change in changes)
    base_prompt = tc.compile_fixture(fixture)
    # Quote every owner fact verbatim without the labelled block so only an
    # illicit authored-grammar exception could accept this on metaso_h3.
    plain_text = "Opening facts: " + " | ".join(fact for _, fact in facts) + "."
    forged = ProviderNativePrompt(
        grammar_contract=forged_grammar,
        prompt_text=plain_text,
        prompt_sha256=hashlib.sha256(plain_text.encode()).hexdigest(),
        expressed_control_paths=base_prompt.expressed_control_paths,
    )
    assert states_causal_facts(forged, facts, provider_name=bound.provider_name) is False
    result = compile_provider_video_request(
        provider_bound=bound,
        requirement=requirement,
        compiler_id="metaso-h3-video-compiler",
        compiler_version="1",
        capabilities=provider.capabilities(),
        continuity_expression=evidence,
        native_prompt=forged,
    )
    assert result.outcome == "unsupported"
    assert result.reason.value == "PROMPT_EXPRESSION_UNSUPPORTED"


@pytest.mark.parametrize("omitted", [None, "open", "close"])
def test_canvas_qa_shape_with_unmapped_causal_hash_rules(monkeypatch, omitted):
    text = CAUSAL_TEXT
    if omitted == "open":
        fact = CAUSAL_FACTS[CausalDimension.GAZE_TARGET][0]
        text = text.replace(fact, fact[:-1])
    elif omitted == "close":
        fact = CAUSAL_FACTS[CausalDimension.AUDIO_BRIDGE][1]
        text = text.replace(fact, fact[:-1])
    provider, bound, requirement = _fixture(monkeypatch, text=text, causal=("open", "close"))
    intent = requirement.generation_intent
    authored = intent.model_dump(mode="json")
    perf_paths = tuple(
        path for path in _leaf_paths(authored)
        if path not in {"generation_intent.open_state.state_hash", "generation_intent.close_state.state_hash"}
        and not path.startswith("generation_intent.close_causal_facts.")
    )
    perf_rule = RequirementExpression(
        requirement_id="character-performance",
        level="acceptance",
        stage="raw_generation",
        dimension="character_performance",
        observable="o",
        tolerance="t",
        measurement="m",
        proof="human",
        production_owner="qa_acceptance",
        intent_paths=perf_paths,
        native_text=(text,),
        native_text_mapping={
            "intent_sha256": canonical_sha256(authored),
            "bindings": [{"intent_path": path, "fragment_indices": [0]} for path in perf_paths],
        },
    )
    hash_rules = tuple(
        RequirementExpression(
            requirement_id=f"causal-{endpoint}",
            level="acceptance",
            stage="raw_generation",
            dimension="causal_state",
            observable=getattr(intent, endpoint).state_hash,
            tolerance="exact",
            measurement=f"Inspect {endpoint}",
            proof="analyzer",
            production_owner="qa_acceptance",
            intent_paths=(f"generation_intent.{endpoint}.state_hash",),
            native_text=(getattr(intent, endpoint).state_hash,),
        )
        for endpoint in ("open_state", "close_state")
    )
    rules = tuple(sorted((perf_rule, *hash_rules), key=lambda item: item.requirement_id))
    acceptance = _sealed_acceptance(rules)
    recipe = GenerationRecipe(
        seed=SeedPolicy(kind="uncontrolled"),
        profile_sha256=bound.provider_profile.profile_sha256,
        compiler_hash=bound.compiler_contract.compiler_hash,
        requirement_hash=requirement.requirement_hash,
        rubric_hash=acceptance.profile_content_hash,
        acceptance_policy=acceptance,
        expressions=rules,
    )
    bound = type(bound).create(
        **{name: getattr(bound, name) for name in type(bound).model_fields
           if name not in {"provider_bound_request_hash", "generation_recipe"}},
        generation_recipe=recipe,
    )
    result = _compile_across_cut(monkeypatch, provider, bound, requirement)
    if omitted is None:
        assert result.outcome == "compiled", result
        assert result.request.prompt_text == text
        assert intent.open_state.state_hash not in result.request.prompt_text
        assert intent.close_state.state_hash not in result.request.prompt_text
    elif omitted == "open":
        assert result.outcome == "unsupported"
        assert result.unsupported_field_paths == (
            "continuity_transition_policy.causal_state_changes.gaze_target.target_open",
        )
    else:
        assert result.outcome == "unsupported"
        assert result.unsupported_field_paths == (
            "generation_intent.close_causal_facts.audio_bridge",
        )


@pytest.mark.parametrize("case", ["valid", "stale", "wrong_path", "missing_intent", "removed"])
def test_explicit_raw_revision_requires_current_scalar_mapping(monkeypatch, case):
    from ai_video.production.generation_authored_retarget import _acceptance_revision_ids
    provider, bound, requirement = _fixture(monkeypatch)
    new = bound.generation_recipe.acceptance_policy
    rule = bound.generation_recipe.expressions[0]
    old_rule = rule.model_copy(update={"native_text_mapping": None, "native_text": ()})
    old = _sealed_acceptance((old_rule,))
    if case in {"stale", "wrong_path"}:
        data = rule.model_dump(mode="json")
        if case == "stale":
            data["native_text_mapping"]["intent_sha256"] = "f" * 64
        else:
            data["native_text_mapping"]["bindings"][0]["intent_path"] = "generation_intent.subject_action"
            data["intent_paths"].append("generation_intent.subject_action")
        new = _sealed_acceptance((RequirementExpression.model_validate(data),))
    if case == "removed":
        old, new = new, old
    result = _acceptance_revision_ids(old, new,
        intent=None if case == "missing_intent" else requirement.generation_intent)
    assert result == (("authored-expression",) if case == "valid" else None)


def test_canonical_qualification_admits_current_mapping_and_rejects_stale_intent(tmp_path):
    from test_generation_authored_retarget import (
        _same_model_reference_repair, _retarget_target, _retarget_binding, _changed_acceptance,
    )
    from ai_video.production._qualification_authoring_revision import allows_authored_generation_retarget
    baseline, retained, target, _, _ = _same_model_reference_repair(tmp_path)
    path = "generation_intent.pacing.cadence"
    acceptance = _changed_acceptance(retained.candidate.recipe.acceptance_policy, changes={
        "performance": {"intent_paths": ["generation_intent.performance_intent", path],
            "native_text": ["压低声音焦急求证"], "native_text_mapping": {
                "intent_sha256": canonical_sha256(target.intent.model_dump(mode="json")),
                "bindings": [{"intent_path": path, "fragment_indices": [0]}]}}})
    target = _retarget_target(baseline, retained, acceptance=acceptance,
                             revised_requirement_ids=("performance",))
    binding, selected = _retarget_binding(baseline, retained, target, request_changes={
        "prompt_text": baseline.compiled_request.activation_scope.request.prompt_text + " 压低声音焦急求证"})
    selected.capabilities = retained.candidate.capabilities
    assert allows_authored_generation_retarget(binding, selected)
    intent = target.intent.model_copy(update={"pacing": target.intent.pacing.model_copy(
        update={"cadence": "未经封存的新节奏"})})
    binding.projection.requirement.generation_intent = intent
    assert not allows_authored_generation_retarget(binding, selected)
