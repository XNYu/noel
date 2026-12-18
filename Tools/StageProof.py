"""Check evaluated study contacts directly against the untouched production triangles."""
import json
from math import hypot
from pathlib import Path

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree


OUT = Path(__file__).resolve().parents[1] / "build/skeleton"
clip = json.loads((OUT / "evaluated.json").read_text())
stage, frames = clip["stage"], clip["frames"]
assert Path(bpy.data.filepath).name == "Noel.blend"
origin = Vector((*stage["center"], -stage["top"]))
inverse = Matrix.Rotation(-stage["yaw"], 3, "Z")
flat_radius = stage["profile"][-1][0]
dg = bpy.context.evaluated_depsgraph_get()


def triangles(objects, stretch=1):
    vertices, faces = [], []
    for source in objects:
        obj = source.evaluated_get(dg)
        mesh = obj.data
        mesh.calc_loop_triangles()
        start = len(vertices)
        for v in mesh.vertices:
            x, y, z = obj.matrix_world @ v.co
            vertices.append((x, y, z*stretch))
        faces.extend(tuple(i+start for i in t.vertices) for t in mesh.loop_triangles)
    return BVHTree.FromPolygons(vertices, faces, all_triangles=True)


scene = bpy.context.scene
lid = triangles([scene.objects["Music box / lid"]])
box = [o for o in scene.objects if o.type == "MESH" and o.name.startswith("Music box / ")]
surface = triangles(box)
volumes = [{v["name"]: v for v in f["volumes"]} for f in frames]
contacts = {}
for name in ("Paw.R", "Foot.L", "Foot.R", "Paw.L"):
    radii, errors, hits = [], [], []
    for i, pose in enumerate(volumes):
        # Both feet and the supporting pad stay down for the entire clip.
        if name == "Paw.L" and 30*4 < i < 164*4:
            continue
        v = pose[name]
        pad = inverse @ (Vector(v["center"])-origin)
        pad.z -= v["radii"][2]
        radius = hypot(pad.x,pad.y)
        assert radius < flat_radius-.02, (name, 1+i/4, "outside flat lid", radius)
        hit = lid.ray_cast(pad+Vector((0,0,1)),Vector((0,0,-1)),2)[0]
        assert hit is not None and abs(hit.z-stage["top"]) < 1e-5, (name,i,"bevel or miss")
        error = abs(hit.z-pad.z)
        assert error < 1e-5, (name,i,"not planted",error)
        radii.append(radius)
        errors.append(error)
        hits.append(hit.z)
    contacts[name] = dict(samples=len(radii), minRadius=min(radii), maxRadius=max(radii),
                          innerMargin=flat_radius-max(radii), minHitZ=min(hits),
                          maxHitZ=max(hits), maxAbsHeightError=max(errors))

# A sampled capsule axis can miss the nearest point by at most half the
# sample spacing. Subtract that distance as well as the full capsule radius.
clearances = {}
for i, bone in enumerate(clip["bones"]):
    if bone["name"] not in ("UpperArm.L","Forearm.L","Wrist.L","Metacarpus.L","Toe.L"):
        continue
    n = 96
    bound = bone["radius"]+bone["length"]/(2*n)
    gaps = []
    for frame in frames:
        a,b = [inverse @ (Vector(q)-origin) for q in frame["points"][i]]
        gaps.append(min(surface.find_nearest(a.lerp(b,j/n))[3] for j in range(n+1))-bound)
    assert min(gaps) > 0, (bone["name"],min(gaps),1+gaps.index(min(gaps))/4)
    clearances[bone["name"]] = min(gaps)

# Normalize the moving horizontal pad ellipsoid to a sphere before the
# nearest-triangle query. Contact is expected at rest and touchdown.
rx,ry,rz = volumes[0]["Paw.L"]["radii"]
assert rx == ry
scaled = triangles(box,rx/rz)
pad_gaps = []
for pose in volumes:
    assert pose["Paw.L"]["radii"] == [rx,ry,rz]
    c = inverse @ (Vector(pose["Paw.L"]["center"])-origin)
    c.z *= rx/rz
    pad_gaps.append((scaled.find_nearest(c)[3]-rx)*rz/rx)
assert min(pad_gaps) > -1e-5, ("pad",min(pad_gaps))
assert min(pad_gaps[4*40:4*154]) > 0
report = dict(flatRadius=flat_radius, contacts=contacts, capsuleMinBoundBU=clearances,
              movingPadMinIncludingContactBU=min(pad_gaps),
              movingPadAirborneBoundF41to154BU=min(pad_gaps[4*40:4*154]))
print(json.dumps(report, indent=2))
(OUT/"mesh-checks.json").write_text(json.dumps(report,indent=2)+"\n")
