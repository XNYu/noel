"""Model-space helpers. +Z up, the kitten faces -Y. One unit = 1/100 BU."""

from contextlib import contextmanager
from math import cos, pi, sin, tau
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector


ROOT = Path(__file__).resolve().parents[1]
PAINTS = {
    "pine": "14352a 365324 707820 9c9c29 c6b538",
    "spruce": "11352e 204429 435b25 6b7924 9f9d28",
    "silk": "590e14 92121b c32120 eb2d1a ff4d24",
    "glass": "580f1b 8f1020 c91817 e62916 ff4923",
    "brass": "713517 a95818 e58c1c ffc344 ffe98a",
    "star": "a65311 dc8612 ffb819 ffd43e ffe986",
    "walnut": "3b1a19 592919 84401e a65724 c77a33",
    "maple": "703415 914723 b4692e d58b41 f0b564",
    "bulb": "ff9816 ffc52d ffe255 fff199 fffbd8",
    "ink": "2d1920 37201e 43211b 512717 592d19",
    "cream": "bc743e d99b5a ecc184 f6d499 ffe5b5",
    "tabby": "994516 c2631c e38528 f39f38 ffb954",
    "stripe": "652716 893819 a34b18 b95619 cc691c",
    "ear": "a43e2c d76843 ef8d66 ffa588 ffb593",
    "nose": "ab3930 c74732 e76b4d ff8b62 ffb187",
    "ribbon": "b4612d ca8745 ecb960 ffd789 ffedb1",
    "key": "713517 a95818 e58c1c ffc344 ffe98a",
    "tail": "a64117 c45c1c e68629 ffa638 ffc46c",
}
MATERIALS = {}
GROUPS = {}
PARTS = []


@contextmanager
def joint(part):
    """Mark the objects built in this block as one moving part."""
    first = len(PARTS)
    yield
    for obj, _, _ in PARTS[first:]:
        if "joint" not in obj:
            obj["joint"] = part


def palette(name):
    return [[v / 255 for v in bytes.fromhex(colour)] + [1] for colour in PAINTS[name].split()]


def paint(name):
    if name in MATERIALS:
        return MATERIALS[name]
    mat = bpy.data.materials.new(name.title())
    tree = mat.node_tree
    tree.nodes.clear()
    normal = tree.nodes.new("ShaderNodeNewGeometry")
    dot = tree.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = (-.52, -.47, .71)
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements.remove(ramp.color_ramp.elements[1])
    for index, rgba in enumerate(palette(name)):
        stop = ramp.color_ramp.elements.new([0, .05, .33, .59, .85][index]) if index else ramp.color_ramp.elements[0]
        stop.color = tuple(c**2.2 for c in rgba)
    mat.diffuse_color = tuple(c**2.2 for c in palette(name)[3])
    emission = tree.nodes.new("ShaderNodeEmission")
    output = tree.nodes.new("ShaderNodeOutputMaterial")
    for x, node in enumerate([normal, dot, ramp, emission, output]):
        node.location = (x * 290 - 740, 0)
    tree.links.new(normal.outputs["Normal"], dot.inputs[0])
    tree.links.new(dot.outputs["Value"], ramp.inputs[0])
    tree.links.new(ramp.outputs[0], emission.inputs["Color"])
    tree.links.new(emission.outputs[0], output.inputs[0])
    MATERIALS[name] = mat
    return mat


def mesh(name, style, points, faces, smooth=True, value=None):
    group = name.split(" / ")[0]
    if group not in GROUPS:
        GROUPS[group] = bpy.data.collections.new(group)
        bpy.context.scene.collection.children.link(GROUPS[group])
    positions = np.array(points, dtype=np.float32)
    pivot = positions.mean(axis=0)
    geo = bpy.data.meshes.new(name)
    geo.from_pydata(((positions - pivot) / 100).tolist(), [], faces)
    geo.materials.append(paint(style))
    geo.polygons.foreach_set("use_smooth", np.full(len(faces), smooth))
    geo.update()
    obj = bpy.data.objects.new(name, geo)
    obj.location = pivot / 100
    GROUPS[group].objects.link(obj)
    PARTS.append((obj, style, value))


def grid(name, style, rows, count, fn, *, wrap=True, smooth=True, field=None):
    points = [fn(i / rows, j / count) for i in range(rows + 1) for j in range(count + int(not wrap))]
    faces = []
    stride = count + int(not wrap)
    for row in range(rows):
        for j in range(count):
            a = row * stride + j
            b = row * stride + (j + 1) % stride
            faces.append((a, b, b + stride, a + stride))
    values = np.repeat([field(t / rows) for t in range(rows + 1)], stride) if field else None
    mesh(name, style, points, faces, smooth, values)


def ball(name, style, center, radius, n=24, rotation=None):
    if isinstance(radius, (int, float)):
        radius = (radius,) * 3
    rx, ry, rz = radius
    rot = rotation if rotation is not None else Matrix.Identity(3)

    def shape(t, u):
        a, b = (t - .5) * pi, u * tau
        return Vector(center) + rot @ Vector((rx * cos(a) * cos(b), ry * cos(a) * sin(b), rz * sin(a)))
    grid(name, style, n // 2, n, shape)


def lathe(name, style, center, profile, rotation=None, n=48):
    rot = rotation if rotation is not None else Matrix.Identity(3)

    def shape(t, u):
        r, z = profile[round(t * (len(profile) - 1))]
        return Vector(center) + rot @ Vector((r * cos(tau * u), r * sin(tau * u), z))
    grid(name, style, len(profile) - 1, n, shape)


def tube(name, style, path, radius, n=10, field=None):
    pts = list(map(Vector, path))
    points, faces = [], []
    side = None
    for i, p in enumerate(pts):
        direction = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        if side is None:
            side = direction.orthogonal().normalized()
        up = direction.cross(side).normalized()
        side = up.cross(direction)
        r = radius(i / (len(pts) - 1)) if callable(radius) else radius
        for j in range(n):
            a = tau * j / n
            points.append(p + r * (cos(a) * side + sin(a) * up))
            if i:
                q = (i - 1) * n + j
                k = (i - 1) * n + (j + 1) % n
                faces.append((q, k, k + n, q + n))
    values = np.repeat(np.linspace(0, 1, len(pts)), n) if field else None
    mesh(name, style, points, faces, value=values)


def ring(name, style, center, radius, thickness, rotation=None, n=36):
    rot = rotation if rotation is not None else Matrix.Identity(3)
    path = [Vector(center) + rot @ Vector((radius * cos(a), radius * sin(a), 0))
            for a in np.linspace(0, tau, n + 1)]
    tube(name, style, path, thickness)


def bezier(points, count=24):
    a, b, c, d = map(Vector, points)
    return [(1-t)**3*a + 3*t*(1-t)**2*b + 3*t*t*(1-t)*c + t**3*d
            for t in np.linspace(0, 1, count)]


def export():
    # Preserve indexed, smooth vertices; split hard folds at their face normals.
    chunks, triangles, offset = [], [], 0
    for obj, style, values in PARTS:
        geo = obj.data
        xyz = np.empty(len(geo.vertices) * 3, dtype="f")
        geo.vertices.foreach_get("co", xyz)
        xyz = xyz.reshape(-1, 3) * 100 + np.array(obj.location) * 100
        indices = np.empty(len(geo.loop_triangles) * 3, dtype="I")
        geo.loop_triangles.foreach_get("vertices", indices)
        if geo.polygons[0].use_smooth:
            normals = np.empty(xyz.size, dtype="f")
            geo.vertices.foreach_get("normal", normals)
            normals = normals.reshape(-1, 3)
        else:
            xyz = xyz[indices]
            normals = np.repeat([list(f.normal) for f in geo.loop_triangles], 3, axis=0)
            indices = np.arange(len(xyz), dtype="I")
        # Mesh v2 keeps the vertex stride: low five bits are the palette ID.
        style_id = np.full(len(xyz), list(PAINTS).index(style) + 32 * obj.get("joint", 0))
        # Separate fur regions in the vertex stream so the haunch and ears
        # never inherit the face's markings when their silhouettes overlap.
        region = {"Kitten / face": 1, "Kitten / ear": 2, "Kitten / tucked thigh": 3}
        data = np.full(len(xyz), region.get(obj.name.split(".")[0], 0)) if values is None else values
        chunks.append(np.column_stack((xyz, style_id, normals, data)).astype("<f4"))
        triangles.append(indices + offset)
        offset += len(xyz)
    with (ROOT / "Art/Noel.mesh").open("wb") as out:
        np.array([offset, sum(map(len, triangles)), len(PAINTS), 2], dtype="<u4").tofile(out)
        np.array([palette(s) for s in PAINTS], dtype="<f4").tofile(out)
        np.concatenate(chunks).tofile(out)
        np.concatenate(triangles).astype("<u4").tofile(out)
    print(f"{len(PARTS)} objects, {offset:,} vertices")
