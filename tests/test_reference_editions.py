"""Version and provenance exercises using independently registered, local PNGs."""
from __future__ import annotations

from copy import deepcopy

import pytest

from ai_video.canvas_assets import prepare_canvas_png_assets
from ai_video.canvas_authoring import author_canvas_project
from ai_video.production.authoring_input import authoring_input_reference
from ai_video.production.project import load_production_project
from ai_video.production.reference_editions import (
    ReferenceDerivation, ReferenceEdition, import_reference_edition, reference_record_input,
    reference_relatives, reference_usage, reopen_reference_record, resolve_reference_choices,
    validate_reference_editions,
)
from ai_video.production.state_commit import ProductionStateCommitter
from production_project_factory import _p7_png
from test_canvas_authoring import direction, packet


def _register(root, names):
    source, selections = packet(), []
    for i, name in enumerate(names):
        image = root / f"{name}.png"
        image.write_bytes(_p7_png(16, 16, rgba=bytes((i, 50, 90, 255))))
        source["assets"].append({"id": name, "type": "image", "data": {"resourceId": name}})
        selections.append({"asset_id": name, "node_id": name, "resource_id": name,
                           "path": image, "usage_license": "fixture-only"})
    registry, artifacts = prepare_canvas_png_assets(
        packet=source, selections=selections, allowed_asset_root=root)
    return source, registry, artifacts


def _asset(registry, name):
    image = next(item for item in registry.assets if item.asset_id == name)
    return {"asset_id": name, "sha256": image.sha256}


def _edition(registry, entry, version, views, *, kind="character"):
    return ReferenceEdition.create(
        series_id="rail", entry_id=entry, version=version, kind=kind,
        members=[dict(_asset(registry, name), form=form, view=view) for form, view, name in views],
        source="costume tests", published_by="fixture", published_at="2026-12-26T12:00:00+08:00")


def _derivation(registry, child, *parents):
    return ReferenceDerivation.create(
        child=_asset(registry, child),
        parents=[dict(_asset(registry, name), purpose=purpose) for name, purpose in parents],
        evidence=authoring_input_reference({"step": child, "inputs": parents}))


def _select(edition, index=0, purpose="identity"):
    member = edition.members[index]
    return dict(series_id=edition.series_id, entry_id=edition.entry_id, version=edition.version,
                edition_hash=edition.content_hash, form=member.form, view=member.view, purpose=purpose)


def _json(records):
    return [record.model_dump(mode="json") for record in records]


@pytest.fixture
def pilot(tmp_path):
    _, registry, _ = _register(tmp_path, (
        "front", "side", "back", "suit", "other", "action", "room", "look", "new", "base", "panel"))
    first = _edition(registry, "lin", 3, [("jacket", v, v) for v in ("front", "side", "back")]
                     + [("suit", "front", "suit"), ("jacket", "moving", "action")])
    second = _edition(registry, "su", 1, [("coat", "front", "other")])
    scene = _edition(registry, "train", 1, [("day", "wide", "room")], kind="scene")
    style = _edition(registry, "palette", 1, [("dawn", "wide", "look")], kind="style")
    newer = _edition(registry, "lin", 4, [("jacket", "front", "new")])
    return registry, (first, second, scene, style), newer


def test_two_characters_three_views_costume_and_independent_shot_upgrade(pilot):
    registry, initial, newer = pilot
    lin, su, train, look = initial
    first = [_select(lin), _select(su), _select(train, purpose="environment"),
             _select(look, purpose="lighting")]
    second = [_select(lin, 1), _select(lin, 4, "action"), _select(su), _select(train, purpose="environment")]
    old = validate_reference_editions(_json(initial), registry)
    old_first = resolve_reference_choices(first, old, shot_id="s13", revision=1)
    old_second = resolve_reference_choices(second, old, shot_id="s14", revision=1)
    added = validate_reference_editions(_json((*initial, newer)), registry, previous=old)
    assert resolve_reference_choices(first, added, shot_id="s13", revision=1) == old_first
    assert resolve_reference_choices(second, added, shot_id="s14", revision=1) == old_second
    upgraded = resolve_reference_choices([_select(newer), *second[1:]], added, shot_id="s14", revision=2)
    assert [(x.asset_id, x.version, x.purpose) for x in upgraded[:2]] == [
        ("new", 4, "identity"), ("action", 3, "action")]
    assert [x.asset_id for x in upgraded[1:]] == [x.asset_id for x in old_second[1:]]
    assert all(x.revision == 2 for x in upgraded)
    choices = (*old_first, *upgraded)
    assert reference_usage(added, choices, series_id="rail", entry_id="lin", version=3,
                           purpose="identity") == (old_first[0],)
    assert reference_usage(added, choices, asset_id="action") == (upgraded[1],)
    assert [c.asset_id for c in resolve_reference_choices(
        [_select(lin, i) for i in range(4)], added, shot_id="three-views", revision=1)
    ] == ["front", "side", "back", "suit"]


@pytest.mark.parametrize("change", [
    {"version": 2}, {"version": True}, {"version": "3"}, {"entry_id": "missing"},
    {"form": "missing"}, {"view": "missing"}, {"edition_hash": "f" * 64},
    {"purpose": " "}, {"asset_id": "other"}, {"unknown": True},
])
def test_no_fallback_to_a_different_view_version_or_asset(pilot, change):
    registry, initial, newer = pilot
    records = validate_reference_editions((*initial, newer), registry)
    selection = dict(_select(initial[0]), **change)
    with pytest.raises(ValueError):
        resolve_reference_choices([selection], records, shot_id="s13", revision=1)


@pytest.mark.parametrize("damage", ["drop", "reorder", "replace", "republish", "kind", "unsealed"])
def test_editions_are_append_only_including_previously_unselected_views(pilot, damage):
    registry, old, _ = pilot
    records = _json(old)
    if damage == "drop":
        records.pop()
    elif damage == "reorder":
        records.reverse()
    elif damage == "replace":
        records[0] = _edition(registry, "lin", 3, [("jacket", "front", "new")]).model_dump(mode="json")
    elif damage == "republish":
        records.append(records[0])
    elif damage == "kind":
        records.extend(_json([_edition(registry, "lin", 5, [("jacket", "front", "new")], kind="scene")]))
    else:
        records[0]["members"][0]["view"] = "unknown"
    with pytest.raises(ValueError):
        validate_reference_editions(records, registry, previous=_json(old))


def test_multisource_provenance_queries_rebuild_without_a_mutable_index(pilot):
    registry, old, _ = pilot
    derived = _edition(registry, "boards", 1, [("train", "wide", "panel")], kind="scene")
    records = (*old, derived, _derivation(registry, "base", ("front", "identity"), ("room", "space")),
               _derivation(registry, "panel", ("base", "framing"), ("look", "lighting")))
    for data in (records, _json(records)):
        verified = validate_reference_editions(data, registry)
        choices = resolve_reference_choices([_select(derived, purpose="composition")],
                                            verified, shot_id="s14", revision=1)
        assert reference_relatives(verified, "panel", direction="ancestors") == (
            "base", "look", "front", "room")
        assert reference_relatives(verified, "front", direction="descendants") == ("base", "panel")
        assert reference_usage(verified, choices, asset_id="front") == choices
        assert reference_usage(verified, choices, series_id="rail", entry_id="lin", version=3) == choices
        assert not reference_usage(verified, choices, asset_id="front", include_derived=False)
        assert not reference_usage(verified, choices, asset_id="front", purpose="identity")
        assert not reference_usage(verified, choices, asset_id="back")
        assert not reference_relatives(verified, "other", direction="ancestors")


@pytest.mark.parametrize("damage", ["cycle", "self", "duplicate", "missing", "changed", "evidence"])
def test_derivations_reject_bad_edges_and_nonaddressed_evidence(pilot, damage):
    registry, old, _ = pilot
    pair = [_derivation(registry, "base", ("front", "identity")),
            _derivation(registry, "panel", ("base", "framing"))]
    values = pair[1].model_dump(mode="json", exclude={"content_hash"})
    if damage == "cycle":
        pair.append(_derivation(registry, "front", ("panel", "seed")))
    elif damage == "self":
        values["parents"][0].update(values["child"])
    elif damage == "duplicate":
        pair.append(pair[0])
    elif damage == "missing":
        values["parents"][0]["asset_id"] = "not-published"
    elif damage == "changed":
        values["parents"][0]["sha256"] = "a" * 64
    else:
        values["evidence"]["reference"] = "unverified.txt"
    with pytest.raises(ValueError):
        pair[1] = ReferenceDerivation.create(**values)
        validate_reference_editions((*old, *pair), registry)


@pytest.mark.parametrize("damage", ["unknown", "asset_hash", "tag", "timestamp", "missing", "extra"])
def test_members_require_exact_registered_images_and_unique_readable_labels(pilot, damage):
    registry, old, _ = pilot
    values = old[0].model_dump(mode="json", exclude={"content_hash"})
    if damage == "unknown":
        values["members"][0]["asset_id"] = "absent"
    elif damage == "asset_hash":
        values["members"][0]["sha256"] = "b" * 64
    elif damage == "tag":
        values["members"][0]["view"] = "side"
    elif damage == "timestamp":
        values["published_at"] = "2026-12-26T12:00:00"
    elif damage == "missing":
        values["members"] = []
    else:
        values["preview_approval"] = "unsupported"
    with pytest.raises(ValueError):
        validate_reference_editions([ReferenceEdition.create(**values)], registry)


def _bootstrap(root, source, registry, artifacts, editions, choices):
    data = direction()
    data["project_id"] = root.name
    data["reference_editions"] = _json(editions)
    data["shots"][0]["reference_choices"] = choices
    bundle = author_canvas_project(packet=source, direction=data, registry=registry, asset_artifacts=artifacts)
    root.mkdir()
    bundle.bootstrap(committer=ProductionStateCommitter(root), attempt_id="edition-project")
    return load_production_project(root / "project.yaml")


def _source(tmp_path):
    source, registry, artifacts = _register(tmp_path, ("front", "side", "unused"))
    original = _edition(registry, "road", 1, [("day", "front", "front"), ("day", "side", "side")],
                        kind="scene")
    project = _bootstrap(tmp_path / "source", source, registry, artifacts, [original], [_select(original, 1, "space")])
    return project, original


def test_explicit_import_verifies_real_registry_images_and_both_projects_reopen_independently(tmp_path):
    from ai_video.canvas_reference_editions import reference_index, reference_original

    project, original = _source(tmp_path)
    before = reference_index(project)
    assert before[0] == (original,)
    assert before[1][0].asset_id == "side"
    assert reopen_reference_record(project, original.content_hash) == original
    source, registry, artifacts = _register(tmp_path, ("road-front", "road-side"))
    imported = import_reference_edition(source_project=project, edition_hash=original.content_hash,
        target_registry=registry, asset_ids={"front": "road-front", "side": "road-side"})
    assert imported.content_hash != original.content_hash
    assert imported.imported_from[0].edition_hash == original.content_hash
    assert imported.imported_from[0].project_hash == project.project.content_hash
    assert imported.imported_from[0].asset_ids == ("front", "side")
    target = _bootstrap(tmp_path / "target", source, registry, artifacts, [imported], [_select(imported, 1, "space")])
    assert reference_index(load_production_project(project.root / "project.yaml")) == before
    image = reference_original(project, edition_hash=original.content_hash, form="day", view="side")
    # A target never follows a stale source path, and a new import must recheck the bytes.
    project.asset_paths["side"].write_bytes(b"replaced")
    with pytest.raises(ValueError, match="changed"):
        import_reference_edition(source_project=project, edition_hash=original.content_hash,
            target_registry=registry, asset_ids={"front": "road-front", "side": "road-side"})
    reopened = load_production_project(target.root / "project.yaml")
    records, choices = reference_index(reopened)
    assert records == (imported,)
    assert choices[0].asset_id == "road-side"
    assert {item.asset_id for item in reopened.registry.assets} == {"road-front", "road-side"}
    assert reference_original(reopened, edition_hash=imported.content_hash, form="day", view="side") == image


@pytest.mark.parametrize("damage", ["missing", "wrong", "unpublished", "unknown", "digest"])
def test_cross_project_does_not_discover_or_redirect_unpublished_images(tmp_path, damage):
    project, original = _source(tmp_path)
    _, target, _ = _register(tmp_path, ("road-front", "road-side"))
    ids = {"front": "road-front", "side": "road-side"}
    digest = original.content_hash
    if damage == "missing":
        ids.pop("front")
    elif damage == "wrong":
        ids.update(front="road-side", side="road-front")
    elif damage == "unpublished":
        digest = _edition(project.registry, "road", 2, [("day", "front", "unused")], kind="scene").content_hash
    elif damage == "unknown":
        ids["unused"] = "road-front"
    else:
        reference, artifact = reference_record_input(original)
        (project.root / reference.reference).write_bytes(
            artifact.payload.replace(original.content_hash.encode(), b"0" * 64))
    with pytest.raises(ValueError):
        import_reference_edition(source_project=project, edition_hash=digest,
                                 target_registry=target, asset_ids=ids)


def test_choice_and_publication_seals_detect_remapping_and_forged_usage(pilot):
    registry, old, _ = pilot
    selected = _select(old[0])
    choice, = resolve_reference_choices([selected], old, shot_id="s13", revision=1)
    wrong = choice.model_copy(update={"asset_id": "other"})
    for record in (*old, choice):
        reference, artifact = reference_record_input(record)
        assert reference.content_hash == record.content_hash
        assert artifact.relative_path.as_posix() == reference.reference
    with pytest.raises(ValueError):
        reference_record_input(wrong)
    with pytest.raises(ValueError):
        reference_usage(old, [wrong], asset_id="other")
    forged = deepcopy(_json(old))
    forged[0]["members"][0]["asset_id"] = "other"
    with pytest.raises(ValueError):
        validate_reference_editions(forged, registry)


def test_conflicting_versions_for_same_purpose_do_not_silently_override(pilot):
    _, old, newer = pilot
    with pytest.raises(ValueError, match="conflicting"):
        resolve_reference_choices([_select(old[0]), _select(newer)], (*old, newer), shot_id="s13", revision=1)
    with pytest.raises(ValueError, match="duplicate"):
        resolve_reference_choices([_select(newer)], (newer, newer), shot_id="s13", revision=1)
    with pytest.raises(ValueError, match="positive integer"):
        reference_usage(old, (), series_id="rail", entry_id="su", version=True)


def test_changing_a_sealed_registry_or_rebinding_a_selected_image_fails(pilot):
    registry, old, _ = pilot
    changed = registry.model_copy(update={"assets": registry.assets[:-1]})
    with pytest.raises(ValueError, match="Registry"):
        validate_reference_editions(old, changed)
    choice, = resolve_reference_choices([_select(old[0])], old, shot_id="s13", revision=1)
    values = choice.model_dump(mode="json", exclude={"content_hash"})
    values.update(_asset(registry, "side"))
    with pytest.raises(ValueError, match="pinned"):
        reference_usage(old, [type(choice).create(**values)], asset_id="side")


@pytest.mark.parametrize("step", [
    {"other": "sealed but unrelated"},
    {"step": "panel", "inputs": [["front", "identity"], ["room", "space"]]},
    {"step": "base", "inputs": [["side", "identity"], ["room", "space"]]},
    {"step": "base", "inputs": [["front", "space"], ["room", "identity"]]},
    {"step": "base", "inputs": [["room", "space"], ["front", "identity"]]},
])
def test_derivation_binds_ordered_roles_and_exact_child_to_step(pilot, step):
    registry, _, _ = pilot
    record = _derivation(registry, "base", ("front", "identity"), ("room", "space"))
    values = record.model_dump(mode="json", exclude={"content_hash", "evidence"})
    with pytest.raises(ValueError, match="step"):
        ReferenceDerivation.create(**values, evidence=authoring_input_reference(step))
