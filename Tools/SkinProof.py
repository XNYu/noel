"""Reopen the study and check the placement and material landmarks in world BU."""
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from SkinAudit import BODY, ROOT, REGIONS, TOP, bvh, coords, read, triangles, world


def stage(scene, rig):
    env = {o.name:o for o in scene.objects if o.type == "MESH" and o.parent != rig}
    with bpy.data.libraries.load(str(ROOT/"Art/Noel.blend"), link=False) as (src, dst):
        names = [n for n in src.objects if n not in ("Portrait", "Kitten Rig")
                 and not n.startswith("Kitten / ")]
        dst.objects = names.copy()  # Blender replaces entries with loaded IDs.
    assert set(env) == set(names)
    for name, original in zip(names, dst.objects):
        copy = env[name]
        # Source IDs are deliberately not linked to the scene/depsgraph.
        assert not original.parent and not original.animation_data and not original.constraints
        assert np.array_equal(copy.matrix_world, original.matrix_basis), name
        assert np.array_equal(coords(copy.data), coords(original.data)), name
        assert np.array_equal(triangles(copy.data), triangles(original.data)), name
        assert not copy.parent and not copy.animation_data and not copy.constraints
        assert not copy.modifiers and not copy.data.shape_keys and not copy.hide_render
    return env


def combine(objects):
    p, t, offset = [], [], 0
    for o in objects:
        p.append(world(coords(o.data), o.matrix_world))
        t.append(triangles(o.data)+offset)
        offset += len(p[-1])
    return bvh(np.concatenate(p), np.concatenate(t))


def connectivity(mesh):
    adjacent = [[] for _ in mesh.vertices]
    for i,j in read(mesh.edges,"vertices",2):
        adjacent[i].append(j)
        adjacent[j].append(i)
    seen, stack = {0}, [0]
    while stack:
        for j in adjacent[stack.pop()]:
            if j not in seen:
                seen.add(j)
                stack.append(j)
    assert len(seen) == len(adjacent)
    assert len(seen)-len(mesh.edges)+len(mesh.polygons) == 2


def main():
    scene = bpy.context.scene
    body, rig = scene.objects[BODY], scene.objects["Feline"]
    env = stage(scene, rig)
    connectivity(body.data)
    assert all(d.driver.is_valid for d in rig.animation_data.drivers)
    assert not rig.data.animation_data and body.modifiers[0].use_deform_preserve_volume
    s = np.array(rig.matrix_world.to_scale())
    assert s.min()>0 and np.ptp(s)<1e-6
    gift = combine([o for o in env.values() if o.name.startswith("Presents / ")
                    and o.get("joint") in (26,40)])
    labels = read(body.data.attributes["region"].data,"value",1).ravel()
    graph = bpy.context.evaluated_depsgraph_get()
    result = dict(sha256=hashlib.sha256(Path(bpy.data.filepath).read_bytes()).hexdigest(),
                  unchangedEnvironmentGeometry=len(env), components=1, scale=float(s[0]),
                  correctiveKeys=len(body.data.shape_keys.key_blocks)-1,
                  groups=len(body.vertex_groups), action=rig.animation_data.action.name)
    base = {b.name:b.length*s[0] for b in rig.data.bones}
    ratios, anchors, probes = [], {}, {}
    for region in range(2,6):
        probes[region] = np.flatnonzero(labels==region)
        if region<4:
            start,rows,count = body["ring"+(".L" if region==2 else ".R")]
            probes[region] = probes[region][probes[region]>=start+21*count]
    notes = {}
    for frame in np.arange(721)/4+1:
        scene.frame_set(int(frame),subframe=float(frame%1))
        arm = rig.evaluated_get(graph)
        m = arm.matrix_world
        for bone in arm.pose.bones:
            ratios.append(abs((m@bone.tail-m@bone.head).length/base[bone.name]-1))
        obj = body.evaluated_get(graph)
        p = world(coords(obj.data), obj.matrix_world)
        for region,ids in probes.items():
            if region == 2 and 31<frame<165:
                continue
            if frame == 1:
                i = ids[p[ids,2].argmin()]
                anchors[region] = (i,p[i])
            i,rest = anchors[region]
            radius = float(np.linalg.norm(p[i,:2]))
            gap = abs(float(p[i,2])-TOP)
            drift = float(np.linalg.norm(p[i]-rest))
            assert radius<2.02 and gap<.001, (region,frame,radius,gap)
            row = notes.setdefault(REGIONS[region],dict(vertex=int(i),maxRadius=0,maxAbsGap=0,maxDrift=0))
            for key,value in (("maxRadius",radius),("maxAbsGap",gap),("maxDrift",drift)):
                row[key] = max(value,row[key])
        paw = p[probes[2]]
        lowest = paw[paw[:,2].argmin()]
        if lowest[2]-TOP < result.get("minPawHeight",0):
            result.update(minPawHeight=float(lowest[2]-TOP), lowestFrame=frame, lowestXYZ=lowest.tolist())
        if frame in (1,30,49,75,101,127,146,165,181):
            faces = triangles(obj.data)
            head = bvh(p,faces[(labels[faces]==1).all(axis=1)])
            row = {"toGift26":min(gift.find_nearest(q)[3] for q in paw)}
            for region in (2,3):
                row[REGIONS[region]+" to head"] = min(head.find_nearest(q)[3] for q in p[probes[region]])
            result.setdefault("distalVertexToSurface",{})[int(frame)] = row
    result["fixedContactVertices"] = notes
    result["maxWorldBoneLengthErrorPct"] = float(max(ratios)*100)
    assert max(ratios)<.01 and result["minPawHeight"]<-.3
    assert result["distalVertexToSurface"][101]["toGift26"] < result["distalVertexToSurface"][1]["toGift26"]
    (ROOT/"build/skin/proof.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result))


if __name__=="__main__":
    main()
