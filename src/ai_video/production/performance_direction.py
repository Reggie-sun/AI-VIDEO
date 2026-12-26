"""Typed, per-character acting direction for a single generated shot."""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

from pydantic import (
    Field,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer,
    model_validator,
)

from ai_video.production.artifact_contracts import StrictModel


_SAFE_ID = r"^[A-Za-z0-9._:/-]{1,256}$"
_SHA256 = r"^[0-9a-f]{64}$"
_PLACEHOLDERS = {
    "-",
    "...",
    "?",
    "n/a",
    "na",
    "none",
    "not applicable",
    "placeholder",
    "tbd",
    "todo",
    "unknown",
    "unspecified",
}
_PHASE_ORDER = {"opening": 0, "response": 1, "settle": 2}
PERFORMANCE_SUMMARY_FIELDS = (
    "trigger",
    "visible_response",
    "gaze_target",
    "body_behavior",
    "hand_behavior",
    "terminal_performance_state",
)
_FRESH_PLACEHOLDERS = _PLACEHOLDERS | {
    "待定", "待填", "待填写", "待补", "待补充", "未填写", "未指定", "占位", "占位符",
}
_TEXT_FIELDS = (
    "trigger",
    "emotion",
    "facial_expression",
    "gaze_target",
    "breathing",
    "body_behavior",
)


def _authored_text(value: object) -> object:
    if not isinstance(value, str):
        return value
    text = unicodedata.normalize("NFC", value.strip())
    folded = text.casefold()
    if (
        not text
        or folded in _PLACEHOLDERS
        or re.fullmatch(_SHA256, folded) is not None
        or not any(character.isalnum() for character in text)
    ):
        raise ValueError("performance direction text must contain authored detail")
    return text


class PerformanceBeat(StrictModel):
    """One authored stage of a visible character's performance."""

    phase: Literal["opening", "response", "settle", "throughout"]
    trigger: str
    emotion: str
    intensity: Literal["none", "subtle", "moderate", "strong"]
    facial_expression: str
    gaze_target: str
    breathing: str
    body_behavior: str

    @field_validator(*_TEXT_FIELDS, mode="before")
    @classmethod
    def _validate_authored_text(cls, value: object) -> object:
        return _authored_text(value)


class CharacterPerformanceDirection(StrictModel):
    """A shot-local direction bound to one canonical character identity."""

    character_id: str = Field(pattern=_SAFE_ID)
    screen_identity: str
    role: Literal["principal", "supporting", "background"]
    visibility: Literal["visible", "offscreen"]
    offscreen_reason: str | None = None
    beats: tuple[PerformanceBeat, ...] = Field(default=(), max_length=3)

    @field_validator("character_id", mode="before")
    @classmethod
    def _validate_character_id(cls, value: object) -> object:
        if isinstance(value, str) and value.strip().casefold() in _PLACEHOLDERS:
            raise ValueError("character_id must bind a real authored Character")
        return value

    @field_validator("screen_identity", "offscreen_reason", mode="before")
    @classmethod
    def _validate_authored_identity_text(cls, value: object) -> object:
        return None if value is None else _authored_text(value)

    @model_validator(mode="after")
    def _validate_visibility_and_beats(self) -> "CharacterPerformanceDirection":
        if self.visibility == "visible":
            if not self.beats:
                raise ValueError("visible characters require at least one performance beat")
            if self.offscreen_reason is not None:
                raise ValueError("visible characters cannot carry an offscreen reason")
        else:
            if self.offscreen_reason is None:
                raise ValueError("offscreen characters require an authored reason")
            if self.beats:
                raise ValueError("offscreen characters cannot carry visible performance beats")

        phases = tuple(beat.phase for beat in self.beats)
        if "throughout" in phases:
            if len(phases) != 1:
                raise ValueError("the throughout phase must stand alone")
        else:
            if len(set(phases)) != len(phases):
                raise ValueError("performance beat phases must be unique")
            if phases != tuple(sorted(phases, key=_PHASE_ORDER.__getitem__)):
                raise ValueError("performance beats must be ordered opening, response, settle")
        return self


class PerformanceIntent(StrictModel):
    trigger: str = Field(min_length=1)
    visible_response: str = Field(min_length=1)
    gaze_target: str = Field(min_length=1)
    body_behavior: str = Field(min_length=1)
    hand_behavior: str = Field(min_length=1)
    terminal_performance_state: str = Field(min_length=1)
    character_directions: tuple[CharacterPerformanceDirection, ...] = Field(
        default=(), max_length=16
    )

    @model_validator(mode="after")
    def _validate_unique_character_directions(self) -> "PerformanceIntent":
        character_ids = tuple(
            direction.character_id for direction in self.character_directions
        )
        if len(character_ids) != len(set(character_ids)):
            raise ValueError("character performance directions require unique character IDs")
        return self

    @model_serializer(mode="wrap")
    def _serialize_legacy_performance_shape(
        self, handler: SerializerFunctionWrapHandler
    ) -> dict[str, object]:
        data = handler(self)
        if not self.character_directions:
            data.pop("character_directions", None)
        return data


def _is_placeholder(value: str) -> bool:
    text = unicodedata.normalize("NFKC", value).strip().casefold()
    return not text or text in _FRESH_PLACEHOLDERS


def performance_direction_issues(intent: object, characters) -> tuple[str, ...]:
    """Return unbound actors and missing detail at a fresh generation boundary.

    ``characters`` accepts canonical Character objects or their already-bound IDs,
    which lets read-only authoring preflight use the same check without materializing
    the Character artifacts.
    """

    performance = getattr(intent, "performance_intent", intent)
    directions = tuple(getattr(performance, "character_directions", ()) or ())
    character_ids = tuple(
        sorted(
            {
                value
                if isinstance(value, str)
                else str(getattr(value, "character_id"))
                for value in (characters or ())
            }
        )
    )
    directed_ids = tuple(sorted(str(item.character_id) for item in directions))
    character_set = set(character_ids)
    directed_set = set(directed_ids)
    root = "generation_intent.performance_intent"
    prefix = f"{root}.character_directions"
    issues = [f"{prefix}[{character_id}]" for character_id in sorted(character_set - directed_set)]
    issues.extend(
        f"{prefix}[{character_id}].character_id"
        for character_id in sorted(directed_set - character_set)
    )
    issues.extend(
        f"{prefix}[{character_id}].character_id"
        for character_id in sorted(
            {character_id for character_id in directed_ids if directed_ids.count(character_id) > 1}
        )
    )
    # Keep placeholder checks out of deserialization so sealed history stays readable.
    if character_ids and performance is not None:
        issues.extend(
            f"{root}.{field}" for field in PERFORMANCE_SUMMARY_FIELDS
            if _is_placeholder(getattr(performance, field))
        )
        for index, direction in enumerate(directions):
            for number, beat in enumerate(direction.beats):
                issues.extend(
                    f"{prefix}.{index}.beats.{number}.{field}" for field in _TEXT_FIELDS
                    if _is_placeholder(getattr(beat, field))
                )
    return tuple(issues)


_ZH_ROLE_LABELS = {"principal": "主要角色", "supporting": "配角", "background": "背景人物"}
_ZH_VISIBILITY_LABELS = {"visible": "在画内", "offscreen": "在画外"}
_ZH_PHASE_LABELS = {
    "opening": "开场时",
    "response": "反应阶段",
    "settle": "表演收束时",
    "throughout": "整个镜头中",
}
_ZH_INTENSITY_LABELS = {
    "none": "不加情绪强调",
    "subtle": "强度轻微",
    "moderate": "强度适中",
    "strong": "强度强烈",
}


def _render_performance_direction_zh(directions: tuple[object, ...]) -> str:
    actors: list[str] = []
    for direction in directions:
        actor = (
            f"{direction.screen_identity}（{_ZH_ROLE_LABELS[direction.role]}，"
            f"{_ZH_VISIBILITY_LABELS[direction.visibility]}）"
        )
        if direction.visibility == "offscreen":
            actors.append(f"{actor}：保持在画外，原因是{direction.offscreen_reason}。")
            continue
        beats = [
            f"{_ZH_PHASE_LABELS[beat.phase]}，在{beat.trigger}之后，表现{beat.emotion}，"
            f"{_ZH_INTENSITY_LABELS[beat.intensity]}；面部表情：{beat.facial_expression}；"
            f"视线目标：{beat.gaze_target}；呼吸：{beat.breathing}；"
            f"身体动作：{beat.body_behavior}。"
            for beat in direction.beats
        ]
        actors.append(f"{actor}：" + "".join(beats))
    return "人物表演指导：" + "".join(actors)


def render_performance_direction(performance: object, *, language: str = "en") -> str:
    """Render authored acting direction as readable native prompt prose."""

    performance = getattr(performance, "performance_intent", performance)
    directions = tuple(getattr(performance, "character_directions", ()) or ())
    if language not in {"en", "zh"}:
        raise ValueError("unsupported performance direction language")
    if not directions:
        return ""
    if language == "zh":
        return _render_performance_direction_zh(directions)

    actors: list[str] = []
    for direction in directions:
        actor = (
            f"For {direction.screen_identity} ({direction.role}, {direction.visibility})"
        )
        if direction.visibility == "offscreen":
            actors.append(f"{actor}: remains offscreen because {direction.offscreen_reason}.")
            continue

        phase_labels = {
            "opening": "At the opening",
            "response": "In the response",
            "settle": "As the performance settles",
            "throughout": "Throughout the shot",
        }
        intensity_labels = {
            "none": "with no emotional emphasis",
            "subtle": "with subtle intensity",
            "moderate": "with moderate intensity",
            "strong": "with strong intensity",
        }
        beats = []
        for beat in direction.beats:
            beats.append(
                f"{phase_labels[beat.phase]}, after {beat.trigger}, show {beat.emotion} "
                f"{intensity_labels[beat.intensity]}; facial expression: "
                f"{beat.facial_expression}; gaze target: {beat.gaze_target}; "
                f"breathing: {beat.breathing}; body behavior: {beat.body_behavior}."
            )
        actors.append(f"{actor}: " + " ".join(beats))

    return "Character performance directions. " + " ".join(actors)


def matching_performance_direction(performance: object, prompt_text: str) -> str | None:
    """Find a complete deterministic block in the original text, without rewriting it."""
    for language in ("zh", "en"):
        block = render_performance_direction(performance, language=language)
        if block and block in prompt_text:
            return block
    return None


__all__ = [
    "CharacterPerformanceDirection",
    "PERFORMANCE_SUMMARY_FIELDS",
    "PerformanceBeat",
    "PerformanceIntent",
    "matching_performance_direction",
    "performance_direction_issues",
    "render_performance_direction",
]
