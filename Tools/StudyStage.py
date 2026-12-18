"""Read Art/Noel.blend in place and export collision shapes in Blender world units."""
import json
from math import cos, hypot, sin
from pathlib import Path

import bpy


OUT = Path(__file__).resolve().parents[1] / "build/skeleton/world.json"
objects = bpy.context.scene.objects


def vertices(obj):
    world = obj.matrix_world
    return [world @ v.co for v in obj.data.vertices]


def midpoint(values):
    return (min(values) + max(values)) / 2


def piping(obj):
    radii, heights = zip(*[(hypot(x, y), z) for x, y, z in vertices(obj)])
    radius, height = midpoint(radii), midpoint(heights)
    # The polygonal tube need not have a vertex at its radial extreme.
    tube = max(hypot(r - radius, z - height) for r, z in zip(radii, heights))
    return [round(v, 6) for v in (radius, height, tube)]


def bounds(gift, part, angle, points):
    c, s = cos(angle), sin(angle)
    axes = list(zip(*[(c*x + s*y, c*y - s*x, z) for x, y, z in points]))
    u, v, z = map(midpoint, axes)
    center = (c*u - s*v, s*u + c*v, z)
    return {"id": gift, "part": part, "angle": angle,
            "center": [round(x, 6) for x in center],
            "size": [round(max(a) - min(a), 6) for a in axes]}


def presents():
    # presents.py bakes yaw into vertices. Joints 38–42 are the moving
    # lids (including upper sashes and bows) of gifts 24–28 respectively.
    for gift, angle in enumerate((-.24, .15, -.18, -.12, .26), start=24):
        parts = {"box": [], "bow": []}
        for obj in objects:
            if obj.name.startswith("Presents / ") and obj.get("joint") in (gift, gift + 14):
                bow = obj.name.startswith(("Presents / bow", "Presents / knot"))
                parts["bow" if bow else "box"].extend(vertices(obj))
        for part, points in parts.items():
            yield bounds(gift, part, angle, points)
    parcel = [o for o in objects if o.name.startswith("Parcel / ") and o.get("joint") == 43]
    for part in ("box", "bow"):
        points = [v for o in parcel
                  if o.name.startswith(("Parcel / tied loops", "Parcel / knot")) == (part == "bow")
                  for v in vertices(o)]
        yield bounds(43, part, 0, points)


# Both lathes in sculpt.py revolve around the world Z axis. Keep both
# radii at the lid step (outside first), omitting only the axial caps.
profile = {(round(hypot(x, y), 6), round(z, 6))
           for name in ("Music box / walnut", "Music box / lid")
           for x, y, z in vertices(objects[name]) if hypot(x, y) > 1e-6}
profile = sorted(profile, key=lambda p: (p[1], -p[0]))
rings = [piping(obj) for obj in objects if obj.name.startswith("Music box / piping")]
world = {"center": [0, 0], "top": profile[-1][1], "profile": profile,
         "rings": sorted(rings, key=lambda r: r[1]), "boxes": list(presents())}
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(world, indent=2) + "\n")
