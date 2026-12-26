"""End-to-end selection through Canvas's original author, writer, graph and reader."""
from copy import deepcopy

import pytest

from ai_video.canvas_dependencies import initialize_canvas_graph
from ai_video.canvas_production import CanvasProductionService
from ai_video.canvas_reference_editions import reference_index
from ai_video.errors import AiVideoError
from ai_video.production._dependency_authoring import shot_projection_fingerprints
from ai_video.production.models import DependencySemanticRole as Role
from ai_video.production.project import load_production_project
from ai_video.production.reference_editions import reference_usage
from ai_video.production.state_commit import ProductionStateCommitter
from test_canvas_authoring import direction
from test_reference_editions import _register, _edition, _select, _json, _derivation


def _project(tmp_path):
    packet, registry, artifacts = _register(tmp_path, ("front", "side", "back", "suit", "other", "next", "room", "look"))
    lin = _edition(registry, "lin", 3, [("jacket", v, v) for v in ("front", "side", "back")]
                   + [("suit", "front", "suit")])
    su = _edition(registry, "su", 2, [("coat", "front", "other")])
    room = _edition(registry, "road", 1, [("day", "wide", "room")], kind="scene")
    look = _edition(registry, "style", 1, [("dawn", "wide", "look")], kind="style")
    next_lin = _edition(registry, "lin", 4, [("suit", "front", "next")])
    data = direction()
    data["reference_editions"] = _json([lin, su, room, look])
    data["characters"] = [dict(character_id=name, name=name, identity=name,
        appearance_bible="fixture", reference_asset_ids=assets) for name, assets in (
        ("lin", ["front", "side", "back", "suit", "next"]), ("su", ["other"]))]
    data["scenes"][0].update(participant_ids=["lin", "su"], visual_reference_asset_ids=["room"])
    for i, row in enumerate(data["shots"]):
        row["shot"]["character_ids"] = ["lin", "su"]
        row["reference_choices"] = [_select(lin, i), _select(su), _select(room, purpose="setting"),
                                    _select(look, purpose="palette")]
    root = tmp_path / "project"
    root.mkdir()
    service = CanvasProductionService(committer=ProductionStateCommitter(root), packet=packet, direction=data)
    bundle = service.author(registry=registry, asset_artifacts=artifacts)
    bundle.bootstrap(committer=service.committer, attempt_id="editions")
    initialize_canvas_graph(service.committer, "graph")
    return service, lin, next_lin


def test_publish_then_explicitly_retarget_one_shot_and_rebuild(tmp_path):
    service, old, new = _project(tmp_path)
    original = service._load()
    records, choices = service.reference_catalog()
    assert len(records) == 4 and len(choices) == 8
    assert [c.shot_id for c in reference_usage(records, choices, series_id="rail", entry_id="lin", version=3)
            ] == ["one", "two"]
    assert service.reference_original(edition_hash=old.content_hash, form="suit", view="front") == (
        tmp_path / "suit.png").read_bytes()
    with pytest.raises(AiVideoError, match="missing"):
        service.reference_original(edition_hash=old.content_hash, form="suit", view="side")
    service.direction["reference_editions"].extend(_json([new]))
    service.revise_authoring(attempt_id="publish-v4")
    published = service._load()
    assert published.shots == original.shots
    assert service.reference_catalog()[1] == choices
    target = deepcopy(service.direction["shots"][1]["reference_choices"])
    target[0] = _select(new)
    impact = service.compare_references(shot_id="two", choices=target)
    assert impact["requires_new_preview"] and impact["review_shots"] == ["two"]
    assert service._load() == published
    service.direction["shots"][1]["reference_choices"] = target
    service.revise_authoring(attempt_id="select-v4")
    changed = load_production_project(original.root / "project.yaml")
    assert changed.shots[0] == original.shots[0]
    assert changed.shots[1].revision == original.shots[1].revision + 1
    before, after = (shot_projection_fingerprints(p.shots[1]) for p in (original, changed))
    assert {role for role in before if before[role] != after[role]} == {Role.VISUAL}
    current = reference_index(changed)[1]
    assert current[4].asset_id == "next" and current[5].asset_id == "other"
    assert reference_index(original) == (records, choices)
    assert reference_index(changed) == service.reference_catalog()


@pytest.mark.parametrize("fault", ["missing", "unpin", "reorder", "remove", "unsealed", "foreign"])
def test_cannot_substitute_or_infer_a_revision(tmp_path, fault):
    service, old, new = _project(tmp_path)
    before = service._load()
    rows, records = service.direction["shots"], service.direction["reference_editions"]
    if fault == "missing":
        rows[0]["reference_choices"][0] = _select(new)
    if fault == "unpin":
        del rows[1]["reference_choices"]
    if fault == "reorder":
        records.reverse()
    if fault == "remove":
        del service.direction["reference_editions"]
    if fault == "unsealed":
        records.extend(_json([_derivation(before.registry, "next", ("front", "identity"))]))
    if fault == "foreign":
        rows[0]["shot"]["character_ids"] = ["su"]
    with pytest.raises(AiVideoError):
        service.revise_authoring(attempt_id="invalid")
    assert load_production_project(before.root / "project.yaml") == before


def test_same_bytes_cannot_reassign_an_independent_performer(tmp_path):
    service, _, _ = _project(tmp_path)
    other = _edition(service._load().registry, "lin", 5, [("suit", "front", "other")])
    service.direction["reference_editions"].extend(_json([other]))
    service.direction["shots"][0]["reference_choices"][0] = _select(other)
    with pytest.raises(AiVideoError, match="independent characters"):
        service.revise_authoring(attempt_id="duplicate-owner")


def test_image_preparation_is_a_real_multisource_choice_not_a_direct_input(tmp_path):
    from pathlib import Path
    from types import SimpleNamespace
    from hashlib import sha256
    from ai_video.production.authoring_input import authoring_input_payload
    from ai_video.production.reference_editions import verify_selected_inputs
    from ai_video.production.state_commit import PreparedArtifact

    service, _, _ = _project(tmp_path)
    parents = [("front", "identity"), ("other", "identity"), ("room", "setting"), ("look", "palette")]
    derived = _derivation(service._load().registry, "next", *parents)
    service.direction["reference_editions"].extend(_json([derived]))
    payload = authoring_input_payload({"step": "next", "inputs": parents})
    step = PreparedArtifact(Path(derived.evidence.reference), payload, sha256(payload).hexdigest())
    service.revise_authoring(attempt_id="preparation", asset_artifacts=(step,))
    project = service._load()
    requirement = SimpleNamespace(target_shot=project.shots[0], asset_evidence=())
    from ai_video.production.video import VideoImageReferenceBinding
    def binding(key):
        record = next(r for r in project.registry.assets if r.asset_id == key)
        return VideoImageReferenceBinding(role="reference", asset_id=key, asset_sha256=record.sha256,
            mime_type=record.mime_type, width=record.width, height=record.height, size_bytes=record.size_bytes)
    verify_selected_inputs(project, requirement, SimpleNamespace(image_bindings=[binding("next")]))
    with pytest.raises(ValueError, match="does not contribute"):
        verify_selected_inputs(project, requirement, SimpleNamespace(image_bindings=[binding("back")]))
    with pytest.raises(ValueError, match="compiled reference owner"):
        verify_selected_inputs(project, requirement, SimpleNamespace(image_bindings=[binding("front")]))


def test_partial_upgrade_preserves_other_performer_and_has_round_trip_choices(tmp_path):
    service, old, new = _project(tmp_path)
    service.direction["reference_editions"].extend(_json([new]))
    service.revise_authoring(attempt_id="publish-new")
    before = service._load()
    same = service.compare_references(shot_id="two", choices=[_select(old, 1)])
    assert not same["requires_new_preview"] and same["current"] == same["proposed"]
    impact = service.compare_references(shot_id="two", choices=[_select(new)])
    assert [c["asset_id"] for c in impact["proposed"]] == ["next", "other", "room", "look"]
    assert impact["reference_choices"][1:] == service.direction["shots"][1]["reference_choices"][1:]
    assert before == service._load()
    service.direction["shots"][1]["reference_choices"] = impact["reference_choices"]
    service.revise_authoring(attempt_id="explicit-upgrade")
    assert service._load().shots[0] == before.shots[0]
    assert [c.model_dump(mode="json") for c in service.reference_catalog()[1][4:]] == impact["proposed"]


@pytest.mark.parametrize("drop", [1, 2, 3])
def test_direct_revision_cannot_silently_drop_a_pinned_duty(tmp_path, drop):
    service, _, new = _project(tmp_path)
    before = service._load()
    service.direction["reference_editions"].extend(_json([new]))
    targets = service.direction["shots"][1]["reference_choices"]
    targets[0] = _select(new)
    targets.pop(drop)
    with pytest.raises(AiVideoError, match="drop a pinned"):
        service.revise_authoring(attempt_id="incomplete")
    assert load_production_project(before.root / "project.yaml") == before


def test_partial_upgrade_reports_stale_generation_inputs(tmp_path):
    service, _, new = _project(tmp_path)
    service.direction["reference_editions"].extend(_json([new]))
    row = service.direction["shots"][1]
    row.setdefault("generation", {})["references"] = [
        {"asset_id": key, "role": "reference"} for key in ("side", "other", "room", "look")]
    service.revise_authoring(attempt_id="direct-inputs")
    impact = service.compare_references(shot_id="two", choices=[_select(new)])
    assert impact["unlinked_assets"] == ["next"]
    row["reference_choices"] = impact["reference_choices"]
    with pytest.raises(AiVideoError, match="neither a direct input"):
        service.revise_authoring(attempt_id="cannot-silently-change-native-input")


def test_multiview_replace_is_explicit_and_never_guesses_another_slot(tmp_path):
    service, lin, new = _project(tmp_path)
    service.direction["reference_editions"].extend(_json([new]))
    service.direction["shots"][0]["reference_choices"].append(_select(lin, 1))
    service.revise_authoring(attempt_id="two-views")
    before = service._load()
    with pytest.raises(AiVideoError, match="multi-view"):
        service.compare_references(shot_id="one", choices=[_select(new)])
    assert before == service._load()
    unchanged = service.compare_references(shot_id="one", choices=[_select(lin), _select(lin, 1)])
    assert not unchanged["requires_new_preview"]
    assert unchanged["current"] == unchanged["proposed"]


def test_partial_upgrade_appends_new_duties_in_director_order(tmp_path):
    service, lin, _ = _project(tmp_path)
    records, _ = service.reference_catalog()
    room = next(r for r in records if r.kind == "scene")
    additions = [_select(lin, 2, "lighting"), _select(room, purpose="composition"),
                 _select(lin, 1, "lighting")]
    impact = service.compare_references(shot_id="one", choices=additions)
    original = service.direction["shots"][0]["reference_choices"]
    assert impact["reference_choices"] == original + additions
    service.direction["shots"][0]["reference_choices"] = impact["reference_choices"]
    service.revise_authoring(attempt_id="select-ordered")
    assert [c.asset_id for c in service.reference_catalog()[1] if c.shot_id == "one"][-3:] == [
        "back", "room", "side"]


def test_impact_prioritizes_downstream_over_direct_sharing(tmp_path):
    from hashlib import sha256
    from pathlib import Path
    from ai_video.production.authoring_input import authoring_input_payload
    from ai_video.production.state_commit import PreparedArtifact

    service, lin, new = _project(tmp_path)
    registry = service._load().registry
    scene = _edition(registry, "composition", 1, [("evening", "wide", "suit")], kind="style")
    edge = _derivation(registry, "suit", ("front", "identity"))
    payload = authoring_input_payload({"step": "suit", "inputs": [["front", "identity"]]})
    step = PreparedArtifact(Path(edge.evidence.reference), payload, sha256(payload).hexdigest())
    service.direction["reference_editions"].extend(_json([new, scene, edge]))
    row = service.direction["shots"][1]
    row["reference_choices"][0] = _select(lin)
    row["reference_choices"].append(_select(scene, purpose="lighting"))
    service.revise_authoring(attempt_id="direct-and-derived", asset_artifacts=(step,))
    impact = service.compare_references(shot_id="one", choices=[_select(new)])
    assert impact["derived_assets"] == ["suit"]
    assert impact["downstream_shots"] == ["two"]
    assert impact["unchanged_shared_shots"] == []
