"""Read-only Blender audit of Skin.blend. Append `-- quick` for eleven poses.

Coordinates are world BU except for the skeleton comparison (armature space).
Each full run checks every quarter frame of the original 120 Hz clip.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import traceback

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import intersect_ray_tri
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build/skin/audit.json"
BODY = "Tabby | Skin"
LID = "Music box / lid"
REGIONS = ("torso", "Head", "Paw.L", "Paw.R", "Foot.L", "Foot.R", "tail")
TOP, RADIUS, CONTACT, EPS = 2.16, 2.02, .001, 1e-5
QUICK = (1, 30, 49, 64, 75, 90, 101, 127, 146, 165, 181)
norm = np.linalg.norm


def read(items, key, n, dtype=np.int32):
    a = np.empty(len(items)*n, dtype=dtype)
    items.foreach_get(key, a)
    return a.reshape(-1, n)


def coords(mesh):
    return read(mesh.vertices, "co", 3, np.float32).astype(float)


def triangles(mesh):
    mesh.calc_loop_triangles()
    return read(mesh.loop_triangles, "vertices", 3)


def world(p, matrix):
    m = np.asarray(matrix)
    return p @ m[:3, :3].T + m[:3, 3]


def bvh(p, t):
    return BVHTree.FromPolygons(p.tolist(), t.tolist(), all_triangles=True)


def volume(p, t):
    a, b, c = (p[t[:, i]] for i in range(3))
    return np.einsum("ij,ij->", a, np.cross(b, c))/6


def intersection(a, b):
    """Locate a crossing for diagnostics, not just a triangle's centroid."""
    for face, other in ((a, b), (b, a)):
        for start, end in zip(other, np.roll(other, 1, axis=0)):
            hit = intersect_ray_tri(*map(Vector, face), Vector(end-start), Vector(start))
            if hit is not None and norm(np.asarray(hit)-start) <= norm(end-start)+EPS:
                return np.asarray(hit)
    return None


def weights(obj, rig, fail):
    deform = {b.name for b in rig.data.bones if b.use_deform}
    valid = {g.index for g in obj.vertex_groups if g.name in deform}
    errors, influences, worst = 0, 0, 0.
    # Blender exposes sparse vertex assignments only via the individual vertices.
    # Read once at bind, never during playback.
    for v in obj.data.vertices:
        ws = [g.weight for g in v.groups if g.group in valid and g.weight != 0]
        delta = abs(sum(ws)-1)
        influences = max(influences, len(ws))
        if not np.isfinite(delta) or delta > EPS or any(w < 0 or w > 1 for w in ws):
            if not errors:
                fail("invalid deform weights", mesh=obj.name, vertex=v.index,
                     xyz=list(obj.matrix_world @ v.co), weights=str(ws))
            errors += 1
        if np.isfinite(delta):
            worst = max(worst, delta)
    return dict(vertices=len(obj.data.vertices), invalid=errors,
                maxInfluences=influences, maxWeightSumError=worst)


def skeleton(rig, names, sample, fail, rest=False):
    """Compare endpoints AND roll/scale; SkeletonScene aligns edit Z to +Y."""
    if rest:
        bones = [rig.data.bones[n] for n in names]
        actual = np.array([[b.head_local, b.tail_local] for b in bones])
        matrices = np.array([b.matrix_local for b in bones])
    else:
        bones = [rig.pose.bones[n] for n in names]
        actual = np.array([[b.head, b.tail] for b in bones])
        matrices = np.array([b.matrix for b in bones])
    if not np.isfinite(actual).all() or not np.isfinite(matrices).all():
        raise ValueError("Non-finite skeleton transform")
    expected = np.asarray(sample["points"])
    bank, yaw = np.radians(sample["planes"]).T
    normal = np.column_stack((-np.sin(yaw)*np.cos(bank), np.cos(yaw)*np.cos(bank), np.sin(bank)))
    y = expected[:, 1]-expected[:, 0]
    y /= norm(y, axis=1, keepdims=True)
    x = np.cross(y, normal)
    x /= norm(x, axis=1, keepdims=True)
    axes = np.stack((x, y, np.cross(x, y)), axis=2)
    delta = norm(actual-expected, axis=2)
    rotation = abs(matrices[:, :3, :3]-axes).max(axis=(1, 2))
    for i in np.flatnonzero((delta.max(axis=1) > EPS) | (rotation > EPS)):
        j = delta[i].argmax()
        fail("rest mismatch" if rest else "pose mismatch", bone=names[i],
             xyz=world(actual[i, j], rig.matrix_world), actual=actual[i, j],
             expected=expected[i, j], axisError=rotation[i])
    return dict(endpointBU=delta.max(), axisError=rotation.max())


def environment(objects, dg, report, fail):
    """One world-space triangle tree, preserving source object and face indices."""
    vertices, faces, offsets, start = [], [], [], 0
    lid = None
    for source in objects:
        obj = source.evaluated_get(dg)
        p, t = world(coords(obj.data), obj.matrix_world), triangles(obj.data)
        if source.name == LID:
            lid = p
        if not len(t):
            fail("empty environment mesh", mesh=source.name)
        vertices.append(p)
        faces.append(t+start)
        offsets.append(len(t))
        start += len(p)
    p, t = np.concatenate(vertices), np.concatenate(faces)
    report["environment"] = dict(objects=len(objects), triangles=len(t),
                                 groups=Counter(o.name.split(" / ")[0] for o in objects))
    if lid is None:
        raise ValueError("Missing original music box lid")
    rim = lid[(abs(lid[:, 2]-TOP) < EPS) & (abs(norm(lid[:, :2], axis=1)-RADIUS) < EPS), :2]
    if len(rim) != 112 or abs(lid[:, 2].max()-TOP) > EPS:
        raise ValueError("Expected 112-sided flat lid at Z=2.16, radius=2.02")
    rim = rim[np.argsort(np.arctan2(rim[:, 1], rim[:, 0]))]
    return p, t, np.cumsum([0, *offsets]), bvh(p, t), rim


def lid_minima(p, t, labels, rim):
    """Minimum height over the *polygonal* flat top, not a radial vertex test.

    A linear height on a projected triangle clipped to the lid attains its
    minimum at an original vertex, a clipped edge end or an enclosed rim
    vertex. Include all three, also for thin triangles straddling the bevel.
    """
    sides = rim-np.roll(rim, 1, axis=0)
    normals = np.column_stack((sides[:, 1], -sides[:, 0]))
    normals /= norm(normals, axis=1, keepdims=True)
    limits = np.einsum("ij,ij->i", normals, rim)
    radius = norm(p[:, :2], axis=1)
    inside = radius <= limits.min()
    band = (radius <= RADIUS+1e-7) & ~inside
    inside[band] = (p[band, :2] @ normals.T <= limits+1e-8).all(axis=1)
    points, regions = [p[inside]], [labels[inside]]
    near = t[~inside[t].all(axis=1)]
    # Remove triangles entirely outside the circumcircle on a common axis.
    if len(near):
        uv = p[near, :2]
        mid = uv.mean(axis=1)
        near = near[np.einsum("ijk,ik->ij", uv, mid).min(axis=1) <= (RADIUS+1e-7)*norm(mid, axis=1)]
    if len(near):
        edges = np.concatenate((near[:, :2], near[:, 1:], near[:, [2, 0]]))
        a, b = p[edges[:, 0]], p[edges[:, 1]]
        # Clip each edge against all lid half-spaces in parallel.
        distance = limits-a[:, :2] @ normals.T
        slope = (b[:, :2]-a[:, :2]) @ normals.T
        with np.errstate(divide="ignore", invalid="ignore"):
            cut = distance/slope
        lo = np.maximum(0, np.where(slope < 0, cut, -np.inf).max(axis=1))
        hi = np.minimum(1, np.where(slope > 0, cut, np.inf).min(axis=1))
        keep = (lo <= hi) & ~((slope == 0) & (distance < 0)).any(axis=1)
        for u in (lo, hi):
            points.append(a[keep]+u[keep, None]*(b[keep]-a[keep]))
            regions.append(labels[edges[keep, (u[keep] > .5).astype(int)]])

        uv = p[near, :2]
        i, j = np.where(((rim >= uv.min(axis=1)[:, None]) &
                         (rim <= uv.max(axis=1)[:, None])).all(axis=2))
        a, b, c = p[near[i]].transpose(1, 0, 2)
        def cross(u, v):
            return u[:, 0]*v[:, 1]-u[:, 1]*v[:, 0]
        d = rim[j]-a[:, :2]
        det = cross(b-a, c-a)
        with np.errstate(divide="ignore", invalid="ignore"):
            u, v = cross(d, c-a)/det, cross(b-a, d)/det
        w = np.column_stack((1-u-v, u, v))
        keep = (w >= 0).all(axis=1)
        points.append(np.einsum("ij,ijk->ik", w[keep], p[near[i[keep]]]))
        regions.append(labels[near[i[keep], w[keep].argmax(axis=1)]])

    q, r = np.concatenate(points), np.concatenate(regions)
    result = {}
    for region in np.unique(r):
        group = q[r == region]
        result[region] = group[group[:, 2].argmin()]
    return result


def contacts(p, t, labels, rim, frame, fail):
    minima = lid_minima(p, t, labels, rim)
    for region, q in minima.items():
        if q[2] < TOP-CONTACT-1e-7:
            fail("lid penetration", region=REGIONS[region], xyz=q, depthBU=TOP-q[2])
    result = {}
    for region in range(2, 6):
        name = REGIONS[region]
        q = minima.get(region)
        required = region != 2 or frame <= 31 or frame >= 165
        gap = q[2]-TOP if q is not None else None
        result[name] = dict(required=required, gapBU=gap, xyz=q)
        if required and (gap is None or gap > CONTACT+1e-7):
            if q is None:
                part = p[labels == region]
                q = part[part[:, 2].argmin()] if len(part) else None
            fail("missing support", region=name, xyz=q, gapBU=gap)
    return result


def collisions(p, t, body_count, labels, objects, stage, fail):
    ep, et, offsets, env, _ = stage
    tree = bvh(p, t)
    pairs = np.asarray(tree.overlap(tree), dtype=int).reshape(-1, 2)
    pairs = pairs[pairs[:, 0] < pairs[:, 1]]
    # Paired triangles sharing even one topological vertex are neighbours.
    pairs = pairs[~(t[pairs[:, 0], :, None] == t[pairs[:, 1], None, :]).any(axis=(1, 2))]
    self_count = np.count_nonzero(pairs[:, 1] < body_count)
    # Discard intentional intersections of facial attachments with other
    # details or the head, but keep every detail-vs-limb candidate.
    tags = labels[t[pairs[:, 0]]]
    pairs = pairs[(pairs[:, 1] < body_count) | ((tags >= 2) & (tags <= 5)).any(axis=1)]
    counts = Counter()
    examples = {}
    for i, j in pairs:
        a, b = set(labels[t[i]]), set(labels[t[j]])
        limbs = {2, 3, 4, 5}
        head_paw = (1 in a and bool(b & limbs)) or (1 in b and bool(a & limbs))
        kind = "head vs paw" if head_paw else "self intersection"
        key = kind, tuple(sorted(a)), tuple(sorted(b))
        counts[key] += 1
        examples.setdefault(key, (i, j))
    for key, (i, j) in examples.items():
        kind, a, b = key
        fail(kind, regions=[[REGIONS[k] for k in s] for s in (a, b)], pairs=counts[key],
             triangles=[i, j], xyz=intersection(p[t[i]], p[t[j]]), vertices=t[[i, j]])

    hits = np.asarray(tree.overlap(env), dtype=int).reshape(-1, 2)
    owners = np.searchsorted(offsets, hits[:, 1], side="right")-1
    total = 0
    for owner in np.unique(owners):
        name = objects[owner].name
        group = hits[owners == owner]
        if name == LID:
            # Exact clipped height above handles the top, including coplanar
            # contacts. Do not waive bevel crossings below the tolerance band.
            flat = (abs(ep[et[group[:, 1]], 2]-TOP) < EPS).all(axis=1)
            shallow = p[t[group[:, 0]], 2].min(axis=1) >= TOP-CONTACT-1e-7
            group = group[~flat & ~shallow]
        if len(group):
            total += len(group)
            i, j = group[0]
            fail("environment collision", mesh=name, pairs=len(group), triangle=i,
                 region=REGIONS[labels[t[i, 0]]], environmentTriangle=j-offsets[owner],
                 xyz=intersection(p[t[i]], ep[et[j]]), vertices=t[i])
    return dict(selfPairs=self_count,
                headPawPairs=sum(n for k, n in counts.items() if k[0] == "head vs paw"),
                environmentPairs=total)


def audit(report, fail):
    scene = bpy.context.scene
    clip = json.loads((ROOT/"build/skeleton/evaluated.json").read_text())
    names = [b["name"] for b in clip["bones"]]
    rig, body = scene.objects["Feline"], scene.objects[BODY]
    if [o for o in scene.objects if o.type == "ARMATURE"] != [rig]:
        fail("expected only Feline armature")
    if (scene.frame_start, scene.frame_end, scene.render.fps/scene.render.fps_base) != (1, 181, 30):
        fail("expected frames 1-181 at 30 Hz")
    if len(clip["frames"]) != 721 or clip["fps"] != 120:
        raise ValueError("Expected original 721 skeleton samples")
    if set(rig.data.bones.keys()) != set(names):
        fail("skeleton bone set changed")
    for name, spec in zip(names, clip["bones"]):
        parent = rig.data.bones[name].parent
        if (parent.name if parent else None) != (names[spec["parent"]] if spec["parent"] >= 0 else None):
            fail("bone parent changed", bone=name)
    report["rest"] = skeleton(rig, names, clip["rest"], fail, rest=True)
    meshes = [o for o in scene.objects if o.type == "MESH" and o != body]
    cat = [body]+[o for o in meshes if o.parent == rig]
    env = [o for o in meshes if o.parent != rig]
    # Read the original inventory only. Nothing is appended or linked.
    with bpy.data.libraries.load(str(ROOT/"Art/Noel.blend")) as (src, _):
        original = {n for n in src.objects if n not in ("Portrait", "Kitten Rig") and not n.startswith("Kitten / ")}
    missing = original-{o.name for o in env}
    if missing:
        fail("missing original environment", meshes=sorted(missing))
    hidden = [o.name for o in cat+env if o.hide_render or not o.visible_get()]
    if hidden:
        fail("hidden meshes", meshes=hidden)
    dynamic = False
    for o in env:
        if o.parent or o.name.startswith(("Kitten / ", "Tabby | ")) or any(m.type == "ARMATURE" for m in o.modifiers):
            fail("unexpected environment object", mesh=o.name)
        if o.animation_data or o.constraints or o.modifiers or o.data.shape_keys or o.data.animation_data:
            dynamic = True
    report["weights"] = {}
    for o in cat:
        mods = [m for m in o.modifiers if m.type == "ARMATURE"]
        if (o.parent != rig or len(mods) != 1 or mods[0].object != rig or
                not mods[0].show_viewport or not mods[0].show_render or not mods[0].use_vertex_groups):
            fail("invalid armature binding", mesh=o.name)
        if any(m.type == "SUBSURF" for m in o.modifiers):
            fail("unexpected subdivision", mesh=o.name)
        report["weights"][o.name] = weights(o, rig, fail)

    mesh = body.data
    attr = mesh.attributes["region"]
    if (attr.domain, attr.data_type) != ("POINT", "INT"):
        raise ValueError("Expected POINT INT region attribute")
    labels = read(attr.data, "value", 1).ravel()
    if set(labels) != set(range(len(REGIONS))):
        raise ValueError(f"Expected all seven body regions, found {np.unique(labels)}")
    p0, t0 = coords(mesh), triangles(mesh)
    loops = read(mesh.loops, "vertex_index", 1)
    edges = read(mesh.edges, "vertices", 2)
    length = norm(p0[edges[:, 0]]-p0[edges[:, 1]], axis=1)
    rest_volume = volume(p0, t0)
    # A closed, coherently wound triangulation uses every directed edge once
    # and has exactly one opposing edge, including internal diagonals.
    sides = np.concatenate((t0[:, :2], t0[:, 1:], t0[:, [2, 0]])).astype(np.int64)
    directed = np.sort(sides @ [len(p0), 1])
    if (np.any(np.diff(directed) == 0) or not np.array_equal(directed, np.sort(sides @ [1, len(p0)]))
            or len(np.unique(t0)) != len(p0) or len(edges) != len(mesh.loops)//2):
        fail("open or inconsistently wound body")
    if not np.isfinite(p0).all() or not rest_volume or length.min() == 0:
        raise ValueError("Invalid bind geometry, zero bind volume or zero-length bind edge")
    report["body"] = dict(vertices=len(p0), edges=len(edges), triangles=len(t0),
                          bindVolumeBU3=abs(rest_volume), regionVertices=np.bincount(labels))

    dg = bpy.context.evaluated_depsgraph_get()
    stage = None
    times = QUICK if report["quick"] else np.arange(721)/4+1
    for frame in times:
        report["frame"] = frame
        scene.frame_set(int(frame), subframe=frame % 1)
        if stage is None or dynamic:
            stage = environment(env, dg, report, fail)
        arm = rig.evaluated_get(dg)
        if not np.isfinite(arm.matrix_world).all():
            raise ValueError("Non-finite armature placement")
        sample = clip["frames"][int((frame-1)*4)]
        row = dict(frame=frame, pose=skeleton(arm, names, sample, fail))
        report["samples"].append(row)
        vertices, faces, start = [], [], 0
        for source in cat:
            obj = source.evaluated_get(dg)
            if not np.allclose(obj.matrix_world, arm.matrix_world, atol=EPS, rtol=0):
                fail("skin transform mismatch", mesh=obj.name, xyz=list(obj.matrix_world.translation))
            q = coords(obj.data)
            if not np.isfinite(q).all() or not np.isfinite(obj.matrix_world).all():
                raise ValueError(f"Non-finite evaluated coordinates: {source.name}")
            if source == body:
                local = q
                if not np.array_equal(loops, read(obj.data.loops, "vertex_index", 1)):
                    raise ValueError("Body face topology changed")
            vertices.append(world(q, obj.matrix_world))
            faces.append(triangles(obj.data)+start)
            start += len(q)
        body_t = faces[0]
        if len(vertices[0]) != len(p0) or len(body_t) != len(t0):
            raise ValueError("Body topology changed")
        p, t = np.concatenate(vertices), np.concatenate(faces)
        regions = np.pad(labels, (0, len(p)-len(labels)), constant_values=1)
        row["contacts"] = contacts(p, t, regions, stage[-1], frame, fail)
        row.update(collisions(p, t, len(body_t), regions, env, stage, fail))
        # Measure deformation in bind space, independently of stage placement.
        row["volumeRatio"] = volume(local, body_t)/rest_volume
        ratio = norm(local[edges[:, 0]]-local[edges[:, 1]], axis=1)/length
        p01, p99 = np.quantile(ratio, [.01, .99])
        row["edges"] = dict(p01=p01, p99=p99,
                            belowHalf=np.count_nonzero(ratio < .5), aboveDouble=np.count_nonzero(ratio > 2))
        for key, i in (("min", ratio.argmin()), ("max", ratio.argmax())):
            row["edges"][key] = dict(ratio=ratio[i], vertices=edges[i], xyz=p[edges[i]].mean(axis=0))
        if row["volumeRatio"] <= 0 or ratio.min() <= EPS:
            fail("collapsed or inverted skin", volumeRatio=row["volumeRatio"], **row["edges"]["min"])
        if frame == 1:
            first = p.copy()
            report["placement"] = np.array(arm.matrix_world)
        if frame == 181:
            drift = norm(p-first, axis=1)
            report["loopErrorBU"] = drift.max()
            if drift.max() > EPS:
                fail("mesh loop mismatch", vertex=drift.argmax(), xyz=p[drift.argmax()], driftBU=drift.max())
    report.pop("frame")


def main():
    args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    report = dict(quick="quick" in args, contactToleranceBU=CONTACT, samples=[], errors=[])
    report["sha256"] = hashlib.sha256(Path(bpy.data.filepath).read_bytes()).hexdigest()

    def fail(kind, **details):
        report["errors"].append(dict(frame=report.get("frame"), kind=kind, **details))

    scene = bpy.context.scene
    old = scene.frame_current, scene.frame_subframe
    try:
        audit(report, fail)
    except Exception:
        fail("audit exception", traceback=traceback.format_exc())
        traceback.print_exc()
    finally:
        scene.frame_set(old[0], subframe=old[1])
        report["ok"] = not report["errors"]
        rows = [s for s in report["samples"] if "edges" in s]
        summary = dict(samples=len(rows), errors=Counter(e["kind"] for e in report["errors"]))
        if rows:
            ratios = [s["volumeRatio"] for s in rows]
            summary.update(volumeRange=[min(ratios), max(ratios)],
                           edgeRange=[min(s["edges"]["min"]["ratio"] for s in rows),
                                      max(s["edges"]["max"]["ratio"] for s in rows)],
                           maxPoseErrorBU=max(s["pose"]["endpointBU"] for s in rows))
            summary["contacts"] = {}
            for name in REGIONS[2:6]:
                required = [(s["frame"], s["contacts"][name]["gapBU"]) for s in rows
                            if s["contacts"][name]["required"]]
                gaps = [(f, abs(g)) for f, g in required if g is not None]
                summary["contacts"][name] = dict(required=len(required), outside=len(required)-len(gaps),
                                                  worstFrameAndAbsGapBU=max(gaps, key=lambda x: x[1], default=None))
        report["summary"] = summary
        def convert(x):
            return x.tolist() if isinstance(x, (np.ndarray, np.generic)) else str(x)
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(report, default=convert, allow_nan=False)+"\n")
        print("Skin audit:", OUT, json.dumps(summary, default=convert))
        for error in report["errors"][:10]:
            print(json.dumps(error, default=convert))
    if not report["ok"]:
        raise RuntimeError(f"Skin audit failed; see {OUT}")


if __name__ == "__main__":
    main()
