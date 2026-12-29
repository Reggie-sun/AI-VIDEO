"""Fail-closed contract for state, camera, and audio handoff between Shots."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class AudioEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: str = Field(min_length=1, max_length=128)
    kind: str = Field(min_length=1, max_length=64)
    expected: str = Field(min_length=1, max_length=256)
    owner: Literal["native_source", "deterministic_overlay", "mute", "review_only"]
    receipt_id: str = Field(min_length=1, max_length=256)

    @field_validator("receipt_id")
    @classmethod
    def reject_placeholder_receipt(cls, value: str) -> str:
        if value.strip().lower() in {"pending", "unknown", "not_evaluated", "none", "null"}:
            raise ValueError("audio receipt cannot be a placeholder")
        return value


class ShotHandoff(BaseModel):
    """The minimum declaration required before one Shot can follow another."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    occurrence_id: str = Field(min_length=1, max_length=128)
    transition_id: str = Field(min_length=1, max_length=128)
    exit_state: str = Field(min_length=1, max_length=512)
    entry_state: str = Field(min_length=1, max_length=512)
    camera_path_or_static: Literal["camera_path", "static"]
    camera_owner: Literal["director", "camera_reference", "deterministic_pipeline"]
    camera_receipt_id: str = Field(min_length=1, max_length=256)
    audio_events: tuple[AudioEvent, ...] = Field(min_length=1, max_length=32)
    required_receipts: tuple[str, ...] = Field(min_length=5, max_length=32)
    source_chain_id: str = Field(min_length=1, max_length=256)
    reference_chain_id: str = Field(min_length=1, max_length=256)
    state_chain_id: str = Field(min_length=1, max_length=256)
    predecessor_occurrence_id: str | None = Field(default=None, max_length=128)

    @model_validator(mode="after")
    def validate_handoff_receipts(self) -> "ShotHandoff":
        required = set(self.required_receipts)
        missing = {"source", "reference", "state", "camera", "audio"} - required
        if missing:
            raise ValueError(f"required_receipts missing {','.join(sorted(missing))}")
        if self.camera_path_or_static == "camera_path" and "camera" not in required:
            raise ValueError("camera_path requires camera receipt")
        if self.camera_receipt_id.strip().lower() in {"pending", "unknown", "not_evaluated", "none", "null"}:
            raise ValueError("camera receipt cannot be a placeholder")
        if any(item.strip().lower() in {"pending", "unknown", "not_evaluated", "none", "null"} for item in required):
            raise ValueError("required receipt cannot be a placeholder")
        if any(event.owner == "review_only" and event.receipt_id == "pending" for event in self.audio_events):
            raise ValueError("review_only audio event cannot use pending receipt")
        return self


class DirectorHandoffDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["director-handoff/v1"]
    handoffs: tuple[ShotHandoff, ...] = Field(min_length=1, max_length=256)

    @model_validator(mode="after")
    def validate_identity(self) -> "DirectorHandoffDraft":
        occurrences = [item.occurrence_id for item in self.handoffs]
        transitions = [item.transition_id for item in self.handoffs]
        if len(set(occurrences)) != len(occurrences):
            raise ValueError("duplicate occurrence_id")
        if len(set(transitions)) != len(transitions):
            raise ValueError("duplicate transition_id")
        if self.handoffs[0].predecessor_occurrence_id is not None:
            raise ValueError("first Shot cannot have a predecessor")
        for previous, current in zip(self.handoffs, self.handoffs[1:]):
            if current.predecessor_occurrence_id != previous.occurrence_id:
                raise ValueError(
                    f"{current.occurrence_id}: predecessor_occurrence_id does not match previous Shot"
                )
            if current.entry_state != previous.exit_state:
                raise ValueError(f"{current.occurrence_id}: entry_state does not match predecessor exit_state")
        return self


__all__ = ["AudioEvent", "ShotHandoff", "DirectorHandoffDraft"]
