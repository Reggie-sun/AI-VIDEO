"""Immutable reference publication, explicit Shot selections and image lineage.

All inputs come from the selected Registry and authoring evidence. No cache,
latest-version lookup, filesystem discovery, media admission or writes.
"""
from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Mapping
from datetime import datetime
from graphlib import CycleError, TopologicalSorter
import hashlib
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, TypeAdapter, ValidationInfo, field_validator, model_validator

from ai_video.production.artifact_contracts import SourceReference, StrictModel
from ai_video.production.authoring_input import (
    PREFIX, authoring_input_payload, authoring_input_reference, reopen_authoring_input, reopen_canvas_direction,
)
from ai_video.production.hashing import canonical_sha256, seal_artifact, verify_artifact_hash
from ai_video.production.models import AssetType
from ai_video.production.paths import _read_regular_file_nofollow
from ai_video.production.registry import registry_semantic_sha256


_Text = Annotated[str, Field(strict=True, min_length=1, pattern=r"^\S(?:.*\S)?$")]
_Digest = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{64}$")]
_Version = Annotated[int, Field(strict=True, ge=1)]
_HASH = TypeAdapter(_Digest)
_SEAL = object()


class _Sealed(StrictModel):
    content_hash: _Digest

    @classmethod
    def create(cls, **fields):
        if "content_hash" in fields:
            raise ValueError("reference record digest is computed at creation")
        return cls.model_validate(dict(fields, content_hash="0" * 64), context=_SEAL)

    @model_validator(mode="after")
    def _verify(self, info: ValidationInfo):
        if info.context is _SEAL:
            return seal_artifact(self)
        if not verify_artifact_hash(self):
            raise ValueError("reference record digest mismatch")
        return self


class _Image(StrictModel):
    asset_id: _Text
    sha256: _Digest


class _Member(_Image):
    form: _Text
    view: _Text


class _Entry(StrictModel):
    series_id: _Text
    entry_id: _Text
    version: _Version

    @property
    def key(self):
        return self.series_id, self.entry_id, self.version


class _Origin(StrictModel):
    project_id: _Text
    project_hash: _Digest
    edition_hash: _Digest
    asset_ids: tuple[_Text, ...] = Field(min_length=1)


class ReferenceEdition(_Entry, _Sealed):
    record: Literal["edition"] = "edition"
    kind: Literal["character", "scene", "style"]
    members: tuple[_Member, ...] = Field(min_length=1)
    source: _Text
    published_by: _Text
    published_at: AwareDatetime
    imported_from: tuple[_Origin, ...] = ()

    @field_validator("published_at", mode="before")
    @classmethod
    def _iso_time(cls, value):
        if not isinstance(value, datetime) and (not isinstance(value, str) or "T" not in value):
            raise ValueError("edition publication needs a timezone-aware ISO timestamp")
        return value

    @model_validator(mode="after")
    def _unique(self):
        if (len({(m.form, m.view) for m in self.members}) != len(self.members)
                or len({m.asset_id for m in self.members}) != len(self.members)
                or len({m.sha256 for m in self.members}) != len(self.members)):
            raise ValueError("each edition view requires a unique label and independent image")
        # An imported edition retains every origin, even after local ID remapping.
        for index, origin in enumerate(self.imported_from):
            if len(set(origin.asset_ids)) != len(self.members) or len(origin.asset_ids) != len(self.members):
                raise ValueError("edition origin requires one source ID per selected image")
            original = self.model_copy(update={
                "members": tuple(m.model_copy(update={"asset_id": aid})
                                 for m, aid in zip(self.members, origin.asset_ids, strict=True)),
                "imported_from": self.imported_from[:index], "content_hash": origin.edition_hash,
            })
            if not verify_artifact_hash(original):
                raise ValueError("imported edition differs from the selected original")
        return self


class _Selection(_Entry):
    edition_hash: _Digest
    form: _Text
    view: _Text
    purpose: _Text


class ReferenceChoice(_Selection, _Image, _Sealed):
    record: Literal["choice"] = "choice"
    shot_id: _Text
    revision: _Version


class _Parent(_Image):
    purpose: _Text


class ReferenceDerivation(_Sealed):
    record: Literal["derivation"] = "derivation"
    child: _Image
    parents: tuple[_Parent, ...] = Field(min_length=1)
    evidence: SourceReference

    @model_validator(mode="after")
    def _direct_sources(self):
        parents = {p.sha256 for p in self.parents}
        if (self.child.sha256 in parents or len(parents) != len(self.parents)
                or self.child.asset_id in {p.asset_id for p in self.parents}):
            raise ValueError("derived image cannot repeat a parent or refer to itself")
        # An arbitrary sealed authoring input proves nothing about this operation.
        # Registry validation separately binds each ID to these exact image bytes.
        step = {"step": self.child.asset_id, "inputs": [[p.asset_id, p.purpose] for p in self.parents]}
        if self.evidence != authoring_input_reference(step):
            raise ValueError("preparation step must bind the child and ordered parent images and purposes")
        return self


_CHOICE = TypeAdapter(ReferenceChoice)
_CATALOG = TypeAdapter(Annotated[ReferenceEdition | ReferenceDerivation, Field(discriminator="record")])
_RECORD = TypeAdapter(Annotated[
    ReferenceEdition | ReferenceDerivation | ReferenceChoice, Field(discriminator="record")])


def _input_reference(digest):
    _HASH.validate_python(digest)
    return SourceReference(kind="user_input", reference=f"{PREFIX}{digest}.json", content_hash=digest)


def _parse(value, adapter):
    # Validate the serialized shape even for model_copy(update=...) instances.
    data = value.model_dump(mode="json") if isinstance(value, _Sealed) else value
    return adapter.validate_python(data)


def _sequence(items):
    if not isinstance(items, (tuple, list)):
        raise ValueError("reference records must be an ordered list")
    return items


def _images(registry):
    if (registry is None or registry.revision_id != registry.content_hash
            or registry_semantic_sha256(registry) != registry.content_hash):
        raise ValueError("reference editions need the selected verified Registry")
    assets = {item.asset_id: item for item in registry.assets}
    if len(assets) != len(registry.assets):
        raise ValueError("duplicate Registry asset ID")
    return {key: value for key, value in assets.items()
            if value.asset_type is AssetType.IMAGE and value.mime_type.startswith("image/")
            and value.size_bytes > 0}


def validate_reference_editions(records, registry, *, previous=()):
    """Check the entire ordered history, including unselected members and edges."""
    parsed = tuple(_parse(record, _CATALOG) for record in _sequence(records))
    old = tuple(_parse(record, _CATALOG) for record in _sequence(previous))
    if parsed[:len(old)] != old:
        raise ValueError("reference editions and derivations are append-only")
    if not parsed:
        return ()
    images = _images(registry)
    published, kinds, children = set(), {}, set()
    graph = TopologicalSorter()
    for record in parsed:
        if isinstance(record, ReferenceEdition):
            if record.key in published or kinds.setdefault(record.key[:2], record.kind) != record.kind:
                raise ValueError("edition identity already published or entry type changed")
            published.add(record.key)
            inputs = record.members
        else:
            if record.child.sha256 in children:
                raise ValueError("derived image already has a recorded step")
            children.add(record.child.sha256)
            graph.add(record.child.sha256, *(p.sha256 for p in record.parents))
            inputs = (record.child, *record.parents)
        for image in inputs:
            if image.asset_id not in images or images[image.asset_id].sha256 != image.sha256:
                raise ValueError(f"missing or changed registered image {image.asset_id}")
    try:
        graph.prepare()
    except CycleError:
        raise ValueError("reference derivation cycle") from None
    return parsed


def _published(records):
    published = {}
    for record in records:
        if isinstance(record, ReferenceEdition):
            if record.key in published or not verify_artifact_hash(record):
                raise ValueError("duplicate or changed published edition")
            published[record.key] = record
    return published


def _member(selection, published):
    edition = published.get(selection.key)
    if edition is None or edition.content_hash != selection.edition_hash:
        raise ValueError(f"missing or changed reference edition {selection.key}")
    for member in edition.members:
        if (member.form, member.view) == (selection.form, selection.view):
            return member
    raise ValueError(f"missing {selection.form}/{selection.view} for edition {selection.key}")


def resolve_reference_choices(choices, editions, *, shot_id, revision):
    """Bind a row to exact published members. Never substitute another view."""
    published = _published(editions)
    result, versions, seen = [], {}, set()
    for item in _sequence(choices):
        selection = _Selection.model_validate(item)
        member = _member(selection, published)
        duty = (selection.series_id, selection.entry_id, selection.purpose)
        if selection in seen or versions.setdefault(duty, selection.version) != selection.version:
            raise ValueError("duplicate choice or conflicting versions for one entry and purpose")
        seen.add(selection)
        result.append(ReferenceChoice.create(**selection.model_dump(), shot_id=shot_id,
            revision=revision, asset_id=member.asset_id, sha256=member.sha256))
    return tuple(result)


def _relatives(records, roots, direction):
    if direction not in {"ancestors", "descendants"}:
        raise ValueError("choose ancestors or descendants")
    edges = defaultdict(list)
    for record in records:
        if isinstance(record, ReferenceDerivation):
            for parent in record.parents:
                a, b = record.child.asset_id, parent.asset_id
                if direction == "descendants":
                    a, b = b, a
                edges[a].append(b)
    seen, pending, result = set(roots), deque(roots), []
    while pending:
        for asset_id in edges[pending.popleft()]:
            if asset_id not in seen:
                seen.add(asset_id)
                result.append(asset_id)
                pending.append(asset_id)
    return tuple(result)


def reference_relatives(records, asset_id, *, direction="ancestors"):
    """Breadth-first, direct links first. Unrecorded origin stays unknown."""
    return _relatives(records, (asset_id,), direction)


def reference_usage(records, choices, *, asset_id=None, series_id=None, entry_id=None,
                    version=None, purpose=None, include_derived=True):
    """Return direct or downstream selections, never treating lineage as identity proof."""
    published = _published(records)
    if version is not None and (type(version) is not int or version < 1):
        raise ValueError("reference edition version must be a positive integer")
    if asset_id is not None:
        if any(v is not None for v in (series_id, entry_id, version)):
            raise ValueError("select either an asset or a published entry")
        keys, roots = set(), (asset_id,)
    else:
        if not series_id or not entry_id:
            raise ValueError("entry lookup needs both series_id and entry_id")
        keys = {key for key in published if key[:2] == (series_id, entry_id)
                and (version is None or version == key[2])}
        roots = tuple(m.asset_id for r in published.values() if r.key in keys for m in r.members)
    linked = set(_relatives(records, roots, "descendants")) if include_derived else set()
    result = []
    for value in choices:
        choice = _parse(value, _CHOICE)
        member = _member(choice, published)
        if (choice.asset_id, choice.sha256) != (member.asset_id, member.sha256):
            raise ValueError("selected asset differs from the pinned edition member")
        if ((choice.key in keys or choice.asset_id == asset_id or choice.asset_id in linked)
                and (purpose is None or choice.purpose == purpose)):
            result.append(choice)
    return tuple(result)


def reference_record_input(record):
    """Prepare immutable evidence for the existing project authoring writer."""
    from ai_video.production.state_commit import PreparedArtifact

    value = _parse(record, _RECORD).model_dump(mode="json")
    reference = authoring_input_reference(value)
    payload = authoring_input_payload(value)
    return reference, PreparedArtifact(Path(reference.reference), payload, hashlib.sha256(payload).hexdigest())


def _project_input(project, content_hash):
    reference = _input_reference(content_hash)
    if reference not in project.project.source_provenance:
        raise ValueError("reference input is not bound by this project")
    return reopen_authoring_input(project.root, reference)


def reopen_reference_record(project, content_hash):
    """Also validate the record's own seal. Authoring input excludes top-level content_hash."""
    record = _parse(_project_input(project, content_hash), _RECORD)
    if record.content_hash != content_hash:
        raise ValueError("reference record disagrees with the selected digest")
    if isinstance(record, ReferenceDerivation):
        validate_reference_editions([record], project.registry)
        _project_input(project, record.evidence.content_hash)
    return record


def import_reference_edition(*, source_project, edition_hash, target_registry, asset_ids):
    """Verify a published source and explicitly mapped, independently admitted target images."""
    original = reopen_reference_record(source_project, edition_hash)
    if not isinstance(original, ReferenceEdition):
        raise ValueError("only published editions can be imported")
    source = reopen_canvas_direction(source_project)
    published = validate_reference_editions(source["direction"].get("reference_editions", ()),
                                            source_project.registry)
    if original not in published:
        raise ValueError("edition not explicitly published by the selected source project")
    if not isinstance(asset_ids, Mapping) or set(asset_ids) != {m.asset_id for m in original.members}:
        raise ValueError("explicit import must map every selected image exactly once")
    originals, targets = _images(source_project.registry), _images(target_registry)
    members = []
    for member in original.members:
        before, after = originals[member.asset_id], targets.get(asset_ids[member.asset_id])
        raw = _read_regular_file_nofollow(source_project.root / before.artifact_path,
                                         contained_by=source_project.root / "assets")
        if (after is None or raw.file_sha256 != member.sha256 or raw.size_bytes != before.size_bytes
                or (after.sha256, after.size_bytes, after.mime_type, after.width, after.height)
                != (before.sha256, before.size_bytes, before.mime_type, before.width, before.height)):
            raise ValueError(f"source or imported image changed for {member.asset_id}")
        members.append(member.model_copy(update={"asset_id": after.asset_id}))
    origin = _Origin(project_id=source_project.project.project_id, project_hash=source_project.project.content_hash,
                     edition_hash=edition_hash, asset_ids=tuple(m.asset_id for m in original.members))
    return ReferenceEdition.create(**original.model_dump(exclude={"members", "imported_from", "content_hash"}),
                                   members=members, imported_from=(*original.imported_from, origin))


CHOICES = "canvas-reference-choices/1"


def choice_hash(choices):
    return canonical_sha256({"choices": choices})


def selected_views(row, records, revision, *, unlinked=None):
    shot = row["shot"]
    resolved = resolve_reference_choices(row.get("reference_choices", []), records,
                                          shot_id=shot["shot_id"], revision=revision)
    by_hash = {r.content_hash: r for r in records}
    references = row.get("generation", {}).get("references", ())
    identity_owners = {}
    for choice in resolved:
        edition = by_hash[choice.edition_hash]
        if edition.kind == "character" and edition.entry_id not in shot.get("character_ids", ()):
            raise ValueError("chosen character edition does not belong to the Shot")
        if edition.kind == "character" and identity_owners.setdefault(choice.sha256, edition.entry_id) != edition.entry_id:
            raise ValueError("independent characters cannot share a selected identity image")
        if edition.kind == "scene" and edition.entry_id != shot["scene_id"]:
            raise ValueError("chosen scene edition does not belong to the Shot")
        if references and not any(r["asset_id"] == choice.asset_id or choice.asset_id in
                reference_relatives(records, r["asset_id"], direction="ancestors") for r in references):
            if unlinked is None:
                raise ValueError("selected view is neither a direct input nor a documented preparation source")
            unlinked.append(choice.asset_id)
    return resolved


def reference_index(project):
    """Rebuild both directions from the exact selected project. No mutable lookup cache."""

    direction = reopen_canvas_direction(project)["direction"]
    records = validate_reference_editions(direction.get("reference_editions", []), project.registry)
    shots = {s.shot_id: s for s in project.shots}
    choices = []
    for row in direction["shots"]:
        if not row.get("reference_choices"):
            continue
        shot = shots.get(row["shot"]["shot_id"])
        if shot is None or not any(s.reference == CHOICES and s.content_hash == choice_hash(row["reference_choices"])
                                   for s in shot.source_provenance):
            raise ValueError("reference choices differ from the selected Shot")
        choices.extend(selected_views(row, records, shot.revision))
    for record in (*records, *choices):
        if reopen_reference_record(project, record.content_hash) != record:
            raise ValueError("reference record was not sealed by the selected project")
    return records, tuple(choices)


def verify_selected_inputs(project, requirement, request):
    """Bind the chosen views to exact compiled inputs or to their evidenced ancestors."""
    shot = getattr(requirement, "target_shot", None)
    if not any(s.reference == CHOICES for s in getattr(shot, "source_provenance", ())):
        return
    records, choices = reference_index(project)
    selected = [c for c in choices if c.shot_id == shot.shot_id and c.revision == shot.revision]
    if not selected or shot not in project.shots:
        raise ValueError("unresolved selection for current Shot revision")
    entries = _published(records)
    images = {b.asset_id: b.asset_sha256 for b in request.image_bindings}
    parents = {p for key in images for p in reference_relatives(records, key)}
    for c in selected:
        if c.asset_id not in images:
            if c.asset_id not in parents:
                raise ValueError("selected view does not contribute to the compiled request")
            continue
        if images[c.asset_id] != c.sha256:
            raise ValueError("compiled input differs from the selected edition")
        edition = entries[c.key]
        semantic_role = {"character": "identity", "scene": "scene"}.get(edition.kind)
        if semantic_role and not any(e.asset_id == c.asset_id and e.asset_sha256 == c.sha256
                and e.canonical_owner_id == c.entry_id and e.role.value == semantic_role
                for e in requirement.asset_evidence):
            raise ValueError("selected edition and compiled reference owner differ")
