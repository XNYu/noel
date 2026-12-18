"""Validate the actual evaluated ribbons separately from the manifold body."""
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from RefinedGroom import BODY, OUT, VELVET
from RefinedRender import camera
from SkinAudit import bvh, coords, read, triangles, world
from SkinProof import combine


def main(quick):
    scene = bpy.context.scene
    coat, body, rig = scene.objects[VELVET],scene.objects[BODY],scene.objects["Feline"]
    assert not coat.hide_render and coat.visible_get() and coat.parent==rig
    assert coat.modifiers[0].show_render and coat.modifiers[0].show_viewport
    stage = [o for o in scene.objects if o.type=="MESH" and o.parent!=rig]
    assert len(stage)==1060
    env = combine(stage)
    mesh = coat.data
    def field(name,dtype=np.float32):
        return read(mesh.attributes[name].data,"value",1,dtype).reshape(-1,4)
    a,b = [field(n,np.int32)[:,0] for n in ("Anchor","Edge")]
    edges = np.sort(read(body.data.edges,"vertices",2),axis=1)
    radix = len(body.data.vertices)
    assert np.isin(np.minimum(a,b)*radix+np.maximum(a,b),edges@[radix,1]).all()
    fraction = field("Along")[:,0:1].astype(float)
    assert np.all((fraction>0)&(fraction<1))
    lengths = np.hypot(field("Loft")[:,3],field("Sweep")[:,3])
    assert lengths.min()>0
    camera(scene,"close",True)
    cam = scene.camera
    basis = np.array(cam.rotation_euler.to_matrix())[:,:2]
    halves = np.array([1,9/16])*cam.data.ortho_scale/2
    graph = bpy.context.evaluated_depsgraph_get()
    frames = [1,30,49,75,101,127,146,165,181] if quick else range(1,182)
    rows,errors = [],[]
    low, high = np.full(2,np.inf),np.full(2,-np.inf)
    previous = None
    for f in frames:
        scene.frame_set(f)
        obj = coat.evaluated_get(graph)
        q = world(coords(obj.data),obj.matrix_world)
        skin = body.evaluated_get(graph)
        p = world(coords(skin.data),skin.matrix_world)
        assert len(q)==4*len(a) and np.isfinite(q).all()
        if f==1:
            start = q.copy()
        roots = p[a]+fraction*(p[b]-p[a])
        root_error = np.linalg.norm(q[::4]-roots,axis=1)
        tips = q[3::4]-q[::4]
        err = abs(np.linalg.norm(tips,axis=1)-lengths*obj.matrix_world.to_scale().x)
        hits = bvh(q,triangles(obj.data)).overlap(env)
        if hits:
            errors.append(dict(frame=f,example=hits[:5],pairs=len(hits)))
        projection = (q-np.array(cam.location))@basis
        low = np.minimum(low,projection.min(axis=0))
        high = np.maximum(high,projection.max(axis=0))
        row = dict(frame=f,rootError=float(root_error.max()),lengthError=float(err.max()),hits=len(hits))
        if previous is not None:
            step = np.linalg.norm(tips-previous,axis=1)
            row.update(tipRelativeStep=float(step.max()),p999=float(np.quantile(step,.999)),
                       brush=int(step.argmax()))
        previous = tips
        rows.append(row)
    metrics = dict(sha256=hashlib.sha256(Path(bpy.data.filepath).read_bytes()).hexdigest(),
                   frames=len(rows),brushes=len(a),environmentMeshes=len(stage),
                   triangles=len(obj.data.loop_triangles),maxRootErrorBU=max(r["rootError"] for r in rows),
                   maxLengthErrorBU=max(r["lengthError"] for r in rows),
                   worstTipStep=max(rows[1:],key=lambda r:r["tipRelativeStep"]),
                   maxP999TipStepBU=max(r["p999"] for r in rows[1:]),
                   loopBU=float(np.linalg.norm(start-q,axis=1).max()),
                   environmentPairs=sum(r["hits"] for r in rows),errors=errors,
                   projectedBounds=[low.tolist(),high.tolist()],movieHalfSpan=halves.tolist())
    metrics["inFrame"] = bool((low>-halves).all() and (high<halves).all())
    metrics["ok"] = not errors and metrics["inFrame"] and max(
        metrics["maxRootErrorBU"],metrics["maxLengthErrorBU"],metrics["loopBU"])<1e-5
    print(json.dumps(metrics)[:1500],flush=True)
    path = OUT/("fiber-quick.json" if quick else "fiber.json")
    path.write_text(json.dumps(dict(metrics=metrics,rows=rows),indent=2,allow_nan=False)+"\n")
    if not metrics["ok"]:
        raise RuntimeError(f"Check {path}")


if __name__=="__main__":
    main("quick" in sys.argv)
