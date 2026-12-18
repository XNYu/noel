"""Build only an armature and unskinned wire volumes from the runtime contract."""
import json
from math import cos, radians, sin, tau
from pathlib import Path

import bpy
from mathutils import Matrix, Vector


OUT = Path(__file__).resolve().parents[1] / "build/skeleton"
clip = json.loads((OUT / "runtime.json").read_text())
bones, frames = clip["bones"], clip["frames"]
rest = clip["rest"]
rate = clip["fps"] // 30
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.frame_start, scene.frame_end, scene.render.fps = 1, 1+(len(frames)-1)//rate, 30
arm = bpy.data.armatures.new("Feline | rim study")
rig = bpy.data.objects.new("Feline", arm)
scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
rig.select_set(True)
rig.show_in_front = True
arm.display_type = "OCTAHEDRAL"
bpy.ops.object.mode_set(mode="EDIT")
for i, spec in enumerate(bones):
    bone = arm.edit_bones.new(spec["name"])
    bone.head, bone.tail = rest["points"][i]
    bone.align_roll(Vector((0, 1, 0)))
    bone.inherit_scale = "NONE"
    bone.use_deform = False
    if spec["parent"] >= 0:
        bone.parent = arm.edit_bones[bones[spec["parent"]]["name"]]
        bone.use_connect = (bone.head-bone.parent.tail).length < 1e-5
bpy.ops.object.mode_set(mode="OBJECT")


def rail(b, i):
    # Only one scalar is editable. Project the dorsal fulcrum onto the
    # thoracic ellipsoid in chest space, then convert to bone-local offsets.
    prop = "Slide." + b.name[-1]
    lo, hi = clip["slide"]
    x, y, z = rest["offsets"][i]
    rx, ry, rz = clip["ribRadii"]
    rig[prop] = x
    rig.id_properties_ui(prop).update(min=lo, max=hi, description="Dorsal glide along ribs")
    for f, sample in enumerate(frames):
        rig[prop] = sample["offsets"][i][0]
        rig.keyframe_insert(data_path=f'["{prop}"]', frame=1+f/rate, group=prop)
    s = f"min({hi},max({lo},s))"
    height = f"{rz}*sqrt({1-(y/ry)**2}-{s}*{s}/{rx**2})"
    for k, row in enumerate(b.bone.matrix_local.to_3x3().transposed()):
        curve = b.driver_add("location", k)
        # Default mapping keys snap small positive offsets to their zero key.
        # Use the analytical value directly, including at the start of glide.
        curve.keyframe_points.clear()
        driver = curve.driver
        var = driver.variables.new()
        var.name = "s"
        var.type = "SINGLE_PROP"
        var.targets[0].id = rig
        var.targets[0].data_path = f'["{prop}"]'
        driver.expression = f"{row.x}*({s}-{x})+{row.z}*({height}-{z})"


def channels(sample):
    # Convert the banked hinge frames to Blender edit-bone axes. Children
    # inherit their parent delta; only the residual belongs in matrix_basis.
    rotation = Matrix.Rotation
    delta, base, pitch, result = [], [], [], []
    for i, spec in enumerate(bones):
        parent = spec["parent"]
        base.append(rest["angles"][i]+(base[parent] if parent >= 0 else 0))
        pitch.append(sample["angles"][i]+(pitch[parent] if parent >= 0 else 0))
        bank, yaw = sample["planes"][i]
        world = (rotation(radians(yaw),3,"Z") @ rotation(radians(bank),3,"X")
                 @ rotation(radians(pitch[i]-base[i]),3,"Y"))
        local = delta[parent].transposed() @ world if parent >= 0 else world
        delta.append(world)
        axes = arm.bones[spec["name"]].matrix_local.to_3x3()
        result.append((axes.transposed() @ local @ axes).to_euler("XYZ"))
    return result


keys = [channels(sample) for sample in frames]
for i, spec in enumerate(bones):
    b = rig.pose.bones[spec["name"]]
    b.rotation_mode = "XYZ"
    b.lock_location = b.lock_scale = (True,)*3
    swing = b.name.split(".")[0] in ("Spine_01","Spine_02","Chest","Neck","UpperArm","Wrist")
    b.lock_rotation = (not swing, not swing, spec["lower"] == spec["upper"])
    b.ik_stretch = 0
    b.bone.color.palette = ("THEME02" if b.name.endswith(".L") else
                            "THEME04" if b.name.endswith(".R") else "THEME03")
    if b.name.startswith("Scapula."):
        rail(b, i)
    base = rest["angles"][i]
    constraint = b.constraints.new("LIMIT_ROTATION")
    constraint.owner_space = "LOCAL"
    constraint.use_limit_x = constraint.use_limit_y = constraint.use_limit_z = True
    if swing:
        extent = radians(60 if b.name.startswith(("UpperArm","Wrist")) else 12)
        constraint.min_x = constraint.min_y = -extent
        constraint.max_x = constraint.max_y = extent
    constraint.min_z = radians(spec["lower"] - base)
    constraint.max_z = radians(spec["upper"] - base)
    constraint.use_transform_limit = True
    for k in range(3):
        if not b.lock_rotation[k] and any(abs(key[i][k]) > 1e-6 for key in keys):
            for f, key in enumerate(keys):
                b.rotation_euler[k] = key[i][k]
                b.keyframe_insert("rotation_euler", index=k, frame=1+f/rate, group=b.name)
action = rig.animation_data.action
action.name = "Prone | Load - lift - extend - recover"
for layer in action.layers:
    for strip in layer.strips:
        for bag in strip.channelbags:
            for curve in bag.fcurves:
                for k in curve.keyframe_points:
                    k.interpolation = "LINEAR"
for n, label in [(1,"Prone"),(30,"Loaded R"),(49,"Lift"),(75,"Clear rim"),
                 (101,"Below deck"),(127,"Clear return"),(146,"Fold"),(165,"Land"),(181,"Prone")]:
    scene.timeline_markers.new(label, frame=n)
scene.frame_set(1)

volumes = bpy.data.collections.new("Volumes | no skin")
scene.collection.children.link(volumes)


def ellipsoid(name, radii):
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_type = "SPHERE"
    obj.empty_display_size = 1
    obj.scale = radii
    obj.hide_select = True
    volumes.objects.link(obj)
    return obj


for v in rest["volumes"]:
    name = v["name"]
    obj = ellipsoid(name, v["radii"])
    obj.location = v["center"]
    if name == "Chest":
        obj.parent, obj.parent_type, obj.parent_bone = rig, "BONE", "Chest"
        b = arm.bones["Chest"]
        obj.location = (0,-b.length,0)
        obj.rotation_euler = b.matrix_local.to_3x3().transposed().to_euler()
    elif name.startswith("Ear."):
        obj.parent, obj.parent_type, obj.parent_bone = rig, "BONE", "Head"
        b = arm.bones["Head"]
        obj.location = b.matrix_local.to_3x3().transposed() @ (Vector(v["center"])-b.tail_local)
    elif name not in ("Belly", "Rump"):
        target = name.replace("Paw.", "Toe.").replace("Foot.", "HindToe.")
        follow = obj.constraints.new("COPY_LOCATION")
        follow.target, follow.subtarget = rig, target
        follow.head_tail = 0.5 if target == "Head" else 0

for b in bones:
    if b["name"] == "Root":
        continue
    r, half = b["radius"], b["length"]/2
    obj = ellipsoid("Envelope | "+b["name"], (r, half+r, r))
    obj.parent, obj.parent_type, obj.parent_bone = rig, "BONE", b["name"]
    obj.location.y = -half

stage = clip["stage"]
proxies = bpy.data.collections.new("Stage | rigid collision proxies")
scene.collection.children.link(proxies)


def wire(name, vertices, edges):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, edges, [])
    obj = bpy.data.objects.new(name, mesh)
    obj.hide_select = True
    proxies.objects.link(obj)
    return obj


def lathe(name, profile):
    cx, cy = stage["center"]
    n = 112
    vertices = [(cx+r*cos(tau*j/n), cy+r*sin(tau*j/n), z) for r,z in profile for j in range(n)]
    edges = [(i, i+1 if (i+1)%n else i-n+1) for i in range(len(vertices))]
    edges += [(i, i+n) for i in range(0,len(vertices)-n,7)]
    wire(name, vertices, edges)


lathe("Walnut and lid", stage["profile"])
for i,(r,z,t) in enumerate(stage["rings"]):
    lathe("Brass %d" % i, [(r+t*cos(j*tau/8),z+t*sin(j*tau/8)) for j in range(8)])
for box in stage["boxes"]:
    corners = [[(.5 if i & (1<<j) else -.5)*s for j,s in enumerate(box["size"])] for i in range(8)]
    obj = wire("Gift %d %s" % (box["id"],box["part"]), corners,
               [(i,i^d) for i in range(8) for d in (1,2,4) if not i&d])
    obj.location = box["center"]
    obj.rotation_euler.z = box["angle"]
rig["World to study yaw (rad)"] = stage["yaw"]
rig["World origin in study"] = [*stage["center"],-stage["top"]]

for area in bpy.context.screen.areas:
    if area.type == "VIEW_3D":
        space = area.spaces.active
        space.overlay.show_relationship_lines = False
        space.overlay.show_floor = False
        space.region_3d.view_location = (0, 0, 0.2)
        space.region_3d.view_distance = 4.5
        space.region_3d.view_rotation = Vector((.6, 1, -.3)).to_track_quat("-Z", "Y")
        space.region_3d.view_perspective = "ORTHO"
scene.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "Skeleton.blend"), compress=True)
