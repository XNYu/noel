"""Read-only V3 study audit: blender -b FILE --python-exit-code 1 -P ... -- quick|full.

Writes build/refined/audit-{quick,full}/{audit,inside,checks}.json. The only
permitted incumbent run is quick, under build/refined/baseline instead.
"""
import hashlib
import json
from pathlib import Path
import sys
import traceback

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import SkinAudit as skin
import SkinInside
import SkinProof


BUILD = skin.ROOT / "build/refined"
SKIN = skin.ROOT / "Art/Noel-Skin.blend"
FINAL = skin.ROOT / "Art/Noel-Refined.blend"
VELVET = "Tabby | Velvet"
DETAIL = "Tabby | smile"
FULL = [1 + i/4 for i in range(721)]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def curves(action):
    return {(c.data_path, c.array_index):
            (c.mute, len(c.modifiers), [(tuple(k.co), k.interpolation) for k in c.keyframe_points])
            for layer in action.layers for strip in layer.strips
            for bag in strip.channelbags for c in bag.fcurves}


def compare_mesh(obj, old):
    a, b = obj.data, old.data
    assert np.array_equal(skin.coords(a), skin.coords(b)), obj.name + " bind coordinates"
    for field, prop, width in (("edges", "vertices", 2), ("loops", "vertex_index", 1),
                               ("polygons", "loop_start", 1)):
        assert np.array_equal(skin.read(getattr(a, field), prop, width),
                              skin.read(getattr(b, field), prop, width)), (obj.name, field, prop)
    if obj.name == DETAIL:
        assert np.array_equal(skin.read(a.polygons, "material_index", 1),
                              skin.read(b.polygons, "material_index", 1)), "detail material slots"
    assert obj.vertex_groups.keys() == old.vertex_groups.keys(), obj.name + " vertex groups"
    for v, w in zip(a.vertices, b.vertices):
        assert [(g.group, g.weight) for g in v.groups] == [
            (g.group, g.weight) for g in w.groups], (obj.name, "weights", v.index)
    mod, = obj.modifiers
    assert mod.type == "ARMATURE" and mod.object == obj.parent and mod.use_deform_preserve_volume
    assert not mod.use_bone_envelopes and not mod.vertex_group and mod.use_vertex_groups
    assert obj.parent_type == "OBJECT" and not obj.constraints and not obj.animation_data
    return dict(vertices=len(a.vertices), groups=len(obj.vertex_groups), polygons=len(a.polygons))


def compare_incumbent(scene, baseline):
    # Keep reference objects out of the active scene and its evaluated BVHs.
    if baseline:
        source = scene
    else:
        with bpy.data.libraries.load(str(SKIN), link=True) as (src, dst):
            dst.scenes = list(src.scenes)
        source, = dst.scenes
    names = set(scene.objects.keys())
    expected = set(source.objects.keys())
    assert names == expected, dict(extra=sorted(names-expected), missing=sorted(expected-names))
    rig, old = scene.objects["Feline"], source.objects["Feline"]
    assert not rig.parent and not rig.constraints and not rig.data.animation_data
    assert rig.data.bones.keys() == old.data.bones.keys()
    for b in rig.data.bones:
        ref = old.data.bones[b.name]
        assert b.use_deform == ref.use_deform and np.array_equal(b.matrix_local, ref.matrix_local), b.name
    action = rig.animation_data.action
    assert action.name == old.animation_data.action.name
    assert curves(action) == curves(old.animation_data.action), "Feline action changed"
    assert all(c.driver.is_valid for c in rig.animation_data.drivers)
    assert len(rig.animation_data.drivers) == len(old.animation_data.drivers)
    body, ref = scene.objects[skin.BODY], source.objects[skin.BODY]
    meshes = {n: compare_mesh(scene.objects[n], source.objects[n]) for n in (skin.BODY, DETAIL)}
    assert not scene.objects[DETAIL].data.shape_keys
    for side in (".L", ".R"):
        assert list(body["ring"+side]) == list(ref["ring"+side]), side
    assert np.array_equal(skin.read(body.data.attributes["region"].data, "value", 1),
                          skin.read(ref.data.attributes["region"].data, "value", 1))
    keys, before = body.data.shape_keys, ref.data.shape_keys
    assert keys.use_relative and keys.reference_key.name == before.reference_key.name
    current = curves(keys.animation_data.action)
    for path, values in curves(before.animation_data.action).items():
        assert current.get(path) == values, ("incumbent key animation", path)
    for original in before.key_blocks:
        key = keys.key_blocks[original.name]
        assert key.relative_key.name == original.relative_key.name and not key.mute, key.name
        assert np.array_equal(skin.read(key.data, "co", 3, np.float32),
                              skin.read(original.data, "co", 3, np.float32)), key.name
    added = sorted(set(keys.key_blocks.keys()) - set(before.key_blocks.keys()))
    assert baseline or added, "No added relative shape keys"
    for name in added:
        key = keys.key_blocks[name]
        assert np.isfinite(skin.read(key.data, "co", 3, np.float32)).all(), name
    return dict(sha256=digest(SKIN), objects=len(names), action=action.name,
                bones=len(rig.data.bones), meshes=meshes, originalKeys=len(before.key_blocks)-1,
                addedKeys=added, placement=np.array(old.matrix_basis).tolist())


def placement(scene, frames, reference, errors):
    """SkinProof helpers plus per-frame world placement and a fixed sole drift limit.

    SkinProof.main hardcodes build/skin and 721 frames; do not invoke it.
    """
    body, rig = scene.objects[skin.BODY], scene.objects["Feline"]
    env = SkinProof.stage(scene, rig)
    SkinProof.connectivity(body.data)
    gift = SkinProof.combine([o for o in env.values() if o.name.startswith("Presents / ")
                              and o.get("joint") in (26, 40)])
    scale = np.asarray(rig.matrix_world.to_scale())
    assert scale.min() > 0 and np.ptp(scale) < 1e-6
    lengths = {b.name: b.length*float(scale[0]) for b in rig.data.bones}
    labels = skin.read(body.data.attributes["region"].data, "value", 1).ravel()
    probes = {}
    for i in range(2, 6):
        ids = np.flatnonzero(labels == i)
        if i < 4:
            start, _, count = body["ring"+(".L" if i == 2 else ".R")]
            ids = ids[ids >= start + 21*count]
        probes[i] = ids
    graph = bpy.context.evaluated_depsgraph_get()
    anchors, distances = {}, {}
    worst = dict(errorPct=-1)
    lowest = dict(heightBU=float("inf"))
    for frame in frames:
        scene.frame_set(int(frame), subframe=frame % 1)
        arm = rig.evaluated_get(graph)
        m = arm.matrix_world
        if not np.allclose(m, reference["placement"], atol=skin.EPS, rtol=0):
            errors.append(dict(kind="armature placement", frame=frame))
        for bone in arm.pose.bones:
            pct = 100*abs((m@bone.tail - m@bone.head).length / lengths[bone.name] - 1)
            if pct > worst["errorPct"]:
                worst = dict(errorPct=pct, bone=bone.name, frame=frame)
        obj = body.evaluated_get(graph)
        p = skin.world(skin.coords(obj.data), obj.matrix_world)
        for i, ids in probes.items():
            if i == 2 and 31 < frame < 165:
                continue
            name = skin.REGIONS[i]
            if frame == 1:
                v = int(ids[p[ids, 2].argmin()])
                anchors[name] = dict(vertex=v, initialXYZ=p[v].tolist(), samples=0)
            row = anchors[name]
            row["samples"] += 1
            q = p[row["vertex"]]
            for field, value in (("driftBU", skin.norm(q-row["initialXYZ"])),
                                 ("absGapBU", abs(q[2]-skin.TOP)), ("radiusBU", skin.norm(q[:2]))):
                if field not in row or value > row[field]["max"]:
                    row[field] = dict(max=value, frame=frame, xyz=q.tolist())
        paw = p[probes[2]]
        q = paw[paw[:, 2].argmin()]
        if q[2]-skin.TOP < lowest["heightBU"]:
            lowest = dict(heightBU=q[2]-skin.TOP, frame=frame, xyz=q.tolist())
        if frame in (1, 30, 49, 75, 101, 127, 146, 165, 181):
            faces = skin.triangles(obj.data)
            head = skin.bvh(p, faces[(labels[faces] == 1).all(axis=1)])
            row = {"toGift26": min(gift.find_nearest(q)[3] for q in paw)}
            for i in (2, 3):
                row[skin.REGIONS[i]+" to head"] = min(head.find_nearest(q)[3] for q in p[probes[i]])
            distances[int(frame)] = row
    # A fixed material point must stay on the flat, not just near another
    # vertex that takes over as the minimum. Use the polygon's inscribed disk.
    for name, row in anchors.items():
        for field, limit in (("driftBU", skin.CONTACT), ("absGapBU", skin.CONTACT),
                             ("radiusBU", skin.RADIUS*np.cos(np.pi/112))):
            if row[field]["max"] > limit:
                errors.append(dict(kind="support "+field, region=name, vertex=row["vertex"],
                                   limit=limit, **row[field]))
    if worst["errorPct"] >= 1:
        errors.append(dict(kind="world bone length", **worst))
    if lowest["heightBU"] >= -.3 or distances[101]["toGift26"] >= distances[1]["toGift26"]:
        errors.append(dict(kind="lost dip toward gift", region="Paw.L", **lowest))
    return dict(samples=len(frames), unchangedEnvironmentGeometry=len(env), components=1,
                fixedContactVertices=anchors, worstWorldBoneLength=worst, lowestPaw=lowest,
                distalVertexToSurface=distances)


def legacy(module, path, errors):
    """Redirect only the audit module's output constant, never file APIs."""
    previous = module.OUT
    try:
        module.OUT = path
        module.main()
    except Exception:
        errors.append(dict(kind=module.__name__, traceback=traceback.format_exc()))
    finally:
        module.OUT = previous
    return json.loads(path.read_text()) if path.exists() else {}


def summarize(audit, inside, scene):
    result = audit.get("summary", {})
    rows = [s for s in audit.get("samples", []) if "edges" in s]
    if rows:
        labels = skin.read(scene.objects[skin.BODY].data.attributes["region"].data, "value", 1).ravel()
        for key, choose in (("min", min), ("max", max)):
            row = choose(rows, key=lambda r: r["edges"][key]["ratio"])
            edge = row["edges"][key]
            result[key+"Edge"] = dict(frame=row["frame"], **edge,
                                      regions=[skin.REGIONS[labels[i]] for i in edge["vertices"]])
        for key in ("selfPairs", "headPawPairs", "environmentPairs"):
            row = max(rows, key=lambda r: r[key])
            result[key] = dict(total=sum(r[key] for r in rows), max=row[key],
                               worstFrame=row["frame"] if row[key] else None)
        result["worstPose"] = max((dict(frame=r["frame"], **r["pose"]) for r in rows),
                                  key=lambda r: r["endpointBU"])
    for kind in ("head vs paw", "self intersection", "environment collision", "lid penetration"):
        matches = [e for e in audit.get("errors", []) if e["kind"] == kind]
        if matches:
            result.setdefault("worstByKind", {})[kind] = max(
                matches, key=lambda e: e.get("pairs", e.get("depthBU")))
    depths = inside.get("minDepthLocalBU_frame_fraction")
    if depths:
        bone, (d, frame, t) = min(depths.items(), key=lambda item: item[1][0])
        result["thinnestCover"] = dict(bone=bone, frame=frame, fraction=t, worldBU=d*inside["worldScale"])
    return result


def main():
    args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    path = Path(bpy.data.filepath).resolve()
    groomed = path in (BUILD/"Velvet.blend", FINAL)
    if args not in (["quick"], ["full"]) or not (groomed or path in (SKIN, BUILD/"Shape.blend")):
        raise ValueError("Expected Shape.blend or Noel-Refined.blend and -- quick|full")
    baseline = path == SKIN
    quick = args == ["quick"]
    if baseline and not quick:
        raise ValueError("Incumbent is quick-only")
    frames = list(skin.QUICK) if quick else FULL
    out = BUILD / ("baseline" if baseline else "audit-"+args[0])
    out.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    start = scene.frame_current, scene.frame_subframe
    errors = []
    report = dict(source=str(path), sha256=digest(path), quick=quick, baseline=baseline,
                  contactToleranceBU=skin.CONTACT, errors=errors)
    try:
        velvet = scene.objects.get(VELVET)
        if (velvet is not None) != groomed:
            errors.append(dict(kind="unexpected Velvet inventory", present=velvet is not None))
        if velvet is not None:
            for collection in list(velvet.users_collection):
                collection.objects.unlink(velvet)
            bpy.context.view_layer.update()
        report["excluded"] = [VELVET] if velvet is not None else []
        scene.frame_set(1)
        report["incumbent"] = compare_incumbent(scene, baseline)
        audit = legacy(skin, out/"audit.json", errors)
        inside = legacy(SkinInside, out/"inside.json", errors)
        report["summary"] = summarize(audit, inside, scene)
        report["insideSamples"] = inside.get("samples")
        for name, data in (("audit", audit), ("inside", inside)):
            if not data.get("ok") or data.get("sha256") != report["sha256"]:
                errors.append(dict(kind=name+" failed", examples=data.get("errors", [])[:10]))
        if [s["frame"] for s in audit.get("samples", [])] != frames or audit.get("quick") != quick:
            errors.append(dict(kind="incomplete pose/collision samples"))
        if inside.get("samples") != (14 if quick else 721) or inside.get("bones") != 37:
            errors.append(dict(kind="incomplete containment samples"))
        if inside and (any(v[0] <= 0 for v in inside["minDepthLocalBU_frame_fraction"].values())
                       or any(v[0] <= 0 for v in inside["bandVolumeRatio"].values())):
            errors.append(dict(kind="nonpositive cover or band volume"))
        report["proof"] = placement(scene, frames, report["incumbent"], errors)
    except Exception:
        errors.append(dict(kind="audit exception", traceback=traceback.format_exc()))
        traceback.print_exc()
    finally:
        scene.frame_set(start[0], subframe=start[1])
        report["ok"] = not errors
        result = out / "checks.json"
        result.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")
        print("Refined audit:", result, "ok:", report["ok"], "errors:", errors[:5])
    if errors:
        raise RuntimeError("Refined audit failed; see "+str(result))


if __name__ == "__main__":
    main()
