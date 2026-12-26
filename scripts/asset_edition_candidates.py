"""Read original images from the exact editions selected for a Shot."""

from collections import defaultdict
from pathlib import Path

from ai_video.canvas_reference_editions import reference_original
from ai_video.production.project import load_production_project
from ai_video.production.reference_editions import ReferenceEdition, reference_index
from ai_video.production.reference_planning_contracts import ReferenceRole
from ai_video.production.video_requirement import GenerationIntent


def _owners(project, editions):
    """Catch conflicting owners even for unselected images and aliases."""
    digests = {asset.asset_id: asset.sha256 for asset in project.registry.assets}
    owners = defaultdict(set)
    for character in project.characters:
        for key in character.reference_asset_ids:
            owners[digests[key]].add(("character", character.character_id))
    for scene in project.scenes:
        for key in scene.visual_reference_asset_ids:
            owners[digests[key]].add(("scene", scene.scene_id))
    for edition in editions:
        if edition.kind in {"character", "scene"}:
            for member in edition.members:
                owners[member.sha256].add((edition.kind, edition.entry_id))
    return owners


def _selected_form(choices, editions, kind, owner):
    # The purpose is free text. Multiple selected views must resolve to a
    # single exact edition and form, even across different authored purposes.
    pins = [
        c
        for c in choices
        if c.entry_id == owner and editions[c.edition_hash].kind == kind
    ]
    if not pins:
        raise ValueError(f"no selected {kind} edition for owner {owner}")
    if len({(c.edition_hash, c.form) for c in pins}) != 1:
        raise ValueError(f"ambiguous selected edition or form for owner {owner}")
    return editions[pins[0].edition_hash], pins[0].form, {c.asset_id for c in pins}


def edition_candidates(
    *,
    root: Path,
    project_path: Path,
    intent: GenerationIntent,
    shot_id: str,
    revision: int,
    subjects: dict[str, str],
) -> list[dict]:
    """Return pinned originals and same-form alternatives without inferring faces."""
    root = root.resolve(strict=True)
    if not project_path.is_absolute() or not project_path.resolve(
        strict=True
    ).is_relative_to(root):
        raise ValueError("the selected project must be inside the media root")
    plan = intent.reference_planning
    if not plan or not subjects:
        raise ValueError("edition candidates require reference anchors and subjects")
    anchors = {a.anchor_id: a for a in plan.anchors}
    tracked = {s.anchor_id for c in plan.camera_references for s in c.subjects}
    project = load_production_project(project_path)
    if type(revision) is not int or not any(
        (s.shot_id, s.revision) == (shot_id, revision) for s in project.shots
    ):
        raise ValueError("the selected Shot revision is not current")

    records, choices = reference_index(project)
    editions = {r.content_hash: r for r in records if isinstance(r, ReferenceEdition)}
    current = [c for c in choices if (c.shot_id, c.revision) == (shot_id, revision)]
    owners = _owners(project, editions.values())
    rows = []
    for key, subject in subjects.items():
        if not isinstance(subject, str) or not subject.strip():
            raise ValueError("an explicit visual subject description is required")
        anchor = anchors.get(key)
        if not anchor or not anchor.owner_id:
            raise ValueError(f"anchor {key} requires an explicit canonical owner")
        if anchor.role is ReferenceRole.IDENTITY and key in tracked:
            kind = "character"
        elif anchor.role is ReferenceRole.SCENE:
            kind = "scene"
        else:
            raise ValueError(f"anchor {key} requires a tracked identity or a scene")
        edition, form, pinned = _selected_form(current, editions, kind, anchor.owner_id)
        for member in edition.members:
            if member.form != form:
                continue
            if owners[member.sha256] != {(kind, anchor.owner_id)}:
                raise ValueError(f"conflicting canonical owners for {member.asset_id}")
            path = project.asset_paths[member.asset_id]
            reference_original(
                project, edition_hash=edition.content_hash, form=form, view=member.view
            )
            rows.append(
                {
                    "anchor_id": key,
                    "asset_id": member.asset_id,
                    "file": path.relative_to(root).as_posix(),
                    "subject": subject,
                    "sha256": member.sha256,
                    "edition_hash": edition.content_hash,
                    "form": form,
                    "view": member.view,
                    "pinned": member.asset_id in pinned,
                }
            )
    return rows
