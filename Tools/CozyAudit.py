"""Evaluate the visible mesh and stage, including support during the roll."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from CozyMotion import BUILD, END, FPS, SAMPLES, SCENE, START, at
from CozyRender import camera
import SkinAudit as skin
import SkinInside


def main():
    assert Path(bpy.data.filepath).resolve()==SCENE
    scene = bpy.context.scene
    rig,body,smile,fur,ink = [scene.objects[n] for n in
        ("Feline",skin.BODY,"Tabby | smile","Tabby | Velvet","Cozy | painted mouth")]
    args = sys.argv[sys.argv.index("--")+1:]
    quick = "quick" in args
    coat = "coat" in args
    fur.hide_viewport = not coat
    graph = bpy.context.evaluated_depsgraph_get()
    objects = [o for o in scene.objects if o.type=="MESH" and o.parent!=rig]
    assert len(objects)==1060 and len(rig.pose.bones)==37
    assert (scene.frame_start,scene.frame_end,scene.render.fps/scene.render.fps_base)==(1,END-1,FPS)
    assert {m.name.lower():m.frame for m in scene.timeline_markers}==START
    report = dict(sha256=hashlib.sha256(Path(bpy.data.filepath).read_bytes()).hexdigest(),rows=[])
    errors = []

    def fail(kind,**details):
        errors.append(dict(frame=f,kind=kind,**details))

    f = 1
    stage = skin.environment(objects,graph,report,fail)
    labels = skin.read(body.data.attributes["region"].data,"value",1).ravel()
    if coat:
        camera(scene)
        camera_axes = np.array(scene.camera.rotation_euler.to_matrix())[:,:2]
        half = np.array([1,9/16])*scene.camera.data.ortho_scale/2
        def attr(name,dtype=np.float32):
            return skin.read(fur.data.attributes[name].data,"value",1,dtype).reshape(-1,4)
        a,b = (attr(n,np.int32)[:,0] for n in ("Anchor","Edge"))
        fraction = attr("Along")[:,:1]
        lengths = np.hypot(attr("Loft")[:,3],attr("Sweep")[:,3])
        report["brushes"] = len(a)
    samples = [START[n]+round(FPS*t) for n in SAMPLES for t in SAMPLES[n]]
    frames = sorted(set(samples+list(START.values())+[END])) if quick else range(1,END+1)
    previous = None
    for f in frames:
        scene.frame_set(f)
        m = rig.matrix_world
        name,t = at(f)
        mesh = body.evaluated_get(graph).data
        p = skin.world(skin.coords(mesh),m)
        tri = skin.triangles(mesh)
        row = dict(frame=f,clip=name)
        if not coat and not quick:
            if previous is not None:
                row["step"] = np.linalg.norm(p-previous,axis=1).max()
                if (f in START.values() or f-1 in START.values() or f==END) and row["step"]>.003:
                    fail("discontinuous boundary",step=row["step"])
            previous = p
        if coat:
            hair = fur.evaluated_get(graph).data
            q = skin.world(skin.coords(hair),m)
            root = np.linalg.norm(q[::4]-(p[a]+fraction*(p[b]-p[a])),axis=1).max()
            actual = np.linalg.norm(q[3::4]-q[::4],axis=1)
            ideal = lengths*m.to_scale().x
            hits = skin.bvh(q,skin.triangles(hair)).overlap(stage[3])
            fill = np.max(abs((q-np.array(scene.camera.location))@camera_axes)/half)
            row.update(root=root,fill=fill,hits=len(hits),maxGrowth=(actual-ideal).max(),
                       maxCompression=(ideal-actual).max())
            if hits:
                counts = Counter(objects[np.searchsorted(stage[2],j,side="right")-1].name for _,j in hits)
                fail("fur",hits=counts)
            if fill>=1 or root>1e-5 or row["maxGrowth"]>1e-5:
                fail("groom",fill=fill,root=root)
        else:
            minima = skin.lid_minima(p,tri,labels,stage[-1])
            gaps = {skin.REGIONS[k]:v[2]-skin.TOP for k,v in minima.items()}
            low = min(gaps.values())
            row.update(gaps=gaps,ground=low)
            if abs(low)>.001:
                fail("support",gaps=gaps)
            if name!="belly":
                pads = ("Paw.R","Foot.L","Foot.R") if name=="wash" else ("Paw.L","Paw.R","Foot.L","Foot.R")
                for pad in pads:
                    if abs(gaps[pad])>.001:
                        fail("lifted support",pad=pad,gap=gaps[pad])
            detail = smile.evaluated_get(graph).data
            q = np.concatenate([p,skin.world(skin.coords(detail),m)])
            faces = np.vstack([tri,skin.triangles(detail)+len(p)])
            tags = np.pad(labels,(0,len(q)-len(p)),constant_values=1)
            row.update(skin.collisions(q,faces,len(tri),tags,objects,stage,fail))
            tree = skin.bvh(p,tri)
            minimum = 100
            for bone in rig.evaluated_get(graph).pose.bones:
                va,vb = m@bone.head,m@bone.tail
                ray = vb-va
                if tree.ray_cast(va,ray.normalized(),ray.length)[0] is not None:
                    fail("segment",bone=bone.name)
                for j in (0,.5,1):
                    point = va+j*ray
                    depth = tree.find_nearest(point)[3]
                    if sum(SkinInside.odd(tree,point,d) for d in SkinInside.DIRECTIONS)<2:
                        fail("outside",bone=bone.name,j=j)
                    minimum = min(minimum,depth)
            row["cover"] = minimum
            mouth = ink.evaluated_get(graph).data
            face = skin.world(skin.coords(mouth),m)
            if skin.bvh(face,skin.triangles(mouth)).overlap(stage[3]):
                fail("mouth-stage")
            if name=="wash" and (1.35<=t<=2.06 or 3.54<=t<=3.73):
                paw = skin.bvh(p,tri[(labels[tri]==2).all(1)])
                row["tongueGap"] = min(paw.find_nearest(v)[3] for v in face[1040::5])
            q = np.vstack([q,face])
        if not np.isfinite(q).all():
            fail("not finite")
        if f==1:
            first = q.copy()
        if f in START.values() or f==END:
            row["seam"] = np.linalg.norm(q-first,axis=1).max()
            if row["seam"]>1e-5:
                fail("loop",delta=row["seam"])
        report["rows"].append(row)
    if not coat and not quick:
        for n in START:
            if max(r.get("step",0) for r in report["rows"] if r["clip"]==n)<.001:
                fail("still gesture",clip=n)
        for start,stop in ((1.35,2.06),(3.54,3.73)):
            gap = min(r["tongueGap"] for r in report["rows"] if "tongueGap" in r
                      and start<=(r["frame"]-START["wash"])/FPS<=stop)
            if gap>.005:
                fail("missed lick",start=start,gap=gap)
    summary = dict(samples=len(frames),errors=Counter(e["kind"] for e in errors))
    report.update(summary=summary,ok=not errors,errors=errors)
    path = BUILD/(("coat" if coat else "body")+("-quick" if quick else "")+".json")
    path.write_text(json.dumps(report,default=lambda x:x.tolist(),allow_nan=False,indent=1))
    print(path,summary)
    if errors:
        print([(e["frame"],e["kind"],e.get("bone",e.get("mesh",e.get("regions",e.get("hits"))))) for e in errors[:25]])
        raise ValueError("See "+str(path))


if __name__=="__main__":
    main()
