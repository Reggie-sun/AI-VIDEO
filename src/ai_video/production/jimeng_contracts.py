"""Sealed technical identities for Jimeng's canvas generation surface."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import ConfigDict, Field, model_serializer, model_validator

from ai_video.errors import AiVideoError, ErrorCode

from ai_video.production.hashing import canonical_sha256
from ai_video.production.models import StrictModel
from ai_video.production.jimeng_models import (
    JIMENG_MODELS as JIMENG_MODELS, JIMENG_MODEL_SPECS,
    JIMENG_INPUT_MODE_SPECS, JimengModelId,
    jimeng_capability_id, jimeng_profile_compiler_id, jimeng_profile_version,
)
from ai_video.production.video import (
    ProviderProfilePointer, ResolvedVideoGenerationRequest,
    VideoFlexibleOutputRequirement,
)


JIMENG_ORIGIN = "https://jimeng.jianying.com"
JIMENG_MODEL = "seedance_2.5"
JIMENG_PROVIDER = "jimeng"
JIMENG_CAPABILITY = "jimeng-seedance-2.5-multimodal-v1"
JIMENG_COMPILER = "jimeng-seedance-2.5-video-compiler"
JIMENG_PROFILE_VERSION = "canvas-seedance-2.5-v1"
JIMENG_BROWSER_SECRET_ID = "JIMENG_BROWSER_SESSION"
JIMENG_CLI_SECRET_ID = "JIMENG_CLI_SESSION"


class JimengSubmitNotDispatched(AiVideoError):
    """Transport proved the native submit action never started, not a retry grant."""

    def __init__(self):
        super().__init__(code=ErrorCode.VIDEO_PROVIDER_FAILED,
            user_message="Jimeng native submission did not start.", retryable=False)


class JimengProfile(StrictModel):
    """One canvas target, account, native output specification and credit bound."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    model_id: JimengModelId = JIMENG_MODEL
    input_mode: Literal["text_to_video", "multimodal", "first_frame", "first_last_frame"] = "multimodal"
    camera_motion: Literal["truck_left", "truck_right"] | None = None
    account_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    project_id: str = Field(pattern=r"^[0-9a-f-]{36}$")
    node_id: str = Field(pattern=r"^node_[A-Za-z0-9]{1,64}$")
    duration_seconds: int = Field(strict=True, ge=4, le=30)
    resolution: Literal["480p", "720p", "1080p", "4k"]
    aspect_ratio: Literal["21:9", "16:9", "9:16", "1:1", "4:3", "3:4"]
    benefit_amount: int = Field(strict=True, gt=0)
    benefit_type: str = Field(pattern=r"^[A-Za-z0-9_]{1,128}$")
    credit_upper_bound: int = Field(strict=True, gt=0)
    # The quote is checked against this operator bound immediately before dispatch.
    # It is not a server-enforced hard spending cap.

    @model_serializer(mode="wrap")
    def _preserve_existing_profile_bytes(self, handler):
        data = handler(self)
        if self.model_id == JIMENG_MODEL:
            data.pop("model_id", None)
        if self.input_mode == "multimodal":
            data.pop("input_mode", None)
        if self.camera_motion is None:
            data.pop("camera_motion", None)
        return data

    @model_validator(mode="after")
    def _selected_model_specs(self):
        spec = JIMENG_MODEL_SPECS[self.model_id]
        if self.camera_motion is not None:
            jimeng_profile_version(self.model_id, self.input_mode, self.camera_motion)
        if self.duration_seconds > spec.max_seconds or self.resolution not in spec.resolutions:
            raise ValueError("Jimeng output specification is unsupported by the exact selected model")
        return self

    @property
    def native_mode(self) -> int:
        return JIMENG_INPUT_MODE_SPECS[self.input_mode].native_mode

    @property
    def capability_id(self) -> str:
        return jimeng_capability_id(self.model_id, self.input_mode)

    @property
    def compiler_id(self) -> str:
        return jimeng_profile_compiler_id(self.model_id, self.input_mode)

    @property
    def profile_version(self) -> str:
        return jimeng_profile_version(self.model_id, self.input_mode, self.camera_motion)

    def pointer(self) -> ProviderProfilePointer:
        digest = canonical_sha256(self.model_dump(mode="json"))
        return ProviderProfilePointer(
            profile_id=JIMENG_PROVIDER,
            profile_version=self.profile_version,
            profile_path=Path(f"provider-profiles/{digest}.json"),
            profile_sha256=digest,
        )

    def output(self) -> VideoFlexibleOutputRequirement:
        return VideoFlexibleOutputRequirement(
            timing_mode="nominal_seconds",
            duration_seconds=self.duration_seconds,
            dimension_mode="adaptive",
            resolution_label=self.resolution,
            ratio=self.aspect_ratio,
            fps=None,
            container="mp4",
            mime_type="video/mp4",
            native_audio=True,
        )


class JimengMaterial(StrictModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    index: int = Field(strict=True, ge=0)
    kind: Literal["image", "audio", "video"]
    asset_id: str = Field(min_length=1)
    asset_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size_bytes: int = Field(strict=True, gt=0)
    duration_millis: int | None = Field(default=None, strict=True, gt=0)
    storage_id: str = Field(min_length=1, max_length=512)
    image_role: Literal["first_frame", "last_frame"] | None = None

    @model_serializer(mode="wrap")
    def _preserve_reference_material_bytes(self, handler):
        data = handler(self)
        if self.image_role is None:
            data.pop("image_role", None)
        return data

    @model_validator(mode="after")
    def _duration(self) -> "JimengMaterial":
        if (self.kind == "image") != (self.duration_millis is None):
            raise ValueError("Jimeng material duration does not match its kind")
        if self.image_role is not None and self.kind != "image":
            raise ValueError("Jimeng frame roles require image materials")
        return self


class JimengDispatchIntent(StrictModel):
    """Immutable pre-network identity; it never claims a task was accepted."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    schema_version: Literal["jimeng-dispatch/1"] = "jimeng-dispatch/1"
    transport_kind: Literal["browser", "cli"] = "browser"
    attempt_id: str = Field(pattern=r"^[A-Za-z0-9._:/-]{1,256}$")
    request_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    preview_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    account_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    project_id: str = Field(pattern=r"^[0-9a-f-]{36}$")
    node_id: str = Field(pattern=r"^node_[A-Za-z0-9]{1,64}$")
    submit_id: str = Field(pattern=r"^[0-9a-f-]{36}$")
    resource_id: str | None = Field(default=None, pattern=r"^[0-9a-f-]{36}$")
    params_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    materials: tuple[JimengMaterial, ...]
    recorded_at: datetime
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")

    @property
    def effect_anchor(self) -> str:
        if self.transport_kind == "cli":
            return self.submit_id
        assert self.resource_id is not None
        return self.resource_id

    @model_serializer(mode="wrap")
    def _preserve_legacy_dispatch_bytes(self, handler):
        data = handler(self)
        if self.transport_kind == "browser":
            data.pop("transport_kind", None)
        return data

    @model_validator(mode="after")
    def _seal(self) -> "JimengDispatchIntent":
        if self.recorded_at.tzinfo is None:
            raise ValueError("Jimeng dispatch time must be timezone-aware")
        if self.transport_kind == "browser" and self.resource_id is None:
            raise ValueError("Jimeng browser dispatch requires a resource_id")
        if tuple(x.index for x in self.materials) != tuple(range(len(self.materials))):
            raise ValueError("Jimeng materials must retain contiguous native indices")
        if self.content_hash != canonical_sha256(self.model_dump(mode="json", exclude={"content_hash"})):
            raise ValueError("Jimeng dispatch identity hash mismatch")
        return self

    @classmethod
    def create(cls, **values):
        data = dict(values)
        trial = cls.model_construct(**data, content_hash="0" * 64)
        data["content_hash"] = canonical_sha256(trial.model_dump(mode="json", exclude={"content_hash"}))
        return cls.model_validate(data)


def dispatch_path(content_hash: str) -> Path:
    """Content-addressed technical evidence, without lifecycle authority."""

    return Path("artifacts/provider-dispatch/jimeng") / f"{content_hash}.json"


class JimengCanvasSnapshot(StrictModel):
    """Exact server-saved draft containing this submitted output node."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    schema_version: Literal["jimeng-canvas-snapshot/1"] = "jimeng-canvas-snapshot/1"
    transport_kind: Literal["browser", "cli"] = "browser"
    attempt_id: str = Field(pattern=r"^[A-Za-z0-9._:/-]{1,256}$")
    dispatch_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    project_id: str = Field(pattern=r"^[0-9a-f-]{36}$")
    node_id: str = Field(pattern=r"^node_[A-Za-z0-9]{1,64}$")
    resource_id: str | None = Field(default=None, pattern=r"^[0-9a-f-]{36}$")
    draft_version: int = Field(strict=True, ge=0)
    head_draft_version: int = Field(strict=True, ge=0)
    draft_json: str = Field(min_length=1)
    draft_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    recorded_at: datetime
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_serializer(mode="wrap")
    def _preserve_legacy_canvas_bytes(self, handler):
        data = handler(self)
        if self.transport_kind == "browser":
            data.pop("transport_kind", None)
        return data

    @model_validator(mode="after")
    def _seal(self) -> "JimengCanvasSnapshot":
        if self.recorded_at.tzinfo is None or self.draft_version > self.head_draft_version:
            raise ValueError("Jimeng canvas version or time is invalid")
        if hashlib.sha256(self.draft_json.encode("utf-8")).hexdigest() != self.draft_sha256:
            raise ValueError("Jimeng canvas draft bytes changed")
        try:
            draft = json.loads(self.draft_json)
        except ValueError as exc:
            raise ValueError("Jimeng canvas draft JSON is invalid") from exc
        nodes = draft.get("nodes") if isinstance(draft, dict) else None
        if self.transport_kind == "cli":
            if draft.get("projectId") != self.project_id or not isinstance(nodes, list):
                raise ValueError("Jimeng CLI node snapshot project or nodes are invalid")
            found = [
                entry["node"] for entry in nodes
                if isinstance(entry, dict) and entry.get("result") == "FOUND"
                and isinstance(entry.get("node"), dict)
                and entry["node"].get("nodeId") == self.node_id
                and entry["node"].get("projectId") == self.project_id
            ]
            if len(found) != 1:
                raise ValueError("Jimeng CLI node snapshot does not contain the exact output node")
            if self.resource_id is not None:
                node_obj = found[0]
                res_ids = {
                    r.get("resourceId") for r in (node_obj.get("resources") or ())
                    if isinstance(r, dict)
                }
                if node_obj.get("currentResourceId") != self.resource_id and self.resource_id not in res_ids:
                    raise ValueError("Jimeng CLI node snapshot does not contain the exact resource_id")
        else:
            if self.resource_id is None:
                raise ValueError("Jimeng browser canvas snapshot requires a resource_id")
            if not isinstance(nodes, list) or sum(
                node.get("id") == self.node_id and
                isinstance(node.get("data"), dict) and
                node["data"].get("resourceId") == self.resource_id
                for node in nodes if isinstance(node, dict)
            ) != 1:
                raise ValueError("Jimeng saved draft does not contain the exact output node")
        if self.content_hash != canonical_sha256(self.model_dump(mode="json", exclude={"content_hash"})):
            raise ValueError("Jimeng canvas snapshot hash mismatch")
        return self

    @classmethod
    def create(cls, **values):
        data = dict(values)
        data["draft_sha256"] = hashlib.sha256(data["draft_json"].encode("utf-8")).hexdigest()
        trial = cls.model_construct(**data, content_hash="0" * 64)
        data["content_hash"] = canonical_sha256(trial.model_dump(mode="json", exclude={"content_hash"}))
        return cls.model_validate(data)


def canvas_snapshot_path(content_hash: str) -> Path:
    return Path("artifacts/provider-canvas/jimeng") / f"{content_hash}.json"


def jimeng_ordered_bindings(request):
    """Native indices: canonical images, then audios, then videos."""

    return (*request.image_bindings,
            *(x for x in request.media_bindings if x.kind == "audio"),
            *(x for x in request.media_bindings if x.kind == "video"))


def jimeng_egress_items(request):
    """Exact ordered egress list for an already validated Jimeng request."""
    from ai_video.production.paid_provider import PaidProviderEgressItem

    raw = request.prompt_text.encode("utf-8")
    items = [PaidProviderEgressItem(item_id="prompt", sha256=hashlib.sha256(raw).hexdigest(),
        size_bytes=len(raw), mime_type="text/plain", purpose="prompt")]
    for binding in jimeng_ordered_bindings(request):
        items.append(PaidProviderEgressItem(item_id=binding.asset_id,
            sha256=binding.asset_sha256, size_bytes=binding.size_bytes,
            mime_type=binding.mime_type, purpose="reference"))
    return tuple(items)


_MARKER = re.compile(r"\{\{(image|audio|video):([0-9]+)\}\}")
_ANY_MARKER = re.compile(r"\{\{[^{}]*\}\}")


def _invalid_marker(message: str) -> AiVideoError:
    return AiVideoError(code=ErrorCode.VIDEO_REQUEST_INVALID, user_message=message, retryable=False)


def _kind(binding) -> str:
    return getattr(binding, "kind", "image")


def jimeng_meta_list(prompt: str, bindings) -> list[dict[str, object]]:
    """Preserve text and bind every explicit reference to its native index."""

    kinds = tuple(_kind(x) for x in bindings)
    pieces: list[dict[str, object]] = []
    used: set[int] = set()
    cursor = 0
    for match in _MARKER.finditer(prompt):
        if match.start() > cursor:
            pieces.append({"type": 1, "text": prompt[cursor:match.start()]})
        kind, number = match.group(1), int(match.group(2))
        if number >= len(kinds) or kinds[number] != kind:
            raise _invalid_marker("Jimeng reference marker does not match its native material index.")
        pieces.append({"type": {"image": 2, "video": 3, "audio": 4}[kind],
                       "material_idx": number})
        used.add(number)
        cursor = match.end()
    if cursor < len(prompt):
        pieces.append({"type": 1, "text": prompt[cursor:]})
    if _ANY_MARKER.search("".join(x["text"] for x in pieces if x["type"] == 1)):
        raise _invalid_marker("Jimeng prompt has an invalid reference marker.")
    if used != set(range(len(bindings))):
        raise _invalid_marker("Jimeng prompt must bind every material by an exact native index.")
    return pieces


def jimeng_marker_locations(request):
    """Return all exact marker occurrences, after the adapter's own validation."""
    bindings = jimeng_ordered_bindings(request)
    jimeng_meta_list(request.prompt_text, bindings)
    locations = [[] for _ in bindings]
    for match in _MARKER.finditer(request.prompt_text):
        locations[int(match.group(2))].append((match.group(), match.start()))
    return locations


def dispatch_matches_request(
    dispatch: JimengDispatchIntent, request: ResolvedVideoGenerationRequest,
) -> bool:
    """Check the sealed native material order against the canonical request."""

    bindings = jimeng_ordered_bindings(request)
    if len(bindings) != len(dispatch.materials):
        return False
    return all(
        material.index == index
        and material.kind == getattr(binding, "kind", "image")
        and material.asset_id == binding.asset_id
        and material.asset_sha256 == binding.asset_sha256
        and material.size_bytes == binding.size_bytes
        and material.duration_millis == getattr(binding, "duration_millis", None)
        and material.image_role == (binding.role if binding.role in {"first_frame", "last_frame"} else None)
        for index, (material, binding) in enumerate(zip(dispatch.materials, bindings, strict=True))
    )
