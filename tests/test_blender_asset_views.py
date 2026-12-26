"""Offline capture tests. Blender operations are fakes, face geometry is shared."""
import base64
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS

import numpy as np
import pytest

from scripts import blender_asset_views as capture
from scripts import blender_camera_samples


_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+"
    "A8AAQUBAScY42YAAAAASUVORK5CYII="
)


class _Vector(np.ndarray):
    def __new__(cls, values):
        return np.asarray(values, dtype=float).view(cls)

    def normalized(self):
        return self / np.linalg.norm(self)

    def cross(self, other):
        return _Vector(np.cross(self, other))


class _Rig:
    children_recursive = ()
    visible_camera = True
    hide_render = False

    def get(self, key, default=None):
        return {"subject_front": "+X"}.get(key, default)


@pytest.fixture
def stage(tmp_path, monkeypatch):
    source = tmp_path / "scene.blend"
    source.write_bytes(b"saved blend")
    root = _Rig()
    cam = NS(name="Cam", data=NS(type="PERSP", clip_start=0.1, clip_end=200),
             matrix_world=NS(translation=_Vector([6, 0, 0])))
    cam.evaluated_get = lambda graph: cam
    render = NS(filepath="//original", image_settings=NS(media_type="VIDEO", file_format="FFMPEG"),
                use_compositing=True, use_sequencer=True, use_border=False, use_multiview=False,
                use_motion_blur=True)
    scene = NS(name="Scene", frame_current=3, frame_subframe=0, camera=cam, render=render,
               objects={"Rig": root})
    scene.ray_cast = lambda *args: (True, _Vector([1, 0, 0]), _Vector([1, 0, 0]), 0, root, None)
    uv = NS(x=0.5, y=0.5, z=5)
    monkeypatch.setitem(sys.modules, "mathutils", NS(Vector=_Vector))
    monkeypatch.setitem(sys.modules, "bpy_extras.object_utils",
                        NS(world_to_camera_view=lambda *args: uv))

    def read(scene, graph, frames, name, *, subject_front, subject_up):
        assert (frames, name, subject_front, subject_up) == ([scene.frame_current], "Rig", "+X", "+Z")
        return {
            "frames": frames, "meters_per_unit": 1.0, "scale_assumed": False,
            "poses": [{"progress": 0, "forward": [-1, 0, 0], "position_m": [6, 0, 0],
                       "up": [0, 0, 1],
                       "lens": {"projection": "perspective", "focal_length_mm": 40}}],
            "subject_poses": [{"progress": 0, "center_m": [0, 0, 0], "forward": [1, 0, 0],
                               "up": [0, 0, 1], "half_extents_m": [1, 1, 1]}],
        }

    monkeypatch.setattr(blender_camera_samples, "read_samples", read)
    paths = []

    def write(*, write_still):
        path = Path(render.filepath)
        assert write_still and not path.exists()
        assert not render.use_compositing and not render.use_sequencer
        assert not render.use_motion_blur
        assert render.image_settings.file_format == "PNG"
        paths.append(path)
        path.write_bytes(_PNG)
        return {"FINISHED"}

    operator = NS(render=write)
    bpy = NS(context=NS(scene=scene, evaluated_depsgraph_get=lambda: NS(update=lambda: None)),
             ops=NS(render=operator), app=NS(background=True, version=(5, 2, 1)), data=NS(filepath=str(source)))
    monkeypatch.setitem(sys.modules, "bpy", bpy)
    image = tmp_path / "rear-side.png"  # Name deliberately contradicts the measured view.
    metadata = tmp_path / "view.json"

    def run():
        return capture.render_asset_view(image, subject="Rig", subject_anchor_id="car",
                                         metadata=metadata)

    return NS(run=run, operator=operator, scene=scene, image=image, metadata=metadata,
              source=source, paths=paths, uv=uv, root=root)


def test_same_render_uses_project_geometry_and_restores_settings(stage):
    row = stage.run()
    assert json.loads(stage.metadata.read_text()) == row
    assert row["asset_sha256"] == hashlib.sha256(stage.image.read_bytes()).hexdigest()
    assert row["blend_sha256"] == hashlib.sha256(stage.source.read_bytes()).hexdigest()
    assert row["faces"] == ["front"] and row["visibility"] == "sampled_visible"
    assert row["reason"] is None and row["subject_front"] == "+X"
    assert row["subject_anchor_id"] == "car" and row["frame"] == 3
    assert len(stage.paths) == 1 and not stage.paths[0].exists()
    settings = stage.scene.render
    assert settings.filepath == "//original" and settings.use_sequencer and settings.use_compositing
    assert settings.use_motion_blur
    assert settings.image_settings == NS(media_type="VIDEO", file_format="FFMPEG")


@pytest.mark.parametrize("existing", ["image", "metadata"])
def test_never_labels_preexisting_files(stage, existing):
    prior = getattr(stage, existing)
    prior.write_bytes(b"unrelated")
    with pytest.raises(ValueError, match="new output"):
        stage.run()
    assert prior.read_bytes() == b"unrelated" and stage.paths == []


@pytest.mark.parametrize("reason", [
    "possible_occlusion", "outside_camera_frame", "insufficient_surface_hits",
    "uncertain_render_visibility", "indeterminate_geometry",
])
def test_uncertain_geometry_does_not_issue_labels(stage, monkeypatch, reason):
    monkeypatch.setattr(capture, "_faces",
                        lambda *args: [] if reason == "indeterminate_geometry" else ["front"])
    if reason == "possible_occlusion":
        stage.scene.ray_cast = lambda *args: (True, _Vector([3, 0, 0]), None, 1, object(), None)
    elif reason == "outside_camera_frame":
        stage.uv.x = 1.25
    elif reason == "insufficient_surface_hits":
        stage.scene.ray_cast = lambda *args: (False, None, None, -1, None, None)
    elif reason == "uncertain_render_visibility":
        stage.root.hide_render = True
    row = stage.run()
    assert row["faces"] == [] and row["reason"] == reason
    assert row["visibility"] == "NOT_EVALUATED"


@pytest.mark.parametrize("failure", ["cancel", "missing", "changed", "invalid", "incomplete"])
def test_no_stale_publication_on_render_failure(stage, monkeypatch, failure):
    monkeypatch.setattr(capture, "_faces", lambda *args: ["front"])
    write = stage.operator.render

    def failed(**kwargs):
        if failure == "changed":
            stage.scene.frame_current += 1
            return write(**kwargs)
        if failure == "incomplete":
            Path(stage.scene.render.filepath).write_bytes(_PNG[:-5])
        if failure == "invalid":
            Path(stage.scene.render.filepath).write_bytes(b"not a png")
        return {"CANCELLED"} if failure == "cancel" else {"FINISHED"}

    stage.operator.render = failed
    with pytest.raises(RuntimeError):
        stage.run()
    assert not stage.image.exists() and not stage.metadata.exists()
    assert stage.scene.render.filepath == "//original"


def test_single_blocker_inside_box_invalidates_otherwise_visible_face(stage, monkeypatch):
    monkeypatch.setattr(capture, "_faces", lambda *args: ["front"])
    original = stage.scene.ray_cast
    count = 0

    def blocked(*args):
        nonlocal count
        count += 1
        if count == 13:
            return True, _Vector([0.7, 0, 0]), None, 1, object(), None
        return original(*args)

    stage.scene.ray_cast = blocked
    row = stage.run()
    assert row["faces"] == [] and row["reason"] == "possible_occlusion"


@pytest.mark.parametrize("replaced", [True, False])
def test_json_contention_only_rolls_back_our_own_png(stage, monkeypatch, replaced):
    monkeypatch.setattr(capture, "_faces", lambda *args: ["front"])
    link = capture.os.link

    def race(src, dest):
        if dest == stage.metadata:
            stage.metadata.write_bytes(b"another job")
            if replaced:
                stage.image.unlink()
                stage.image.write_bytes(b"another image")
        link(src, dest)

    monkeypatch.setattr(capture.os, "link", race)
    with pytest.raises(FileExistsError):
        stage.run()
    assert stage.metadata.read_bytes() == b"another job"
    if replaced:
        assert stage.image.read_bytes() == b"another image"
    else:
        assert not stage.image.exists()


@pytest.mark.parametrize(("hits_per_plane", "expected"), [
    ((0, 3, 0), ["front"]), ((2, 2, 2), []),
])
def test_recessed_surface_requires_full_threshold_on_one_plane(
    stage, monkeypatch, hits_per_plane, expected,
):
    monkeypatch.setattr(capture, "_faces", lambda *args: ["front"])
    original = stage.scene.ray_cast
    rays = iter(hit < count for count in hits_per_plane for hit in range(25))

    def recessed(*args):
        return original(*args) if next(rays) else (False, None, None, -1, None, None)

    stage.scene.ray_cast = recessed
    assert stage.run()["faces"] == expected


def test_python_worktree_and_blender_choose_separate_interpreters(tmp_path, monkeypatch):
    monkeypatch.setattr(capture, "_REPO", tmp_path)
    monkeypatch.setattr(sys, "executable", "/external/venv/bin/python3")
    assert capture._project_python() == Path("/external/venv/bin/python3")
    monkeypatch.setitem(sys.modules, "bpy", NS(app=NS(binary_path="/opt/blender/blender")))
    with pytest.raises(ValueError, match="requires"):
        capture._project_python()
    monkeypatch.setattr(sys, "executable", "/opt/blender/blender")
    with pytest.raises(ValueError, match="requires"):
        capture._project_python()
    project_python = tmp_path / ".venv/bin/python"
    project_python.parent.mkdir(parents=True)
    project_python.touch()
    assert capture._project_python() == project_python
