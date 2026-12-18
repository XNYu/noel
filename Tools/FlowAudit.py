"""blender -b FILE --python-exit-code 1 -P Tools/FlowAudit.py -- body|fiber quick|full

Run each pass in a fresh process. Body unlinks Velvet in memory only; fiber
needs the original evaluated groom. Noel-Refined is a quick-only smoke test.
"""
import json
from pathlib import Path
import sys
import traceback

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import RefinedAudit as audit
import RefinedFiber as fiber
import SkinAudit as skin
import SkinInside
from FlowRender import camera
from RefinedAudit import compare_mesh as strict_mesh


OUT = skin.ROOT / "build/flow"
REFERENCE = skin.ROOT / "Art/Noel-Refined.blend"


def weight_changes(obj, old):
    """Compare sparse assignments by bone name, independent of group order."""
    names = obj.vertex_groups.keys()
    assert set(names) == set(old.vertex_groups.keys()), "changed skin groups"
    assert set(names) == {b.name for b in obj.parent.data.bones if b.use_deform}

    def matrix(mesh):
        columns = [names.index(g.name) for g in mesh.vertex_groups]
        values = np.zeros((len(mesh.data.vertices), len(names)))
        for v in mesh.data.vertices:
            for g in v.groups:
                values[v.index, columns[g.group]] = g.weight
        return values

    # SkinAudit independently checks every actual weight and sum before playback.
    delta = np.abs(matrix(obj) - matrix(old))
    assert np.isfinite(delta).all(), "non-finite weights"
    changed = delta.max(axis=1) > skin.EPS
    # The smoothed shoulder mask crosses region boundaries. Report the spread
    # rather than treating a hard region label as the edge of the repaint.
    labels = skin.read(old.data.attributes["region"].data, "value", 1).ravel()
    return dict(vertices=int(changed.sum()), maxDelta=float(delta.max()),
                groups=[names[i] for i in np.flatnonzero(delta.max(axis=0) > skin.EPS)],
                byRegion={r: int((changed & (labels == i)).sum()) for i, r in enumerate(skin.REGIONS)})


def compare_mesh(obj, old):
    assert not obj.data.animation_data, obj.name
    if obj.name == audit.DETAIL:
        # Use the strict pre-face comparison: even smile bind coordinates,
        # polygon slots and individual Head assignments must match Refined.
        result = strict_mesh(obj, old)
        slots = [(s.name, s.link) for s in obj.material_slots]
        assert slots == [(s.name, s.link) for s in old.material_slots], "smile materials"
        result["materials"] = [name for name, _ in slots]
        return result

    assert obj.name == skin.BODY
    a, b = obj.data, old.data
    assert np.array_equal(skin.coords(a), skin.coords(b)), "skin bind coordinates"
    for field, prop, width in (("edges", "vertices", 2), ("loops", "vertex_index", 1),
                               ("polygons", "loop_start", 1)):
        assert np.array_equal(skin.read(getattr(a, field), prop, width),
                              skin.read(getattr(b, field), prop, width)), (obj.name, field, prop)
    mod, = obj.modifiers
    assert mod.type == "ARMATURE" and mod.object == obj.parent and mod.use_deform_preserve_volume
    assert mod.use_vertex_groups and not mod.use_bone_envelopes and not mod.vertex_group
    assert obj.parent_type == "OBJECT" and not obj.constraints and not obj.animation_data
    # matrix_local in RefinedAudit covers the rest origin and axes, not length.
    for bone in obj.parent.data.bones:
        assert np.array_equal(bone.tail_local, old.parent.data.bones[bone.name].tail_local), bone.name
    keys = a.shape_keys
    assert not keys.animation_data.drivers and not keys.animation_data.nla_tracks
    face = "Kitten | facial planes"
    assert keys.key_blocks[face].value == b.shape_keys.key_blocks[face].value, face
    return dict(vertices=len(a.vertices), groups=len(obj.vertex_groups), polygons=len(a.polygons),
                weightChanges=weight_changes(obj, old))


def incumbent(scene, baseline):
    coat = scene.objects[audit.VELVET]
    assert coat.type == "MESH" and coat.parent == scene.objects["Feline"]
    assert not coat.animation_data and not coat.data.animation_data, "new Velvet animation"
    # Compare the real, still-groomed scene. Retain RefinedAudit's inventory,
    # rig, action, region, ring and original key checks, including key curves.
    previous = audit.SKIN
    try:
        audit.SKIN = REFERENCE
        audit.compare_mesh = compare_mesh
        result = audit.compare_incumbent(scene, baseline)
    finally:
        audit.SKIN = previous
        audit.compare_mesh = strict_mesh
    result["source"] = str(REFERENCE)
    return result


def write(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def body(path, out, quick, baseline):
    scene = bpy.context.scene
    frames = list(skin.QUICK) if quick else audit.FULL
    errors = []
    report = dict(source=str(path), sha256=audit.digest(path), quick=quick, baseline=baseline,
                  contactToleranceBU=skin.CONTACT, errors=errors, excluded=[])
    checks = out / "checks.json"
    # A partial run must not be mistaken for a successful one.
    for name in ("checks", "audit", "inside"):
        write(out / f"{name}.json", dict(ok=False, sha256=report["sha256"], status="in progress"))
    try:
        scene.frame_set(1)
        try:
            report["incumbent"] = incumbent(scene, baseline)
        except Exception:
            # A comparison failure should not hide independent collision/cover findings.
            errors.append(dict(kind="incumbent", traceback=traceback.format_exc()))
        coat = scene.objects.get(audit.VELVET)
        if coat is not None:
            for collection in list(coat.users_collection):
                collection.objects.unlink(coat)
            bpy.context.view_layer.update()
            report["excluded"].append(audit.VELVET)

        surface = audit.legacy(skin, out / "audit.json", errors)
        inside = audit.legacy(SkinInside, out / "inside.json", errors)
        for name, data in (("audit", surface), ("inside", inside)):
            if not data.get("ok") or data.get("sha256") != report["sha256"]:
                errors.append(dict(kind=name+" failed", examples=data.get("errors", [])[:10]))
        if [s["frame"] for s in surface.get("samples", [])] != frames or surface.get("quick") != quick:
            errors.append(dict(kind="incomplete pose/collision samples"))
        report["insideSamples"] = inside.get("samples")
        if inside.get("samples") != (14 if quick else 721) or inside.get("bones") != 37:
            errors.append(dict(kind="incomplete containment samples"))
        if inside and (any(v[0] <= 0 for v in inside["minDepthLocalBU_frame_fraction"].values())
                       or any(v[0] <= 0 for v in inside["bandVolumeRatio"].values())):
            errors.append(dict(kind="nonpositive cover or band volume"))
        report["summary"] = audit.summarize(surface, inside, scene)
        if "incumbent" in report:
            # placement also runs SkinProof.stage, connectivity and gift BVH checks.
            report["proof"] = audit.placement(scene, frames, report["incumbent"], errors)
    except Exception:
        errors.append(dict(kind="audit exception", traceback=traceback.format_exc()))
    finally:
        report["ok"] = not errors
        try:
            write(checks, report)
        except (TypeError, ValueError):
            # A non-finite measurement must not prevent a failed report.
            errors.append(dict(kind="invalid report data", traceback=traceback.format_exc()))
            report["ok"] = False
            write(checks, dict(ok=False, sha256=report["sha256"], errors=errors[-1:]))
        for name in ("audit", "inside"):
            target = out / f"{name}.json"
            if not target.exists():
                write(target, dict(ok=False, sha256=report["sha256"], errors=errors))
        print("Flow audit:", checks, "ok:", report["ok"], "errors:", errors[:5], flush=True)
    if errors:
        raise RuntimeError(f"Flow audit failed; see {checks}")


def ribbons(path, out, quick):
    target = out / ("fiber-quick.json" if quick else "fiber.json")
    write(target,dict(metrics=dict(ok=False, status="in progress"), rows=[]))
    previous = fiber.OUT, fiber.camera
    try:
        fiber.OUT = out
        fiber.camera = camera
        fiber.main(quick)
    except Exception:
        # RefinedFiber writes its own detailed failed metrics except on early exceptions.
        if json.loads(target.read_text())["metrics"].get("status")=="in progress":
            metrics = dict(ok=False, sha256=audit.digest(path), errors=[traceback.format_exc()])
            write(target, dict(metrics=metrics, rows=[]))
        raise
    finally:
        fiber.OUT, fiber.camera = previous


def main():
    args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    if len(args) != 2 or args[0] not in ("body", "fiber") or args[1] not in ("quick", "full"):
        raise ValueError("Expected -- body|fiber quick|full")
    path = Path(bpy.data.filepath).resolve()
    quick = args[1] == "quick"
    baseline = path == REFERENCE
    if baseline:
        if not quick:
            raise ValueError("Noel-Refined is quick-only")
        out = OUT / "baseline"
    elif path in (OUT / "Flow.blend", skin.ROOT / "Art/Noel-Flow.blend"):
        out = OUT / ("audit-"+args[1]) if args[0] == "body" else OUT
    else:
        raise ValueError("Expected build/flow/Flow.blend or Art/Noel-Flow.blend")
    out.mkdir(parents=True, exist_ok=True)
    if args[0] == "body":
        body(path, out, quick, baseline)
    else:
        ribbons(path, out, quick)


if __name__ == "__main__":
    main()
