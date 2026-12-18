"""Temporal continuity across the sleeve rim and original Head/Chest seam."""
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import FaceProfile
from FlowMeasure import OUT, tangent
from RefinedGroom import VELVET
from SkinAudit import BODY, coords, read, triangles


def main():
    path = Path(bpy.data.filepath)
    old = path.name=="Noel-Refined.blend"
    scene = bpy.context.scene
    scene.objects[VELVET].hide_viewport = True
    if not old:
        FaceProfile.OUT = OUT
        FaceProfile.main()
    body = scene.objects[BODY]
    p = coords(body.data)
    x,y,z = p.T
    tag = read(body.data.attributes["region"].data,"value",1).ravel()
    edges = read(body.data.edges,"vertices",2)
    pair = np.sort(tag[edges],axis=1)
    t = triangles(body.data)
    # Fixed material charts, including the arm rings through the proximal belly.
    region = (tag<=1)&(x>-.76)&(x<.51)&(z>.36)
    for side in (".L",".R"):
        start,_,stride = body["ring"+side]
        region[start:start+stride*8] = True
    t = t[region[t].all(axis=1)]
    base = tangent(p,t)
    inv = np.linalg.inv(np.linalg.cholesky(base.transpose(0,2,1)@base).transpose(0,2,1))
    report = dict(samples=721,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                  charts=len(t),worst={},seams={})
    dg = bpy.context.evaluated_depsgraph_get()
    scale = body.matrix_world.to_scale().x
    previous = None
    for step in range(721):
        frame = 1+step/4
        scene.frame_set(int(frame),subframe=frame%1)
        mesh = body.evaluated_get(dg).data
        q = coords(mesh)
        n = read(mesh.vertices,"normal",3,np.float32)
        material = tangent(q,t)@inv
        gram = material.transpose(0,2,1)@material
        mean = (gram[:,0,0]+gram[:,1,1])*.5
        radius = np.hypot((gram[:,0,0]-gram[:,1,1])*.5,gram[:,0,1])
        ratio = np.sqrt(mean+radius)
        assert np.isfinite(ratio).all()
        worst = int(ratio.argmax())
        if ratio[worst]>report["worst"].get("stretch",0):
            report["worst"] = dict(stretch=float(ratio[worst]),frame=frame,triangle=t[worst].tolist())
        for i,name in enumerate(("neck","left","right"),1):
            a,b = edges[(pair[:,0]==0)&(pair[:,1]==i)].T
            seam = report["seams"].setdefault(name,dict(edgeCount=len(a)))
            angle = np.degrees(np.arccos(np.clip((n[a]*n[b]).sum(1),-1,1)))
            metrics = {"p95BendDegrees":np.percentile(angle,95)}
            if previous is not None:
                slip = ((q[a]-previous[a])-(q[b]-previous[b]))*scale
                metrics["maxDifferentialBU"] = np.linalg.norm(slip,axis=1).max()
            for key,value in metrics.items():
                if value>seam.get(key,[-1])[0]:
                    seam[key] = [float(value),frame]
        previous = q
    report["ok"] = all(len(d)==3 and d["edgeCount"]>0 for d in report["seams"].values())
    target = OUT/("old-motion.json" if old else "new-motion.json")
    target.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(report)
    assert report["ok"]


if __name__=="__main__":
    main()
