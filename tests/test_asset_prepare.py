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
