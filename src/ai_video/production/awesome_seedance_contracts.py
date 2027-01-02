"""Contracts for the pinned awesome-seedance canonical adapter.

The models in this module are deliberately authoring-only.  They carry the
immutable output of the adapter and never own Registry, Manifest, provider or
lifecycle state.  The execution owners stay in the existing production
modules.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Mapping

from pydantic import Field, field_validator, model_validator

from ai_video.production.artifact_contracts import StrictModel
from ai_video.production._shot_router_contracts import ProviderBoundVideoRequest


SHA256 = r"^[0-9a-f]{64}$"
SAFE_ID = r"^[A-Za-z0-9._:/-]{1,256}$"


class AwesomeSeedanceReference(StrictModel):
    """One ordered, byte-bound reference from the input package."""

    stable_id: str = Field(pattern=SAFE_ID)
    registry_asset_id: str | None = Field(default=None, pattern=SAFE_ID)
    source: str = Field(min_length=1)
    rights: str | Mapping[str, Any]
    role: str = Field(min_length=1)
    controls: tuple[str, ...] = ()
    must_not_control: tuple[str, ...] = ()
    position: int = Field(ge=0, strict=True)
    path: Path
    sha256: str = Field(pattern=SHA256)
    size_bytes: int = Field(ge=0, strict=True)

    @field_validator("controls", "must_not_control", mode="before")
    @classmethod
    def _coerce_ordered_text(cls, value: object) -> object:
        if isinstance(value, str):
            return (value,)
        return value


class AwesomeSeedanceShot(StrictModel):
    """A shot-plan row after strict package parsing."""

    shot_id: str = Field(pattern=SAFE_ID)
    scene_id: str = Field(pattern=SAFE_ID)
    storyboard_beat_id: str = Field(pattern=SAFE_ID)
    start_seconds: float = Field(ge=0, allow_inf_nan=False)
    end_seconds: float = Field(gt=0, allow_inf_nan=False)
    action: str = Field(min_length=1)
    camera: str = Field(min_length=1)
    audio: str = Field(min_length=1)
    entry_state: str = Field(min_length=1)
    exit_state: str = Field(min_length=1)
    reference_ids: tuple[str, ...] = ()
    provider_reference_ids: tuple[str, ...] = ()
    character_ids: tuple[str, ...] = ()
    prompt: str = Field(min_length=1)
    prompt_markers: tuple[str, ...] = ()
    dialogue: str = ""
    narration: str = ""
    facets: tuple[str, ...] = ()
    events: tuple[Mapping[str, Any], ...] = ()
    anchors: tuple[Mapping[str, Any], ...] = ()
    camera_references: tuple[Mapping[str, Any], ...] = ()
    natural_generation: tuple[str, ...] = ()
    motion_reference_policy: str = "auto"

    @field_validator("reference_ids", "prompt_markers", mode="before")
    @classmethod
    def _coerce_ids(cls, value: object) -> object:
        if isinstance(value, str):
            return (value,)
        return value

    @field_validator("character_ids", mode="before")
    @classmethod
    def _coerce_character_ids(cls, value: object) -> object:
        if isinstance(value, str):
            return (value,)
        return value

    @field_validator("provider_reference_ids", mode="before")
    @classmethod
    def _coerce_provider_reference_ids(cls, value: object) -> object:
        if isinstance(value, str):
            return (value,)
        return value

    @field_validator("facets", "natural_generation", mode="before")
    @classmethod
    def _coerce_text_lists(cls, value: object) -> object:
        if isinstance(value, str):
            return (value,)
        return value

    def duration_seconds(self) -> float:
        return self.end_seconds - self.start_seconds


class AwesomeSeedanceRegistryBinding(StrictModel):
    """Lossless projection of a reference-map item for the canonical Registry owner."""

    stable_id: str = Field(pattern=SAFE_ID)
    registry_asset_id: str = Field(pattern=SAFE_ID)
    source: str = Field(min_length=1)
    rights: str | Mapping[str, Any]
    role: str = Field(min_length=1)
    controls: tuple[str, ...] = ()
    must_not_control: tuple[str, ...] = ()
    ordered_position: int = Field(ge=0, strict=True)
    artifact_path: Path
    exact_bytes_sha256: str = Field(pattern=SHA256)
    size_bytes: int = Field(ge=0, strict=True)


class AwesomeSeedanceSourcePin(StrictModel):
    repository: str
    commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    license: str
    source_manifest_sha256: str = Field(pattern=SHA256)
    file_hashes: Mapping[str, str]


class AwesomeSeedanceMappingReceipt(StrictModel):
    """Evidence only.  This receipt has no lifecycle authority."""

    schema_version: str = "awesome-seedance-mapping-receipt/1"
    adapter_version: str
    upstream_repository: str
    upstream_commit: str
    source_manifest_sha256: str = Field(pattern=SHA256)
    package_provenance_sha256: str = Field(pattern=SHA256)
    input_file_hashes: Mapping[str, str]
    shot_ids: tuple[str, ...]
    shot_content_hashes: Mapping[str, str]
    registry_asset_hashes: Mapping[str, str]
    marker_to_registry_asset_id: Mapping[str, str] = Field(default_factory=dict)
    ordered_reference_mapping: Mapping[str, tuple[str, ...]]
    provider_reference_mapping: Mapping[str, tuple[str, ...]] = Field(default_factory=dict)
    provider_registry_order: Mapping[str, tuple[str, ...]] = Field(default_factory=dict)
    authored_prompt_hashes: Mapping[str, str]
    unsupported_fields: tuple[str, ...] = ()
    provider_bound_request_hash: str | None = Field(default=None, pattern=SHA256)
    provider_bound_request_hashes: Mapping[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_request_hashes(self) -> "AwesomeSeedanceMappingReceipt":
        for shot_id, digest in self.provider_bound_request_hashes.items():
            if shot_id not in self.shot_ids or not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise ValueError("provider-bound request hash map contains an invalid entry")
        if self.provider_bound_request_hash is not None:
            if self.provider_bound_request_hash not in self.provider_bound_request_hashes.values():
                raise ValueError("provider-bound request hash must be present in hash map")
        return self


class AwesomeSeedancePromptArtifact(StrictModel):
    text: str = Field(min_length=1)
    sha256: str = Field(pattern=SHA256)
    source_path: Path | None = None

    @model_validator(mode="after")
    def _hash_matches(self) -> "AwesomeSeedancePromptArtifact":
        import hashlib
        if hashlib.sha256(self.text.encode("utf-8")).hexdigest() != self.sha256:
            raise ValueError("prompt artifact hash does not match exact UTF-8 bytes")
        return self


class AwesomeSeedanceControlStructure(StrictModel):
    kind: str = Field(min_length=1)
    shot_count: int = Field(ge=1, strict=True)
    requires_storyboard: bool = False
    reference_roles: tuple[str, ...] = ()
    native_extension_requested: bool = False
    segment_handoff_requested: bool = False


class AwesomeSeedanceExtensionPlan(StrictModel):
    mode: str = Field(min_length=1)
    source_shot_id: str = Field(pattern=SAFE_ID)
    target_duration_seconds: float = Field(gt=0, allow_inf_nan=False)
    last_frame_required: bool = False
    reference_video_required: bool = False


class AwesomeSeedanceSegmentHandoff(StrictModel):
    from_shot_id: str = Field(pattern=SAFE_ID)
    to_shot_id: str = Field(pattern=SAFE_ID)
    handoff_type: str = Field(min_length=1)
    source_artifact_role: str = Field(min_length=1)
    expected_state: str = Field(min_length=1)


class AwesomeSeedanceProviderCapabilitySnapshot(StrictModel):
    provider: str = Field(min_length=1)
    model_id: str = Field(min_length=1)
    capabilities: Mapping[str, Any]
    source: str = Field(min_length=1)


class AwesomeSeedancePackage(StrictModel):
    """Parsed package input, retaining raw-file hashes for replay."""

    schema_version: str = "awesome-seedance-package/1"
    package_root: Path
    package_provenance_sha256: str = Field(pattern=SHA256)
    brief: Mapping[str, Any]
    references: tuple[AwesomeSeedanceReference, ...]
    shots: tuple[AwesomeSeedanceShot, ...]
    authored_prompts: Mapping[str, str]
    deliverables: Mapping[str, Any]
    qa_intent: Mapping[str, Any]
    master_reference_prompt: AwesomeSeedancePromptArtifact | None = None
    storyboard_prompt: AwesomeSeedancePromptArtifact | None = None
    control_structure: AwesomeSeedanceControlStructure | None = None
    extension_plan: AwesomeSeedanceExtensionPlan | None = None
    segment_handoff: AwesomeSeedanceSegmentHandoff | None = None
    provider_capabilities: AwesomeSeedanceProviderCapabilitySnapshot | None = None
    input_file_hashes: Mapping[str, str]
    source_pin: AwesomeSeedanceSourcePin


class AwesomeSeedanceCanonicalPlan(StrictModel):
    """Immutable adapter output consumed by existing canonical owners."""

    schema_version: str = "awesome-seedance-canonical-plan/1"
    package: AwesomeSeedancePackage
    brief: Any
    story: Any
    characters: tuple[Any, ...]
    scenes: tuple[Any, ...]
    storyboard: Any
    shots: tuple[Any, ...]
    generation_intents: Mapping[str, Any]
    reference_planning: Mapping[str, Any]
    registry_bindings: tuple[AwesomeSeedanceRegistryBinding, ...]
    deliverables: Mapping[str, Any]
    qa_intent: Mapping[str, Any]
    master_reference_prompt: AwesomeSeedancePromptArtifact | None = None
    storyboard_prompt: AwesomeSeedancePromptArtifact | None = None
    control_structure: AwesomeSeedanceControlStructure | None = None
    extension_plan: AwesomeSeedanceExtensionPlan | None = None
    segment_handoff: AwesomeSeedanceSegmentHandoff | None = None
    provider_capabilities: AwesomeSeedanceProviderCapabilitySnapshot | None = None
    mapping_receipt: AwesomeSeedanceMappingReceipt
    provider_bound_video_request: ProviderBoundVideoRequest | None = None
    provider_bound_video_requests: Mapping[str, ProviderBoundVideoRequest] = Field(default_factory=dict)


__all__ = [
    "AwesomeSeedanceCanonicalPlan",
    "AwesomeSeedanceControlStructure",
    "AwesomeSeedanceExtensionPlan",
    "AwesomeSeedanceMappingReceipt",
    "AwesomeSeedancePackage",
    "AwesomeSeedancePromptArtifact",
    "AwesomeSeedanceProviderCapabilitySnapshot",
    "AwesomeSeedanceReference",
    "AwesomeSeedanceRegistryBinding",
    "AwesomeSeedanceShot",
    "AwesomeSeedanceSourcePin",
    "AwesomeSeedanceSegmentHandoff",
]
