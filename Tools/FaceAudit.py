"""V4: blender -b FILE --python-exit-code 1 -P Tools/FaceAudit.py -- body|fiber quick|full.

Use a fresh process for each pass. The body audit unlinks Velvet in memory;
the fiber audit needs the original scene and evaluates the actual ribbons.
"""
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import RefinedAudit as audit
import RefinedFiber as fiber
import SkinAudit as skin


OUT = skin.ROOT / "build/face"
REFERENCE = skin.ROOT / "build/refined/Velvet.blend"
FACE_KEY = "Kitten | facial planes"


def displacement(points, before, name):
    assert points.shape == before.shape and np.isfinite(points).all(), (name, "invalid coordinates")
    distances = np.linalg.norm(points - before, axis=1)
    moved = int(np.count_nonzero(distances))
    assert moved, (name, "no displacement from V3")
    return dict(movedVertices=moved, maxDeltaLocalBU=float(distances.max()))


def compare_smile(obj, old):
    """Only the bind positions may differ; do not substitute V3 geometry for collision tests."""
    a, b = obj.data, old.data
    delta = displacement(skin.coords(a), skin.coords(b), obj.name)
    for field, prop, width in (("edges", "vertices", 2), ("loops", "vertex_index", 1),
                               ("polygons", "loop_start", 1), ("polygons", "material_index", 1)):
        assert np.array_equal(skin.read(getattr(a, field), prop, width),
                              skin.read(getattr(b, field), prop, width)), (obj.name, field, prop)
    slots = [(s.name, s.link) for s in obj.material_slots]
    assert slots == [(s.name, s.link) for s in old.material_slots], "smile material slots"
    assert obj.vertex_groups.keys() == old.vertex_groups.keys() == ["Head"], "smile groups"
    for v, w in zip(a.vertices, b.vertices):
        assert [(g.group, g.weight) for g in v.groups] == [
            (g.group, g.weight) for g in w.groups] == [(0, 1.0)], ("smile weights", v.index)
    mod, = obj.modifiers
    assert mod.type == "ARMATURE" and mod.object == obj.parent and mod.use_deform_preserve_volume
    assert not mod.use_bone_envelopes and not mod.vertex_group and mod.use_vertex_groups
    assert obj.parent_type == "OBJECT" and not obj.constraints and not obj.animation_data
    assert not a.animation_data and not a.shape_keys, "smile must use only the Head binding"
    return dict(vertices=len(a.vertices), groups=1, polygons=len(a.polygons),
                materials=[name for name, _ in slots], **delta)


def face_key(obj, old):
    keys, before = obj.data.shape_keys, old.data.shape_keys
    assert keys.key_blocks.keys() == before.key_blocks.keys() + [FACE_KEY], "unexpected V4 shape keys"
    key = keys.key_blocks[FACE_KEY]
    assert key.relative_key == keys.reference_key and not key.vertex_group, "expected additive Basis key"
    assert not key.mute and np.isfinite(key.value) and key.value != 0, "inactive facial planes"
    anim = keys.animation_data
    assert not anim.drivers and not anim.nla_tracks and not obj.data.animation_data, "new skin animation"
    assert audit.curves(anim.action) == audit.curves(before.animation_data.action), "key animation changed"
    delta = displacement(skin.read(key.data, "co", 3, np.float32),
                         skin.read(keys.reference_key.data, "co", 3, np.float32), FACE_KEY)
    return dict(name=key.name, relativeTo=key.relative_key.name, value=key.value, **delta)


def body(path, mode):
    # RefinedAudit normally compares against a pre-groom scene. Capture the real
    # groomed inventory before its unlink, not a second scene in the depsgraph.
    inventory = SimpleNamespace(objects=dict(bpy.context.scene.objects.items()))
    original_incumbent = audit.compare_incumbent
    original_mesh = audit.compare_mesh

    def compare_mesh(obj, old):
        if obj.name == audit.DETAIL:
            return compare_smile(obj, old)
        result = original_mesh(obj, old)
        result["faceKey"] = face_key(obj, old)
        return result

    def compare_incumbent(scene, baseline):
        assert not baseline and audit.VELVET not in scene.objects
        coat = inventory.objects[audit.VELVET]
        assert coat.type == "MESH" and coat.parent == scene.objects["Feline"]
        assert not coat.animation_data and not coat.data.animation_data, "new Velvet animation"
        result = original_incumbent(inventory, baseline)
        result["source"] = str(REFERENCE)
        return result

    with patch.multiple(audit, BUILD=OUT, FINAL=path, SKIN=REFERENCE,
                        compare_incumbent=compare_incumbent, compare_mesh=compare_mesh), \
            patch.object(sys, "argv", [__file__, "--", mode]):
        audit.main()


def main():
    args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    if len(args) != 2 or args[0] not in ("body", "fiber") or args[1] not in ("quick", "full"):
        raise ValueError("Expected -- body|fiber quick|full")
    path = Path(bpy.data.filepath).resolve()
    if path not in (OUT / "Face.blend", skin.ROOT / "Art/Noel-Refined.blend"):
        raise ValueError("Expected build/face/Face.blend or Art/Noel-Refined.blend")
    if args[0] == "body":
        body(path, args[1])
    else:
        OUT.mkdir(parents=True, exist_ok=True)
        with patch.object(fiber, "OUT", OUT):
            fiber.main(args[1] == "quick")


if __name__ == "__main__":
    main()
