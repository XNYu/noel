"""Run Vinish and Noel separately. No scene is ever saved from this measurement."""
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from FaceBuild import AXES, FACE, OUT
from SkinAudit import BODY, bvh, coords, read, triangles, world
from SkinGeometry import unit


def facial(eyes,nose):
    center = (eyes.max(axis=0)+eyes.min(axis=0))*.5
    left,right = [eyes[mask] for mask in (eyes[:,0]<center[0],eyes[:,0]>center[0])]
    def midpoint(p):
        return (p.max(axis=0)+p.min(axis=0))/2
    a,b = midpoint(left),midpoint(right)
    gap = float(abs(b[0]-a[0]))
    return dict(eyeSpacing=gap,noseBreadth=float(np.ptp(nose[:,0])),
                noseToEyeSpacing=float(np.ptp(nose[:,0])/gap),
                eyeToNoseDropOverSpacing=float((center[2]-midpoint(nose)[2])/gap),
                noseAheadOfEyesOverSpacing=float((center[1]-nose[:,1].min())/gap))


def sample(scene,rig,body,ref,frames):
    dg = bpy.context.evaluated_depsgraph_get()
    measured = []
    for f in frames:
        scene.frame_set(int(f),subframe=float(f%1))
        obj,arm = body.evaluated_get(dg),rig.evaluated_get(dg)
        bones = arm.pose.bones
        p = world(coords(obj.data),obj.matrix_world)
        t = triangles(obj.data)
        if ref:
            slots = read(obj.data.loop_triangles,"material_index",1).ravel()
            t = t[slots==0]
        tree = bvh(p,t)
        row = dict(frame=float(f))
        for side in ("L","R"):
            names = (["Front_Upper_"+side,"Front_Lower_"+side,"Front_Pastern_"+side]
                     if ref else ["UpperArm."+side,"Forearm."+side,"Wrist."+side])
            shoulder,elbow,wrist = [np.array(arm.matrix_world@bones[n].head) for n in names]
            fore = unit(wrist-elbow)
            up = unit(shoulder-elbow)
            axis = np.array([1.,0,0]) if ref else np.array(arm.matrix_world.to_3x3())[:,1]
            axis = unit(axis-axis.dot(fore)*fore)
            widths = []
            for fraction in (.30,.55,.92):
                root = elbow+fraction*(wrist-elbow)
                hits = [tree.ray_cast(root,sign*axis)[3] for sign in (-1,1)]
                assert None not in hits,(f,side,fraction)
                widths.append(float(sum(hits)))
            row[side] = dict(chords=widths,taper=widths[0]/widths[-1],
                             elbowAngle=float(np.degrees(np.arccos(np.clip(up.dot(fore),-1,1)))))
        measured.append(row)
    return measured


def main():
    args = sys.argv[sys.argv.index("--")+1:]
    ref = args[0]=="vinish"
    scene = bpy.context.scene
    if ref:
        assert not bpy.data.filepath, "Import only into a factory-startup process"
        path = Path(args[1])
        bpy.ops.import_scene.gltf(filepath=str(path))
        rig,body = scene.objects["Armature"],scene.objects["Orange_Tabby_Body"]
        assert not any(not t.mute for t in rig.animation_data.nla_tracks)
        rig.animation_data.action = bpy.data.actions["Idle"]
        scene.frame_set(0)
        obj = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
        p = world(coords(obj.data),obj.matrix_world)
        t = triangles(obj.data)
        slots = read(obj.data.loop_triangles,"material_index",1).ravel()
        face = facial(*[p[np.unique(t[slots==k])] for k in (1,2)])
        poses = {}
        for name in ("Idle","Walk"):
            action = bpy.data.actions[name]
            rig.animation_data.action = action
            rig.animation_data.action_slot = action.slots[0]
            poses[name] = sample(scene,rig,body,True,np.linspace(*action.frame_range,25))
        leaf = "Front_Paw_"
    else:
        assert args==["noel"]
        path = Path(bpy.data.filepath)
        rig,body = scene.objects["Feline"],scene.objects[BODY]
        scene.frame_set(1)
        obj = scene.objects["Tabby | smile"].evaluated_get(bpy.context.evaluated_depsgraph_get())
        p = (coords(obj.data)-FACE)@AXES.T
        face = facial(np.vstack((p[:198],p[906:1104])),p[1902:])
        poses = {"Reach":sample(scene,rig,body,False,[1,30,49,75,101,127,146,165,181])}
        leaf = "Toe."
    chains = {}
    for side in "LR":
        b = rig.data.bones[leaf+side]
        chains[side] = list(reversed([b.name]+[a.name for a in b.parent_recursive]))
    report = dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                  rigBones=len(rig.data.bones),chains=chains,face=face,
                  actions=list(bpy.data.actions.keys()),samples=poses,
                  method="Eye / lid bounding box centres, visible nose geometry; head axes "
                  "at Idle F0 or Noel F1. Body-only transverse first-hit chords through "
                  "30%, 55%, 92% of elbow to carpus. Not equivalent feline landmarks or gait.")
    for name,rows in poses.items():
        for side in "LR":
            print(name,side,rows[0][side],{k:np.round(np.percentile([r[side][k] for r in rows],
                  [0,50,100]),4).tolist() for k in ("elbowAngle","taper")})
    print(chains,face)
    (OUT/(args[0]+".json")).write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    main()
