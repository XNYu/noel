"""Bind the editable Blender kitten after exporting the runtime's parametric mesh."""

from math import cos, pi, sin, sqrt, tau

import bpy
from mathutils import Matrix, Vector

from forms import PARTS, ROOT
from kitten import HEAD, local


def smoothstep(lo, hi, x):
    t = min(1, max(0, (x-lo)/(hi-lo)))
    return t*t*(3-2*t)


# Model units, in the order of kitten.paws() and the shader's limb indices.
LEGS = [
    ("Front.L", (-17,-129,267), (-82,-177,233), (0,0,1)),
    ("Front.R", (19,-148,269), (-11,-181,233), (0,1,1)),
    ("Rear.L", (89,-91,265), (63,-108,249), (0,1,.75)),
    ("Rear.R", (115,-143,264), (83,-141,245), (0,1,.4)),
]
ELBOW = [smoothstep(.34, .66, i/20) for i in range(21)]
NECK = (-42, 28)
TAIL = [f"Tail.{i+1:02d}" for i in range(8)]


def tail_joints(obj):
    # Sample the centers of the actual curled tube, including its two end rings.
    verts = obj.data.vertices
    centers = [sum((v.co for v in verts[i:i+36]), Vector())/36 + obj.location
               for i in range(0, len(verts), 36)]
    for i in range(9):
        u = i*(len(centers)-1)/8
        j = int(u)
        yield centers[j].lerp(centers[min(j+1, len(centers)-1)], u-j)*100


def skeleton(tail):
    rig = bpy.data.objects.new("Kitten Rig", bpy.data.armatures.new("Kitten Rig"))
    bpy.context.scene.collection.objects.link(rig)
    rig.show_in_front = True
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    bones = rig.data.edit_bones

    def bone(name, start, end, parent=None, connected=False, deform=True):
        b = bones.new(name)
        b.head, b.tail = Vector(start)/100, Vector(end)/100
        if parent:
            b.parent = bones[parent]
            b.use_connect = connected
        b.use_deform = deform
        return b

    bone("Body", (108,-98,271), (0,-122,273))
    bone("Thigh", (115,-143,264), (78,-145,267), "Body")
    bone("Head", HEAD, local(0,-50,0), "Body")
    for s, name in [(-1,"Ear.L"), (1,"Ear.R")]:
        bone(name, local(44*s,7,20), local(58*s,1,73), "Head")
    path = list(tail_joints(tail))
    for i, name in enumerate(TAIL):
        bone(name, path[i], path[i+1], TAIL[i-1] if i else "Body", connected=i > 0)

    for i, (name, root, foot, pole) in enumerate(LEGS):
        root, foot, pole = map(Vector, (root, foot, pole))
        upper, lower = (80,84) if i < 2 else (54,57)
        span = foot-root
        axis = span.normalized()
        bend = (pole-axis*pole.dot(axis)).normalized()
        along = (upper**2-lower**2+span.length_squared)/(2*span.length)
        elbow = root + axis*along + bend*sqrt(upper**2-along**2)
        parent = "Thigh" if i == 3 else "Body"
        arm = bone("Upper."+name, root, elbow, parent)
        # X points toward the projected pole, so IK needs no roll correction.
        arm.align_roll(bend.cross(axis))
        bone("Lower."+name, elbow, foot, arm.name, connected=True)
        bone("Paw."+name, foot, foot+Vector((0,-21,0)), "Lower."+name, connected=True)
        # Extend the handle beyond the deform bone for easy picking.
        bone("IK."+name, foot, foot+Vector((0,-35,0)), deform=False)
        target = elbow + bend*50
        bone("Pole."+name, target, target+Vector((0,0,16)), parent, deform=False)

    bpy.ops.object.mode_set(mode="OBJECT")
    for name, *_ in LEGS:
        ik = rig.pose.bones["Lower."+name].constraints.new("IK")
        ik.target, ik.subtarget = rig, "IK."+name
        ik.pole_target, ik.pole_subtarget = rig, "Pole."+name
        ik.chain_count = 2
        ik.use_stretch = False
        wrist = rig.pose.bones["Paw."+name].constraints.new("COPY_ROTATION")
        wrist.target, wrist.subtarget = rig, "IK."+name
    return rig


def leg_mesh(obj, bones, name):
    # Replace the shader's cylinder with rings in the rest bone plane.
    upper, lower = bones["Upper."+name], bones["Lower."+name]
    a, b, c = upper.head_local, lower.head_local, lower.tail_local
    side = (b-a).cross(c-b).normalized()
    front = name.startswith("Front.")
    count = len(obj.data.vertices) // len(ELBOW)
    obj.location = b
    groups = [obj.vertex_groups.new(name=bone.name) for bone in (upper, lower)]
    if front:
        palm = obj.vertex_groups.new(name="Paw."+name)
        forward = Vector((0,-1,0))
        lower_axis = (c-b).normalized()
        wrist_side = forward.rotation_difference(lower_axis) @ Vector((1,0,0))
    for i, w in enumerate(ELBOW):
        t = i/20
        # Round the folded elbow with a quadratic segment tangent to both bones.
        u = min(1, max(0, (t-.2)/.6))
        if t < .2:
            center = a.lerp(b, 2*t)
        elif t > .8:
            center = b.lerp(c, 2*t-1)
        else:
            center = b + .6*((a-b)*(1-u)**2 + (c-b)*u**2)
        tangent = (b-a).lerp(c-b, u).normalized()
        radius = (26-10*smoothstep(.07,.91,t)-3*smoothstep(.78,1,t))*sqrt(min(1,t*10))
        if front:
            radius += 1.6*sin(pi*min(1,max(0,(t-.5)/.34))) - 2*sin(pi*min(1,max(0,(t-.71)/.29)))
            # Transport the wrist axes down the forearm and round the bend.
            side = lower_axis.rotation_difference(tangent) @ wrist_side
            if t > .8:
                f = (t-.8)/.2
                center = (c-.336*lower_axis)*(1-f)**2 + 2*(c-.16*forward)*f*(1-f) + c*f*f
                tangent = lower_axis.lerp(forward, f*f*(2-f)).normalized()
                side = forward.rotation_difference(tangent) @ Vector((1,0,0))
        up = tangent.cross(side)
        indices = list(range(count*i, count*(i+1)))
        for j, index in enumerate(indices):
            angle = tau*j/count
            obj.data.vertices[index].co = center-b + radius/100*(side*cos(angle)+up*sin(angle))
        groups[0].add(indices, 1-w, "REPLACE")
        # Share the last ring with the paw when the IK handle turns.
        flex = smoothstep(.8,1,t) if front else 0
        groups[1].add(indices, w-flex, "REPLACE")
        if flex:
            palm.add(indices, flex, "REPLACE")
    obj.data.update()


def skin(obj, part, values, bones):
    if 30 <= part < 34:
        leg_mesh(obj, bones, LEGS[part-30][0])
        return
    if part == 1:
        body = obj.vertex_groups.new(name="Body")
        head = obj.vertex_groups.new(name="Head")
        for v in obj.data.vertices:
            x, _, z = (obj.location+v.co)*100
            w = (1-smoothstep(*NECK, x))*.48*smoothstep(218,270,z)
            body.add([v.index], 1-w, "REPLACE")
            head.add([v.index], w, "REPLACE")
        return
    if part == 6:
        groups = [obj.vertex_groups.new(name=name) for name in TAIL]
        for i, t in enumerate(values):
            u = min(7, max(0, t*8-.5))
            j = min(6, int(u))
            w = smoothstep(j, j+1, u)
            groups[j].add([i], 1-w, "REPLACE")
            groups[j+1].add([i], w, "REPLACE")
        return
    if 34 <= part < 38:
        i = part-34
        name = "Paw."+LEGS[i][0]
        # The pads face down in the folded pose; rotate around the shared wrist.
        turn = Matrix.Rotation(pi/2, 3, "X")
        offset = Vector((40, -101.5 if i < 2 else -100, 270))
        obj.location = bones[name].head_local + turn @ (obj.location-offset/100)
        obj.data.transform(turn.to_4x4())
    else:
        name = {2:"Thigh", 4:"Ear.L", 5:"Ear.R", 7:TAIL[-1],
                8:"Paw.Front.L", 11:"Paw.Front.R"}.get(part, "Head")
    obj.vertex_groups.new(name=name).add(list(range(len(obj.data.vertices))), 1, "REPLACE")


def write_bind(bones):
    def endpoints(label, segment, point):
        rows = []
        for name, *_ in LEGS:
            b = bones[segment+"."+name]
            xyzw = (*getattr(b, point), b.length)
            rows.append("    float4(" + ", ".join(f"{v*100:.6g}" for v in xyzw) + ")")
        return f"constant float4 {label}[4] = {{\n" + ",\n".join(rows) + "\n};\n"

    data = "// Generated by Tools/cat_rig.py from the Blender rest rig.\n"
    data += endpoints("catRoots", "Upper", "head_local")
    data += endpoints("catFeet", "Lower", "tail_local")
    data += "constant float catElbowWeights[21] = {" + ", ".join(f"{w:.9g}" for w in ELBOW) + "};\n"
    data += f"constant float2 catNeckRange = float2({NECK[0]}, {NECK[1]});\n"
    (ROOT / "Art/CatBind.metal").write_text(data)


def bind_kitten():
    meshes = [(obj, values) for obj, _, values in PARTS if obj.name.startswith("Kitten / ")]
    rig = skeleton(next(obj for obj, _ in meshes if obj["joint"] == 6))
    for obj, values in meshes:
        skin(obj, obj["joint"], values, rig.data.bones)
        obj.parent = rig
        modifier = obj.modifiers.new("Kitten Rig", "ARMATURE")
        modifier.object = rig
        modifier.use_deform_preserve_volume = True
    write_bind(rig.data.bones)
