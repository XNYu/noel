"""Fixed material triangles and cross-seam bending, measured on evaluated skin."""
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from RefinedShape import KEYS, rings_for
from SkinAudit import BODY, coords, read, triangles


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/"build/flow"
FRAMES = sorted(set(KEYS)|{30,64,75.75,98,127,165,181})


def tangent(p,t):
    a,b,c = p[t].transpose(1,0,2)
    return np.stack((b-a,c-a),axis=-1)


def measure(body):
    mesh = body.data
    p = coords(mesh)
    x,y,z = p.T
    rings = rings_for(body)
    labels = read(mesh.attributes["region"].data,"value",1).ravel()
    edges = read(mesh.edges,"vertices",2)
    i,j = edges.T
    directed = np.vstack((edges,edges[:,::-1]))
    v,w = directed.T
    groups = np.zeros((len(p),len(body.vertex_groups)))
    for a in mesh.vertices:
        for g in a.groups:
            groups[a.index,g.group] = g.weight
    weight_step = np.abs(groups[i]-groups[j]).sum(1)/2
    color = read(mesh.color_attributes["Marmalade"].data,"color",4,np.float32)[:,:3]
    pigment = np.linalg.norm(color[i]-color[j],axis=1)
    joins = np.sort(labels[edges],axis=1)
    reach = np.zeros(len(p),bool)
    reach[0] = True
    while True:
        total = reach.sum()
        reach[w[reach[v]]] = True
        if reach.sum()==total:
            break
    assert reach.all()
    regions = {"neck":((x>-.76)&(x<-.21)&(z>.36)&(labels<=1)),
               "pectoral":((x>-.23)&(x<.51)&(z<.8)&(labels==0))}
    for side,r in rings.items():
        collar = np.zeros(len(p),bool)
        collar[r[:2]] = True
        for _ in range(3):
            collar[w[collar[v]]] = True
        regions["collar"+side] = collar
    select = np.logical_or.reduce(list(regions.values()))
    t = triangles(mesh)
    t = t[select[t].all(axis=1)]
    # Use the same three material points even if a quad's display diagonal flips.
    basis = tangent(p,t)
    inv = np.linalg.inv(np.linalg.cholesky(basis.transpose(0,2,1)@basis).transpose(0,2,1))
    length = np.linalg.norm(p[i]-p[j],axis=1)
    dg = bpy.context.evaluated_depsgraph_get()
    results = dict(connectedVertices=int(reach.sum()),smoothFaces=sum(f.use_smooth for f in mesh.polygons),
                   sharpEdges=sum(e.use_edge_sharp for e in mesh.edges),customNormals=mesh.has_custom_normals,
                   triangles=len(t),weightJumps={},colorJumps={},frames={})
    for name,tag in (("neck",1),("collar.L",2),("collar.R",3)):
        across = pigment[(joins[:,0]==0)&(joins[:,1]==tag)]
        results["colorJumps"][name] = dict(edges=len(across),mean=float(across.mean()),
                                          peak=float(across.max()))
    for name,region in regions.items():
        results["weightJumps"][name] = float(weight_step[region[i]&region[j]].max())
    for f in FRAMES:
        bpy.context.scene.frame_set(int(f),subframe=f%1)
        m = body.evaluated_get(dg).data
        q = coords(m)
        n = read(m.vertices,"normal",3,np.float32)
        angle = np.degrees(np.arccos(np.clip((n[i]*n[j]).sum(1),-1,1)))
        ratio = np.linalg.norm(q[i]-q[j],axis=1)/length
        transform = tangent(q,t)@inv
        stretch = np.sqrt(np.maximum(0,np.linalg.eigvalsh(transform.transpose(0,2,1)@transform)))
        row = {}
        for name,region in regions.items():
            ids = np.where(region[i]&region[j])[0]
            turns = angle[ids]
            tris = np.flatnonzero(region[t].all(1))
            peak = tris[stretch[tris,1].argmax()]
            row[name] = dict(normalAngle95Max=np.percentile(turns,[95,100]).tolist(),
                             edgeMinMax=np.percentile(ratio[ids],[0,100]).tolist(),
                             principal95Max=np.percentile(stretch[tris,1],[95,100]).tolist(),
                             worst=t[peak].tolist())
        row["watch"] = [float(np.linalg.norm(q[a]-q[b])/np.linalg.norm(p[a]-p[b]))
                        for a,b in ((5846,6011),(8853,8854))]
        results["frames"][str(f)] = row
    return results


if __name__=="__main__":
    path = Path(bpy.data.filepath)
    data = measure(bpy.context.scene.objects[BODY])
    data["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    name = "old" if path.name=="Noel-Refined.blend" else "new"
    (OUT/f"{name}-measure.json").write_text(json.dumps(data,indent=2,allow_nan=False)+"\n")
    print(name,data["weightJumps"])
    for area in data["weightJumps"]:
        rows = list(data["frames"].values())
        print(area,{k:np.max([r[area][k] for r in rows],axis=0).round(3)
                    for k in ("normalAngle95Max","principal95Max")})
    print("old extreme edges",data["frames"]["98"]["watch"][0],data["frames"]["75.75"]["watch"][1])
