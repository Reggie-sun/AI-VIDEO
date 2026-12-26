"""Edition discovery through the real Canvas author, Registry and project reader."""

from hashlib import sha256

import pytest

from ai_video.errors import AiVideoError
from scripts.asset_edition_candidates import edition_candidates
from test_canvas_reference_editions import _project
from test_reference_editions import _edition, _json, _select, _source
from tests.test_reference_planning import intent
from tests.test_subject_view_coverage import BODY, orbit, study


def _identity(owner="lin", **changes):
    anchor = dict(BODY, role="identity", owner_id=owner)
    anchor.update(changes)
    return study(orbit(3, -3), selections=[], anchors=[anchor])


def _lookup(project, **changes):
    shot = project.shots[0]
    options = dict(
        root=project.root.parent,
        project_path=project.root / "project.yaml",
        intent=_identity(),
        shot_id=shot.shot_id,
        revision=shot.revision,
        subjects={"body": "穿夹克的旅客"},
    )
    options.update(changes)
    return edition_candidates(**options)


def test_only_selected_edition_form_and_owner_are_offered(tmp_path):
    service, old, newer = _project(tmp_path)
    service.direction["reference_editions"].extend(_json([newer]))
    service.revise_authoring(attempt_id="publish")
    project = service._load()
    rows = _lookup(project)
    assert [r["asset_id"] for r in rows] == ["front", "side", "back"]
    for row, member in zip(rows, old.members[:3], strict=True):
        assert row == {
            "anchor_id": "body",
            "asset_id": member.asset_id,
            "file": project.asset_paths[member.asset_id]
            .relative_to(tmp_path)
            .as_posix(),
            "subject": "穿夹克的旅客",
            "sha256": sha256((tmp_path / row["file"]).read_bytes()).hexdigest(),
            "edition_hash": old.content_hash,
            "form": "jacket",
            "view": member.view,
            "pinned": member.asset_id == "front",
        }
    other = _lookup(project, shot_id="two")
    assert [r["asset_id"] for r in other if r["pinned"]] == ["side"]
    assert service._load() == project


def test_independent_people_and_multiple_pins_in_one_form(tmp_path):
    service, old, _ = _project(tmp_path)
    service.direction["shots"][0]["reference_choices"].append(_select(old, 2))
    service.revise_authoring(attempt_id="second-view")
    project = service._load()
    camera = orbit(3, -3)
    camera["subjects"].append(dict(camera["subjects"][0], anchor_id="second"))
    anchors = [
        dict(BODY, anchor_id=key, role="identity", owner_id=owner)
        for key, owner in [("body", "lin"), ("second", "su")]
    ]
    rows = _lookup(
        project,
        intent=study(camera, anchors=anchors, selections=[]),
        subjects={"body": "旅客", "second": "旅客"},
    )
    assert [(r["anchor_id"], r["asset_id"], r["pinned"]) for r in rows] == [
        ("body", "front", True),
        ("body", "side", False),
        ("body", "back", True),
        ("second", "other", True),
    ]


def test_scene_uses_a_selected_entry_and_explicit_owner(tmp_path):
    project, edition = _source(tmp_path)
    scene = dict(anchor_id="place", role="scene_environment", purpose="道路")
    options = {"subjects": {"place": "道路"}}
    with pytest.raises(ValueError, match="explicit canonical owner"):
        _lookup(project, intent=intent(anchors=[scene]), **options)
    options["intent"] = intent(anchors=[dict(scene, owner_id="road")])
    rows = _lookup(project, **options)
    assert [(r["view"], r["pinned"]) for r in rows] == [
        ("front", False),
        ("side", True),
    ]
    assert {r["edition_hash"] for r in rows} == {edition.content_hash}
    with pytest.raises(ValueError, match="no selected"):
        _lookup(project, shot_id="two", **options)
    with pytest.raises(ValueError, match="no selected"):
        _lookup(project, intent=_identity("road"))


def test_rejects_wrong_revision_anchor_role_and_root(tmp_path):
    service, _, _ = _project(tmp_path)
    project = service._load()
    for changes, message in [
        ({"shot_id": "absent"}, "Shot revision"),
        ({"revision": project.shots[0].revision + 1}, "Shot revision"),
        ({"revision": True}, "Shot revision"),
        ({"subjects": {"other": "旅客"}}, "canonical owner"),
        ({"subjects": {"body": " "}}, "subject description"),
        ({"intent": _identity("unknown")}, "no selected"),
        ({"intent": _identity(role="product_object")}, "tracked identity"),
        (
            {"intent": intent(anchors=_identity().reference_planning.anchors)},
            "tracked identity",
        ),
        ({"root": project.root / "assets"}, "media root"),
    ]:
        with pytest.raises(ValueError, match=message):
            _lookup(project, **changes)


@pytest.mark.parametrize("change", ["form", "version"])
def test_multiple_selected_forms_or_editions_do_not_guess(tmp_path, change):
    service, old, newer = _project(tmp_path)
    service.direction["reference_editions"].extend(_json([newer]))
    pins = service.direction["shots"][0]["reference_choices"]
    pins.append(
        _select(old, 3) if change == "form" else _select(newer, purpose="action")
    )
    service.revise_authoring(attempt_id="ambiguous")
    with pytest.raises(ValueError, match="ambiguous"):
        _lookup(service._load())


def test_unselected_member_cannot_reassign_another_characters_image(tmp_path):
    service, _, _ = _project(tmp_path)
    conflict = _edition(
        service._load().registry,
        "lin",
        5,
        [("jacket", "front", "front"), ("jacket", "side", "other")],
    )
    service.direction["reference_editions"].extend(_json([conflict]))
    service.direction["shots"][0]["reference_choices"][0] = _select(conflict)
    service.revise_authoring(attempt_id="owner-conflict")
    with pytest.raises(ValueError, match="conflicting canonical owners"):
        _lookup(service._load())


def test_changed_original_fails_before_returning_candidates(tmp_path):
    service, _, _ = _project(tmp_path)
    project = service._load()
    project.asset_paths["side"].write_bytes(b"replaced")
    with pytest.raises(AiVideoError, match="mismatch"):
        _lookup(project)
