"""Matched orthographic plates. Clay strips away even the ink and fur."""
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from RefinedShape import BODY, KEYS, OUT
from SkinRender import configure


def clay(scene):
    for o in scene.objects:
        if o.type=="MESH" and o.name!=BODY:
            o.hide_render = True
    mat = scene.objects[BODY].data.materials[0]
    tree = mat.node_tree
    color = next(n for n in tree.nodes if n.type=="VERTEX_COLOR")
    mix = color.outputs[0].links[0].to_node
    tree.links.remove(mix.inputs[1].links[0])
    mix.inputs[1].default_value = (.65,.62,.58,1)
    ramp = next(n for n in tree.nodes if n.type=="VALTORGB")
    stops = ramp.color_ramp.elements
    while len(stops)>2:
        stops.remove(stops[-1])
    stops[0].position,stops[1].position = 0,1
    stops[0].color,stops[1].color = (.22,.22,.22,1),(1.12,1.12,1.12,1)
    ramp.color_ramp.interpolation = "LINEAR"
    dot = next(n for n in tree.nodes if n.type=="VECT_MATH")
    dot.inputs[1].default_value = (-.48,-.38,.79)
    ao = next(n for n in tree.nodes if n.type=="AMBIENT_OCCLUSION")
    ao.inputs["Distance"].default_value = .45
    ao.outputs[0].links[0].to_node.inputs[0].default_value = .86


def camera(scene,view,movie=False):
    direction,x,y = {
        "close":((-.72,-1,.09),.572,2.446),
        "side":((0,-1,.08),-.482,2.452)
    }[view]
    direction = scene.objects["Feline"].matrix_world.to_quaternion() @ Vector(direction)
    if movie:
        x += .085
    cam = scene.camera
    cam.rotation_euler = (-direction).to_track_quat("-Z","Y").to_euler()
    cam.location = cam.rotation_euler.to_matrix() @ Vector((x,y,30))
    cam.data.type,cam.data.sensor_fit = "ORTHO","AUTO"
    cam.data.ortho_scale = 3.53 if movie else 3.07
    cam.data.shift_x = cam.data.shift_y = 0
    scene.render.resolution_x,scene.render.resolution_y = (1920,1080) if movie else (1280,860)


def main(mode,quick):
    scene = bpy.context.scene
    configure(scene)
    scene.frame_set(1)
    if mode=="movie":
        camera(scene,"close",True)
        path = OUT/"movie"
        path.mkdir(exist_ok=True)
        scene.render.filepath = str(path/"####")
        bpy.ops.render.render(animation=True)
        return
    assert mode in ("old","new","oldgray","newgray")
    if mode.endswith("gray"):
        clay(scene)
    plates = OUT/"plates"
    plates.mkdir(exist_ok=True)
    for view in ("close","side"):
        camera(scene,view)
        for f in ((1,101) if quick else KEYS):
            scene.frame_set(f)
            scene.render.filepath = str(plates/f"{mode}-{view}-{f:04d}.png")
            bpy.ops.render.render(write_still=True)


if __name__=="__main__":
    args = sys.argv[sys.argv.index("--")+1:]
    main(args[0],"quick" in args)
