"""Sample actual world-space skin, movable bow, stage and groom independently."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import SkinAudit as s
import SkinInside
from PawsMotion import END, FILE, LOOK, OUT, ROLL
from PawsRender import camera
from PawsTail import TAIL, PILE, SIDES
from RefinedShape import rings_for
from SkinProof import combine, connectivity


def main():
    scene = bpy.context.scene
    args = sys.argv[sys.argv.index("--")+1:]
    fur = args[0]=="coat"
    quick = "quick" in args
    rig,body,detail,coat,box = [scene.objects[n] for n in
        ("Feline",s.BODY,"Tabby | smile","Tabby | Velvet","Paws | Gift 26")]
    coat.hide_viewport = not fur
    pile = scene.objects[PILE]
    pile.hide_viewport = not fur
    tail = scene.objects[TAIL]
    touch = box["touch"]
    graph = bpy.context.evaluated_depsgraph_get()
    static = [o for o in scene.objects if o.type=="MESH" and o.parent not in (rig,box)]
    gift = list(box.children)
    assert len(gift)==13 and len(rig.pose.bones)==37 and Path(bpy.data.filepath)==FILE
    connectivity(body.data)
    report = dict(scene=hashlib.sha256(FILE.read_bytes()).hexdigest(),touch=touch,rows=[],errors=[])
    f = 1
    def fail(kind,**extra):
        report["errors"].append(dict(f=f,kind=kind,**extra))
    stage = s.environment(static,graph,report,fail)
    stand = [o for o in static if o.name.startswith("Paws | lower")]
    support = np.vstack([s.world(s.coords(o.data),o.matrix_world) for o in stand])
    rest_of_stage = combine([o for o in static if o not in stand])
    if combine(stand).overlap(rest_of_stage) or abs(support[:,2].min()-.62)>.0001:
        fail("base placement")
    scene.frame_set(1)
    rest = np.array(box.matrix_world)
    labels = s.read(body.data.attributes["region"].data,"value",1).ravel()
    rings = rings_for(body)
    left = rings[".L"]
    start = left[16,0]
    ids = np.r_[left[16:].ravel(),left.max()+1]
    edges = s.read(body.data.edges,"vertices",2)
    edges = edges[(edges>=start).all(1)&(edges<=ids[-1]).all(1)]
    if fur:
        def guides(obj):
            def field(n,dtype=np.float32):
                return s.read(obj.data.attributes[n].data,"value",1,dtype).reshape(-1,4)
            a,b = (field(n,np.int32)[:,0] for n in ("Anchor","Edge"))
            ideal = np.hypot(field("Loft")[:,3],field("Sweep")[:,3])*.625
            return a,b,field("Along")[:,:1],ideal
        body_map,tail_map = guides(coat),guides(pile)
        assert len(body_map[0])==106000 and len(tail_map[0])==11400
        def groom(q,p,chart):
            a,b,alpha,ideal = chart
            root = np.linalg.norm(q[::4]-p[a]-alpha*(p[b]-p[a]),axis=1).max()
            growth = (np.linalg.norm(q[3::4]-q[::4],axis=1)-ideal).max()
            return root,growth
    previous = None
    frames = sorted(set(LOOK+[ROLL,END,21,25,30,35,40,44,45,46,49,58,70,80,132,140,148,153,155,157,162,163,237,
                              168,173,185,193,217,226,235,251,255,263,273,281])) if quick else range(1,END+1)
    for f in frames:
        scene.frame_set(f)
        mat = rig.matrix_world
        mesh = body.evaluated_get(graph).data
        p = s.world(s.coords(mesh),mat)
        tube = tail.evaluated_get(graph).data
        tp = s.world(s.coords(tube),mat)
        tt = s.triangles(tube)
        brush = s.bvh(tp,tt)
        row = dict(f=f)
        prop = combine(gift)
        if fur:
            hair = coat.evaluated_get(graph).data
            q = s.world(s.coords(hair),mat)
            tail_hair = pile.evaluated_get(graph).data
            h = s.world(s.coords(tail_hair),mat)
            locks = s.bvh(h,s.triangles(tail_hair))
            if locks.overlap(stage[3]) or locks.overlap(prop):
                fail("tail fur-stage")
            tree = s.bvh(q,s.triangles(hair))
            root,growth = np.maximum(groom(q,p,body_map),groom(h,tp,tail_map))
            q = np.vstack([q,h])
            camera(scene,f)
            cam = scene.camera
            xy = (q-np.array(cam.location))@np.array(cam.rotation_euler.to_matrix())[:,:2]
            fill = np.max(abs(xy)/(cam.data.ortho_scale*np.array([.5,9/32])))
            hits = tree.overlap(stage[3])
            moving = tree.overlap(prop)
            row.update(root=root,growth=growth,fill=fill,static=len(hits),gift=len(moving))
            if hits:
                fail("fur-stage",counts=Counter(static[np.searchsorted(stage[2],j,side="right")-1].name
                                                for _,j in hits))
            if moving:
                fail("fur-gift",count=len(moving))
            if root>1e-5 or growth>1e-5 or fill>=1:
                fail("fur",root=root,growth=growth,fill=fill)
        else:
            tri = s.triangles(mesh)
            d = detail.evaluated_get(graph).data
            q = np.vstack([p,s.world(s.coords(d),mat)])
            faces = np.vstack([tri,s.triangles(d)+len(p)])
            row.update(s.collisions(q,faces,len(tri),np.pad(labels,(0,len(q)-len(p)),
                                    constant_values=1),static,stage,fail))
            if s.bvh(q,faces).overlap(prop):
                fail("gift crossing")
            if prop.overlap(stage[3]):
                fail("gift-stage")
            bottom = min(s.world(s.coords(o.data),o.matrix_world)[:,2].min() for o in gift)
            row["parcelGap"] = bottom-support[:,2].max()
            if not 0<=row["parcelGap"]<.001:
                fail("parcel support",gap=row["parcelGap"])
            low = s.lid_minima(p,tri,labels,stage[-1])
            gaps = {s.REGIONS[k]:v[2]-s.TOP for k,v in low.items()}
            gaps["tail"] = tp[:,2].min()-s.TOP
            row["tailTip"] = tp[-SIDES:].mean(0)
            if brush.overlap(stage[3]) or brush.overlap(prop) or gaps["tail"]<-.0001:
                fail("tail stage",gap=gaps["tail"])
            pairs = [(i,j) for i,j in brush.overlap(brush) if i<j and not set(tt[i])&set(tt[j])]
            if pairs:
                fail("tail self",pairs=len(pairs),example=pairs[0])
            row["gaps"] = gaps
            if abs(min(gaps.values()))>.001:
                fail("ground",gap=min(gaps.values()))
            if f<ROLL and abs(gaps["Paw.R"])>.001:
                fail("support",gap=gaps["Paw.R"])
            if 180<=f<=227 and max(gaps["Head"],gaps["torso"])>.003:
                fail("flank support",gaps=gaps)
            if (138<=f<=151 or 245<=f<=254) and abs(gaps["Paw.R"])>.003:
                fail("brace",gap=gaps["Paw.R"])
            row["boxMotion"] = np.abs(rest-np.array(box.matrix_world)).max()
            if f<=touch and row["boxMotion"]>1e-6:
                fail("early response")
            if 30<=f<=62:
                bows = [o for o in gift if "bow" in o.name]
                bow = combine(bows)
                row["bowGap"] = min(bow.find_nearest(v)[3] for v in p[ids])
                if row["bowGap"]<.02:
                    paw = s.bvh(p,tri[(tri>=start).all(1)&(tri<=ids[-1]).all(1)])
                    row["bowGap"] = min(row["bowGap"],min(paw.find_nearest(v)[3] for o in bows
                        for v in s.world(s.coords(o.data),o.matrix_world)))
            bones = rig.evaluated_get(graph).pose.bones
            tree = s.bvh(p,tri)
            # Only the short rooted cuff may enter the croup.
            outside = [(i,j) for i,j in brush.overlap(tree) if tt[i].min()>=18*SIDES]
            if outside:
                fail("tail body",pairs=len(outside))
            q = np.vstack([q,tp])
            depth = 10
            for bone in bones:
                envelope = brush if bone.name.startswith("Tail_") else tree
                v,w = mat@bone.head,mat@bone.tail
                direction = w-v
                if envelope.ray_cast(v,direction.normalized(),direction.length)[0] is not None:
                    fail("segment",bone=bone.name)
                for u in (0,.5,1):
                    point = v+u*direction
                    depth = min(depth,envelope.find_nearest(point)[3])
                    if sum(SkinInside.odd(envelope,point,k) for k in SkinInside.DIRECTIONS)<2:
                        fail("outside",bone=bone.name)
            row["cover"] = depth
            row["tip"] = np.array(mat@bones["Toe.L"].tail)
            row["rear"] = [np.array(mat@bones["HindToe"+side].tail) for side in (".L",".R")]
            for name in ("Pelvis","Spine_01","Spine_02","Chest","Head"):
                bone = bones[name]
                lateral = (mat@bone.matrix@bone.bone.matrix_local.inverted()).to_3x3()@Vector((0,1,0))
                row[name] = np.degrees(np.arctan2(-lateral.z,lateral.y))
            for side,r in rings.items():
                loops = p[r]
                row[side] = np.linalg.norm(loops[[8,16,26],12]-loops[[8,16,26],36],axis=1)
                row[side+"depth"] = np.linalg.norm(loops[26,0]-loops[26,24])
            lengths = np.linalg.norm(p[edges[:,0]]-p[edges[:,1]],axis=1)
            if f==1:
                neutral = lengths
            row["edge"] = [(lengths/neutral).min(),(lengths/neutral).max()]
            if previous is not None:
                row["step"] = np.max(np.linalg.norm(p-previous,axis=1))
            previous = p
        if f==1:
            first = q.copy()
        if f in (ROLL,END):
            row["seam"] = np.max(np.linalg.norm(q-first,axis=1))
            if row["seam"]>1e-5:
                fail("loop",delta=row["seam"])
        report["rows"].append(row)
    if not quick and not fur:
        rows = report["rows"]
        nearest = min(rows,key=lambda r:r.get("bowGap",1))
        reaction = next((r["f"] for r in rows if r["boxMotion"]>1e-5),None)
        if nearest["bowGap"]>.004 or nearest["f"]!=touch or reaction!=touch+1:
            fail("mistimed touch",nearest=nearest["f"],reaction=reaction)
        if max(r.get("step",0) for r in rows)>.1 or max(r["edge"][1] for r in rows)>2.5:
            fail("excessive step or strain")
        if max(r["Chest"]-r["Pelvis"] for r in rows)<15 or rows[-1]["boxMotion"]>1e-5:
            fail("rigid roll or unsettled gift")
    errors = report["errors"]
    report["ok"] = not errors
    path = OUT/(args[0]+("-quick" if quick else "")+".json")
    path.write_text(json.dumps(report,default=lambda x:x.tolist(),allow_nan=False,indent=1))
    print(path,len(frames),Counter(e["kind"] for e in errors),flush=True)
    if errors:
        print([(e["f"],e["kind"],e.get("bone",e.get("mesh",e.get("regions",e.get("counts")))))
               for e in errors[:12]])
        raise ValueError("Inspect report")


if __name__=="__main__":
    main()
