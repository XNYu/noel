"""Locked color camera plus foreleg and sole orthographic studies."""
import hashlib
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from FaceRender import bisque
from PawsMotion import END, FILE, LOOK, OUT, ROLL
from SkinAudit import BODY
from SkinRender import configure


def camera(scene,frame):
    cam = scene.camera
    a = frame<ROLL
    center = Vector((-.22,-1.825,2.456) if a else (-.12,-1.69,2.77))
    cam.rotation_euler = Vector((.54,1,-.275) if a else (.72,1,-.27)).to_track_quat("-Z","Y").to_euler()
    cam.location = center+cam.rotation_euler.to_matrix()@Vector((0,0,24))
    cam.data.ortho_scale = 3.41 if a else 3.42


def clay(scene,folder,small):
    rig = scene.objects["Feline"]
    for o in scene.objects:
        if o.type=="MESH" and o.name!=BODY:
            o.hide_render = True
    bisque(scene)
    # Bisque is an emission shader. Aim its normal-based key in camera
    # space so the pad study has the same relief as the dorsal view.
    nodes = scene.objects[BODY].data.materials[0].node_tree.nodes
    key = next(n for n in nodes if n.type=="VECT_MATH" and n.operation=="DOT_PRODUCT")
    cam = scene.camera
    size = 640 if small else 1200
    scene.render.resolution_x,scene.render.resolution_y = size,size*2//3
    scene.cycles.samples = 4 if small else 10
    for name,f,view in [("load",1,(-.55,-1,.135)),("profile",1,(.04,-1,-.04)),
                        ("dorsal",42,(-.4,-.43,1)),("sole",38,(0,0,-1)),
                        ("curl",53,(-.83,-1,-.19)),("tuck",195,(-.6,-1,.16))]:
        scene.frame_set(f)
        arm = rig.pose.bones
        wrist = arm["Wrist.L"]
        target = rig.matrix_world@(wrist.head*.52+arm["Toe.L"].tail*.36+arm["Forearm.L"].head*.12)
        light = (-.59,.62,.52)
        scale = 1.19 if name in ("load","profile") else .94
        if name=="sole":
            view = rig.matrix_world.to_3x3()@arm["Toe.L"].matrix.to_3x3()@Vector((1,0,0))
            target = rig.matrix_world@wrist.head*.43+rig.matrix_world@arm["Toe.L"].tail*.57
            target += .10*view.normalized()
            light,scale = (.75,-.65,.16),.65
        cam.rotation_euler = (-Vector(view)).to_track_quat("-Z","Y").to_euler()
        cam.location = target+Vector(view).normalized()*20
        key.inputs[1].default_value = cam.rotation_euler.to_matrix()@Vector(light).normalized()
        cam.data.ortho_scale = scale
        scene.render.filepath = str(folder/f"{name}.png")
        bpy.ops.render.render(write_still=True)


def main():
    scene = bpy.context.scene
    args = sys.argv[sys.argv.index("--")+1:]
    mode = args[0]
    folder = OUT/(args[1] if len(args)>1 else mode)
    if folder.resolve().parent!=OUT.resolve():
        raise ValueError("Render folders must stay under build/paws")
    folder.mkdir(parents=True,exist_ok=True)
    configure(scene)
    scene.view_settings.look = "None"
    scene.view_settings.exposure,scene.view_settings.gamma = 0,1
    scene.frame_end = END-1
    digest = hashlib.sha256(FILE.read_bytes()).hexdigest()
    if mode=="gray":
        clay(scene,folder,"fast" in args)
        assert digest==hashlib.sha256(FILE.read_bytes()).hexdigest()
        (folder/"frames.json").write_text(json.dumps(dict(scene=digest,
            frames={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.glob("*.png")})))
        return
    w = dict(look=896,draft=640,movie=1920)[mode]
    scene.render.resolution_x,scene.render.resolution_y = w,w*9//16
    scene.cycles.samples = dict(look=3,draft=2,movie=6)[mode]
    frames = LOOK if mode=="look" else range(1,END,2 if mode=="draft" else 1)
    files = {}
    for f in frames:
        scene.frame_set(f)
        camera(scene,f)
        path = folder/f"{f:04d}.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        files[f] = hashlib.sha256(path.read_bytes()).hexdigest()
    assert digest==hashlib.sha256(FILE.read_bytes()).hexdigest()
    (folder/"frames.json").write_text(json.dumps(dict(scene=digest,frames=files)))


if __name__=="__main__":
    main()
