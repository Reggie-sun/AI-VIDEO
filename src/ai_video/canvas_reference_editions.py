"""Explicit Canvas opt-in for pinned reference editions. No mutable index or new writer."""
from __future__ import annotations

from collections import Counter, defaultdict, deque
from hashlib import sha256

from ai_video.production.authoring_input import (
    prepared_authoring_input_references, reopen_authoring_input, reopen_canvas_direction,
)
from ai_video.production.paths import _read_regular_file_nofollow
from ai_video.production.reference_editions import reference_index, selected_views


def _duty(choice):
    return choice["series_id"], choice["entry_id"], choice["purpose"]


def _upgrade_targets(previous, updates):
    """Replace named duties in place. Never interpret an omitted duty as a removal."""
    slots = defaultdict(deque)
    for index, old in enumerate(previous):
        slots[_duty(old)].append(index)
    requested = Counter(map(_duty, updates))
    if any(count < len(slots.get(key, ())) for key, count in requested.items()):
        raise ValueError("specify every view when changing a multi-view duty")
    if slots.keys() <= requested.keys():
        return list(updates)
    merged = list(previous)
    for item in updates:
        positions = slots[_duty(item)]
        if positions:
            merged[positions.popleft()] = item
        else:
            merged.append(item)
    return merged


def prepare_edition_evidence(direction, registry, previous, shots, incoming):
    """Seal exact records and per-revision selections via the existing project author."""
    from ai_video.production.reference_editions import validate_reference_editions, reference_record_input

    prior = reopen_canvas_direction(previous, required=False) if previous is not None else None
    baseline = prior["direction"] if prior else {}
    old = baseline.get("reference_editions", ())
    new = direction.get("reference_editions", ())
    rows = direction["shots"]
    if not old and not new and not any("reference_choices" in r for r in rows):
        return ()
    if registry is None:
        raise ValueError("editions require an exact registered image")
    records = validate_reference_editions(new, registry, previous=old)
    prior_refs = previous.project.source_provenance if previous is not None else ()
    prepared = prepared_authoring_input_references(incoming)
    former = {r["occurrence_id"]: r for r in baseline.get("shots", ())}
    by_shot = {r["shot"]["shot_id"]: r for r in baseline.get("shots", ())}
    additions = {}
    for record in records:
        if record.record == "derivation":
            if record.evidence in prior_refs:
                reopen_authoring_input(previous.root, record.evidence)
            elif record.evidence not in prepared:
                raise ValueError("image preparation evidence must be sealed with its source project")
    choices = []
    for row, shot in zip(rows, shots, strict=True):
        selected = selected_views(row, records, shot.revision)
        duties = Counter(map(_duty, row.get("reference_choices", ())))
        for prior_row in (former.get(row["occurrence_id"]), by_shot.get(row["shot"]["shot_id"])):
            if prior_row and Counter(map(_duty, prior_row.get("reference_choices", ()))) - duties:
                raise ValueError("cannot silently drop a pinned reference choice")
        choices.extend(selected)
    for record in (*records, *choices):
        reference, artifact = reference_record_input(record)
        if reference in prior_refs:
            if reopen_authoring_input(previous.root, reference) != record.model_dump(mode="json"):
                raise ValueError("reference record differs from the sealed original")
        elif reference in prepared:
            if not all(a.payload == artifact.payload for a in incoming if a.relative_path == artifact.relative_path):
                raise ValueError("reference record differs from supplied authoring evidence")
        else:
            additions[artifact.relative_path] = artifact
    return tuple(additions.values())


def reference_original(project, *, edition_hash, form, view):
    """Return a single verified local original, never the latest same-name file."""
    records, _ = reference_index(project)
    members = [m for r in records if r.record == "edition" and r.content_hash == edition_hash
               for m in r.members if m.form == form and m.view == view]
    if len(members) != 1:
        raise ValueError("missing exact reference edition or view")
    member = members[0]
    data = _read_regular_file_nofollow(project.asset_paths[member.asset_id], contained_by=project.root).data
    if sha256(data).hexdigest() != member.sha256:
        raise ValueError("selected original differs from the published image")
    return data


def compare_reference_choices(project, *, shot_id, choices):
    """Read-only upgrade impact. Report downstream relationships without retargeting them."""
    from ai_video.production.reference_editions import reference_relatives, reference_usage

    records, current = reference_index(project)
    direction = reopen_canvas_direction(project)["direction"]
    row = next((r for r in direction["shots"] if r["shot"]["shot_id"] == shot_id), None)
    if row is None or not choices:
        raise ValueError("select one known Shot and its exact target views")
    original = tuple(c for c in current if c.shot_id == shot_id)
    shot = next(s for s in project.shots if s.shot_id == shot_id)
    # Resolve changes against the pinned row. Keep stale input mappings visible
    # until the author revises them, and never rewrite native slots here.
    from ai_video.production.reference_editions import resolve_reference_choices
    resolve_reference_choices(choices, records, shot_id=shot_id, revision=shot.revision)
    previous = row.get("reference_choices", [])
    targets = _upgrade_targets(previous, choices)
    changed = targets != previous
    unlinked = []
    proposed = selected_views({**row, "reference_choices": targets}, records,
                              shot.revision + int(changed), unlinked=unlinked)
    affected, dependent, shared = set(), set(), set()
    def pin(c):
        return c.edition_hash, c.form, c.view, c.purpose

    retained = {pin(c) for c in proposed}
    for former in original:
        if pin(former) in retained:
            continue
        children = reference_relatives(records, former.asset_id, direction="descendants")
        affected.update(children)
        for match in reference_usage(records, current, asset_id=former.asset_id):
            if match.shot_id != shot_id:
                (dependent if match.asset_id in children else shared).add(match.shot_id)
    return {"current": [c.model_dump(mode="json") for c in original],
            "proposed": [c.model_dump(mode="json") for c in proposed],
            "reference_choices": targets, "unlinked_assets": unlinked,
            "review_shots": [shot_id] if changed else [], "derived_assets": sorted(affected),
            "downstream_shots": sorted(dependent), "unchanged_shared_shots": sorted(shared - dependent),
            "requires_new_preview": changed}
