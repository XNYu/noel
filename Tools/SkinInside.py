"""Bone containment in the deformed skin, independent of facial geometry."""
import hashlib
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np


OUT = Path(__file__).resolve().parents[1]/"build/skin/inside.json"
DIRECTIONS = [Vector(x).normalized() for x in ((.77,.157,.8),(-.37,.818,.15),(.68,-.93,-.284))]


def odd(tree, point, ray):
    count = 0
    while count < 64:
        hit = tree.ray_cast(point,ray)[0]
        if hit is None:
            return count%2
        point = hit+ray*.000005
        count += 1
    raise ValueError("Ray stalled at "+str(point))


def spans(p,body):
    areas = {}
    for s in (".L",".R"):
        start,rows,n = body["ring"+s]
        loops = p[start:start+rows*n].reshape(rows,n,3)
        offsets = loops-loops.mean(axis=1,keepdims=True)
        slices = np.linalg.norm(np.cross(offsets,np.roll(offsets,1,axis=1)).sum(axis=1),axis=1)/2
        for name,a,b in (("elbow",3,9),("wrist",14,19),("pad",23,30)):
            areas[name+s] = float(slices[a:b].mean())
    return areas


def volumes(p,body):
    """Close fixed material bands with centroid fans, sum oriented tetrahedra."""
    values = {}
    for s in (".L",".R"):
        start,rows,n = body["ring"+s]
        loops = p[start:start+rows*n].reshape(rows,n,3)
        for name,first,last in (("elbow",1,12),("wrist",12,21),("pad",21,35)):
            band = loops[first:last+1].astype(float)
            band -= band.mean(axis=(0,1))
            band = np.concatenate([np.tile(band[0].mean(axis=0),(1,n,1)),band,
                                   np.tile(band[-1].mean(axis=0),(1,n,1))])
            a,b = band[:-1],band[1:]
            c,d = np.roll(b,-1,axis=1),np.roll(a,-1,axis=1)
            values[name+s] = abs(float((a*(np.cross(b,c)+np.cross(c,d))).sum()/6))
    return values


def read(mesh):
    points = np.empty((len(mesh.vertices),3),dtype='f')
    mesh.vertices.foreach_get("co",points.ravel())
    return points


def main():
    scene = bpy.context.scene
    body,rig = scene.objects["Tabby | Skin"],scene.objects["Feline"]
    graph = bpy.context.evaluated_depsgraph_get()
    quick = "quick" in sys.argv
    frames = [1,30,41,49,58,64,75,90,101,127,146,155,165,181] if quick else np.arange(721)/4+1
    minima = {}
    errors = []
    areas = spans(read(body.data),body)
    bind = volumes(read(body.data),body)
    bands = {n:[] for n in bind}
    ranges = {n:[] for n in areas}
    clearance = {}
    detail = {}
    probes = {"Forearm": (0,4,8),"Wrist":(4,),"Metacarpus":(4,),"HindToe":(8,),
              "UpperArm":(0,),"Foot":(4,),"Tail_01":(0,4,),"Tail_08":(8,)}
    scale = rig.matrix_world.to_scale().x
    for frame in frames:
        scene.frame_set(int(frame),subframe=float(frame%1))
        mesh = body.evaluated_get(graph).data
        points = read(mesh)
        tris = np.empty((len(mesh.loop_triangles),3),dtype=np.int32)
        mesh.loop_triangles.foreach_get("vertices",tris.ravel())
        tree = BVHTree.FromPolygons(points.tolist(),tris.tolist(),all_triangles=True)
        for n,a in spans(points,body).items():
            ranges[n].append(a/areas[n])
        for n,value in volumes(points,body).items():
            bands[n].append(value/bind[n])
        for b in rig.evaluated_get(graph).pose.bones:
            ray = b.tail-b.head
            hit = tree.ray_cast(b.head,ray.normalized(),ray.length)[0]
            if hit is not None:
                errors.append((frame,b.name,"crossing",list(hit)))
            for k in range(9):
                q = b.head+ray*(k/8)
                d = tree.find_nearest(q)[3]
                if sum(odd(tree,q,ray) for ray in DIRECTIONS)<2:
                    errors.append((frame,b.name,k/8,list(q)))
                    d = -d
                if b.name not in minima or d<minima[b.name][0]:
                    minima[b.name] = [d,frame,k/8]
                if k in probes.get(b.name.split(".")[0],()):
                    name = f"{b.name}@{k/8:g}"
                    if name not in clearance or scale*d<clearance[name][0]:
                        clearance[name] = [scale*d,frame]
                    if frame in (1,49,75,101,146,165):
                        detail.setdefault(int(frame),{})[name] = scale*d
    report = dict(samples=len(frames),bones=len(minima),pointsPerSegment=9,
                  sha256=hashlib.sha256(Path(bpy.data.filepath).read_bytes()).hexdigest(),
                  minDepthLocalBU_frame_fraction=minima,
                  worldScale=scale, minLandmarkWorldBU_frame=clearance, landmarkWorldBU=detail,
                  bandVolumeRatio={k:[min(v),max(v)] for k,v in bands.items()},
                  sectionAreaRatio={k:[min(v),max(v)] for k,v in ranges.items()},
                  errors=errors,ok=not errors)
    OUT.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("Worst cover",sorted(minima.items(),key=lambda i:i[1][0])[:12])
    print("Section areas",report["sectionAreaRatio"])
    if errors:
        print("Outside",len(errors),errors[:8])
        raise ValueError("Check "+str(OUT))


if __name__=="__main__":
    main()
