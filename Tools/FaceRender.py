"""Head-relative portraits and isolated final render directories."""
from pathlib import Path
import sys

import bpy
from mathutils import Vector
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from RefinedGroom import VELVET, graph
from RefinedRender import camera
from RefinedShape import BODY, KEYS
from SkinGeometry import FACE, TURN
from SkinRender import configure


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/"build/face"
FRONT = Vector((-np.cos(TURN),-np.sin(TURN),0))
SIDE = Vector((np.sin(TURN),-np.cos(TURN),0))


def bisque(scene):
    tree = scene.objects[BODY].data.materials[0].node_tree
    tree.nodes.clear()
    make,feed,vec = graph(tree)
    normal = make("ShaderNodeNewGeometry",-4,0).outputs["Normal"]
    light = vec("DOT_PRODUCT",-3,2,normal,(-.68,-.285,.676))
    ramp = make("ShaderNodeMapRange",-2,2)
    feed(ramp,0,light)
    for i,v in enumerate((-.68,1,.105,.90),1):
        feed(ramp,i,v)
    occlusion = make("ShaderNodeAmbientOcclusion",-2,-1,samples=12)
    feed(occlusion,"Distance",.225)
    shade = vec("SCALE",0,1,occlusion.outputs[0],ramp.outputs[0])
    emission = make("ShaderNodeEmission",1,1)
    feed(emission,0,shade)
    feed(make("ShaderNodeOutputMaterial",2,1),0,emission.outputs[0])


def portrait(scene,angle):
    head = scene.objects["Feline"].pose.bones["Head"]
    m = scene.objects["Feline"].matrix_world @ head.matrix @ head.bone.matrix_local.inverted()
    origin = m @ (Vector(FACE)+.095*FRONT+Vector((0,0,.086)))
    orientation = {"front":FRONT,"side":SIDE,"three":(FRONT+SIDE).normalized()}[angle]
    direction = (m.to_3x3()@orientation).normalized()
    cam = scene.camera
    cam.location = origin+direction*10
    cam.rotation_euler = (m.to_quaternion()@(-orientation).to_track_quat("-Z","Y")).to_euler()
    cam.data.type,cam.data.sensor_fit = "ORTHO","AUTO"
    cam.data.ortho_scale = 1.456
    cam.data.shift_x = cam.data.shift_y = 0
    scene.render.resolution_x,scene.render.resolution_y = 960,860


def main(mode,quick):
    scene = bpy.context.scene
    configure(scene)
    scene.frame_set(1)
    if mode=="movie":
        camera(scene,"close",True)
        folder = OUT/"movie"
        folder.mkdir(exist_ok=True)
        scene.render.filepath = str(folder/"####")
        bpy.ops.render.render(animation=True)
        return
    headshot = not mode.startswith("body-")
    label = mode.removeprefix("body-")
    assert label in ("old","new","oldgray","newgray")
    gray = label.endswith("gray")
    if headshot or gray:
        for o in scene.objects:
            if o.type=="MESH":
                o.hide_render = o.name!=BODY and (gray or o.name not in (VELVET,"Tabby | smile"))
    if gray:
        bisque(scene)
    folder = OUT/("portraits" if headshot else "plates")
    folder.mkdir(exist_ok=True)
    for frame in ((1,) if quick else (1,101) if headshot else KEYS):
        scene.frame_set(frame)
        for view in (("front","side","three") if headshot else ("close","side")):
            (portrait if headshot else camera)(scene,view)
            scene.render.filepath = str(folder/f"{label}-{view}-{frame:04d}.png")
            bpy.ops.render.render(write_still=True)


if __name__=="__main__":
    args = sys.argv[sys.argv.index("--")+1:]
    main(args[0],"quick" in args)
