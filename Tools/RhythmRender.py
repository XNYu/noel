"""Use the exact Flow close camera and color settings for a synchronized comparison."""
from pathlib import Path
import sys

import bpy

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from FlowRender import camera, configure
from RhythmTiming import OUT, TARGET


def main():
    assert Path(bpy.data.filepath).resolve()==TARGET
    scene = bpy.context.scene
    configure(scene)
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1
    scene.view_settings.look = "None"
    scene.frame_set(1)
    camera(scene,"close",True)
    if "movie" in sys.argv:
        folder = OUT/"movie"
        folder.mkdir(exist_ok=True)
        scene.render.filepath = str(folder/"####")
        scene.render.use_overwrite = True
        bpy.ops.render.render(animation=True)
    else:
        folder = OUT/"poses"
        folder.mkdir(exist_ok=True)
        scene.render.resolution_percentage = 50
        scene.cycles.samples = 4
        for f in [1,22,27,32,37,44,54,64,75,83,90,96,103,113,120,132,144,150,160]:
            scene.frame_set(f)
            scene.render.filepath = str(folder/f"{f:04d}.png")
            bpy.ops.render.render(write_still=True)


if __name__=="__main__":
    main()
