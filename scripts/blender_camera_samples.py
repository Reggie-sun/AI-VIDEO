"""Read the selected scene from Blender in background mode. JSON to stdout, no render/save.

blender -b --factory-startup --disable-autoexec input.blend -S Scene --python-exit-code 1 \
    -P scripts/blender_camera_samples.py -- --frames 1 12 24 --subject Car
"""
import argparse
import json
import sys


_AXES = ("+X", "-X", "+Y", "-Y", "+Z", "-Z")


def _subject_pose(root, members, depsgraph, unit, progress, front, up):
    """Enclose evaluated mesh/curve bounds in the subject's moving local axes."""
    from mathutils import Vector

    basis = root.matrix_world.to_3x3()
    if basis.determinant() <= 0:
        raise ValueError("mirrored or singular subject transform")
    def direction(name):
        axis = basis.col["XYZ".index(name[-1])].normalized()
        return axis if name[0] == "+" else -axis
    forward, vertical = direction(front), direction(up)
    if abs(forward.dot(vertical)) > 1e-5:
        raise ValueError("subject axes must be perpendicular")
    axes = (forward, vertical.cross(forward), vertical)
    low, high = [float("inf")] * 3, [-float("inf")] * 3
    for member in members:
        obj = member.evaluated_get(depsgraph)
        if obj.hide_render or obj.type not in {"MESH", "CURVE", "SURFACE", "FONT", "META"}:
            continue
        for corner in obj.bound_box:
            world = obj.matrix_world @ Vector(corner)
            for i, axis in enumerate(axes):
                value = axis.dot(world)
                low[i], high[i] = min(low[i], value), max(high[i], value)
    if any(a >= b for a, b in zip(low, high)):
        raise ValueError("subject requires nonempty three-dimensional geometry")
    center = sum((axis * ((a+b)/2) for axis, a, b in zip(axes, low, high)), Vector())
    return {"progress": progress, "center_m": list(center * unit), "forward": list(forward),
            "up": list(vertical), "half_extents_m": [(b-a)*unit/2 for a,b in zip(low, high)]}


def read_samples(scene, depsgraph, frames, subject=None, *, subject_front=None, subject_up="+Z"):
    if subject_front and (not subject or subject_front not in _AXES or subject_up not in _AXES
                          or subject_front[-1] == subject_up[-1]):
        raise ValueError("select a subject and distinct front and up axes")
    if not frames or frames != sorted(set(frames)):
        raise ValueError("supply ordered unique frames")
    if frames[0] < scene.frame_start or frames[-1] > scene.frame_end:
        raise ValueError("reference frames outside scene")
    unit = scene.unit_settings.scale_length
    if scene.unit_settings.system == "NONE":
        unit = 1.0
    poses, subject_positions = [], []
    boxes = []
    if subject_front:
        root = scene.objects[subject]
        members = [root, *root.children_recursive]
    initial = scene.frame_current
    try:
        for frame in frames:
            scene.frame_set(frame)
            depsgraph.update()
            if not scene.camera:
                raise ValueError("missing active camera")
            cam = scene.camera.evaluated_get(depsgraph)
            if cam.data.type == "PERSP":
                lens = {"projection": "perspective", "focal_length_mm": cam.data.lens,
                        "sensor_width_mm": cam.data.sensor_width}
            elif cam.data.type == "ORTHO":
                lens = {"projection": "orthographic", "scale_m": cam.data.ortho_scale * unit}
            else:
                raise ValueError("unsupported camera projection")
            world = cam.matrix_world
            rotation = world.to_quaternion().to_matrix()
            poses.append({
                "progress": (frame - frames[0]) / max(1, frames[-1] - frames[0]),
                "position_m": list(world.translation * unit),
                "forward": list(-rotation.col[2]),
                "up": list(rotation.col[1]),
                "lens": lens,
            })
            if subject:
                obj = scene.objects[subject].evaluated_get(depsgraph)
                subject_positions.append(list(obj.matrix_world.translation * unit))
                if subject_front:
                    boxes.append(_subject_pose(obj, members, depsgraph, unit,
                                               poses[-1]["progress"], subject_front, subject_up))
    finally:
        scene.frame_set(initial)
    return {"scene": scene.name, "frames": frames, "fps": scene.render.fps / scene.render.fps_base,
            "meters_per_unit": unit, "scale_assumed": scene.unit_settings.system == "NONE",
            "poses": poses, "subject": subject, "subject_positions_m": subject_positions,
            **({"subject_poses": boxes} if boxes else {})}


def main():
    import bpy

    if not bpy.app.background or not bpy.data.filepath:
        raise ValueError("use a saved file in background mode")
    parser = argparse.ArgumentParser()
    parser.add_argument("--frames", type=int, nargs="+")
    parser.add_argument("--subject")
    parser.add_argument("--subject-front", choices=_AXES, help="local front, e.g. --subject-front=-X")
    parser.add_argument("--subject-up", choices=_AXES, default="+Z")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    scene = bpy.context.scene
    data = read_samples(scene, bpy.context.evaluated_depsgraph_get(),
                        args.frames or [scene.frame_current], args.subject,
                        subject_front=args.subject_front, subject_up=args.subject_up)
    print("CAMERA_SAMPLES=" + json.dumps(data, allow_nan=False))


if __name__ == "__main__":
    main()
