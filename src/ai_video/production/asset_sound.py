"""Compare declared sound identities in composition order, without listening or routing.

Registry owns media identity. Voice routing owns speech and exact reference evidence.
These planning hints neither bind a track nor attest to the resulting sound.
"""

from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_serializer, model_validator

from ai_video.production.artifact_contracts import StrictModel
from ai_video.production.hashing import canonical_sha256
from ai_video.production.voice_routing_contracts import VoiceMode, VoiceRoutingRequirement

_Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9._:/-]{1,256}$")]
_VoiceKey = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,255}$")]
_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_Language = Annotated[
    str,
    Field(
        pattern=(
            r"^[a-z]{2,3}(?:-[A-Z][a-z]{3})?"
            r"(?:-(?:[A-Z]{2}|[0-9]{3}))?"
            r"(?:-(?:[A-Za-z0-9]{5,8}|[0-9][A-Za-z0-9]{3}))*$"
        )
    ),
]
_DeliveryControl = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256)
]
RightsEvidenceStatus = Literal["PASS", "MISSING", "NOT_EVALUATED", "CONFLICT"]


class VoiceDeliveryProfile(StrictModel):
    """Immutable asset-layer delivery controls for one already-routed speaker.

    ``VoiceRoutingRequirement`` remains the owner of route mode, script text,
    consistency and speaker inventory. This profile only carries the optional
    Dreamina-style delivery controls and the exact reference bytes they bind.
    ``content_hash`` is the semantic hash of the complete profile excluding the
    hash field itself, so a serialized profile can be reopened without trust in
    the caller's in-memory object.
    """

    speaker_id: _VoiceKey
    language: _Language
    reference_sha256: _Digest
    tone: _DeliveryControl | None = None
    emotion: _DeliveryControl | None = None
    pace: _DeliveryControl | None = None
    pause: _DeliveryControl | None = None
    delivery: _DeliveryControl | None = None
    rights_record_id: _Id | None = None
    rights_evidence_status: RightsEvidenceStatus = "MISSING"
    content_hash: _Digest

    @model_serializer(mode="wrap")
    def _serialize_legacy_rights_shape(self, handler):
        payload = handler(self)
        if self.rights_record_id is None and self.rights_evidence_status == "MISSING":
            payload.pop("rights_record_id", None)
            payload.pop("rights_evidence_status", None)
        return payload

    @model_validator(mode="after")
    def _content_hash(self):
        if self.rights_evidence_status == "PASS" and self.rights_record_id is None:
            raise ValueError("rights PASS requires rights_record_id")
        expected = canonical_sha256(
            self.model_dump(mode="json", exclude={"content_hash"})
        )
        if self.content_hash != expected:
            raise ValueError("voice delivery profile content_hash does not match")
        return self

    def expected_content_hash(self) -> str:
        return canonical_sha256(
            self.model_dump(mode="json", exclude={"content_hash"})
        )

    @classmethod
    def create(cls, **values):
        data = dict(values)
        data.pop("content_hash", None)
        provisional = cls.model_construct(**data, content_hash="0" * 64)
        data["content_hash"] = canonical_sha256(
            provisional.model_dump(mode="json", exclude={"content_hash"})
        )
        return cls.model_validate(data)

    @classmethod
    def reopen(cls, value):
        """Revalidate a serialized profile and its hash before use."""
        payload = (
            value.model_dump(mode="python") if isinstance(value, cls) else dict(value)
        )
        return cls.model_validate(payload)


class SoundSpeaker(StrictModel):
    """A recurring role maps to a canonical speaker, independently of spoken text."""

    role_id: _Id
    speaker_id: _VoiceKey
    voice_id: str | None = Field(default=None, pattern=r"^\S(.*\S)?$")
    reference_asset_id: _VoiceKey | None = None
    reference_sha256: _Digest | None = None
    rights_record_id: _Id | None = None
    rights_evidence_status: RightsEvidenceStatus = "MISSING"

    @model_serializer(mode="wrap")
    def _serialize_legacy_rights_shape(self, handler):
        payload = handler(self)
        if self.rights_record_id is None and self.rights_evidence_status == "MISSING":
            payload.pop("rights_record_id", None)
            payload.pop("rights_evidence_status", None)
        return payload

    @model_validator(mode="after")
    def _rights_binding(self):
        if self.rights_evidence_status == "PASS" and self.rights_record_id is None:
            raise ValueError("rights PASS requires rights_record_id")
        return self

    @model_validator(mode="after")
    def _paired_reference(self):
        if (self.reference_asset_id is None) != (self.reference_sha256 is None):
            raise ValueError("reference_asset_id and reference_sha256 must be paired")
        return self


class SoundLayer(StrictModel):
    """One recurring sound, e.g. engine idle, distinct from another cue on the same prop."""

    source_id: _Id
    asset_id: _Id | None = None
    rights_record_id: _Id | None = None
    rights_evidence_status: RightsEvidenceStatus = "MISSING"

    @model_serializer(mode="wrap")
    def _serialize_legacy_rights_shape(self, handler):
        payload = handler(self)
        if self.rights_record_id is None and self.rights_evidence_status == "MISSING":
            payload.pop("rights_record_id", None)
            payload.pop("rights_evidence_status", None)
        return payload

    @model_validator(mode="after")
    def _rights_binding(self):
        if self.rights_evidence_status == "PASS" and self.rights_record_id is None:
            raise ValueError("rights PASS requires rights_record_id")
        return self


class AssetSound(StrictModel):
    speakers: tuple[SoundSpeaker, ...] = ()
    ambience: tuple[SoundLayer, ...] = ()
    mechanical: tuple[SoundLayer, ...] = ()
    native_sound_required: bool = Field(default=False, strict=True)
    silence: bool = Field(default=False, strict=True)
    voice_delivery_profile: VoiceDeliveryProfile | None = None

    @model_serializer(mode="wrap")
    def _serialize(self, handler):
        payload = handler(self)
        # Keep the pre-profile AssetSound wire shape byte-for-byte compatible.
        if self.voice_delivery_profile is None:
            payload.pop("voice_delivery_profile", None)
        return payload

    @model_validator(mode="after")
    def _unambiguous(self):
        if self.silence and (
            self.speakers
            or self.ambience
            or self.mechanical
            or self.native_sound_required
            or self.voice_delivery_profile
        ):
            raise ValueError("silence conflicts with audible sound requirements")
        if len({s.role_id for s in self.speakers}) != len(self.speakers):
            raise ValueError("duplicate sound role")
        if len({s.speaker_id for s in self.speakers}) != len(self.speakers):
            raise ValueError("duplicate sound speaker")
        for layers in (self.ambience, self.mechanical):
            if len({layer.source_id for layer in layers}) != len(layers):
                raise ValueError("duplicate sound source within a layer kind")
        return self


def _dialogue_ids(generation, routing, occurrence, gaps) -> tuple[str, ...]:
    intent = generation.get("generation_intent") or {}
    dialogue = intent.get("dialogue_intent") or {}
    if dialogue.get("mode") == "conversation":
        if routing:
            gaps.append(f"ASSET_SOUND_CONVERSATION_ROUTING_UNSUPPORTED:{occurrence}")
        if generation.get("audio_need") == "forbidden":
            gaps.append(f"ASSET_SOUND_CONVERSATION_AUDIO_FORBIDDEN:{occurrence}")
        return tuple(dict.fromkeys(turn["speaker_id"] for turn in dialogue["turns"]))
    if dialogue.get("mode") == "dialogue":
        # The first routed speaker binds the dialogue. A second may be narration.
        speaker = dialogue["speaker_id"]
        if routing and (not routing.speakers or routing.speakers[0].speaker_id != speaker):
            gaps.append(f"ASSET_SOUND_DIALOGUE_SPEAKER_MISMATCH:{occurrence}:{speaker}")
        return (speaker,)
    if dialogue.get("mode") == "none" and routing and routing.speakers:
        gaps.append(f"ASSET_SOUND_DIALOGUE_ABSENT:{occurrence}")
    return ()


def _speaker_rows(sound, routing, dialogue, occurrence, gaps):
    """Join by speaker ID only. Never project script text or infer a speaker from it."""
    declared = {s.speaker_id: s for s in sound.speakers}
    routed = {s.speaker_id: s for s in routing.speakers} if routing else {}
    canonical = tuple(routed) if routing else dialogue or tuple(declared)
    speakers = []
    for speaker_id in declared:
        if speaker_id not in canonical:
            gaps.append(f"ASSET_SOUND_SPEAKER_MISMATCH:{occurrence}:{speaker_id}")
    for speaker_id in canonical:
        planned = declared.get(speaker_id)
        owner = routed.get(speaker_id)
        key = f"{occurrence}:{speaker_id}"
        if planned and owner:
            if any(getattr(planned, field) is not None
                   and getattr(planned, field) != getattr(owner, field)
                   for field in ("voice_id", "reference_asset_id", "reference_sha256")):
                gaps.append(f"ASSET_SOUND_VOICE_ROUTING_MISMATCH:{key}")
        identity = owner or planned
        speakers.append({
            "role_id": planned.role_id if planned else None,
            "speaker_id": speaker_id,
            "consistency": owner.consistency if owner else None,
            "voice_id": identity.voice_id if identity else None,
            "reference_asset_id": identity.reference_asset_id if identity else None,
            "reference_sha256": identity.reference_sha256 if identity else None,
            "rights_record_id": (
                getattr(identity, "rights_record_id", None) if identity else None
            ),
            "rights_evidence_status": (
                getattr(identity, "rights_evidence_status", None) if identity else None
            ),
        })
    return speakers


def _source_gaps(sound, generation, routing, dialogue, occurrence):
    # audio_need describes video generation. A separate voice can legitimately
    # accompany a video generated with audio_need=forbidden.
    need = generation.get("audio_need")
    settings = generation.get("composition") or {}
    muted = settings.get("muted") is True or settings.get("source_audio_policy") == "MUTE"
    replaced = settings.get("source_audio_policy") == "REPLACE"
    gaps = []
    if routing and need != routing.audio_need:
        gaps.append(f"ASSET_SOUND_AUDIO_NEED_MISMATCH:{occurrence}")
    if sound.silence:
        if dialogue or (routing and routing.speakers):
            gaps.append(f"ASSET_SOUND_SILENCE_WITH_SPEECH:{occurrence}")
        if replaced or (need != "forbidden" and not muted):
            gaps.append(f"ASSET_SOUND_SILENCE_UNRESOLVED:{occurrence}")
    routed_native = routing and (
        routing.mode == VoiceMode.NATIVE_REQUIRED or routing.native_sound_required
    )
    if sound.native_sound_required or routed_native:
        if need != "required" and not (routed_native and need == routing.audio_need):
            gaps.append(f"ASSET_SOUND_NATIVE_NOT_REQUIRED:{occurrence}")
        if muted or replaced:
            gaps.append(f"ASSET_SOUND_NATIVE_DISCARDED:{occurrence}")
    return gaps


def _voice_delivery_gaps(sound, routing, occurrence):
    """Bind optional delivery controls to an existing routed speaker identity."""
    profile = sound.voice_delivery_profile
    if profile is None:
        return []
    routed = next(
        (speaker for speaker in routing.speakers if speaker.speaker_id == profile.speaker_id),
        None,
    ) if routing else None
    declared = next(
        (speaker for speaker in sound.speakers if speaker.speaker_id == profile.speaker_id),
        None,
    )
    if routing and routed is None:
        return [
            f"ASSET_SOUND_VOICE_DELIVERY_SPEAKER_MISMATCH:{occurrence}:{profile.speaker_id}"
        ]
    if not routing and sound.speakers and declared is None:
        return [
            f"ASSET_SOUND_VOICE_DELIVERY_SPEAKER_MISMATCH:{occurrence}:{profile.speaker_id}"
        ]
    gaps = []
    if routed is not None:
        if profile.language != routed.language:
            gaps.append(
                f"ASSET_SOUND_VOICE_DELIVERY_LANGUAGE_MISMATCH:{occurrence}:{profile.speaker_id}"
            )
        if profile.reference_sha256 != routed.reference_sha256:
            gaps.append(
                f"ASSET_SOUND_VOICE_DELIVERY_REFERENCE_MISMATCH:{occurrence}:{profile.speaker_id}"
            )
    elif (
        declared is not None
        and declared.reference_sha256 is not None
        and profile.reference_sha256 != declared.reference_sha256
    ):
        gaps.append(
            f"ASSET_SOUND_VOICE_DELIVERY_REFERENCE_MISMATCH:{occurrence}:{profile.speaker_id}"
        )
    return gaps


def sound_report(rows: list[tuple[str, AssetSound | None, dict | str | None]]) -> dict:
    """Compare against the first binding, including nonadjacent occurrences.

    Accept a serialized generation with optional Shot voice_routing and composition
    settings, or just the legacy audio_need string. Missing intent never implies
    silence. A supplied voice route remains authoritative for speaker identity.
    """
    shots, gaps = {}, []
    roles, speakers, voices, sources, delivery_bindings = {}, {}, {}, {}, {}
    for occurrence, intent, generation in rows:
        if occurrence in shots:
            raise ValueError(f"duplicate asset sound occurrence: {occurrence}")
        if isinstance(generation, str):
            generation = {"audio_need": generation}
        generation = generation or {}
        sound = (
            AssetSound.model_validate(intent)
            if isinstance(intent, dict)
            else intent or AssetSound()
        )
        raw_routing = generation.get("voice_routing")
        routing = (VoiceRoutingRequirement.model_validate(raw_routing)
                   if raw_routing is not None else None)
        dialogue = _dialogue_ids(generation, routing, occurrence, gaps)
        gaps.extend(_source_gaps(sound, generation, routing, dialogue, occurrence))
        gaps.extend(_voice_delivery_gaps(sound, routing, occurrence))
        people = _speaker_rows(sound, routing, dialogue, occurrence, gaps)
        for person in people:
            role, speaker = person["role_id"], person["speaker_id"]
            key = f"{occurrence}:{speaker}"
            if role is not None:
                if role in roles and roles[role] != speaker:
                    gaps.append(f"ASSET_SOUND_SPEAKER_CHANGED:{occurrence}:{role}")
                    continue
                if speaker in speakers and speakers[speaker] != role:
                    gaps.append(f"ASSET_SOUND_ROLE_CHANGED:{key}")
                    continue
                roles[role], speakers[speaker] = speaker, role
            elif person["consistency"] == "single_shot" and speaker not in voices:
                # A legacy single-shot route alone asserts no recurring voice.
                continue
            identity = (person["voice_id"], person["reference_asset_id"],
                        person["reference_sha256"])
            if not any(identity):
                if role is not None or speaker in voices:
                    gaps.append(f"ASSET_SOUND_VOICE_MISSING:{key}")
            elif voices.setdefault(speaker, identity) != identity:
                gaps.append(f"ASSET_SOUND_VOICE_CHANGED:{key}")
        profile = sound.voice_delivery_profile
        if profile is not None:
            delivery_identity = (profile.language, profile.reference_sha256)
            prior = delivery_bindings.setdefault(profile.speaker_id, delivery_identity)
            if prior != delivery_identity:
                gaps.append(
                    f"ASSET_SOUND_VOICE_DELIVERY_BINDING_CHANGED:{occurrence}:{profile.speaker_id}"
                )
        for kind, layers in (("AMBIENCE", sound.ambience), ("MECHANICAL", sound.mechanical)):
            for layer in layers:
                label = f"{occurrence}:{layer.source_id}"
                if layer.asset_id is None:
                    gaps.append(f"ASSET_SOUND_{kind}_MISSING:{label}")
                elif sources.setdefault((kind, layer.source_id), layer.asset_id) != layer.asset_id:
                    gaps.append(f"ASSET_SOUND_{kind}_CHANGED:{label}")
        shots[occurrence] = {
            "audio_need": generation.get("audio_need"),
            "voice_mode": routing.mode.value if routing else None,
            "silence": sound.silence if intent else None,
            "native_sound_required": sound.native_sound_required if intent else None,
            "speakers": people,
            "ambience": [layer.model_dump(mode="json") for layer in sound.ambience],
            "mechanical": [layer.model_dump(mode="json") for layer in sound.mechanical],
            "actual_quality": "NOT_EVALUATED",
        }
        if sound.voice_delivery_profile is not None:
            shots[occurrence]["voice_delivery_profile"] = (
                sound.voice_delivery_profile.model_dump(mode="json")
            )
    return {"gaps": gaps, "shots": shots}


def sound_registry_gaps(shots: dict, assets: dict) -> list[str]:
    """Check explicit IDs in composition order using the canonical speaker projection.

    Registry 2.0 has asset types but no audio subtypes. No lookup here binds a
    track, chooses a voice or establishes that the resulting sound was heard.
    """
    from ai_video.production.models import AUDIO_KIND_TO_ASSET_TYPE, AudioKind

    groups = (
        ("speakers", "speaker_id", "reference_asset_id", (AudioKind.DIALOGUE, AudioKind.NARRATION)),
        ("ambience", "source_id", "asset_id", (AudioKind.AMBIENCE,)),
        ("mechanical", "source_id", "asset_id", (AudioKind.SFX,)),
    )
    gaps = []
    for occurrence, shot in shots.items():
        for group, owner_key, asset_key, kinds in groups:
            for source in shot[group]:
                asset_id = source[asset_key]
                if asset_id is None:
                    continue
                label = f"{occurrence}:{group}:{source[owner_key]}:{asset_id}"
                asset = assets.get(asset_id)
                if asset is None:
                    gaps.append(f"ASSET_SOUND_UNREGISTERED:{label}")
                    continue
                metadata = asset.audio_metadata
                if (asset.asset_type != AUDIO_KIND_TO_ASSET_TYPE[kinds[0]]
                        or not asset.mime_type.startswith("audio/")
                        or (metadata is not None and metadata.audio_kind not in kinds)):
                    gaps.append(f"ASSET_SOUND_KIND_MISMATCH:{label}")
                if group == "speakers" and source["reference_sha256"] != asset.sha256:
                    gaps.append(f"ASSET_SOUND_REFERENCE_SHA256_MISMATCH:{label}")
                rights_record_id = source.get("rights_record_id")
                rights_status = source.get("rights_evidence_status")
                if rights_record_id is not None and rights_status != "PASS":
                    gaps.append(f"ASSET_SOUND_RIGHTS_{rights_status}:{label}")
        profile = shot.get("voice_delivery_profile")
        if isinstance(profile, dict) and profile.get("rights_record_id") is not None:
            status = profile.get("rights_evidence_status")
            if status != "PASS":
                gaps.append(
                    f"ASSET_SOUND_RIGHTS_{status}:{occurrence}:voice_delivery_profile"
                )
    return gaps
