"""Read-only canonical compiler for the pinned awesome-seedance package.

This adapter projects authored package data into existing AI-VIDEO contracts.
It has no provider, Registry writer, Manifest writer or lifecycle code.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ai_video.production.artifact_contracts import SourceReference
from ai_video.production.hashing import canonical_sha256
from ai_video.production.hashing import verify_artifact_hash
from ai_video.production.models import (
    Character,
    DurationPolicy,
    ProductionBrief,
    Scene,
    Shot,
    Story,
    StoryBeat,
    Storyboard,
    StoryboardBeat,
    VisualStrategy,
)
from ai_video.production.reference_planning_contracts import (
    ReferenceEvent,
    ReferenceAnchor,
    ShotCameraReference,
    ShotFacet,
    ReferenceAssetBinding,
    ReferencePlanningIntent,
    ReferenceSelection,
    ReferenceRole,
)
from ai_video.production._shot_router_contracts import ProviderBoundVideoRequest
from ai_video.production.video_requirement import (
    ActionEndpoint, AmbienceIntent, CameraEndpoint, CameraIntent, ContinuityStateKind,
    GenerationIntent, IdentityContinuity, IdentityPreservation, Pacing,
    SubjectAction, TypedStateReference,
)
from .awesome_seedance_contracts import (
    AwesomeSeedanceCanonicalPlan, AwesomeSeedanceMappingReceipt,
    AwesomeSeedancePackage, AwesomeSeedanceRegistryBinding,
    AwesomeSeedanceSourcePin,
)
from .awesome_seedance_loader import (
    ADAPTER_VERSION, PINNED_COMMIT, PINNED_REPOSITORY,
    AwesomeSeedanceAdapterError, _as_text_tuple, _parse_package, _role,
    _sha256_bytes, _fail, verify_pinned_awesome_seedance_source,
)
from .awesome_seedance_full_repo import verify_full_repository_inventory

def _source_provenance(package: AwesomeSeedancePackage, name: str, content_hash: str) -> tuple[SourceReference, ...]:
    return (
        SourceReference(
            kind="imported",
            reference=f"awesome-seedance:{package.source_pin.commit}:{name}",
            content_hash=content_hash,
        ),
    )


_FACET_ALIASES = {
    "spatial": "spatial_precision",
    "identity": "identity_consistency",
    "product": "product_accuracy",
    "contact": "contact_timing",
    "physics": "continuous_physics",
    "blocking": "multi_subject_blocking",
}


def _seal_artifact(model_type: type, values: Mapping[str, Any]) -> Any:
    provisional = model_type.model_construct(**dict(values), content_hash="0" * 64)
    body = provisional.model_dump(mode="json", exclude={"content_hash"})
    return model_type.model_validate({**body, "content_hash": canonical_sha256(body)})


def _rights_projection(rights: object, stable_id: str) -> tuple[str | None, str]:
    """Preserve rights evidence without minting a clearance verdict."""

    if not isinstance(rights, Mapping):
        return None, "NOT_EVALUATED"
    if "status" in rights and "evidence_status" in rights:
        _fail(f"reference {stable_id} rights cannot specify status aliases together")
    if "record_id" in rights and "rights_record_id" in rights:
        _fail(f"reference {stable_id} rights cannot specify record ID aliases together")
    status_value = rights.get("status", rights.get("evidence_status", "NOT_EVALUATED"))
    if not isinstance(status_value, str) or not status_value.strip():
        _fail(f"reference {stable_id} rights status must be text")
    status = status_value.upper()
    if status not in {"PASS", "MISSING", "NOT_EVALUATED", "CONFLICT"}:
        _fail(f"reference {stable_id} has an unsupported rights evidence status")
    record_id = rights.get("record_id", rights.get("rights_record_id"))
    if status == "PASS" and (not isinstance(record_id, str) or not record_id.strip()):
        _fail(f"reference {stable_id} PASS rights evidence requires record_id")
    if status != "PASS":
        record_id = None
    return record_id, status


def _compile_projection(package: AwesomeSeedancePackage) -> AwesomeSeedanceCanonicalPlan:
    brief_raw = package.brief
    concept = str(brief_raw.get("concept", brief_raw.get("title", "awesome-seedance production")))
    objective = str(brief_raw.get("objective", concept))
    audience = str(brief_raw.get("audience", "unspecified viewer"))
    format_value = str(brief_raw.get("format", brief_raw.get("ratio", "16:9")))
    language = str(brief_raw.get("language", "zh-CN"))
    constraints = _as_text_tuple(brief_raw.get("constraints", ()), "brief constraints")
    brief = _seal_artifact(ProductionBrief, {
        "artifact_id": "brief:awesome-seedance",
        "revision": 1,
        "creation_receipt_id": f"awesome-seedance:{package.package_provenance_sha256}",
        "source_provenance": _source_provenance(package, "brief", package.package_provenance_sha256),
        "title": str(brief_raw.get("title", concept)), "objective": objective,
        "audience": audience, "format": format_value, "language": language,
        "constraints": constraints,
    })
    beats = tuple(StoryBeat(beat_id=shot.storyboard_beat_id, summary=shot.action) for shot in package.shots)
    story = _seal_artifact(Story, {
        "artifact_id": "story:awesome-seedance", "revision": 1,
        "creation_receipt_id": f"awesome-seedance:{package.package_provenance_sha256}",
        "source_provenance": _source_provenance(package, "story", package.package_provenance_sha256),
        "language": language, "logline": concept, "synopsis": objective, "beats": beats,
        "source_references": tuple(ref.source for ref in package.references),
    })

    characters_raw = brief_raw.get("characters")
    if characters_raw is None:
        characters_raw = ({"character_id": "character-1", "name": str(brief_raw.get("subject", "subject")),
                           "identity": str(brief_raw.get("subject", "subject")),
                           "appearance_bible": str(brief_raw.get("look", "as authored")),
                           "reference_asset_ids": tuple(ref.stable_id for ref in package.references if _role(ref.role) is ReferenceRole.IDENTITY)},)
    if not isinstance(characters_raw, Sequence) or isinstance(characters_raw, (str, bytes)):
        _fail("brief.characters must be an ordered list")
    characters = []
    character_ids = set()
    for item in characters_raw:
        if not isinstance(item, Mapping):
            _fail("each character must be an object")
        character_id = str(item.get("character_id", item.get("id", "")))
        if not character_id or character_id in character_ids:
            _fail("character IDs must be unique and non-empty")
        character_ids.add(character_id)
        characters.append(_seal_artifact(Character, {
            "artifact_id": f"character:{character_id}", "revision": 1,
            "creation_receipt_id": f"awesome-seedance:{package.package_provenance_sha256}",
            "source_provenance": _source_provenance(package, f"character:{character_id}", package.package_provenance_sha256),
            "character_id": character_id, "name": str(item.get("name", character_id)),
            "identity": str(item.get("identity", item.get("name", character_id))),
            "appearance_bible": str(item.get("appearance_bible", item.get("appearance", brief_raw.get("look", "as authored")))),
            "wardrobe": _as_text_tuple(item.get("wardrobe", ()), f"character {character_id} wardrobe"),
            "reference_asset_ids": _as_text_tuple(item.get("reference_asset_ids", ()), f"character {character_id} reference_asset_ids"),
            "allowed_variations": _as_text_tuple(item.get("allowed_variations", ()), f"character {character_id} allowed_variations"),
        }))

    scenes_raw = brief_raw.get("scenes")
    if scenes_raw is None:
        scenes_raw = ({"scene_id": "scene-1", "location": str(brief_raw.get("location", brief_raw.get("look", "authored location"))),
                       "time": str(brief_raw.get("time", "as authored")), "mood": str(brief_raw.get("mood", brief_raw.get("look", "as authored")))},)
    if not isinstance(scenes_raw, Sequence) or isinstance(scenes_raw, (str, bytes)):
        _fail("brief.scenes must be an ordered list")
    scenes = []
    scene_ids = set()
    for item in scenes_raw:
        if not isinstance(item, Mapping):
            _fail("each scene must be an object")
        scene_id = str(item.get("scene_id", item.get("id", "")))
        if not scene_id or scene_id in scene_ids:
            _fail("scene IDs must be unique and non-empty")
        scene_ids.add(scene_id)
        scenes.append(_seal_artifact(Scene, {
            "artifact_id": f"scene:{scene_id}", "revision": 1,
            "creation_receipt_id": f"awesome-seedance:{package.package_provenance_sha256}",
            "source_provenance": _source_provenance(package, f"scene:{scene_id}", package.package_provenance_sha256),
            "scene_id": scene_id, "location": str(item.get("location", scene_id)),
            "time": str(item.get("time", "as authored")), "mood": str(item.get("mood", "as authored")),
            "participant_ids": _as_text_tuple(item.get("participant_ids", ()), f"scene {scene_id} participant_ids"),
            "continuity_constraints": _as_text_tuple(item.get("continuity_constraints", ()), f"scene {scene_id} continuity_constraints"),
            "visual_reference_asset_ids": _as_text_tuple(item.get("visual_reference_asset_ids", ()), f"scene {scene_id} visual_reference_asset_ids"),
        }))
    reference_ids = {
        identifier
        for ref in package.references
        for identifier in (ref.stable_id, ref.registry_asset_id or ref.stable_id)
    }
    for character in characters:
        unknown = set(character.reference_asset_ids) - reference_ids
        if unknown:
            _fail(f"character {character.character_id} references unknown assets: {', '.join(sorted(unknown))}")
    for scene in scenes:
        if set(scene.participant_ids) - character_ids:
            _fail(f"scene {scene.scene_id} references unknown participants")
        if set(scene.visual_reference_asset_ids) - reference_ids:
            _fail(f"scene {scene.scene_id} references unknown visual assets")
    if any(shot.scene_id not in scene_ids for shot in package.shots):
        _fail("shot references an unknown scene")
    if len(character_ids) > 1:
        missing_scope = [shot.shot_id for shot in package.shots if not shot.character_ids]
        if missing_scope:
            _fail(f"multi-character package requires shot character_ids: {', '.join(missing_scope)}")
    for shot in package.shots:
        if set(shot.character_ids) - character_ids:
            _fail(f"shot {shot.shot_id} references unknown characters")

    storyboard_beats = tuple(
        StoryboardBeat(beat_id=shot.storyboard_beat_id, scene_id=shot.scene_id,
                       shot_ids=(shot.shot_id,), narrative_intent=shot.action)
        for shot in package.shots
    )
    storyboard = _seal_artifact(Storyboard, {
        "artifact_id": "storyboard:awesome-seedance", "revision": 1,
        "creation_receipt_id": f"awesome-seedance:{package.package_provenance_sha256}",
        "source_provenance": _source_provenance(package, "storyboard", package.package_provenance_sha256),
        "beats": storyboard_beats,
    })
    ref_by_id = {ref.stable_id: ref for ref in package.references}
    planning: dict[str, ReferencePlanningIntent] = {}
    generation_intents: dict[str, GenerationIntent] = {}
    canonical_shots = []
    registry_bindings = []
    shot_hashes: dict[str, str] = {}
    prompt_hashes = {shot.shot_id: _sha256_bytes(shot.prompt.encode("utf-8")) for shot in package.shots}
    all_bindings: dict[str, AwesomeSeedanceRegistryBinding] = {}
    for ref in package.references:
        all_bindings[ref.stable_id] = AwesomeSeedanceRegistryBinding(
            stable_id=ref.stable_id, registry_asset_id=ref.registry_asset_id or ref.stable_id,
            source=ref.source, rights=ref.rights, role=ref.role,
            controls=ref.controls, must_not_control=ref.must_not_control,
            ordered_position=ref.position, artifact_path=ref.path,
            exact_bytes_sha256=ref.sha256, size_bytes=ref.size_bytes,
        )
    registry_bindings = list(all_bindings.values())
    for shot in package.shots:
        selections = []
        for ref_id in shot.reference_ids:
            ref = ref_by_id[ref_id]
            canonical_role = _role(ref.role)
            rights_record_id, rights_status = _rights_projection(ref.rights, ref.stable_id)
            binding = ReferenceAssetBinding.create(
                asset_id=ref.registry_asset_id or ref.stable_id, asset_sha256=ref.sha256, role=canonical_role,
                source_path=str(ref.path), source_sha=ref.sha256, allowed_properties=ref.controls,
                forbidden_properties=ref.must_not_control, transfers=ref.controls,
                must_not_transfer=ref.must_not_control, native_role=ref.role,
                rights_record_id=rights_record_id, rights_evidence_status=rights_status,
            )
            selections.append(ReferenceSelection(need_id=f"{shot.shot_id}:reference:{ref_id}", asset_id=ref.registry_asset_id or ref.stable_id, binding=binding))
            structure = "multi_shot" if len(package.shots) > 1 else "continuous"
            planning[shot.shot_id] = ReferencePlanningIntent(
            facets=tuple(ShotFacet(_FACET_ALIASES.get(item, item)) for item in shot.facets),
                structure=structure,
                segment_ids=tuple(item.shot_id for item in package.shots) if structure == "multi_shot" else (),
            events=tuple(ReferenceEvent.model_validate(item) for item in shot.events),
            anchors=tuple(ReferenceAnchor.model_validate(item) for item in shot.anchors),
            selections=tuple(selections), provider_marker_order=shot.provider_reference_ids,
            camera_references=tuple(ShotCameraReference.model_validate(item) for item in shot.camera_references),
            natural_generation=shot.natural_generation,
            motion_reference_policy=shot.motion_reference_policy,
        )
        generation_intents[shot.shot_id] = GenerationIntent(
            reference_planning=planning[shot.shot_id],
            open_state=TypedStateReference(
                kind=ContinuityStateKind.TYPED_TEXT, state_text=shot.entry_state
            ),
            close_state=TypedStateReference(
                kind=ContinuityStateKind.TYPED_TEXT, state_text=shot.exit_state
            ),
            identity_continuity=IdentityContinuity(
                character_ids=shot.character_ids or tuple(character.character_id for character in characters),
                preservation=IdentityPreservation.EXACT,
            ),
            subject_action=SubjectAction(
                start_state=shot.entry_state,
                progression=shot.action,
                endpoint=ActionEndpoint(state_text=shot.exit_state),
            ),
            pacing=Pacing(shot_duration_seconds=shot.duration_seconds()),
            camera_intent=CameraIntent(
                movement=shot.camera, framing_intent=shot.camera
            ),
            camera_endpoint=CameraEndpoint(
                start_framing=shot.camera, end_framing=shot.camera
            ),
            ambience_intent=(
                AmbienceIntent(environment_bed="none", explicitly_silent=True)
                if shot.audio.strip().lower() == "silent"
                else AmbienceIntent(environment_bed=shot.audio)
            ),
        )
        # AssetRoleRequirement is an ingestion-facing model and requires provider
        # asset types.  Keep the authoring Shot free of guessed Registry types.
        canonical_shot = _seal_artifact(Shot, {
            "artifact_id": f"shot:{shot.shot_id}", "revision": 1,
            "creation_receipt_id": f"awesome-seedance:{package.package_provenance_sha256}",
            "source_provenance": _source_provenance(package, f"shot:{shot.shot_id}", prompt_hashes[shot.shot_id]),
            "shot_id": shot.shot_id, "scene_id": shot.scene_id,
            "storyboard_beat_id": shot.storyboard_beat_id, "intent": shot.prompt,
            "dialogue": shot.dialogue, "narration": shot.narration,
            "duration_policy": DurationPolicy(mode="fixed", seconds=shot.duration_seconds()),
            "character_ids": shot.character_ids or tuple(character.character_id for character in characters),
            "continuity_constraints": (f"entry:{shot.entry_state}", f"exit:{shot.exit_state}"),
            "visual_strategy": VisualStrategy.GENERATED_VIDEO,
            "required_asset_roles": (),
        })
        canonical_override = brief_raw.get("canonical_shot")
        if isinstance(canonical_override, Mapping) and canonical_override.get("shot_id") == shot.shot_id:
            try:
                reopened = Shot.model_validate(canonical_override)
            except Exception as exc:
                _fail(f"canonical_shot override is invalid: {exc}")
            if reopened.intent != shot.prompt or not verify_artifact_hash(reopened):
                _fail("canonical_shot override does not preserve the authored prompt or sealed hash")
            canonical_shot = reopened
        canonical_shots.append(canonical_shot)
        shot_hashes[shot.shot_id] = canonical_shot.content_hash
    receipt = AwesomeSeedanceMappingReceipt(
        adapter_version=ADAPTER_VERSION, upstream_repository=package.source_pin.repository,
        upstream_commit=package.source_pin.commit, source_manifest_sha256=package.source_pin.source_manifest_sha256,
        package_provenance_sha256=package.package_provenance_sha256, input_file_hashes=package.input_file_hashes,
        shot_ids=tuple(shot.shot_id for shot in package.shots), shot_content_hashes=shot_hashes,
        registry_asset_hashes={(ref.registry_asset_id or ref.stable_id): ref.sha256 for ref in package.references},
        marker_to_registry_asset_id={ref.stable_id: (ref.registry_asset_id or ref.stable_id) for ref in package.references},
        ordered_reference_mapping={shot.shot_id: shot.reference_ids for shot in package.shots},
        provider_reference_mapping={shot.shot_id: shot.provider_reference_ids for shot in package.shots},
        provider_registry_order={
            shot.shot_id: tuple(
                next(ref.registry_asset_id or ref.stable_id for ref in package.references if ref.stable_id == marker)
                for marker in shot.provider_reference_ids
            )
            for shot in package.shots
        },
        authored_prompt_hashes=prompt_hashes,
    )
    return AwesomeSeedanceCanonicalPlan(
        package=package, brief=brief, story=story, characters=tuple(characters), scenes=tuple(scenes),
        storyboard=storyboard, shots=tuple(canonical_shots), generation_intents=generation_intents,
        reference_planning=planning,
        registry_bindings=tuple(registry_bindings), deliverables=package.deliverables,
        qa_intent=package.qa_intent, mapping_receipt=receipt,
        master_reference_prompt=package.master_reference_prompt,
        storyboard_prompt=package.storyboard_prompt,
        control_structure=package.control_structure,
        extension_plan=package.extension_plan,
        segment_handoff=package.segment_handoff,
        provider_capabilities=package.provider_capabilities,
    )


def compile_awesome_seedance_package(
    package_root: str | Path,
    *,
    source_root: str | Path | None = None,
) -> AwesomeSeedanceCanonicalPlan:
    """Compile a package without touching canonical state or making a provider call."""

    root = Path(package_root)
    source = Path(source_root) if source_root is not None else None
    source_pin = verify_pinned_awesome_seedance_source(source)
    package = _parse_package(root, source_pin)
    return _compile_projection(package)


def attach_provider_bound_request(
    plan: AwesomeSeedanceCanonicalPlan,
    request: ProviderBoundVideoRequest,
) -> AwesomeSeedanceCanonicalPlan:
    """Attach a request already produced by Shot Router, with exact identity checks."""

    if not isinstance(request, ProviderBoundVideoRequest):
        _fail("provider binding requires a ProviderBoundVideoRequest from Shot Router")
    matching = next((shot for shot in plan.shots if shot.shot_id == request.target_shot_id), None)
    if matching is None:
        _fail("ProviderBoundVideoRequest target Shot is absent from the adapter plan")
    if request.provider_name != "jimeng":
        _fail("awesome-seedance canonical route requires the Jimeng Provider")
    if request.target_shot_revision != matching.revision:
        _fail("ProviderBoundVideoRequest Shot revision does not match adapter output")
    if request.target_shot_content_hash != matching.content_hash:
        _fail("ProviderBoundVideoRequest Shot content hash does not match adapter output")
    package_shot = next(shot for shot in plan.package.shots if shot.shot_id == request.target_shot_id)
    marker_to_registry = {
        ref.stable_id: (ref.registry_asset_id or ref.stable_id)
        for ref in plan.package.references
    }
    expected_provider_ids = tuple(marker_to_registry[marker] for marker in package_shot.provider_reference_ids)
    expected_reference_hashes = {
        (ref.registry_asset_id or ref.stable_id): ref.sha256
        for ref in plan.package.references
        if ref.stable_id in package_shot.reference_ids
    }
    request_assets = tuple(getattr(request, "input_assets", ()))
    request_asset_ids = tuple(asset.asset_id for asset in request_assets)
    if set(request_asset_ids) != set(expected_provider_ids):
        _fail("ProviderBoundVideoRequest reference set does not match authored plan")
    for asset in request_assets:
        if asset.asset_id not in expected_reference_hashes or asset.asset_sha256 != expected_reference_hashes[asset.asset_id]:
            _fail(f"ProviderBoundVideoRequest reference hash drift for {asset.asset_id}")
    request_hashes = dict(plan.mapping_receipt.provider_bound_request_hashes)
    request_hashes[request.target_shot_id] = request.provider_bound_request_hash
    receipt_data = plan.mapping_receipt.model_dump(mode="python")
    receipt_data["provider_bound_request_hash"] = request.provider_bound_request_hash
    receipt_data["provider_bound_request_hashes"] = request_hashes
    receipt = AwesomeSeedanceMappingReceipt.model_validate(receipt_data)
    bound_requests = dict(plan.provider_bound_video_requests)
    bound_requests[request.target_shot_id] = request
    # ProviderBoundVideoRequest has already been sealed by Shot Router. The
    # receipt is revalidated above. Update only these fields so nested canonical
    # models remain typed and immutable across multiple Shot attachments.
    return plan.model_copy(update={
        "provider_bound_video_request": request,
        "provider_bound_video_requests": bound_requests,
        "mapping_receipt": receipt,
    })


def resolve_with_shot_router(
    plan: AwesomeSeedanceCanonicalPlan,
    *,
    shot_id: str,
    shot_router: Any,
    **router_arguments: Any,
) -> AwesomeSeedanceCanonicalPlan:
    """Bridge a compiled Shot into the existing Shot Router only.

    The caller supplies the already prepared canonical projection/context,
    policy, lifecycle and input arguments.  This function never constructs a
    provider request itself and refuses a blocked routing result.
    """

    if shot_id not in plan.reference_planning:
        _fail(f"Shot {shot_id} is absent from the adapter plan")
    if plan.extension_plan is not None:
        _fail("awesome-seedance extension_plan is not expressible by the selected Jimeng CLI profile")
    if plan.segment_handoff is not None:
        _fail("awesome-seedance segment_handoff is not expressible by the selected Jimeng CLI profile")
    result = shot_router.resolve_requirement(**router_arguments)
    request = getattr(result, "provider_bound_request", None)
    if request is None:
        _fail("Shot Router did not return a ProviderBoundVideoRequest")
    if request.target_shot_id != shot_id:
        _fail("Shot Router returned a request for a different Shot")
    return attach_provider_bound_request(plan, request)


class AwesomeSeedanceCanonicalAdapter:
    """Stable object-oriented entry point used by open-video routing."""

    def __init__(self, *, source_root: str | Path | None = None,
                 full_repo_root: str | Path | None = None) -> None:
        self.source_root = Path(source_root) if source_root is not None else None
        self.full_repo_root = Path(full_repo_root) if full_repo_root is not None else None

    def verify_source(self) -> AwesomeSeedanceSourcePin:
        return verify_pinned_awesome_seedance_source(self.source_root)

    def verify_full_repository(self):
        """Verify the optional full pinned mirror without changing canonical state."""
        root = self.full_repo_root
        if root is None:
            root = Path(__file__).resolve().parents[3] / "third_party/awesome-seedance" / PINNED_COMMIT
        return verify_full_repository_inventory(
            root, root.parent / f"FULL_INVENTORY-{PINNED_COMMIT}.json"
        )

    def compile(self, package_root: str | Path) -> AwesomeSeedanceCanonicalPlan:
        return compile_awesome_seedance_package(package_root, source_root=self.source_root)


load_awesome_seedance_package = compile_awesome_seedance_package


__all__ = [
    "ADAPTER_VERSION",
    "AwesomeSeedanceAdapterError",
    "AwesomeSeedanceCanonicalAdapter",
    "PINNED_COMMIT",
    "PINNED_REPOSITORY",
    "attach_provider_bound_request",
    "compile_awesome_seedance_package",
    "load_awesome_seedance_package",
    "resolve_with_shot_router",
    "verify_pinned_awesome_seedance_source",
]
