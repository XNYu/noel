"""One locked lens for playback and all return-to-rest seams."""
import hashlib
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from CozyMotion import BUILD, END, FPS, SAMPLES, SCENE, START
from SkinRender import configure


def camera(scene):
    cam = scene.camera
    cam.rotation_euler = Vector((.795,1,-.23)).to_track_quat("-Z","Y").to_euler()
    center = Vector((-.32,-1.69,2.834))
    cam.location = center+cam.rotation_euler.to_matrix()@Vector((0,0,30))
    cam.data.type,cam.data.sensor_fit = "ORTHO","AUTO"
    cam.data.ortho_scale = 3.11
    cam.data.shift_x = cam.data.shift_y = 0


def main():
    assert Path(bpy.data.filepath).resolve()==SCENE
    scene = bpy.context.scene
    configure(scene)
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1
    scene.view_settings.look = "None"
    scene.frame_set(1)
    camera(scene)
    render = scene.render
    args = sys.argv[sys.argv.index("--")+1:]
    mode = args[0]
    folder = BUILD/mode
    folder.mkdir(exist_ok=True)
    if mode=="movie":
        render.resolution_x,render.resolution_y = 1280,720
        scene.cycles.samples = 4
        render.filepath = str(folder/"####")
        scene.frame_start,scene.frame_end = (map(int,args[1:]) if len(args)>1 else (1,END-1))
        digest = hashlib.sha256(SCENE.read_bytes()).hexdigest()
        manifest = folder/f"frames-{scene.frame_start}-{scene.frame_end}.json"
        bpy.ops.render.render(animation=True)
        assert hashlib.sha256(SCENE.read_bytes()).hexdigest()==digest
        hashes = {str(f):hashlib.sha256((folder/f"{f:04d}.png").read_bytes()).hexdigest()
                  for f in range(scene.frame_start,scene.frame_end+1)}
        manifest.write_text(json.dumps(dict(scene=digest,frames=hashes)))
        return
    render.resolution_x,render.resolution_y = 768,432
    scene.cycles.samples = 3
    for n in args[1:] or SAMPLES:
        for t in SAMPLES[n]:
            f = START[n]+round(FPS*t)
            scene.frame_set(f)
            render.filepath = str(folder/f"{f:04d}-{n}.png")
            bpy.ops.render.render(write_still=True)


if __name__=="__main__":
    main()
