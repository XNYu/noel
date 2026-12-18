"""blender -b FILE --python-exit-code 1 -P Tools/RhythmAudit.py -- body|fiber quick|full

Run in fresh processes: body unlinks Velvet in memory, fiber needs the groom.
Flow itself is accepted for quick diagnostics only, under build/rhythm/smoke.
"""
from collections import Counter
import json
from pathlib import Path
import sys
import traceback
from types import SimpleNamespace
from unittest.mock import patch

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import FlowRender
import RefinedAudit as audit
import RefinedFiber as fiber
import SkinAudit as skin
import SkinInside
import SkinProof
from RhythmSource import resolve


OUT = skin.ROOT / "build/rhythm"
FLOW = resolve("Art/Noel-Flow.blend")
QUICK = [1, 21, 25, 29, 34, 39, 44, 49, 53, 58, 63, 68, 74, 81,
         89, 96, 102, 109, 116, 124, 131, 137, 142, 146, 149, 157, 168, 181]
CAT = (skin.BODY, audit.DETAIL)


def write(path, data):
    try:
        text = json.dumps(data, default=lambda v: v.tolist(), allow_nan=False, indent=2)
    except (AttributeError, TypeError, ValueError):
        status = data.get("metrics", data)
        status["ok"] = False
        status.setdefault("errors", []).append(dict(kind="invalid measurement", traceback=traceback.format_exc()))
        text = json.dumps(data, default=str, allow_nan=True, indent=2)
        text = json.dumps(json.loads(text, parse_constant=lambda _: None), indent=2)
    path.write_text(text + "\n")


def incumbent(scene, smoke):
    """Link only a reference scene. Neither its action nor its key curves are targets."""
    if smoke:
        source = scene
    else:
        with bpy.data.libraries.load(str(FLOW), link=True) as (src, dst):
            dst.scenes = list(src.scenes)
        source, = dst.scenes
    names = set(scene.objects.keys())
    assert names == set(source.objects.keys()), names.symmetric_difference(source.objects.keys())
    rig, old = scene.objects["Feline"], source.objects["Feline"]
    assert not rig.parent and not rig.constraints and not rig.data.animation_data
    assert len(rig.data.bones) == 37 and rig.data.bones.keys() == old.data.bones.keys()
    for b in rig.data.bones:
        ref = old.data.bones[b.name]
        assert (b.parent.name if b.parent else None) == (ref.parent.name if ref.parent else None), b.name
        assert (b.use_connect, b.use_deform, b.inherit_scale) == (
            ref.use_connect, ref.use_deform, ref.inherit_scale), b.name
        assert np.array_equal(b.matrix_local, ref.matrix_local), b.name
        assert np.array_equal(b.tail_local, ref.tail_local), b.name
    coat = scene.objects[audit.VELVET]
    assert coat.parent == rig and coat.type == "MESH" and not coat.animation_data
    meshes = {}
    for name in CAT:
        obj, ref = scene.objects[name], source.objects[name]
        meshes[name] = audit.compare_mesh(obj, ref)  # exact bind, topology and sparse weights
        assert obj.parent == rig and not obj.data.animation_data, name
        assert obj.modifiers[0].show_viewport and obj.modifiers[0].show_render, name
    assert not scene.objects[audit.DETAIL].data.shape_keys
    body, ref = scene.objects[skin.BODY], source.objects[skin.BODY]
    for side in (".L", ".R"):
        assert list(body["ring"+side]) == list(ref["ring"+side]), side
    assert np.array_equal(skin.read(body.data.attributes["region"].data, "value", 1),
                          skin.read(ref.data.attributes["region"].data, "value", 1))
    assert np.array_equal(skin.read(body.data.shape_keys.reference_key.data, "co", 3, np.float32),
                          skin.read(ref.data.shape_keys.reference_key.data, "co", 3, np.float32)), "Basis"
    count = 0
    for ref in source.objects:
        if ref.type != "MESH" or ref.parent == old:
            continue
        obj = scene.objects[ref.name]
        assert not (obj.parent or obj.modifiers or obj.constraints or obj.animation_data
                    or obj.data.shape_keys or obj.data.animation_data), obj.name
        assert obj.get("joint") == ref.get("joint"), obj.name
        assert np.array_equal(obj.matrix_world, ref.matrix_basis), obj.name
        assert np.array_equal(skin.coords(obj.data), skin.coords(ref.data)), obj.name
        assert np.array_equal(skin.triangles(obj.data), skin.triangles(ref.data)), obj.name
        assert obj.material_slots.keys() == ref.material_slots.keys(), obj.name
        assert np.array_equal(skin.read(obj.data.polygons, "material_index", 1),
                              skin.read(ref.data.polygons, "material_index", 1)), obj.name
        count += 1
    assert count == 1060, count
    return dict(source=str(FLOW), sha256=audit.digest(FLOW), objects=len(names), bones=37,
                meshes=meshes, placement=np.array(old.matrix_basis), unchangedEnvironmentGeometry=count)


def supports(p, faces, labels, rim, probes, anchors, frame, fail):
    minima = skin.lid_minima(p, faces, labels, rim)
    for i, q in minima.items():
        if q[2] < skin.TOP - skin.CONTACT - 1e-7:
            fail("lid penetration", region=skin.REGIONS[i], xyz=q, depthBU=skin.TOP-q[2])
    contacts = {}
    for i, ids in probes.items():
        name = skin.REGIONS[i]
        q = minima.get(i)
        required = i != 2 or frame <= 22 or frame >= 149
        gap = None if q is None else q[2]-skin.TOP
        contacts[name] = dict(required=required, gapBU=gap, xyz=q)
        if not required:
            continue
        if gap is None or gap > skin.CONTACT + 1e-7:
            fail("missing support", region=name, xyz=q, gapBU=gap)
        # Track the same material point across both planted intervals.
        if frame == 1:
            v = int(ids[p[ids, 2].argmin()])
            anchors[name] = dict(vertex=v, initialXYZ=p[v].copy(), samples=0)
        row = anchors[name]
        row["samples"] += 1
        q = p[row["vertex"]]
        for key, value in (("driftBU", skin.norm(q-row["initialXYZ"])),
                           ("absGapBU", abs(q[2]-skin.TOP)), ("radiusBU", skin.norm(q[:2]))):
            if key not in row or value > row[key]["max"]:
                row[key] = dict(max=value, frame=frame, xyz=q.copy())
    return contacts


def surface(scene, frames, report, proof, placement):
    def fail(kind, **details):
        report["errors"].append(dict(kind=kind, frame=frame, **details))

    frame = None
    rig = scene.objects["Feline"]
    body, smile = cat = [scene.objects[n] for n in CAT]
    env = [o for o in scene.objects if o.type == "MESH" and o not in cat]
    hidden = [o.name for o in cat+env if o.hide_render or not o.visible_get()]
    if hidden:
        fail("hidden meshes", meshes=hidden)
    if (scene.frame_start, scene.frame_end, scene.render.fps/scene.render.fps_base) != (1, 181, 30):
        fail("expected frames 1-181 at 30 Hz")
    SkinProof.connectivity(body.data)
    proof["components"] = 1
    report["weights"] = {o.name: skin.weights(o, rig, fail) for o in cat}
    graph = bpy.context.evaluated_depsgraph_get()
    stage = skin.environment(env, graph, report, fail)
    gift = SkinProof.combine([o for o in env if o.name.startswith("Presents / ")
                              and o.get("joint") in (26, 40)])
    labels = skin.read(body.data.attributes["region"].data, "value", 1).ravel()
    regions = np.pad(labels, (0, len(smile.data.vertices)), constant_values=1)
    probes = {i: np.flatnonzero(labels == i) for i in range(2, 6)}
    for i, side in ((2, ".L"), (3, ".R")):
        start, _, width = body["ring"+side]
        probes[i] = probes[i][probes[i] >= start+21*width]
    bind = skin.coords(body.data)
    edges = skin.read(body.data.edges, "vertices", 2)
    lengths = skin.norm(bind[edges[:, 0]]-bind[edges[:, 1]], axis=1)
    volume = skin.volume(bind, skin.triangles(body.data))
    report["body"] = dict(vertices=len(bind), edges=len(edges), bindVolumeBU3=abs(volume))
    scale = np.array(rig.matrix_world.to_scale())
    assert scale.min() > 0 and np.ptp(scale) < 1e-6, scale
    rest = {b.name: b.length*float(scale[0]) for b in rig.data.bones}
    proof["worstWorldBoneLength"] = dict(errorPct=-1)
    anchors = proof["fixedContactVertices"] = {}
    distances = proof["distalVertexToSurface"] = {}
    for frame in frames:
        scene.frame_set(int(frame), subframe=frame % 1)
        arm = rig.evaluated_get(graph)
        m = arm.matrix_world
        if not np.allclose(m, placement, atol=skin.EPS, rtol=0):
            fail("armature placement")
        bones = arm.pose.bones
        matrices = np.array([m @ b.matrix for b in bones])
        if not np.isfinite(matrices).all():
            raise ValueError(f"non-finite pose at {frame}")
        for b in bones:
            pct = 100*abs((m @ b.tail - m @ b.head).length/rest[b.name]-1)
            if pct > proof["worstWorldBoneLength"]["errorPct"]:
                proof["worstWorldBoneLength"] = dict(errorPct=pct, bone=b.name, frame=frame)
        toe = np.array(m @ bones["Toe.L"].tail)
        if frame == 1 or toe[2]-skin.TOP < proof["lowestToe"]["heightBU"]:
            proof["lowestToe"] = dict(frame=frame, heightBU=toe[2]-skin.TOP, xyz=toe)
        vertices, triangles = [], []
        for obj in cat:
            evaluated = obj.evaluated_get(graph)
            if not np.allclose(evaluated.matrix_world, m, atol=skin.EPS, rtol=0):
                fail("skin transform mismatch", mesh=obj.name)
            q = skin.coords(evaluated.data)
            if len(q) != len(obj.data.vertices) or not np.isfinite(q).all():
                raise ValueError(f"invalid evaluated {obj.name} at {frame}")
            if obj == body:
                local = q
            vertices.append(skin.world(q, evaluated.matrix_world))
            triangles.append(skin.triangles(evaluated.data) + (0 if obj == body else len(bind)))
        p, t = np.concatenate(vertices), np.concatenate(triangles)
        row = dict(frame=frame, contacts=supports(p, t, regions, stage[-1], probes, anchors, frame, fail))
        row.update(skin.collisions(p, t, len(triangles[0]), regions, env, stage, fail))
        ratio = skin.norm(local[edges[:, 0]]-local[edges[:, 1]], axis=1)/lengths
        row.update(volumeRatio=skin.volume(local, triangles[0])/volume, edgeRange=[ratio.min(), ratio.max()])
        if row["volumeRatio"] <= 0 or ratio.min() <= skin.EPS:
            fail("collapsed or inverted skin")
        report["samples"].append(row)
        paw = p[probes[2]]
        tip = paw[paw[:, 2].argmin()]
        height = tip[2]-skin.TOP
        distance = min(gift.find_nearest(v)[3] for v in paw)
        row.update(pawHeightBU=height, toGift26=distance)
        if frame == 1 or height < proof["lowestPaw"]["heightBU"]:
            proof["lowestPaw"] = dict(frame=frame, heightBU=height, xyz=tip.copy(), toGift26=distance)
        if frame == 1 or distance < proof["closestGift26"]["distanceBU"]:
            proof["closestGift26"] = dict(frame=frame, distanceBU=distance)
        if frame in QUICK:
            head = skin.bvh(p, triangles[0][(labels[triangles[0]] == 1).all(axis=1)])
            distances[frame] = dict(toGift26=distance, pawHeightBU=height)
            for i in (2, 3):
                distances[frame][skin.REGIONS[i]+" to head"] = min(
                    head.find_nearest(v)[3] for v in p[probes[i]])
        if frame == 1:
            first, pose = p, matrices
    report["loopErrorBU"] = skin.norm(p-first, axis=1).max()
    proof["boneLoopMatrixError"] = abs(matrices-pose).max()
    if max(report["loopErrorBU"], proof["boneLoopMatrixError"]) > skin.EPS:
        fail("loop mismatch")
    proof["samples"] = len(report["samples"])
    for name, row in anchors.items():
        for key, limit in (("driftBU", skin.CONTACT), ("absGapBU", skin.CONTACT),
                           ("radiusBU", skin.RADIUS*np.cos(np.pi/112))):
            if row[key]["max"] > limit:
                report["errors"].append(dict(kind="support "+key, region=name, vertex=row["vertex"],
                                             limit=limit, **row[key]))
    if proof["worstWorldBoneLength"]["errorPct"] >= 1:
        report["errors"].append(dict(kind="world bone length", **proof["worstWorldBoneLength"]))
    low = proof["lowestPaw"]
    if low["heightBU"] >= -.3 or low["toGift26"] >= distances[1]["toGift26"]:
        report["errors"].append(dict(kind="lost dip toward gift", **low))


def summarize(report, inside):
    rows = report["samples"]
    result = dict(samples=len(rows), errors=Counter(e["kind"] for e in report["errors"]))
    if rows:
        result["volumeRange"] = [f(r["volumeRatio"] for r in rows) for f in (min, max)]
        result["edgeRange"] = [min(r["edgeRange"][0] for r in rows), max(r["edgeRange"][1] for r in rows)]
        for key in ("selfPairs", "headPawPairs", "environmentPairs"):
            worst = max(rows, key=lambda r: r[key])
            result[key] = dict(total=sum(r[key] for r in rows), max=worst[key],
                               worstFrame=worst["frame"] if worst[key] else None)
        result["contacts"] = {}
        for name in skin.REGIONS[2:6]:
            required = [(r["frame"], r["contacts"][name]["gapBU"]) for r in rows
                        if r["contacts"][name]["required"]]
            gaps = [(f, abs(g)) for f, g in required if g is not None]
            result["contacts"][name] = dict(required=len(required), outside=len(required)-len(gaps),
                                             worstFrameAndAbsGapBU=max(gaps, key=lambda x: x[1], default=None))
    depths = inside.get("minDepthLocalBU_frame_fraction")
    if depths:
        bone, (d, frame, fraction) = min(depths.items(), key=lambda x: x[1][0])
        result["thinnestCover"] = dict(bone=bone, frame=frame, fraction=fraction, worldBU=d*inside["worldScale"])
    return result


def body(path, out, quick, smoke):
    scene = bpy.context.scene
    frames = QUICK if quick else audit.FULL
    checks, detail, cover = [out / (name+".json") for name in ("checks", "audit", "inside")]
    meta = dict(source=str(path), sha256=audit.digest(path), quick=quick, contactToleranceBU=skin.CONTACT)
    errors, proof = [], {}
    result = dict(**meta, baseline=smoke, errors=errors, proof=proof, excluded=[])
    report = dict(**meta, samples=[], errors=[])
    for target in (checks, detail, cover):
        write(target, dict(**meta, ok=False, status="in progress"))
    try:
        scene.frame_set(1)
        placement = np.array(scene.objects["Feline"].matrix_world)
        try:
            ref = result["incumbent"] = incumbent(scene, smoke)
            placement = ref["placement"]
            proof["unchangedEnvironmentGeometry"] = ref["unchangedEnvironmentGeometry"]
        except Exception:
            errors.append(dict(kind="Flow comparison", traceback=traceback.format_exc()))
        coat = scene.objects.get(audit.VELVET)
        if coat:
            for collection in list(coat.users_collection):
                collection.objects.unlink(coat)
            bpy.context.view_layer.update()
            result["excluded"].append(audit.VELVET)
        try:
            surface(scene, frames, report, proof, placement)
        except Exception:
            report["errors"].append(dict(kind="surface exception", frame=scene.frame_current_final,
                                         traceback=traceback.format_exc()))
        if [r["frame"] for r in report["samples"]] != frames:
            report["errors"].append(dict(kind="incomplete surface samples"))
        # SkinInside's quick list is hard-coded. Supply quarter-frame indices to
        # its full loop instead, scoped to this module's private NumPy alias.
        if quick:
            local = SimpleNamespace(**vars(np))
            local.arange = lambda n: (np.array(QUICK)-1)*4 if n == 721 else np.arange(n)
            with patch.object(SkinInside, "np", local), patch.object(sys, "argv", [__file__, "--", "full"]):
                inside = audit.legacy(SkinInside, cover, errors)
        else:
            inside = audit.legacy(SkinInside, cover, errors)
        result["insideSamples"] = inside.get("samples")
        if (not inside.get("ok") or inside.get("sha256") != meta["sha256"]
                or inside.get("samples") != len(frames) or inside.get("bones") != 37
                or any(v[0] <= 0 for v in inside["minDepthLocalBU_frame_fraction"].values())
                or any(v[0] <= 0 for v in inside["bandVolumeRatio"].values())):
            errors.append(dict(kind="containment", examples=inside.get("errors", [])[:10]))
        result["summary"] = report["summary"] = summarize(report, inside)
    except Exception:
        errors.append(dict(kind="audit exception", traceback=traceback.format_exc()))
    finally:
        report["ok"] = not report["errors"] and len(report["samples"]) == len(frames)
        write(detail, report)
        if not report["ok"]:
            errors.append(dict(kind="surface", examples=report["errors"][:10]))
        if json.loads(cover.read_text()).get("status") == "in progress":
            write(cover, dict(**meta, ok=False, errors=errors))
        result["ok"] = not errors
        write(checks, result)
        print("Rhythm body:", checks, "ok:", result["ok"], flush=True)
    if errors:
        raise RuntimeError(f"Rhythm body failed; see {checks}")


def ribbons(path, out, quick):
    # RefinedFiber also hard-codes the old quick poses. Override only its
    # integer playback range, staging quick output away from any full report.
    folder = out / "audit-quick" if quick else out
    folder.mkdir(exist_ok=True)
    staged = folder / "fiber.json"
    target = out / "fiber-quick.json" if quick else staged
    pending = dict(metrics=dict(ok=False, status="in progress", sha256=audit.digest(path)), rows=[])
    write(target, pending)
    if quick:
        write(staged, pending)
    frames = QUICK if quick else list(range(1, 182))
    try:
        with patch.multiple(fiber, OUT=folder, camera=FlowRender.camera):
            if quick:
                def playback(*args):
                    return QUICK if args == (1, 182) else range(*args)
                with patch.object(fiber, "range", playback, create=True):
                    fiber.main(False)
            else:
                fiber.main(False)
        assert [r["frame"] for r in json.loads(staged.read_text())["rows"]] == frames
    except Exception:
        data = json.loads(staged.read_text())
        data["metrics"].pop("status", None)
        data["metrics"].update(ok=False, traceback=traceback.format_exc())
        write(staged, data)
        raise
    finally:
        if quick:
            staged.replace(target)
        print("Rhythm fiber:", target, flush=True)


def main():
    args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    if len(args) != 2 or args[0] not in ("body", "fiber") or args[1] not in ("quick", "full"):
        raise ValueError("Expected -- body|fiber quick|full")
    path = Path(bpy.data.filepath).resolve()
    quick = args[1] == "quick"
    smoke = path == FLOW and quick
    if not smoke and path not in (OUT / "Rhythm.blend", skin.ROOT / "Art/Noel-Rhythm.blend"):
        raise ValueError("Expected build/rhythm/Rhythm.blend or Art/Noel-Rhythm.blend")
    out = OUT / "smoke" if smoke else OUT
    out.mkdir(parents=True, exist_ok=True)
    if args[0] == "body":
        folder = out / ("audit-"+args[1])
        folder.mkdir(exist_ok=True)
        body(path, folder, quick, smoke)
    else:
        ribbons(path, out, quick)


if __name__ == "__main__":
    main()
