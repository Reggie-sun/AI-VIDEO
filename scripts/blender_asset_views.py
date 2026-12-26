"""Render one new, measured reference PNG in a saved background Blender scene.

blender -b --factory-startup --disable-autoexec input.blend --python-exit-code 1 \
    -P scripts/blender_asset_views.py -- --subject Car --subject-anchor-id car \
    --subject-front=-X --output car.png --metadata car.json

The source digest identifies the loaded file on disk. An art script may change
the active camera and materials in memory before calling render_asset_view().
Visibility samples probe geometry, not shading, legibility or final output QA.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

_REPO = Path(__file__).resolve().parents[1]
_PAIRS = (("front", "rear"), ("left", "right"), ("top", "bottom"))


def _production_faces():
    """Run only in project Python. Blender's embedded Python may lack Pydantic."""
    sys.path.insert(0, str(_REPO / "src"))
    from ai_video.production.shot_camera_reference import CameraPose
    from ai_video.production.subject_view_coverage import (
        SubjectPose,
        SubjectTrack,
        exposed_faces,
    )

    camera, subject, anchor = json.load(sys.stdin)
    pose = SubjectPose.model_validate(subject)
    SubjectTrack(anchor_id=anchor, poses=(pose,))
    print(json.dumps(exposed_faces(CameraPose.model_validate(camera), pose)))


def _project_python():
    # Blender 5 may expose its bundled python3 as sys.executable. It lacks
    # the application dependencies, so prefer the project environment.
    python = _REPO / ".venv/bin/python"
    if python.is_file():
        return python
    # An isolated checkout under ordinary Python can use its invoking venv.
    active = Path(sys.executable)
    app = getattr(sys.modules.get("bpy"), "app", None)
    if not getattr(app, "binary_path", "") and active.name.lower().startswith(("python", "pypy")):
        return active
    raise ValueError("Blender capture requires the project's .venv/bin/python")


def _faces(camera, subject, anchor):
    # Neither object names nor measurements become executable arguments.
    result = subprocess.run(
        [str(_project_python()), "-I", "-B", str(Path(__file__).resolve()),
         "--measure"],
        cwd=_REPO, input=json.dumps([camera, subject, anchor], allow_nan=False),
        capture_output=True, text=True, timeout=60,
    )
    if result.returncode:
        raise ValueError("project Python failed to validate the anchor and poses")
    return json.loads(result.stdout)


def _digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _measure(scene, graph, name, front, up):
    if str(_REPO) not in sys.path:
        sys.path.insert(0, str(_REPO))
    from scripts.blender_camera_samples import read_samples

    if scene.frame_subframe:
        raise ValueError("render an integer scene frame")
    camera = scene.camera
    sample = read_samples(scene, graph, [scene.frame_current], name,
                          subject_front=front, subject_up=up)
    graph.update()
    if scene.camera != camera or not sample.get("subject_poses"):
        raise ValueError("unstable camera or missing subject front axis")
    return {
        "scene": scene.name, "frame": sample["frames"][0], "camera_name": camera.name,
        "subject_name": name, "subject_front": front, "subject_up": up,
        "camera": sample["poses"][0], "subject": sample["subject_poses"][0],
        "meters_per_unit": sample["meters_per_unit"], "scale_assumed": sample["scale_assumed"],
    }


def _visibility(scene, graph, sample, faces):
    """Check 5x5 ray grids at three depths through each predicted side."""
    from bpy_extras.object_utils import world_to_camera_view
    from mathutils import Vector

    if not faces:
        return "indeterminate_geometry"
    unit = sample["meters_per_unit"]
    box = sample["subject"]
    center = Vector(box["center_m"]) / unit
    forward, up = Vector(box["forward"]), Vector(box["up"])
    axes = (forward, up.cross(forward), up)
    extents = [value / unit for value in box["half_extents_m"]]
    root = scene.objects[sample["subject_name"]]
    members = {root, *root.children_recursive}
    cam = scene.camera.evaluated_get(graph)
    eye = cam.matrix_world.translation
    direction = Vector(sample["camera"]["forward"])
    parallel = cam.data.type == "ORTHO"
    for face in faces:
        index, sign = next((i, 1 if face == pair[0] else -1)
                           for i, pair in enumerate(_PAIRS) if face in pair)
        normal = axes[index] * sign
        a, b = [axis * size for i, (axis, size) in enumerate(zip(axes, extents))
                if i != index]
        # A protrusion or a rotated child's bounds may push the outer plane
        # well past the body. Test parallel slices in the camera-facing half.
        # Never combine sparse hits across slices or ignore a sampled blocker.
        most_hits = 0
        for fraction in (1.0, 0.75, 0.5):
            base = center + normal * (extents[index] * fraction)
            hits = 0
            for x in range(-2, 3):
                for y in range(-2, 3):
                    point = base + (a * x + b * y) * 0.3
                    uv = world_to_camera_view(scene, cam, point)
                    if not (0 <= uv.x <= 1 and 0 <= uv.y <= 1
                            and cam.data.clip_start < uv.z < cam.data.clip_end):
                        return "outside_camera_frame"
                    start = point - direction * uv.z if parallel else eye
                    ray = (point - start).normalized()
                    hit, location, surface, _, obj, _ = scene.ray_cast(graph, start, ray)
                    if not hit:
                        continue
                    if obj not in members:
                        # A blocker can sit *inside* the proxy, in front of a recessed
                        # surface. Only disregard background hits beyond the box.
                        offset = location - center
                        inside = all(abs(offset.dot(axis)) <= extent + 1e-5
                                     for axis, extent in zip(axes, extents))
                        if inside or (location - point).dot(ray) < 0:
                            return "possible_occlusion"
                        continue
                    depth = (location - eye).dot(direction)
                    if not cam.data.clip_start < depth < cam.data.clip_end:
                        return "outside_camera_frame"
                    if obj.hide_render or not obj.visible_camera:
                        return "uncertain_render_visibility"
                    # Require the sampled side itself, not just some part of the rig.
                    if surface.dot(normal) >= 0.5 and (location - center).dot(normal) > 0:
                        hits += 1
            most_hits = max(most_hits, hits)
        if most_hits < 3:
            return "insufficient_surface_hits"
    return None


def _render_png(bpy, path):
    render = bpy.context.scene.render
    settings = render.image_settings
    previous = (render.filepath, settings.media_type, settings.file_format,
                render.use_compositing, render.use_sequencer, render.use_motion_blur)
    try:
        # An unrelated strip or compositor image cannot replace the scene.
        render.use_compositing = render.use_sequencer = False
        # One integer measurement only establishes a single instant.
        render.use_motion_blur = False
        settings.media_type = "IMAGE"
        settings.file_format = "PNG"
        render.filepath = str(path)
        if bpy.ops.render.render(write_still=True) != {"FINISHED"}:
            raise RuntimeError("Blender did not finish rendering")
        if path.is_symlink() or not path.is_file():
            raise RuntimeError("no fresh rendered PNG")
        with path.open("rb") as stream:
            if stream.read(16) != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR":
                raise RuntimeError("unexpected render format")
            stream.seek(-12, os.SEEK_END)
            if stream.read() != b"\x00\x00\x00\x00IEND\xaeB`\x82":
                raise RuntimeError("incomplete PNG render")
    finally:
        (render.filepath, settings.media_type, settings.file_format,
         render.use_compositing, render.use_sequencer, render.use_motion_blur) = previous


def _publish(fresh, image, record, row):
    """Publish complete, exclusive files. Remove our own image on JSON contention."""
    if not record:
        os.link(fresh, image)
        return
    with tempfile.TemporaryDirectory(dir=record.parent) as temp:
        staged = Path(temp) / "metadata.json"
        staged.write_text(json.dumps(row, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                          encoding="utf-8")
        os.link(fresh, image)
        try:
            os.link(staged, record)
        except BaseException:
            try:
                if os.path.samestat(fresh.stat(), image.lstat()):
                    image.unlink()
            except FileNotFoundError:
                pass
            raise


def render_asset_view(output, *, subject, subject_anchor_id, subject_front=None,
                      subject_up=None, metadata=None):
    """Return one row tied to a fresh render. Existing destinations are refused.

    The rig can store its local axes as subject_front / subject_up properties.
    Uncertain measurements carry no usable face labels.
    """
    import bpy

    if bpy.app.version < (5, 0, 0):
        raise ValueError("requires Blender 5 or newer for render media settings")
    if not bpy.app.background or not bpy.data.filepath:
        raise ValueError("use a saved file in background mode")
    image = Path(output).absolute()
    record = Path(metadata).absolute() if metadata is not None else None
    if image.suffix.lower() != ".png" or (record and record.suffix.lower() != ".json"):
        raise ValueError("expected PNG and optional JSON destinations")
    for path in (image, record):
        if path and (path.exists() or path.is_symlink() or not path.parent.is_dir()):
            raise ValueError("use new output paths in existing directories")
    source = Path(bpy.data.filepath)
    source_sha = _digest(source)
    scene = bpy.context.scene
    if scene.render.use_border or scene.render.use_multiview:
        raise ValueError("select a single full-frame camera")
    root = scene.objects[subject]
    front = subject_front or root.get("subject_front")
    up = subject_up or root.get("subject_up", "+Z")
    if not front:
        raise ValueError("set subject_front on the rig or specify its local front axis")
    graph = bpy.context.evaluated_depsgraph_get()
    sample = _measure(scene, graph, subject, front, up)
    faces = _faces(sample["camera"], sample["subject"], subject_anchor_id)
    reason = _visibility(scene, graph, sample, faces)
    with tempfile.TemporaryDirectory(dir=image.parent) as temp:
        fresh = Path(temp) / "render.png"
        _render_png(bpy, fresh)
        if (_measure(scene, bpy.context.evaluated_depsgraph_get(), subject, front, up) != sample
                or _digest(source) != source_sha):
            raise RuntimeError("scene, camera or subject changed during capture")
        row = {
            "schema": "blender-asset-view/1", **sample, "blend_sha256": source_sha,
            "subject_anchor_id": subject_anchor_id, "asset_sha256": _digest(fresh),
            "faces": [] if reason else faces,
            "visibility": "NOT_EVALUATED" if reason else "sampled_visible", "reason": reason,
        }
        _publish(fresh, image, record, row)
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    parser.add_argument("--metadata")
    parser.add_argument("--subject", required=True)
    parser.add_argument("--subject-anchor-id", required=True)
    parser.add_argument("--subject-front")
    parser.add_argument("--subject-up")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    row = render_asset_view(**vars(args))
    print("ASSET_VIEW=" + json.dumps(row, allow_nan=False))


if __name__ == "__main__":
    if sys.argv[1:] == ["--measure"]:
        _production_faces()
    else:
        main()
