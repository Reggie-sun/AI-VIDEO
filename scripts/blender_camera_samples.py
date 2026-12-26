"""Read the selected scene from Blender in background mode. JSON to stdout, no render/save.

blender -b --factory-startup --disable-autoexec input.blend -S Scene --python-exit-code 1 \
    -P scripts/blender_camera_samples.py -- --frames 1 12 24 --subject Car
"""
import argparse
import json
import sys


def read_samples(scene, depsgraph, frames, subject=None):
    if not frames or frames != sorted(set(frames)):
        raise ValueError("supply ordered unique frames")
    if frames[0] < scene.frame_start or frames[-1] > scene.frame_end:
        raise ValueError("reference frames outside scene")
    unit = scene.unit_settings.scale_length
    if scene.unit_settings.system == "NONE":
        unit = 1.0
    poses, subject_positions = [], []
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
    finally:
        scene.frame_set(initial)
    return {"scene": scene.name, "frames": frames, "fps": scene.render.fps / scene.render.fps_base,
            "meters_per_unit": unit, "scale_assumed": scene.unit_settings.system == "NONE",
            "poses": poses, "subject": subject, "subject_positions_m": subject_positions}


def main():
    import bpy

    if not bpy.app.background or not bpy.data.filepath:
        raise ValueError("use a saved file in background mode")
    parser = argparse.ArgumentParser()
    parser.add_argument("--frames", type=int, nargs="+")
    parser.add_argument("--subject")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    scene = bpy.context.scene
    data = read_samples(scene, bpy.context.evaluated_depsgraph_get(),
                        args.frames or [scene.frame_current], args.subject)
    print("CAMERA_SAMPLES=" + json.dumps(data, allow_nan=False))


if __name__ == "__main__":
    main()
