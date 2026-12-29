"""Authored Shot semantics and derived reference advice, not asset/state authority."""

from collections.abc import Mapping
from enum import Enum
from pathlib import Path
from typing import Annotated, Literal

from pydantic import (
    AliasChoices,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
    model_serializer,
)

from ai_video.production.artifact_contracts import StrictModel
from ai_video.production.asset_interaction import AssetInteraction
from ai_video.production.asset_sound import AssetSound
from ai_video.production.asset_state import AssetState
from ai_video.production.hashing import canonical_sha256
from .prop_scale_contract import PropScaleEvidence
from ai_video.production.shot_camera_reference import ShotCameraReference
from ai_video.production.subject_view_coverage import SubjectView

Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9._:/-]{1,256}$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
RightsEvidenceStatus = Literal["PASS", "MISSING", "NOT_EVALUATED", "CONFLICT"]


class ReferenceRole(str, Enum):
    IDENTITY = "identity"
    PRODUCT = "product_object"
    SCENE = "scene_environment"
    STYLE = "style_lighting"
    COMPOSITION = "composition"
    KEYFRAME = "temporal_keyframe"
    POSE = "action_pose"
    MOTION = "motion_camera_video"
    CAMERA_VIEW = "camera_view"
    CAMERA_PATH = "camera_path"
    BLOCKING = "physical_previsualization"
    GRAPHICS = "postproduction_graphics"


class ShotFacet(str, Enum):
    STABLE = "stable"
    SLOW_CAMERA = "slow_camera"
    COMPLEX_CAMERA = "complex_camera"
    DIALOGUE = "dialogue"
    EMOTIONAL_CHANGE = "emotional_change"
    BLOCKING = "multi_subject_blocking"
    OCCLUSION = "occlusion_change"
    HIGH_SPEED = "high_speed"
    CONTACT = "contact_timing"
    SUSTAINED_CONTACT = "sustained_contact"
    SUPPORT_TRANSFER = "support_transfer"
    PHYSICS = "continuous_physics"
    TRANSFORMATION = "visual_transformation"
    DISAPPEARANCE = "disappearance"
    ENVIRONMENT_CHANGE = "environment_change"
    PRODUCT = "product_accuracy"
    PRODUCT_ROTATION = "product_rotation"
    EXACT_GRAPHICS = "exact_graphics"
    IDENTITY = "identity_consistency"
    SPATIAL = "spatial_precision"


class ReferenceEvent(StrictModel):
    event_id: Identifier
    kind: Literal["composition", "performance", "blocking", "occlusion", "contact",
                  "force", "impact", "state_change", "appearance", "disappearance",
                  "graphic", "cut", "transition"]
    visual_state: Text
    purpose: Text
    phase: Literal["start", "interior", "end"] = "interior"
    segment_id: Identifier | None = None
    at_seconds: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    after_event_ids: tuple[Identifier, ...] = ()
    control: Literal["review_only", "model_guidance", "endpoint", "exact_time"] = "review_only"
    priority: Literal["required", "preferred"] = "preferred"

    @model_validator(mode="after")
    def _timing(self):
        if self.control == "endpoint" and self.phase == "interior":
            raise ValueError("endpoint control requires start or end phase")
        if self.control == "exact_time" and self.at_seconds is None:
            raise ValueError("exact_time requires an authored time")
        if self.phase == "start" and self.segment_id is None and self.at_seconds not in {None, 0}:
            raise ValueError("start event cannot have a nonzero time")
        return self


class ReferenceAnchor(StrictModel):
    anchor_id: Identifier
    role: ReferenceRole
    purpose: Text
    owner_id: Identifier | None = None
    priority: Literal["required", "preferred"] = "required"

    @model_validator(mode="after")
    def _persistent_role(self):
        if self.role not in {ReferenceRole.IDENTITY, ReferenceRole.PRODUCT,
                             ReferenceRole.SCENE, ReferenceRole.STYLE, ReferenceRole.COMPOSITION,
                             ReferenceRole.POSE}:
            raise ValueError("persistent anchor cannot claim temporal, motion or postproduction duty")
        if self.role is ReferenceRole.IDENTITY and self.owner_id is None:
            raise ValueError("identity anchor requires its canonical character owner")
        return self


class ReferenceAssetBinding(StrictModel):
    """Exact bytes and bounded duties for one selected reference asset.

    This is an authoring-side lineage contract.  It records the source bytes,
    optional parent lineage, and the properties that may or may not transfer
    through a reference.  Provider adapters consume their own projections;
    this model intentionally has no submission or transport behavior.
    """

    schema_version: Literal["reference-asset-binding/1"] = "reference-asset-binding/1"
    asset_id: Identifier
    asset_sha256: str = Field(
        pattern=r"^[0-9a-f]{64}$",
        validation_alias=AliasChoices("asset_sha256", "asset_sha", "sha256"),
    )
    role: ReferenceRole
    source_path: Text
    source_sha: str = Field(
        pattern=r"^[0-9a-f]{64}$",
        validation_alias=AliasChoices("source_sha", "source_sha256"),
    )
    lineage_parent_sha: Annotated[
        str | None,
        Field(
            pattern=r"^[0-9a-f]{64}$",
            validation_alias=AliasChoices("lineage_parent_sha", "lineage_parent_sha256"),
        ),
    ] = None
    allowed_properties: tuple[Text, ...] = ()
    forbidden_properties: tuple[Text, ...] = ()
    transfers: tuple[Text, ...] = ()
    must_not_transfer: tuple[Text, ...] = ()
    native_role: Identifier
    rights_record_id: Identifier | None = None
    rights_evidence_status: RightsEvidenceStatus = "MISSING"
    content_hash: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]

    @property
    def asset_sha(self) -> str:
        """Compatibility view for handoffs that abbreviate ``asset_sha256``."""

        return self.asset_sha256

    @property
    def source_sha256(self) -> str:
        """Compatibility view using the repository's usual SHA-256 spelling."""

        return self.source_sha

    @property
    def lineage_parent_sha256(self) -> str | None:
        """Compatibility view using the repository's usual SHA-256 spelling."""

        return self.lineage_parent_sha

    @model_serializer(mode="wrap")
    def _serialize_legacy_rights_shape(self, handler):
        payload = handler(self)
        if self.rights_record_id is None and self.rights_evidence_status == "MISSING":
            payload.pop("rights_record_id", None)
            payload.pop("rights_evidence_status", None)
        return payload

    @field_validator(
        "allowed_properties",
        "forbidden_properties",
        "transfers",
        "must_not_transfer",
        mode="before",
    )
    @classmethod
    def _coerce_single_property(cls, value):
        # Authoring handoffs historically used one prose string for these
        # fields; the sealed contract stores an ordered tuple.
        return (value,) if isinstance(value, str) else value

    @model_validator(mode="after")
    def _validate_contract_and_seal(self) -> "ReferenceAssetBinding":
        if self.rights_evidence_status == "PASS" and self.rights_record_id is None:
            raise ValueError("rights PASS requires rights_record_id")
        for label, values in (
            ("allowed_properties", self.allowed_properties),
            ("forbidden_properties", self.forbidden_properties),
            ("transfers", self.transfers),
            ("must_not_transfer", self.must_not_transfer),
        ):
            if len(values) != len(set(values)):
                raise ValueError(f"{label} must be unique")
        if set(self.allowed_properties) & set(self.forbidden_properties):
            raise ValueError("allowed_properties and forbidden_properties must be disjoint")
        if set(self.transfers) & set(self.must_not_transfer):
            raise ValueError("transfers and must_not_transfer must be disjoint")
        expected = canonical_sha256(self.model_dump(mode="json", exclude={"content_hash"}))
        if self.content_hash != expected:
            raise ValueError("reference asset binding content_hash does not match")
        return self

    @classmethod
    def create(cls, **values: object) -> "ReferenceAssetBinding":
        """Create a content-addressed binding from its semantic fields."""

        data = dict(values)
        data.setdefault("schema_version", "reference-asset-binding/1")
        # Accept the abbreviated names used by authoring handoffs while
        # serializing the canonical fields above.
        for canonical, aliases in (
            ("asset_sha256", ("asset_sha", "sha256")),
            ("source_sha", ("source_sha256",)),
            ("lineage_parent_sha", ("lineage_parent_sha256",)),
        ):
            if canonical not in data:
                for alias in aliases:
                    if alias in data:
                        data[canonical] = data.pop(alias)
                        break
        if isinstance(data.get("role"), str):
            data["role"] = ReferenceRole(data["role"])
        if isinstance(data.get("source_path"), Path):
            data["source_path"] = str(data["source_path"])
        for field in (
            "allowed_properties",
            "forbidden_properties",
            "transfers",
            "must_not_transfer",
        ):
            if isinstance(data.get(field), str):
                data[field] = (data[field],)
        data.pop("content_hash", None)
        provisional = cls.model_construct(**data, content_hash="0" * 64)
        body = provisional.model_dump(mode="json", exclude={"content_hash"})
        return cls.model_validate({**body, "content_hash": canonical_sha256(body)})

    @classmethod
    def reopen(
        cls, payload: bytes | str | Mapping[str, object]
    ) -> "ReferenceAssetBinding":
        """Reopen a serialized binding and revalidate its exact content hash."""

        if isinstance(payload, Mapping):
            return cls.model_validate(payload)
        return cls.model_validate_json(payload)


class ReferenceSelection(StrictModel):
    need_id: Identifier
    asset_id: Identifier
    subject_view: SubjectView | None = None
    binding: ReferenceAssetBinding | None = None

    @model_serializer(mode="wrap")
    def _serialize(self, handler):
        payload = handler(self)
        if self.subject_view is None:
            payload.pop("subject_view", None)
        if self.binding is None:
            payload.pop("binding", None)
        return payload


class DirectorCoverageBinding(StrictModel):
    """Exact Director coverage evidence this Shot realizes; bytes live in authoring input."""

    coverage_hash: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    unit_id: Identifier


class PreviewApprovalBinding(StrictModel):
    """Exact user approval of the visual preview; bytes live in authoring input."""

    approval_hash: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class IdentityWaiver(StrictModel):
    """Director's explicit choice to generate a visible performer without an identity sheet."""

    character_id: Identifier
    reason: Text


class ReferencePlanningIntent(StrictModel):
    contract_version: Literal["shot-reference-intent/1"] = "shot-reference-intent/1"
    facets: tuple[ShotFacet, ...] = ()
    structure: Literal["continuous", "multi_shot"] = "continuous"
    segment_ids: tuple[Identifier, ...] = ()
    events: tuple[ReferenceEvent, ...] = ()
    anchors: tuple[ReferenceAnchor, ...] = ()
    selections: tuple[ReferenceSelection, ...] = ()
    camera_references: tuple[ShotCameraReference, ...] = ()
    natural_generation: tuple[Text, ...] = ()
    motion_reference_policy: Literal["auto", "required"] = "auto"
    director_coverage: DirectorCoverageBinding | None = None
    preview_approval: PreviewApprovalBinding | None = None
    prop_scale_required: bool = False
    prop_scale_evidence: PropScaleEvidence | None = None
    identity_waivers: tuple[IdentityWaiver, ...] = ()
    asset_state: AssetState | None = None
    asset_interaction: AssetInteraction | None = None
    asset_sound: AssetSound | None = None

    @model_serializer(mode="wrap")
    def _serialize(self, handler):
        payload = handler(self)
        for key in ("asset_state", "asset_interaction", "asset_sound"):
            if getattr(self, key) is None:
                payload.pop(key, None)
        if not self.camera_references:
            payload.pop("camera_references", None)
        if self.motion_reference_policy == "auto":
            payload.pop("motion_reference_policy", None)
        if self.director_coverage is None:
            payload.pop("director_coverage", None)
        if self.preview_approval is None:
            payload.pop("preview_approval", None)
        if self.prop_scale_evidence is None:
            payload.pop("prop_scale_evidence", None)
        if not self.prop_scale_required:
            payload.pop("prop_scale_required", None)
        if not self.identity_waivers:
            payload.pop("identity_waivers", None)
        return payload

    @field_validator("facets")
    @classmethod
    def _facets(cls, value):
        return tuple(sorted(set(value), key=lambda item: item.value))

    @model_validator(mode="after")
    def _structure(self):
        ids = [e.event_id for e in self.events] + [a.anchor_id for a in self.anchors]
        if len(set(ids)) != len(ids) or any(i.startswith("auto:") for i in ids):
            raise ValueError("reference event/anchor IDs must be unique and cannot use auto: prefix")
        if len(set(self.segment_ids)) != len(self.segment_ids):
            raise ValueError("segment IDs must be unique")
        if self.structure == "continuous" and self.segment_ids:
            raise ValueError("continuous Shot cannot declare cut segments")
        if self.structure == "multi_shot" and len(self.segment_ids) < 2:
            raise ValueError("multi-shot generation requires explicit ordered segments")
        if self.camera_references:
            expected = self.segment_ids or (None,)
            if tuple(c.segment_id for c in self.camera_references) != expected:
                raise ValueError("camera references must cover the Shot or each segment exactly once in order")
        seen, last_time, last_segment = set(), -1.0, -1
        phases = {}
        for event in self.events:
            if self.structure == "continuous":
                if event.segment_id is not None or event.kind == "cut":
                    raise ValueError("continuous Shot cannot contain a cut or segment binding")
            else:
                if event.segment_id not in self.segment_ids:
                    raise ValueError("multi-shot event must bind an explicit segment")
                index = self.segment_ids.index(event.segment_id)
                if index < last_segment:
                    raise ValueError("event order contradicts segment order")
                last_segment = index
            phase = {"start": 0, "interior": 1, "end": 2}[event.phase]
            if phase < phases.get(event.segment_id, 0):
                raise ValueError("event phases must follow start/interior/end order")
            phases[event.segment_id] = phase
            if not set(event.after_event_ids).issubset(seen):
                raise ValueError("causal predecessors must precede the event")
            if event.at_seconds is not None:
                if event.at_seconds < last_time:
                    raise ValueError("authored event times contradict event order")
                last_time = event.at_seconds
            seen.add(event.event_id)
        needs = [s.need_id for s in self.selections]
        if len(set(needs)) != len(needs):
            raise ValueError("select at most one exact asset per reference need")
        for selection in self.selections:
            if selection.binding is not None and selection.binding.asset_id != selection.asset_id:
                raise ValueError("reference selection binding asset ID must match selection")
        if self.asset_state:
            order = {event.event_id: i for i, event in enumerate(self.events)}
            indices = [order.get(change.event_id, -1) for change in self.asset_state.changes]
            if -1 in indices or indices != sorted(indices):
                raise ValueError("asset state effects must follow existing shot events in order")
        if self.prop_scale_required:
            if self.prop_scale_evidence is None:
                raise ValueError("prop_scale_required requires prop_scale_evidence")
            if self.prop_scale_evidence.status == "NOT_EVALUATED":
                raise ValueError(
                    "prop_scale_required rejects NOT_EVALUATED prop_scale_evidence"
                )
        self._validate_subjects()
        return self

    def _validate_subjects(self):
        anchors = {a.anchor_id: a for a in self.anchors
                   if a.role in {ReferenceRole.IDENTITY, ReferenceRole.PRODUCT}}
        tracked = {t.anchor_id for c in self.camera_references for t in c.subjects}
        if not tracked.issubset(anchors):
            raise ValueError("tracked subject requires an identity or product anchor")
        descriptions = {}
        for selection in self.selections:
            view = selection.subject_view
            if not view:
                continue
            if view.observation and selection.asset_id != view.observation.asset_id:
                raise ValueError("image observation belongs to another selection")
            root = anchors.get(view.subject_anchor_id)
            anchor = anchors.get(selection.need_id)
            if (view.subject_anchor_id not in tracked or not anchor or not root
                    or (anchor.role, anchor.owner_id) != (root.role, root.owner_id)
                    or (selection.need_id in tracked and selection.need_id != root.anchor_id)):
                raise ValueError("subject view requires a matching tracked subject and image anchor")
            key = (root.anchor_id, view.asset_sha256)
            if descriptions.setdefault(key, set(view.faces)) != set(view.faces):
                raise ValueError("same subject and image bytes have inconsistent face labels")


class ReferenceNeed(StrictModel):
    need_id: Identifier
    role: ReferenceRole
    scope: Literal["persistent", "shot_view", "shot_state", "continuous_motion", "postproduction", "preparation"]
    purpose: Text
    priority: Literal["required", "preferred"]
    mechanism: Literal["review_only", "reference", "first_frame", "last_frame",
                     "reference_video", "exact_time", "composition", "previsualization"]
    event_id: Identifier | None = None
    owner_id: Identifier | None = None
    segment_id: Identifier | None = None
    phase: Literal["start", "interior", "end"] | None = None
    at_seconds: float | None = None
    after_event_ids: tuple[Identifier, ...] = ()


class ShotReferencePlan(StrictModel):
    rule_version: Literal["shot-reference-rules/1", "shot-reference-rules/2"] = "shot-reference-rules/2"
    source_intent_hash: str
    facets: tuple[ShotFacet, ...]
    structure: Literal["continuous", "multi_shot"]
    needs: tuple[ReferenceNeed, ...]
    natural_generation: tuple[str, ...]
    omitted: tuple[str, ...]
    risks: tuple[str, ...]
    alternatives: tuple[str, ...]
    motion_reference_level: Literal["none", "recommended", "previs_priority", "required"] = "none"
    motion_reference_reasons: tuple[str, ...] = ()
    whitebox_decision: Literal["not_needed", "optional_static", "reuse_motion_first"] = "not_needed"
    whitebox_reasons: tuple[str, ...] = ()
    actual_quality: Literal["NOT_EVALUATED"] = "NOT_EVALUATED"

    @property
    def keyframes(self):
        return tuple(n for n in self.needs if n.scope == "shot_state")

    @property
    def image_reference_needed(self):
        return any(n.scope in {"persistent", "shot_view", "shot_state"}
                   and n.mechanism != "review_only" for n in self.needs)
