"""Bake the complete ornament catalogue into a copy of the v2 tree mesh."""

from pathlib import Path

import bpy
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "build/painted"
# The original stocking, sculpted fish and snowflake keep design indices 0, 1, 2.
KIT_NUMBERS = [1, None, 12] + [n for n in range(2, 31) if n != 12]
FIRST = 44
THREAD_OFFSET = len(KIT_NUMBERS)


def ornament(obj, joint):
    # Ignore catalogue offsets: each local origin is the center of the gold ring.
    mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    mesh.calc_loop_triangles()
    uv = mesh.uv_layers.active.data
    corners = []
    for triangle in mesh.loop_triangles:
        # Ink marks the illustrated faces; sides and bevels use maple and brass.
        paint = (9, 7, 4)[triangle.material_index]
        for loop in triangle.loops:
            position = mesh.vertices[mesh.loops[loop].vertex_index].co * 3.85
            detail = 0
            if paint == 9:
                u, v = uv[loop].uv
                assert 0 <= u <= 1 and 0 <= v <= 1
                # Two 12-bit coordinates fit exactly into the existing float field.
                detail = round(u * 4095) + 4096 * round((1 - v) * 4095)
            corners.append((*position, joint * 32 + paint, *mesh.corner_normals[loop].vector, detail))
    vertices = np.array(corners, dtype="<f4")
    assert np.isfinite(vertices).all() and vertices[:, 2].min() < -15
    print(obj.name, len(vertices) // 3, "triangles")
    return vertices


def bake():
    with (ROOT / "Art/Noel.mesh").open("rb") as source:
        nv, ni, colors, version = map(int, np.fromfile(source, "<u4", 4))
        assert (colors, version) == (18, 2)
        palette = source.read(colors * 80)
        vertices = np.fromfile(source, "<f4", nv * 8).reshape(-1, 8)
        triangles = np.fromfile(source, "<u4", ni).reshape(-1, 3)
    joints = vertices[:, 3].astype(int) // 32
    assert set(range(44, 50)).issubset(joints)
    keep = joints < FIRST
    assert np.all(keep[triangles] == keep[triangles[:, :1]])
    indices = (np.cumsum(keep) - 1)[triangles[keep[triangles[:, 0]]]].ravel()
    parts = [vertices[keep]]
    images = set()

    def original(old_part, new_part):
        verts = vertices[triangles[joints[triangles[:, 0]] == old_part].ravel()].copy()
        verts[:, 3] += (new_part - old_part) * 32
        return verts

    for design, number in enumerate(KIT_NUMBERS):
        joint = FIRST + design
        if number is None:
            parts.append(original(45, joint))
        else:
            obj, = [obj for obj in bpy.data.objects if obj.name.split()[0] == f"N{number:02}"]
            images.add(obj.data.materials[0].node_tree.nodes["Image Texture"].image)
            parts.append(ornament(obj, joint))
        parts.append(original(47, joint + THREAD_OFFSET))
    atlas, = images
    if not atlas.packed_file or not atlas.packed_file.data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("The AssetKit illustration must be a packed PNG")
    vertices = np.concatenate(parts)
    indices = np.concatenate((indices, np.arange(len(parts[0]), len(vertices)))).astype("<u4")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "Painted.png").write_bytes(atlas.packed_file.data)
    with (OUTPUT / "Noel.mesh").open("wb") as out:
        np.array([len(vertices), len(indices), colors, version], dtype="<u4").tofile(out)
        out.write(palette)
        vertices.tofile(out)
        indices.tofile(out)


if __name__ == "__main__":
    bake()
