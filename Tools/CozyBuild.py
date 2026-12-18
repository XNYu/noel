"""Blender 5.3: build the six-gesture study in a new scene file."""
from math import atan2, acos, cos, hypot, radians, sin, sqrt
from pathlib import Path
import sys

import bpy
from mathutils import Matrix
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import CozyFace
from CozyMotion import BUILD, END, SCENE, SOURCE, START, at, pose
from CozyRender import camera
from SkinAudit import BODY, TOP, coords, read
from SkinGeometry import smooth, unit


def curves(owner):
    return owner.animation_data.action.layers[0].strips[0].channelbags[0].fcurves


def write(c,frames,values):
    k = c.keyframe_points
    k.clear()
    k.add(len(frames))
    k.foreach_set("co",np.column_stack((frames,values)).astype("f").ravel())
    for point in k:
        point.interpolation = "LINEAR"
    c.update()


def animate(owner,path,index,frames,values):
    owner.keyframe_insert(data_path=path,index=index,frame=1)
    c = next(c for c in curves(owner) if c.data_path==path and c.array_index==max(index,0))
    write(c,frames,values)


def forward(rig,side,t):
    """Scapular slide with the elbow folded behind the wrist; keep pads flat."""
    turn = Matrix.Rotation
    sign = -1 if side==".L" else 1
    arm = rig.data.bones
    blade = arm["Scapula"+side]
    chest = arm["Chest"].head_local
    slide = .12-.08*t
    z = .55*sqrt(1-(slide/.68)**2-(.415/.50)**2)
    delta = radians(26*t)
    joint = np.array([chest.x+slide,sign*.415,chest.z+z])+np.array(turn(delta,3,"Y")@(blade.tail_local-blade.head_local))
    base = [-.12,-.21,.205] if sign<0 else [-.35,.415,.205]
    x,y,h = np.array(base)+[-.39*t,sign*.034*t,0]-joint
    bank = atan2(y,-h)
    elbow = acos(np.clip((x*x+y*y+h*h-.48**2-.61**2)/(2*.48*.61),-1,1))
    upper = atan2(-hypot(h,y),-x)-atan2(.61*sin(elbow),.48+.61*cos(elbow))
    prev = turn(delta,3,"Y")
    angles = {"Scapula"+side:(0,0,delta)}
    for part,pitch in (("UpperArm",upper),("Forearm",upper+elbow),("Wrist",0)):
        b = arm[part+side]
        axes = b.matrix_local.to_3x3()
        if part=="Wrist":
            world = turn(radians(-17 if sign<0 else 0),3,"Z")
        else:
            axis = b.tail_local-b.head_local
            world = turn(bank,3,"X")@turn(pitch-atan2(axis.z,-axis.x),3,"Y")
        angles[b.name] = (axes.transposed()@prev.transposed()@world@axes).to_euler("XYZ")
        prev = world
    return angles


def motion(rig,body,frames,poses):
    if any(b.rotation_mode!="XYZ" for b in rig.pose.bones):
        raise ValueError("Expected the Rhythm XYZ armature")
    clock = [p["clock"] for p in poses]
    keys = body.data.shape_keys
    for c in curves(keys):
        write(c,frames,[c.evaluate(t) for t in clock])
    keys.animation_data.action.name = "Cozy | skin"
    for p in poses:
        p["reach"] = {}
        for side,t in zip((".L",".R"),p["stretch"]):
            if t:
                p["reach"].update(forward(rig,side,t))
        p["arms"]["Neck"] = (-p["turn"],-p["tilt"]+.20*p["roll"],p["neck"])
        p["arms"]["Head"] = (0,0,p["pitch"]-p["neck"])
    pending = {(n,i) for p in poses for n,angles in p["arms"].items()
               for i,angle in enumerate(angles) if angle}
    for c in list(curves(rig)):
        i = c.array_index
        values = []
        if c.data_path.startswith('["Slide'):
            side = 0 if ".L" in c.data_path else 1
            values = [c.evaluate(t)-.08*p["stretch"][side] for t,p in zip(clock,poses)]
        elif c.data_path.endswith(".rotation_euler"):
            name = c.data_path.split('"')[1]
            for t,p in zip(clock,poses):
                value = p["reach"][name][i] if name in p["reach"] else c.evaluate(t)
                values.append(value+radians(p["arms"].get(name,(0,0,0))[i]))
            pending.discard((name,i))
        else:
            raise ValueError(f"Unexpected Rhythm curve: {c.data_path}")
        write(c,frames,values)
    for name,i in sorted(pending):
        animate(rig,f'pose.bones["{name}"].rotation_euler',i,frames,
                [radians(p["arms"].get(name,(0,0,0))[i]) for p in poses])
    for name in ("Neck","Head"):
        bone = rig.pose.bones[name]
        bone.constraints[0].min_y = radians(-40)
        bone.lock_rotation[1] = False
    animate(rig,rig.pose.bones["Head"].path_from_id("rotation_euler"),1,frames,
            [radians(.33*p["roll"]) for p in poses])
    for n,gain in ((7,4),(8,8)):
        bone = rig.pose.bones[f"Tail_{n:02d}"]
        bone.constraints[0].max_z = radians(12)
        bone.lock_rotation[2] = False
        animate(rig,bone.path_from_id("rotation_euler"),2,frames,[radians(gain*p["tip"]) for p in poses])
    rig.animation_data.action.name = "Cozy | six gestures"


def glide(scene,rig,body,frames,poses):
    # Transport the resting foreleg envelope with each sliding pad. Distribute
    # its displacement up through the armpit, not across the face or sole.
    graph = bpy.context.evaluated_depsgraph_get()
    scene.frame_set(1)
    rest = coords(body.evaluated_get(graph).data)
    x,y,z = rest.T
    label = read(body.data.attributes["region"].data,"value",1).ravel()
    arm = (label==2)|(label==3)
    blend = (smooth(-.96,.015,x)*smooth(.93,.49,x)*smooth(1.04,.4,z)
             *smooth(.92,.58,abs(y))*(label<2))
    blend[arm] = 1
    left = smooth(.21,-.22,y)
    left[arm] = label[arm]==2
    i,j = read(body.data.edges,"vertices",2).T
    i,j = np.r_[i,j],np.r_[j,i]
    degree = np.bincount(i)
    for field in (blend,left):
        for _ in range(12):
            field += .65*(np.bincount(i,field[j])/degree-field)
    ids = np.flatnonzero((blend>0)|(arm))
    weights = np.zeros((len(rest),len(body.vertex_groups)))
    for idx in ids:
        for g in body.data.vertices[int(idx)].groups:
            weights[idx,g.group] = g.weight
    bind = coords(body.data)
    knots = np.arange(START["stretch"],START["belly"]+1,5)
    for k,f in enumerate(knots[1:-1],1):
        scene.frame_set(int(f))
        posed = coords(body.evaluated_get(graph).data)
        bones = rig.evaluated_get(graph).pose.bones
        rot = np.array([(bones[g.name].matrix@bones[g.name].bone.matrix_local.inverted()).to_quaternion()
                        for g in body.vertex_groups])
        a,b = poses[f-1]["stretch"]
        travel = blend*(a*left+b*(1-left))
        goal = rest.copy()
        goal[:,0] -= .39*travel
        goal[:,1] += .034*travel*(1-2*left)
        goal[:,2] += travel*(.042*left+.11*(1-left))*smooth(.08,.27,z)*smooth(-.44,.06,x)
        correction = (goal-posed)*smooth(.01,.45,blend)[:,None]
        correction[arm] = (goal-posed)[arm]
        for _ in range(4):
            mean = np.column_stack([np.bincount(i,w[j])/degree for w in correction.T])
            correction += .42*smooth(.08,.24,z)[:,None]*(mean-correction)
        quat = unit(weights[ids]@rot)
        axis = -quat[:,1:]
        spin = 2*np.cross(axis,correction[ids])
        q = bind.copy()
        q[ids] += correction[ids]+quat[:,:1]*spin+np.cross(axis,spin)
        key = CozyFace.key(body,f"pad glide {k:02d}",q)
        animate(key.id_data,key.path_from_id("value"),-1,knots[k-1:k+2],[0,1,0])


def ground(scene,rig,body,frames,poses):
    # Rotate about the long axis, solving support height from the evaluated
    # body instead of interpolating the height of a bounding box.
    angles = np.radians([p["roll"] for p in poses])
    animate(rig,"rotation_euler",0,frames,angles)
    graph = bpy.context.evaluated_depsgraph_get()
    base = np.array([-.34,-1.60,TOP])
    rig.scale = (.625,)*3
    xyz = np.tile(base,(len(frames),1))
    for i in np.flatnonzero(angles):
        scene.frame_set(int(frames[i]))
        q = coords(body.evaluated_get(graph).data)
        mat = np.array(rig.matrix_world.to_3x3())
        rotated = q@mat.T
        xyz[i,2] -= rotated[:,2].min()
        xyz[i,:2] -= mat[:2,2]*.74
        # Keep the supporting far paw inside the circular rim as it rolls
        # over its outer edge. Ease the weight back before the spine lands.
        weight = smooth(.42,1.18,-angles[i])*smooth(1.77,1.32,-angles[i])
        xyz[i,:2] += weight*np.array([.072,.019])
    for i in range(3):
        animate(rig,"location",i,frames,xyz[:,i])


def ground_groom(coat):
    # Flatten protruding tips against the lid in world space. Do not move
    # anchors, even on the small numerical tolerance band of a planted pad.
    tree = coat.modifiers[0].node_group
    move = next(n for n in tree.nodes if n.type=="SET_POSITION")
    pos = move.inputs["Position"].links[0].from_socket
    source = tree.nodes.new("GeometryNodeSelfObject")
    info = tree.nodes.new("GeometryNodeObjectInfo")
    inverse = tree.nodes.new("FunctionNodeInvertMatrix")
    source.location,info.location,inverse.location = (1120,-1280),(1330,-1280),(1790,-1410)
    tree.links.new(source.outputs[0],info.inputs[0])
    tree.links.new(info.outputs["Transform"],inverse.inputs[0])
    def convert(src,matrix,x):
        node = tree.nodes.new("FunctionNodeTransformPoint")
        node.location = (x,-1150)
        tree.links.new(src,node.inputs[0])
        tree.links.new(matrix,node.inputs[1])
        return node.outputs[0]
    world = convert(pos,info.outputs["Transform"],1600)
    clamp = tree.nodes.new("ShaderNodeVectorMath")
    clamp.operation = "MAXIMUM"
    clamp.location = (1810,-1150)
    clamp.inputs[1].default_value = (-100,-100,TOP+.00001)
    tree.links.new(world,clamp.inputs[0])
    local = convert(clamp.outputs[0],inverse.outputs[0],2020)
    align = tree.nodes.new("GeometryNodeInputNamedAttribute")
    align.data_type = "FLOAT"
    align.inputs[0].default_value = "Loft"
    align.location = (2010,-1380)
    switch = tree.nodes.new("GeometryNodeSwitch")
    switch.input_type = "VECTOR"
    switch.location = (2220,-1160)
    tree.links.new(align.outputs[0],switch.inputs[0])
    tree.links.new(pos,switch.inputs[1])
    tree.links.new(local,switch.inputs[2])
    tree.links.new(switch.outputs[0],move.inputs["Position"])


def main():
    assert Path(bpy.data.filepath).resolve()==SOURCE
    scene = bpy.context.scene
    scene.frame_set(1)
    rig,body,smile,coat = [scene.objects[n] for n in ("Feline",BODY,"Tabby | smile","Tabby | Velvet")]
    coat.hide_viewport = True
    frames = np.arange(1,END+1)
    poses = [pose(*at(f)) for f in frames]
    motion(rig,body,frames,poses)
    keys = CozyFace.soft(body,smile)
    keys.update(CozyFace.mouth(rig,body))
    for name,k in keys.items():
        prop = "jaw" if name in ("lip","open") else name
        values = [p.get(prop,0) if prop!="lick" else p["tongue"]*p.get("whiskers",0) for p in poses]
        animate(k.id_data,k.path_from_id("value"),-1,frames,values)
    glide(scene,rig,body,frames,poses)
    ground(scene,rig,body,frames,poses)
    ground_groom(coat)
    scene.timeline_markers.clear()
    for name,frame in START.items():
        scene.timeline_markers.new(name.title(),frame=frame)
    scene.frame_start,scene.frame_end = 1,END-1
    camera(scene)
    scene.render.resolution_x,scene.render.resolution_y = 1280,720
    scene.render.resolution_percentage = 100
    coat.hide_viewport = False
    scene.frame_set(1)
    bpy.context.preferences.filepaths.save_version = 0
    BUILD.mkdir(exist_ok=True,parents=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(SCENE),compress=True)


if __name__=="__main__":
    main()
