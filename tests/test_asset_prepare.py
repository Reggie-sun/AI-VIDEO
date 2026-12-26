"""Verify the command boundary, including the two independent evidence paths."""

import json
from hashlib import sha256
from copy import deepcopy

import pytest

from scripts import asset_prepare as app
from tests.test_subject_view_coverage import orbit, study
from ai_video.production.video_requirement import GenerationIntent


@pytest.fixture
def manifest(tmp_path):
    image = pytest.importorskip("PIL.Image")
    camera = orbit(3, -3)
    intent = study({**camera, "subjects": []}, selections=[])
    payload = {
        "poses": camera["poses"],
        "subject_poses": camera["subjects"][0]["poses"],
        "scale_assumed": False,
    }
    (tmp_path / "samples").write_text(json.dumps(payload))
    (tmp_path / "rig").write_bytes(b"rig")
    images = []
    for index, name in enumerate(["front", "rear"]):
        image.new("RGB", (3, 2), (index, 0, 0)).save(
            tmp_path / (name + ".png"), format="PNG"
        )
        record = {
            "schema": "blender-asset-view/1",
            "subject_anchor_id": "body",
            "scale_assumed": False,
            "blend_sha256": sha256(b"rig").hexdigest(),
            "asset_sha256": sha256(
                (tmp_path / (name + ".png")).read_bytes()
            ).hexdigest(),
            "camera": camera["poses"][index],
            "subject": payload["subject_poses"][index],
            "camera_name": "plate",
            "subject_name": "rig",
            "faces": [name, "right"],
            "reason": None,
            "visibility": "sampled_visible",
        }
        (tmp_path / (name + ".json")).write_text(json.dumps(record))
        images.append(
            dict(
                file=name + ".png",
                anchor_id="body",
                asset_id=name,
                render=name + ".json",
                blend="rig",
            )
        )
    return dict(
        intent=intent.model_dump(mode="json"),
        images=images,
        tracks=[dict(anchor_id="body", samples="samples")],
    )


def test_cli(tmp_path, manifest, capsys):
    data = tmp_path / "manifest"
    data.write_text(json.dumps(manifest))
    args = [str(data), "--root", str(tmp_path)]
    assert app.main(args) == 0
    result = json.loads(capsys.readouterr().out)
    plan = GenerationIntent.model_validate(result["intent"]).reference_planning
    assert all(
        item.subject_view.observation.source == "blender" for item in plan.selections
    )
    assert len(plan.selections) == 2
    manifest["images"].pop()
    data.write_text(json.dumps(manifest))
    assert app.main(args) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["intent"] is None
    assert report["selection"]["suggested_views"][0]["face"] == "rear"
    data.write_text('{"images":[], "images":[]}')
    assert app.main(args) == 2


@pytest.mark.parametrize(
    "corruption",
    [
        "file",
        "rig",
        "faces",
        "scale",
        "track",
        "owner",
        "escape",
        "camera",
        "duplicate",
        "manual",
    ],
)
def test_reject_changes(manifest, corruption, tmp_path):
    item = manifest["images"][0]
    path = tmp_path / item["render"]
    record = json.loads(path.read_text())
    if corruption == "file":
        (tmp_path / "front.png").write_bytes(b"other image")
    elif corruption == "rig":
        (tmp_path / "rig").write_bytes(b"new scene")
    elif corruption == "faces":
        record["faces"] = ["top"]
    elif corruption == "scale":
        record["scale_assumed"] = True
    elif corruption == "track":
        manifest["tracks"] = []
    elif corruption == "owner":
        record["subject_anchor_id"] = "other"
    elif corruption == "escape":
        item["file"] = "../other"
    elif corruption == "camera":
        manifest["intent"]["reference_planning"]["camera_references"][0]["poses"][0][
            "position_m"
        ][0] += 1
    elif corruption == "duplicate":
        manifest["images"].append(item)
    else:
        item["faces"] = ["rear"]
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError):
        app.prepare(manifest, root=tmp_path)


def test_occluded(tmp_path, manifest):
    path = tmp_path / "rear.json"
    record = json.loads(path.read_text())
    record.update(
        visibility="NOT_EVALUATED", reason="insufficient_surface_hits", faces=[]
    )
    path.write_text(json.dumps(record))
    result = app.prepare(manifest, root=tmp_path)
    assert result["intent"] is None and not result["observations"]["body"][1]["usable"]


def test_raw_images_require_live_measurement(tmp_path, manifest, monkeypatch):
    def observe(path, **kwargs):
        assert kwargs["verify_side"]
        return dict(
            asset_id=kwargs["asset_id"],
            asset_sha256=sha256(path.read_bytes()).hexdigest(),
            source="vision",
            faces=["front", "right"],
            confidence=0.91,
            details=["headlights"],
            subject="car",
        )

    monkeypatch.setattr(app, "probe_image", observe)
    manifest["images"][0] = dict(
        file="front.png", asset_id="front", anchor_id="body", subject="car"
    )
    before = deepcopy(manifest)
    with pytest.raises(ValueError):
        app.prepare(manifest, root=tmp_path)
    report = app.prepare(manifest, root=tmp_path, endpoint="local", model="test")
    assert report["status"] == "draft" and manifest == before
    assert {r["source"] for r in report["selection"]["selected"]} == {
        "vision",
        "blender",
    }


def test_board_reads_exact_candidates_and_preserves_files(tmp_path, manifest, capsys):
    path = tmp_path / "test.html"
    data = tmp_path / "manifest"
    data.write_text(json.dumps(manifest))
    args = [str(data), "--root", str(tmp_path), "--board", str(path)]
    assert app.main(args) == 0
    result = json.loads(capsys.readouterr().out)
    content = path.read_text()
    assert content.count("<figure") == 2 and "全镜 · body" in content
    assert app.main(args) == 2 and path.read_text() == content
    (tmp_path / "front.png").write_bytes((tmp_path / "rear.png").read_bytes())
    with pytest.raises(ValueError, match="changed"):
        app.preparation_board(manifest, result, root=tmp_path)


@pytest.mark.parametrize("mismatch", ["frames", "scene", "fps", "meters_per_unit"])
def test_tracks_in_same_segment_share_sample_context(tmp_path, manifest, mismatch):
    plan = manifest["intent"]["reference_planning"]
    plan["anchors"].append(dict(plan["anchors"][0], anchor_id="second"))
    sample = json.loads((tmp_path / "samples").read_text())
    sample.update(scene="stage", frames=[1, 2], fps=24, meters_per_unit=1.0)
    (tmp_path / "samples").write_text(json.dumps(sample))
    manifest["tracks"].append(dict(anchor_id="second", samples="track2"))
    sample[mismatch] = dict(
        frames=[3, 4], scene="elsewhere", fps=25, meters_per_unit=0.1
    )[mismatch]
    (tmp_path / "track2").write_text(json.dumps(sample))
    with pytest.raises(ValueError, match="sampling context"):
        app.prepare(manifest, root=tmp_path)


def test_same_blend_library_completes_missing_view_without_manual_labels(
    tmp_path, manifest
):
    library = tmp_path / "views.json"
    rear = manifest["images"].pop()
    wrong = dict(rear, asset_id="wrong", blend="other", render="other.json")
    (tmp_path / "other").write_bytes(b"other paint")
    (tmp_path / "other.json").write_text(
        json.dumps(
            dict(
                json.loads((tmp_path / "rear.json").read_text()),
                blend_sha256=sha256(b"other paint").hexdigest(),
            )
        )
    )
    manifest["library"] = "views.json"
    library.write_text(json.dumps({"images": [wrong]}))
    blocked = app.prepare(manifest, root=tmp_path)
    assert blocked["status"] == "blocked"
    assert blocked["selection"]["suggested_views"][0]["face"] == "rear"
    library.write_text(json.dumps({"images": [wrong, rear]}))
    result = app.prepare(manifest, root=tmp_path)
    assert result["status"] == "draft"
    assert [r["asset_id"] for r in result["selection"]["selected"]] == ["front", "rear"]
    assert [r["asset_id"] for r in result["supply"]["added"]] == ["rear"]
    assert "rear" in app.preparation_board(manifest, result, root=tmp_path)
    assert all(r["asset_id"] != "wrong" for r in result["observations"]["body"])
    assert result["handoff"]["output_match"] == "NOT_EVALUATED"
    handoff = result["handoff"]["director"]
    assert handoff["cast_coverage"] == handoff["compiled_text"] == "NOT_EVALUATED"
    assert handoff["can_submit"] is False and handoff["directed_ids"] == []
    assert "scripts.director_preflight" in handoff["drama_rehearsal"]
    manifest["max_images"] = 1
    assert app.prepare(manifest, root=tmp_path)["status"] == "blocked"


def test_required_camera_path_is_a_different_duty_from_the_subject(tmp_path, manifest):
    plan = manifest["intent"]["reference_planning"]
    plan["camera_references"][0]["path"] = {
        "purpose": "track right",
        "control": "required",
    }
    result = app.prepare(manifest, root=tmp_path)
    assert result["intent"] is None and result["status"] == "blocked"
    assert (
        "MISSING_REQUIRED_CAMERA_GUIDE:auto:camera:path" in result["selection"]["gaps"]
    )
    plan["selections"] = [{"need_id": "auto:camera:path", "asset_id": "guide"}]
    result = app.prepare(manifest, root=tmp_path)
    assert result["status"] == "draft"
    assert result["handoff"]["provider_inputs"] == "NOT_EVALUATED"
    assert any(
        n["need_id"] == "auto:camera:path" and n["asset_id"] == "guide"
        for n in result["handoff"]["duties"]
    )


def test_same_segment_synchronized_tracks_can_be_checked(tmp_path, manifest):
    plan = manifest["intent"]["reference_planning"]
    plan["anchors"].append(dict(plan["anchors"][0], anchor_id="second"))
    sample = json.loads((tmp_path / "samples").read_text())
    sample.update(scene="stage", frames=[1, 2], fps=24, meters_per_unit=1)
    (tmp_path / "samples").write_text(json.dumps(sample))
    manifest["tracks"].append(dict(anchor_id="second", samples="samples"))
    report = app.prepare(manifest, root=tmp_path)
    assert any("second" in g for g in report["selection"]["gaps"])


def test_old_track_without_metadata_not_mixed_with_another_unknown_source(
    tmp_path, manifest
):
    plan = manifest["intent"]["reference_planning"]
    plan["anchors"].append(dict(plan["anchors"][0], anchor_id="second"))
    manifest["tracks"].append(dict(anchor_id="second", samples="samples"))
    with pytest.raises(ValueError, match="sampling context"):
        app.prepare(manifest, root=tmp_path)


@pytest.mark.parametrize("multiple", [True, False])
def test_project_edition_through_cli_keeps_pins_and_blocks_mixing(
    tmp_path, monkeypatch, capsys, multiple
):
    from test_canvas_reference_editions import _project
    from test_reference_editions import _select
    from tests.test_subject_view_coverage import BODY

    service, edition, _ = _project(tmp_path)
    if multiple:
        service.direction["shots"][0]["reference_choices"].append(_select(edition, 2))
        service.revise_authoring(attempt_id="another-view")
    project = service._load()
    shot = project.shots[0]
    identity = dict(BODY, role="identity", owner_id="lin")
    intent = study(orbit(3, -3), anchors=[identity], selections=[])
    data = dict(
        intent=intent.model_dump(mode="json"),
        edition=dict(
            project="project/project.yaml",
            shot_id=shot.shot_id,
            revision=shot.revision,
            subjects={"body": "穿夹克的旅客"},
        ),
        max_images=2,
    )
    seen = []

    def observe(path, *, asset_id, subject, **kwargs):
        seen.append(asset_id)
        return dict(
            asset_id=asset_id,
            asset_sha256=sha256(path.read_bytes()).hexdigest(),
            subject=subject,
            source="vision",
            confidence=0.96,
            details=["clothing"],
            faces={"front": ["front", "right"], "back": ["rear"], "side": ["right"]}[
                asset_id
            ],
        )

    monkeypatch.setattr(app, "probe_image", observe)
    request = tmp_path / "input.json"
    request.write_text(json.dumps(data))
    assert (
        app.main(
            [
                str(request),
                "--root",
                str(tmp_path),
                "--endpoint",
                "local",
                "--model",
                "mock",
                "--board",
                str(tmp_path / "index.html"),
            ]
        )
        == 0
    )
    result = json.loads(capsys.readouterr().out)
    assert seen == ["front", "side", "back"]
    assert {s["asset_id"] for s in result["selection"]["selected"]} == {"front", "back"}
    assert result["selection"]["new_image_count"] == int(not multiple)
    assert all(s["form"] == "jacket" for s in result["supply"]["added"])
    assert service._load() == project
    data["max_images"] = 1
    assert (
        app.prepare(data, root=tmp_path, endpoint="local", model="mock")["intent"]
        is None
    )
    data["images"] = [
        dict(anchor_id="body", asset_id="other", file="other.png", subject="other")
    ]
    with pytest.raises(ValueError, match="cannot mix"):
        app.prepare(data, root=tmp_path, endpoint="local", model="mock")
    data["images"] = []
    data["intent"]["reference_planning"]["selections"] = [
        dict(need_id="body", asset_id="suit")
    ]
    with pytest.raises(ValueError, match="outside the pinned"):
        app.prepare(data, root=tmp_path, endpoint="local", model="mock")


def test_required_motion_cannot_be_satisfied_by_a_subject_still(tmp_path, manifest):
    plan = manifest["intent"]["reference_planning"]
    plan["motion_reference_policy"] = "required"
    result = app.prepare(manifest, root=tmp_path)
    assert result["intent"] is None
    assert "auto:motion" in result["handoff"]["pending_bindings"]
    plan["selections"] = [dict(need_id="auto:motion", asset_id="front")]
    result = app.prepare(manifest, root=tmp_path)
    assert result["intent"] is None
    assert "REFERENCE_MEDIA_TYPE_CONFLICT:front" in result["selection"]["gaps"]


def test_preparation_preserves_measured_contact_failure(tmp_path, manifest):
    plan = manifest["intent"]["reference_planning"]
    plan["asset_interaction"] = dict(
        actor_id="b", giver_id="a", object_id="jar", grip_lead_seconds=-0.2
    )
    report = app.prepare(manifest, root=tmp_path)
    assert report["status"] == "blocked" and report["intent"] is None
    assert any(
        g.startswith("ASSET_HANDOFF_RELEASE_TOO_EARLY")
        for g in report["selection"]["gaps"]
    )
