"""Run with Blender -b build/skin/Skin.blend -P Tools/SkinRender.py [-- quick].

Lock the cameras to the swept silhouettes, not the rest mesh or individual
poses. Only the cameras and render settings change, and only in memory.
"""

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build/skin"
FPS = 30
FRAMES = range(1, 181)  # 181 repeats the opening pose.
KEYS = (1, 49, 75, 101, 146, 165)
QUICK = (1, 101)
SIZES = {
    "close": (1260, 1040),
    "full": (600, 1040),
    "side": (1260, 1040),
    "front": (1000, 1040),
}


def vertices(objects, graph):
    """Read just the evaluated mesh positions, including skin and bone parenting."""
    import numpy as np

    parts = []
    for source in objects:
        obj = source.evaluated_get(graph)
        verts = obj.data.vertices
        if not verts:
            continue
        co = np.empty(len(verts) * 3, dtype=np.float32)
        verts.foreach_get("co", co)
        world = np.asarray(obj.matrix_world, dtype=np.float32)
        parts.append(co.reshape(-1, 3) @ world[:3, :3].T + world[:3, 3])
    return np.concatenate(parts)


def fit(scene, graph, rig, cameras):
    """Project actual vertices onto the right/up axes of each orthographic view."""
    import numpy as np

    cat = [o for o in rig.children_recursive if o.type == "MESH" and not o.hide_render]
    if not cat:
        raise ValueError("Expected skin meshes parented to the Feline armature")
    stage = [o for o in scene.objects if o.type == "MESH" and not o.hide_render and o not in cat]
    axes = {name: np.asarray(cam.rotation_euler.to_matrix(), dtype=np.float32)[:, :2]
            for name, cam in cameras.items()}
    # The stage is static. Include the entire set in the portrait, but use
    # only the cat to meter the three details. All views render the same set.
    background = vertices(stage, graph) @ axes["full"]
    low = {name: np.full(2, np.inf) for name in cameras}
    high = {name: np.full(2, -np.inf) for name in cameras}
    low["full"], high["full"] = background.min(axis=0), background.max(axis=0)
    for frame in FRAMES:
        scene.frame_set(frame)
        points = vertices(cat, graph)
        for name, basis in axes.items():
            xy = points @ basis
            low[name] = np.minimum(low[name], xy.min(axis=0))
            high[name] = np.maximum(high[name], xy.max(axis=0))

    for name, cam in cameras.items():
        size = SIZES[name]
        center = (low[name] + high[name]) / 2
        # AUTO sensor fit uses the longer image dimension for ortho_scale.
        fill = .925 if name == "full" else .90
        cam.data.ortho_scale = max((high[name] - low[name]) / size) * max(size) / fill
        cam.location = cam.rotation_euler.to_matrix() @ Vector((*center, 30))
        print(f"{name}: center {center}, span {cam.data.ortho_scale:.4f}", flush=True)


def configure(scene):
    render = scene.render
    render.engine = "CYCLES"
    render.fps, render.fps_base = FPS, 1
    render.resolution_percentage = 100
    render.pixel_aspect_x = render.pixel_aspect_y = 1
    render.use_border = False
    render.use_persistent_data = True
    render.film_transparent = True
    render.use_file_extension = True
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGBA"
    render.image_settings.color_depth = "8"
    render.image_settings.compression = 15
    render.dither_intensity = 0
    scene.view_settings.view_transform = "Standard"
    scene.cycles.samples = 8
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_animated_seed = False
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 0  # Original normal-ramp emission only.
    scene.frame_start, scene.frame_end, scene.frame_step = FRAMES[0], FRAMES[-1], 1


def main(quick):
    scene = bpy.context.scene
    configure(scene)
    scene.frame_set(1)
    rig = scene.objects["Feline"]
    local = rig.matrix_world.to_quaternion()
    directions = {
        "close": local @ Vector((-.72, -1, .09)),
        "full": Vector((0, -1, .07)),
        "side": local @ Vector((0, -1, .08)),
        "front": local @ Vector((-1, -.38, .05)),
    }
    cameras = {}
    for name, direction in directions.items():
        data = bpy.data.cameras.new(name)
        data.type, data.sensor_fit = "ORTHO", "AUTO"
        camera = bpy.data.objects.new(name, data)
        scene.collection.objects.link(camera)
        camera.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
        cameras[name] = camera

    output = BUILD / ("quick" if quick else "frames")
    output.mkdir(parents=True, exist_ok=True)
    print(f"Fitting views for {output}", flush=True)
    fit(scene, bpy.context.evaluated_depsgraph_get(), rig, cameras)
    for name, camera in cameras.items():
        scene.camera = camera
        scene.render.resolution_x, scene.render.resolution_y = SIZES[name]
        if not quick and name in ("close", "full"):
            scene.render.filepath = str(output / f"{name}-####")
            bpy.ops.render.render(animation=True)
        else:
            for frame in QUICK if quick else KEYS:
                scene.frame_set(frame)
                scene.render.filepath = str(output / f"{name}-{frame:04d}.png")
                bpy.ops.render.render(write_still=True)
                print(scene.render.filepath, flush=True)
    print(f"Rendered plates: {output}", flush=True)


if __name__ == "__main__":
    # SkinBoard imports the plate contract above without requiring Blender.
    import bpy
    from mathutils import Vector

    main("--" in sys.argv and "quick" in sys.argv[sys.argv.index("--") + 1:])
