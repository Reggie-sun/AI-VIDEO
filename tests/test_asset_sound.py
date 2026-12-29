"""Offline checks of authored identities. No audio evaluation or provider calls."""

import json

import pytest
from pydantic import ValidationError

from ai_video.production.asset_sound import AssetSound, VoiceDeliveryProfile, sound_report
from ai_video.production.hashing import canonical_sha256
from ai_video.production.reference_planning_contracts import ReferencePlanningIntent
from ai_video.production.voice_routing_contracts import VoiceRoutingRequirement


def _speaker(**changes):
    return {"role_id": "pilot", "speaker_id": "lee", "voice_id": "v1", **changes}


def _route(**changes):
    speaker = {"speaker_id": "lee", "language": "zh", "script_text": "收到。",
               "consistency": "cross_shot_fixed", "voice_id": "v1", **changes}
    voice = VoiceRoutingRequirement(mode="separate_required", speakers=(speaker,))
    return {"audio_need": voice.audio_need, "voice_routing": voice.model_dump(mode="json")}


def _delivery_profile(**changes):
    values = {
        "speaker_id": "lee",
        "language": "zh-Hans-CN",
        "reference_sha256": "a" * 64,
        "tone": "warm",
        "emotion": "calm",
        "pace": "measured",
        "pause": "brief",
        "delivery": "natural conversational delivery",
    }
    values.update(changes)
    return VoiceDeliveryProfile.create(**values)


def test_voice_delivery_profile_is_content_addressed_and_reopens_strictly():
    profile = _delivery_profile()
    assert profile.content_hash == canonical_sha256(profile.model_dump(mode="json"))
    reopened = VoiceDeliveryProfile.reopen(profile.model_dump(mode="json"))
    assert reopened == profile

    altered = profile.model_dump(mode="json")
    altered["emotion"] = "urgent"
    with pytest.raises(ValidationError, match="content_hash"):
        VoiceDeliveryProfile.reopen(altered)

    altered = profile.model_dump(mode="json")
    altered["content_hash"] = "f" * 64
    with pytest.raises(ValidationError, match="content_hash"):
        VoiceDeliveryProfile.reopen(altered)


def test_voice_delivery_profile_is_optional_without_changing_legacy_asset_sound_shape():
    legacy = AssetSound(speakers=[_speaker()]).model_dump(mode="json")
    assert "voice_delivery_profile" not in legacy

    profile = _delivery_profile()
    enriched = AssetSound(voice_delivery_profile=profile).model_dump(mode="json")
    assert enriched["voice_delivery_profile"] == profile.model_dump(mode="json")


def test_voice_delivery_profile_binds_language_and_reference_to_routed_speaker():
    reference = "a" * 64
    route = _route(
        language="zh-Hans-CN",
        reference_asset_id="voice-ref",
        reference_sha256=reference,
    )
    profile = _delivery_profile(reference_sha256=reference)
    report = sound_report([("shot", AssetSound(voice_delivery_profile=profile), route)])
    assert report["gaps"] == []
    assert report["shots"]["shot"]["voice_delivery_profile"] == profile.model_dump(mode="json")
    serialized = {"voice_delivery_profile": profile.model_dump(mode="json")}
    assert not sound_report([("serialized", serialized, route)])["gaps"]

    mismatch = _delivery_profile(language="en-US", reference_sha256=reference)
    report = sound_report([("shot", AssetSound(voice_delivery_profile=mismatch), route)])
    assert report["gaps"] == ["ASSET_SOUND_VOICE_DELIVERY_LANGUAGE_MISMATCH:shot:lee"]

    mismatch = _delivery_profile(reference_sha256="b" * 64)
    report = sound_report([("shot", AssetSound(voice_delivery_profile=mismatch), route)])
    assert report["gaps"] == ["ASSET_SOUND_VOICE_DELIVERY_REFERENCE_MISMATCH:shot:lee"]
    declared = _speaker(reference_asset_id="voice-ref", reference_sha256=reference)
    report = sound_report(
        [("shot", AssetSound(speakers=[declared], voice_delivery_profile=mismatch), route)]
    )
    assert report["gaps"] == ["ASSET_SOUND_VOICE_DELIVERY_REFERENCE_MISMATCH:shot:lee"]

    mismatch = _delivery_profile(speaker_id="chen")
    report = sound_report([("shot", AssetSound(speakers=[_speaker()], voice_delivery_profile=mismatch), None)])
    assert report["gaps"] == ["ASSET_SOUND_VOICE_DELIVERY_SPEAKER_MISMATCH:shot:chen"]


def test_audio_chain_carries_explicit_missing_rights_without_breaking_legacy_shape():
    profile = _delivery_profile(
        rights_record_id="rights-voice-lee", rights_evidence_status="MISSING"
    )
    assert profile.model_dump(mode="json")["rights_evidence_status"] == "MISSING"

    speaker = {
        **_speaker(),
        "rights_record_id": "rights-voice-lee",
        "rights_evidence_status": "MISSING",
    }
    layer = {
        "source_id": "rain",
        "asset_id": "rain-bed",
        "rights_record_id": "rights-rain-bed",
        "rights_evidence_status": "MISSING",
    }
    sound = AssetSound(speakers=[speaker], ambience=[layer], voice_delivery_profile=profile)
    payload = sound.model_dump(mode="json")
    assert payload["speakers"][0]["rights_record_id"] == "rights-voice-lee"
    assert payload["ambience"][0]["rights_evidence_status"] == "MISSING"

    with pytest.raises(ValidationError, match="rights_record_id"):
        _delivery_profile(rights_evidence_status="PASS")
    with pytest.raises(ValidationError, match="rights_record_id"):
        AssetSound(speakers=[{**_speaker(), "rights_evidence_status": "PASS"}])
    with pytest.raises(ValidationError, match="rights_record_id"):
        AssetSound(ambience=[{"source_id": "rain", "rights_evidence_status": "PASS"}])


def test_voice_delivery_controls_can_change_per_shot_but_identity_binding_cannot():
    reference = "a" * 64
    route = _route(
        language="zh-Hans-CN",
        reference_asset_id="voice-ref",
        reference_sha256=reference,
    )
    first = AssetSound(voice_delivery_profile=_delivery_profile(emotion="calm"))
    second = AssetSound(voice_delivery_profile=_delivery_profile(emotion="urgent"))
    report = sound_report([("one", first, route), ("two", second, route)])
    assert report["gaps"] == []

    changed = AssetSound(voice_delivery_profile=_delivery_profile(reference_sha256="b" * 64))
    changed_route = _route(
        language="zh-Hans-CN",
        reference_asset_id="voice-ref-2",
        reference_sha256="b" * 64,
    )
    report = sound_report([("one", first, route), ("two", changed, changed_route)])
    assert "ASSET_SOUND_VOICE_DELIVERY_BINDING_CHANGED:two:lee" in report["gaps"]


@pytest.mark.parametrize(
    "changes",
    [
        {"language": "Chinese"},
        {"speaker_id": "bad id"},
        {"reference_sha256": None},
        {"tone": " "},
        {"content_hash": "f" * 64},
    ],
)
def test_voice_delivery_profile_rejects_unsealed_or_invalid_controls(changes):
    values = {
        "speaker_id": "lee",
        "language": "zh-Hans-CN",
        "reference_sha256": "a" * 64,
        "tone": "warm",
    }
    values.update(changes)
    if "content_hash" in changes:
        with pytest.raises(ValidationError, match="content_hash"):
            VoiceDeliveryProfile.model_validate(values)
    else:
        with pytest.raises(ValidationError):
            VoiceDeliveryProfile.create(**values)


def test_legacy_and_undeclared_shots_do_not_invent_silence_or_an_asset():
    assert sound_report([]) == {"gaps": [], "shots": {}}
    report = sound_report([("z", None, "forbidden"), ("a", None, None)])
    assert not report["gaps"]
    assert list(report["shots"]) == ["z", "a"]
    assert report["shots"]["z"]["silence"] is None
    assert report["shots"]["z"]["actual_quality"] == "NOT_EVALUATED"
    with pytest.raises(ValueError, match="duplicate"):
        sound_report([("z", None, None), ("z", None, None)])


def test_reference_planning_round_trip_omits_unset_sound_and_preserves_typed_intent():
    assert "asset_sound" not in ReferencePlanningIntent().model_dump(mode="json")
    planning = ReferencePlanningIntent(asset_sound={"speakers": [_speaker()]})
    restored = ReferencePlanningIntent.model_validate_json(planning.model_dump_json())
    assert restored.asset_sound == AssetSound(speakers=[_speaker()])


def test_existing_single_shot_routes_do_not_create_an_implicit_cross_shot_lock():
    one = _route(consistency="single_shot")
    two = _route(consistency="single_shot", voice_id="v2")
    assert not sound_report([("one", None, one), ("two", None, two)])["gaps"]
    assert sound_report([("one", None, _route()), ("two", None, two)])["gaps"] == [
        "ASSET_SOUND_VOICE_CHANGED:two:lee"
    ]


def test_recurring_role_and_voice_use_first_binding_across_gaps_in_composition_order():
    start = AssetSound(speakers=[_speaker()])
    report = sound_report([
        ("z", start, None),
        ("pause", AssetSound(silence=True), "forbidden"),
        ("b", AssetSound(speakers=[_speaker(voice_id="v2")]), None),
        ("a", AssetSound(speakers=[_speaker(speaker_id="chen")]), None),
        ("c", AssetSound(speakers=[_speaker(role_id="doctor")]), None),
        ("d", AssetSound(speakers=[_speaker(role_id="doctor", speaker_id="chen",
                                          voice_id="v3")]), None),
        ("end", start, None),
    ])
    assert report["gaps"] == [
        "ASSET_SOUND_VOICE_CHANGED:b:lee", "ASSET_SOUND_SPEAKER_CHANGED:a:pilot",
        "ASSET_SOUND_ROLE_CHANGED:c:lee",
    ]


def test_voice_owner_supplies_identity_without_repeating_script_or_requiring_native_audio():
    planned = AssetSound(speakers=[_speaker(voice_id=None)])
    report = sound_report([("one", planned, _route()),
                           ("two", None, _route(script_text="请继续。"))])
    assert not report["gaps"]
    assert report["shots"]["one"]["speakers"][0]["voice_id"] == "v1"
    assert "script_text" not in json.dumps(report)
    assert "收到" not in json.dumps(report, ensure_ascii=False)


def test_exact_voice_reference_includes_bytes_and_uses_canonical_identity_on_disagreement():
    route = _route(voice_id=None, reference_asset_id="ref", reference_sha256="a" * 64)
    changed = _route(voice_id=None, reference_asset_id="ref", reference_sha256="b" * 64)
    plan = AssetSound(speakers=[_speaker(voice_id=None, reference_asset_id="ref",
                                        reference_sha256="a" * 64)])
    report = sound_report([("one", plan, route), ("two", plan, changed)])
    assert report["gaps"] == [
        "ASSET_SOUND_VOICE_ROUTING_MISMATCH:two:lee", "ASSET_SOUND_VOICE_CHANGED:two:lee",
    ]
    assert report["shots"]["two"]["speakers"][0]["reference_sha256"] == "b" * 64


def test_conversation_joins_speakers_by_id_and_flags_unassigned_voice():
    generation = {"generation_intent": {"dialogue_intent": {
        "mode": "conversation", "turns": [{"speaker_id": i} for i in ("lee", "chen", "lee")]
    }}}
    plan = AssetSound(speakers=[_speaker(), _speaker(role_id="guest", speaker_id="unknown"),
                                _speaker(role_id="doctor", speaker_id="chen", voice_id=None)])
    report = sound_report([("dialogue", plan, generation)])
    assert report["gaps"] == [
        "ASSET_SOUND_SPEAKER_MISMATCH:dialogue:unknown",
        "ASSET_SOUND_VOICE_MISSING:dialogue:chen",
    ]
    assert [s["speaker_id"] for s in report["shots"]["dialogue"]["speakers"]] == [
        "lee", "chen",
    ]


def test_dialogue_uses_first_routed_speaker_and_allows_separate_narrator():
    data = _route()
    data["voice_routing"]["speakers"].append({
        "speaker_id": "chen", "language": "zh", "script_text": "旁白", "voice_id": "v2",
    })
    def with_dialogue(speaker_id):
        return dict(data, generation_intent={"dialogue_intent": {
            "mode": "dialogue", "speaker_id": speaker_id,
        }})
    report = sound_report([("a", None, with_dialogue("lee")),
                           ("b", None, with_dialogue("chen"))])
    assert report["gaps"] == ["ASSET_SOUND_DIALOGUE_SPEAKER_MISMATCH:b:chen"]


def test_no_voice_cannot_override_dialogue_and_audio_need_cannot_override_routing():
    data = {"generation_intent": {"dialogue_intent": {"mode": "dialogue", "speaker_id": "lee"}},
            "voice_routing": {"mode": "no_voice"}, "audio_need": "required"}
    report = sound_report([("a", None, data)])
    assert report["gaps"] == [
        "ASSET_SOUND_DIALOGUE_SPEAKER_MISMATCH:a:lee",
        "ASSET_SOUND_AUDIO_NEED_MISMATCH:a",
    ]
    assert report["shots"]["a"]["speakers"] == []


def test_conversation_cannot_be_routed_as_single_speaker_or_silent():
    data = dict(_route(), generation_intent={"dialogue_intent": {
        "mode": "conversation", "turns": [{"speaker_id": "lee"}, {"speaker_id": "chen"}],
    }})
    report = sound_report([("a", None, data)])
    assert report["gaps"] == [
        "ASSET_SOUND_CONVERSATION_ROUTING_UNSUPPORTED:a",
        "ASSET_SOUND_CONVERSATION_AUDIO_FORBIDDEN:a",
    ]


def test_ambience_and_machine_cues_are_separate_even_on_same_object():
    wind = {"source_id": "ship", "asset_id": "air"}
    motor = {"source_id": "ship", "asset_id": "motor"}
    first = AssetSound(ambience=[wind], mechanical=[motor])
    changed = AssetSound(ambience=[motor], mechanical=[wind])
    unresolved = AssetSound(mechanical=[{"source_id": "latch"}])
    result = sound_report([("a", first, "forbidden"), ("b", None, None),
                           ("c", changed, None), ("d", first, None), ("e", unresolved, None)])
    assert result["gaps"] == [
        "ASSET_SOUND_AMBIENCE_CHANGED:c:ship", "ASSET_SOUND_MECHANICAL_CHANGED:c:ship",
        "ASSET_SOUND_MECHANICAL_MISSING:e:latch",
    ]
    assert result["shots"]["a"]["ambience"] == [wind]


def test_silence_checks_both_native_audio_and_separate_speech():
    quiet = AssetSound(silence=True)
    result = sound_report([
        ("a", quiet, _route()), ("b", quiet, "required"),
        ("c", quiet, {"audio_need": "required", "composition": {"muted": True}}),
        ("d", quiet, None),
    ])
    assert result["gaps"] == ["ASSET_SOUND_SILENCE_WITH_SPEECH:a",
                              "ASSET_SOUND_SILENCE_UNRESOLVED:b",
                              "ASSET_SOUND_SILENCE_UNRESOLVED:d"]


def test_native_requirement_cannot_be_satisfied_by_other_tracks_or_implicit_fallback():
    plan = AssetSound(native_sound_required=True)
    result = sound_report([
        ("a", plan, "required"), ("b", plan, "optional"), ("c", plan, "forbidden"),
        ("d", plan, {"audio_need": "required", "composition": {"muted": True}}),
        ("e", plan, {"audio_need": "required", "composition": {"source_audio_policy": "REPLACE"}}),
    ])
    assert result["gaps"] == [
        "ASSET_SOUND_NATIVE_NOT_REQUIRED:b", "ASSET_SOUND_NATIVE_NOT_REQUIRED:c",
        "ASSET_SOUND_NATIVE_DISCARDED:d", "ASSET_SOUND_NATIVE_DISCARDED:e",
    ]


@pytest.mark.parametrize("bad", [
    {"silence": "true"}, {"silence": True, "native_sound_required": True},
    {"silence": True, "speakers": [_speaker()]}, {"speakers": [_speaker(voice_id=" ")]},
    {"silence": True, "voice_delivery_profile": _delivery_profile()},
    {"speakers": [_speaker(reference_asset_id="voice")]},
    {"speakers": [_speaker(reference_asset_id="voice", reference_sha256="invalid")]},
    {"speakers": [_speaker(), _speaker(speaker_id="chen")]},
    {"speakers": [_speaker(), _speaker(role_id="other")]},
    {"ambience": [{"source_id": "a"}, {"source_id": "a"}]},
    {"mechanical": [{"source_id": "a", "asset_id": ""}]},
    {"accepted": True},
])
def test_reject_ambiguous_or_unowned_claims(bad):
    with pytest.raises(ValidationError):
        AssetSound.model_validate(bad)


def _canvas_sound(registry, sound, route=None, *, preceding=None):
    from ai_video.canvas_preflight import canvas_reference_preflight
    from test_canvas_authoring import direction, packet
    from tests.test_reference_planning import intent

    data = direction()
    first = data["shots"][0]
    first["generation"] = {
        "audio_need": "required",
        "generation_intent": intent(asset_sound=sound).model_dump(mode="json"),
    }
    if route:
        first["shot"]["voice_routing"] = route
    if preceding:
        data["composition_order"] = ["b", "a"]
        data["shots"][1]["generation"] = {
            "generation_intent": intent(asset_sound=preceding).model_dump(mode="json"),
        }
    report = canvas_reference_preflight(packet=packet(), direction=data, registry=registry)
    sequence = report["asset_sequence"]
    assert sequence["gaps"] == sequence["sound"]["gaps"]
    assert sequence["sound"]["shots"]["a"]["actual_quality"] == "NOT_EVALUATED"
    assert sequence["output_match"] == "NOT_EVALUATED"
    assert report["shots"][0]["references"] == []
    return sequence["gaps"]


def test_canvas_sound_checks_exact_registry_entries_without_binding_tracks(tmp_path):
    from production_project_factory import make_p4_composition_fixture

    loaded, _ = make_p4_composition_fixture(tmp_path, decodable_pngs=True)
    registry = loaded.registry
    assets = {asset.asset_id: asset for asset in registry.assets}
    sound = {
        "speakers": [_speaker(voice_id=None, reference_asset_id="voice-dialogue",
                              reference_sha256=assets["voice-dialogue"].sha256)],
        "ambience": [{"source_id": "room", "asset_id": "ambience-room"}],
        "mechanical": [{"source_id": "door", "asset_id": "sfx-hit"}],
    }
    assert not _canvas_sound(registry, sound)
    sound["speakers"][0]["reference_sha256"] = "f" * 64
    sound["ambience"][0]["asset_id"] = "sfx-hit"
    sound["mechanical"][0]["asset_id"] = "ambience-room"
    assert _canvas_sound(registry, sound) == [
        "ASSET_SOUND_REFERENCE_SHA256_MISMATCH:a:speakers:lee:voice-dialogue",
        "ASSET_SOUND_KIND_MISMATCH:a:ambience:room:sfx-hit",
        "ASSET_SOUND_KIND_MISMATCH:a:mechanical:door:ambience-room",
    ]
    sound["speakers"][0].update(reference_asset_id="bgm-theme",
                                 reference_sha256=assets["bgm-theme"].sha256)
    sound["ambience"][0]["asset_id"] = "unknown"
    sound["mechanical"][0]["asset_id"] = "voice-dialogue"
    assert _canvas_sound(registry, sound) == [
        "ASSET_SOUND_KIND_MISMATCH:a:speakers:lee:bgm-theme",
        "ASSET_SOUND_UNREGISTERED:a:ambience:room:unknown",
        "ASSET_SOUND_KIND_MISMATCH:a:mechanical:door:voice-dialogue",
    ]


def test_canvas_sound_uses_routed_reference_and_does_not_require_an_asset_for_native(tmp_path):
    from production_project_factory import make_p4_composition_fixture

    loaded, _ = make_p4_composition_fixture(tmp_path, decodable_pngs=True)
    registry = loaded.registry
    narration = next(a for a in registry.assets if a.asset_id == "voice-narration")
    route = _route(voice_id=None, reference_asset_id=narration.asset_id,
                   reference_sha256=narration.sha256)["voice_routing"]
    route["mode"] = "native_required"
    sound = {"speakers": [_speaker(voice_id=None)]}
    assert not _canvas_sound(registry, sound, route)
    route["speakers"][0]["reference_asset_id"] = "unregistered"
    assert _canvas_sound(registry, sound, route) == [
        "ASSET_SOUND_UNREGISTERED:a:speakers:lee:unregistered",
    ]
    assert not _canvas_sound(registry, {"native_sound_required": True})
    assert not _canvas_sound(registry, {"speakers": [_speaker()]})


def test_canvas_sound_legacy_registry_checks_available_identity_without_metadata():
    from ai_video.production.models import AssetRegistrySnapshot
    from test_production_models import make_asset_record

    voice = make_asset_record()
    registry = AssetRegistrySnapshot(revision_id="0" * 64, content_hash="0" * 64,
                                     assets=(voice,))
    sound = {"speakers": [_speaker(voice_id=None, reference_asset_id=voice.asset_id,
                                   reference_sha256=voice.sha256)]}
    assert not _canvas_sound(registry, sound)
    image = voice.model_copy(update={"mime_type": "image/png"})
    assert _canvas_sound(registry.model_copy(update={"assets": (image,)}), sound) == [
        "ASSET_SOUND_KIND_MISMATCH:a:speakers:lee:asset-1"
    ]
    sound["speakers"][0]["reference_asset_id"] = "ghost"
    preceding = {"mechanical": [{"source_id": "motor", "asset_id": "missing"}]}
    assert _canvas_sound(registry, sound, preceding=preceding) == [
        "ASSET_SOUND_UNREGISTERED:b:mechanical:motor:missing",
        "ASSET_SOUND_UNREGISTERED:a:speakers:lee:ghost",
    ]
