"""Compare declared sound identities in composition order, without listening or routing.

Registry owns media identity. Voice routing owns speech and exact reference evidence.
These planning hints neither bind a track nor attest to the resulting sound.
"""

from typing import Annotated

from pydantic import Field, model_validator

from ai_video.production.artifact_contracts import StrictModel
from ai_video.production.voice_routing_contracts import VoiceMode, VoiceRoutingRequirement

_Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9._:/-]{1,256}$")]
_VoiceKey = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,255}$")]
_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class SoundSpeaker(StrictModel):
    """A recurring role maps to a canonical speaker, independently of spoken text."""

    role_id: _Id
    speaker_id: _VoiceKey
    voice_id: str | None = Field(default=None, pattern=r"^\S(.*\S)?$")
    reference_asset_id: _VoiceKey | None = None
    reference_sha256: _Digest | None = None

    @model_validator(mode="after")
    def _paired_reference(self):
        if (self.reference_asset_id is None) != (self.reference_sha256 is None):
            raise ValueError("reference_asset_id and reference_sha256 must be paired")
        return self


class SoundLayer(StrictModel):
    """One recurring sound, e.g. engine idle, distinct from another cue on the same prop."""

    source_id: _Id
    asset_id: _Id | None = None


class AssetSound(StrictModel):
    speakers: tuple[SoundSpeaker, ...] = ()
    ambience: tuple[SoundLayer, ...] = ()
    mechanical: tuple[SoundLayer, ...] = ()
    native_sound_required: bool = Field(default=False, strict=True)
    silence: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def _unambiguous(self):
        if self.silence and (
            self.speakers or self.ambience or self.mechanical or self.native_sound_required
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


def sound_report(rows: list[tuple[str, AssetSound | None, dict | str | None]]) -> dict:
    """Compare against the first binding, including nonadjacent occurrences.

    Accept a serialized generation with optional Shot voice_routing and composition
    settings, or just the legacy audio_need string. Missing intent never implies
    silence. A supplied voice route remains authoritative for speaker identity.
    """
    shots, gaps = {}, []
    roles, speakers, voices, sources = {}, {}, {}, {}
    for occurrence, intent, generation in rows:
        if occurrence in shots:
            raise ValueError(f"duplicate asset sound occurrence: {occurrence}")
        if isinstance(generation, str):
            generation = {"audio_need": generation}
        generation = generation or {}
        sound = intent or AssetSound()
        raw_routing = generation.get("voice_routing")
        routing = (VoiceRoutingRequirement.model_validate(raw_routing)
                   if raw_routing is not None else None)
        dialogue = _dialogue_ids(generation, routing, occurrence, gaps)
        gaps.extend(_source_gaps(sound, generation, routing, dialogue, occurrence))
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
    return gaps
