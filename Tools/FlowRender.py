"""Blender -b --python-exit-code 1 -P Tools/FlowRender.py -- MODE [quick].

MODE is oldgray, old, newgray, new, desktop or movie. Never save the render overrides.
"""
import argparse
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from FaceRender import bisque
from RefinedShape import BODY, KEYS, ROOT
from SkinRender import QUICK, configure, vertices


BUILD = ROOT / "build/flow"
OLD = ROOT / "Art/Noel-Refined.blend"
NEW = BUILD / "Flow.blend"

# Directions in Feline space, then fixed projected world-space centers and
# widths. Cover the sweep from the lifted ear tips to the lowest reaching toe.
# The shoulder inset looks slightly forward from behind the near upper arm.
VIEWS = {
    "close": ((-.72, -1, .10), .572, 2.430, 3.07),
    "side": ((0, -1, 0), -.482, 2.625, 3.07),
    "shoulder": ((.18, -1, .08), -.960, 2.548, 1.83),
}


def camera(scene, view, movie=False):
    direction, x, y, width = VIEWS[view]
    direction = scene.objects["Feline"].matrix_world.to_quaternion() @ Vector(direction)
    cam = scene.camera
    cam.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
    if movie:
        x += .085
        width = 3.53
    cam.location = cam.rotation_euler.to_matrix() @ Vector((x, y, 30))
    cam.data.type, cam.data.sensor_fit = "ORTHO", "AUTO"
    cam.data.ortho_scale = width
    cam.data.shift_x = cam.data.shift_y = 0
    scene.render.resolution_x, scene.render.resolution_y = (1920, 1080) if movie else (1280, 860)


def desktop(scene):
    cam = scene.camera
    cam.rotation_euler = Vector((0,1,-.07)).to_track_quat("-Z","Y").to_euler()
    axes = cam.rotation_euler.to_matrix()
    stage = [o for o in scene.objects if o.type=="MESH" and not o.hide_render]
    points = vertices(stage,bpy.context.evaluated_depsgraph_get())@np.asarray(axes)[:,:2]
    center = (points.max(0)+points.min(0))/2
    cam.location = axes@Vector((*center,30))
    cam.data.type,cam.data.sensor_fit = "ORTHO","AUTO"
    cam.data.ortho_scale = max(np.ptp(points,axis=0)/[682,1024])*1024/.94
    cam.data.shift_x = cam.data.shift_y = 0
    scene.render.resolution_x,scene.render.resolution_y = 682,1024
    for frame in (1,101):
        scene.frame_set(frame)
        scene.render.filepath = str(BUILD/f"desktop-{frame:04d}.png")
        bpy.ops.render.render(write_still=True)


def main(mode, quick):
    source = OLD if mode.startswith("old") else NEW
    if Path(bpy.data.filepath).resolve() != source.resolve():
        bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    configure(scene)
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1
    scene.view_settings.look = "None"
    scene.frame_set(1)
    if mode == "desktop":
        desktop(scene)
        return
    if mode.endswith("gray"):
        for obj in scene.objects:
            if obj.type == "MESH":
                obj.hide_render = obj.name != BODY
        bisque(scene)  # Neutral normal ramp and short-range ambient occlusion.

    movie = mode == "movie"
    folder = BUILD / ("movie" if movie else "plates")
    folder.mkdir(parents=True, exist_ok=True)
    for view in (("close",) if movie else VIEWS):
        scene.frame_set(1)
        camera(scene, view, movie)
        if movie and not quick:
            scene.render.filepath = str(folder / "####")
            bpy.ops.render.render(animation=True)
            return
        for frame in QUICK if quick else KEYS:
            scene.frame_set(frame)
            prefix = "" if movie else f"{mode}-{view}-"
            scene.render.filepath = str(folder / f"{prefix}{frame:04d}.png")
            bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("oldgray", "old", "newgray", "new", "movie", "desktop"))
    parser.add_argument("quick", nargs="?", choices=("quick",))
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    main(args.mode, args.quick)
