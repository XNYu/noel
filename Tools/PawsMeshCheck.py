"""Check the packed tail swish and yawn surfaces, sleeping endpoints, stationary gifts
and the skin resting on the lid."""
from collections import Counter
from pathlib import Path
import sys

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from SkinAudit import CONTACT, LID, RADIUS, TOP, bvh, triangles
from SkinProof import combine
from PawsTail import SIDES


root = Path(__file__).resolve().parents[1]
scene = bpy.context.scene
assert Path(bpy.data.filepath) == root/"Art/Noel-Paws.blend"
with (root/"build/paws/Paws.mesh").open("rb") as f:
    magic, nv, ni, nk = map(int, np.fromfile(f, "<u4", 4))
    assert magic == 0x31574150
    times = np.fromfile(f, "<f4", 661)
    tags = np.fromfile(f, "u1", 16*nv).reshape(-1, 16)
    poses = np.fromfile(f, "<i2", 4*nk*nv).reshape(nk, nv, 4)
    faces = np.fromfile(f, "<u4", ni).reshape(-1, 3)
    assert not f.read() and np.all(np.diff(times) >= 0)
    assert times[0] == 0 and times[-1] == nk-1
    assert np.all(times[:301] == 0) and np.all(times[540:] == nk-1)
    assert times[450].is_integer() and 0 < times[450] < nk-1
    assert np.array_equal(poses[0], poses[int(times[450])])
    assert np.array_equal(poses[0], poses[-1])

static = [o for o in scene.objects if o.type == "MESH" and o.name != LID
          and o.parent not in (scene.objects["Feline"], scene.objects["Paws | Gift 26"])
          and not o.name.startswith("Paws | lower")]
stage = combine(static)
ends = np.cumsum([len(triangles(o.data)) for o in static])
body = np.flatnonzero(tags[:, 8] == 1)[0]
skin = faces[faces[:, 0] < body]
gift = faces[tags[faces[:, 0], 8] == 2]
parcels = np.flatnonzero(tags[:, 8] == 2)
cat = faces[tags[faces[:, 0], 8] != 2]
assert np.all(poses[:, parcels] == poses[0, parcels])
# The brush starts inside the haunch. Check its surface for folds.
tail = faces[(tags[faces[:, 0], 3] == 6) & (faces[:, 0] < parcels[0])]
tip = np.unique(tail)[-SIDES:]
split = int(times[450])
assert np.all(poses[:split+1, tags[:, 3] != 6] == poses[0, tags[:, 3] != 6])
assert np.all(poses[split:, tags[:, 3] == 6] == poses[0, tags[:, 3] == 6])
# The tip hangs down the walnut wall and flicks up and out with the swish.
tip_height = poses[:split+1, tip, 2].mean(axis=1)/128
assert -90 < tip_height[0] < -60 and 30 < np.ptp(tip_height) < 85
# Paws.metal knows the head, ear and nose lines by their ink alone: only
# those decals carry it, and no other pigment comes near it.
ink = np.abs(tags[:, :3].astype(int) - (88, 42, 10)).max(axis=1)
contour = ink == 0
assert contour.any() and np.all(tags[contour, 8] == 1) and np.isin(tags[contour, 3], (3, 4, 5)).all()
assert not np.any((ink <= 3) & ~contour)
# Select the same two cheek patches from the resting skin at every
# sample. Compare 3D distances so a natural head tilt is not a failure.
cheeks = np.flatnonzero((tags[:body, 3] == 3) & (tags[:body, 4] == 255))
cheeks = cheeks[poses[0, cheeks, 0].argsort()]
eyes = [np.flatnonzero(tags[:, 3] == part) for part in (9, 10)]
nose = np.flatnonzero((tags[:, 8] == 1) & (tags[:, 3] == 3) & (tags[:, 0] > 200))
landmarks = [*eyes, nose, cheeks[:40], cheeks[-40:]]
assert all(len(patch) for patch in landmarks)
measurements = []
issues = Counter()
quick = "quick" in sys.argv
for t in range(300, 541):
    if quick and t not in (300, 345, 385, 450, 495, 540):
        continue
    key = times[t]
    i = int(key)
    p = poses[i, :, :3].astype(float)
    if i+1 < nk:
        p += (poses[i+1, :, :3]-p)*(key-i)
    p = (p/128 + [0, -160, 216])/100
    centers = np.array([p[patch].mean(axis=0) for patch in landmarks])
    measurements.append(100*np.linalg.norm(centers[:, None]-centers, axis=2))
    tree = bvh(p[:body], skin)
    hits = [(a, b) for a, b in tree.overlap(tree) if a < b and not set(skin[a]).intersection(skin[b])]
    if hits:
        a, b = hits[0]
        issues["self", int(tags[skin[a, 0], 3]), int(tags[skin[b, 0], 3])] += 1
    surface = bvh(p, cat)
    hits = stage.overlap(surface)
    if hits:
        a, b = hits[0]
        issues[static[np.searchsorted(ends, a, side="right")].name, int(tags[cat[b, 0], 3])] += 1
    brush = bvh(p, tail)
    if any(a < b and not set(tail[a]).intersection(tail[b]) for a, b in brush.overlap(brush)):
        issues["tail fold"] += 1
    # The root leaves the haunch within the first 70 of the brush's 255 steps.
    contacts = tree.overlap(brush)
    if not contacts or any(tags[tail[b, 0], 7] > 70 for _, b in contacts):
        issues["tail attachment"] += 1
    # The lid is left out of the stage so the cat can rest on it. Over the
    # lid, out to the rim's outer step at 2.05, the brush stays above the
    # top; beyond that it drapes over the wall.
    brush_points = p[tags[:, 3] == 6]
    if np.any((np.hypot(*brush_points[:, :2].T) < 2.06) & (brush_points[:, 2] < TOP)):
        issues["tail / lid"] += 1
    # The skin rests on the lid without sinking into it.
    sole = p[:body]
    if np.any((np.hypot(*sole[:, :2].T) < RADIUS) & (sole[:, 2] < TOP-CONTACT)):
        issues["skin / lid"] += 1
    # Past the rim the skin drapes over the edge, no lower than the line
    # from the rim out .1 and down .03 to the walnut's edge over the piping,
    # and rises at 45° beyond it, so none hangs in the air.
    over = np.maximum(np.hypot(*sole[:, :2].T) - RADIUS, 0)
    floor = TOP - .3*np.minimum(over, .1) + np.maximum(over-.1, 0)
    if np.any((over > 0) & (sole[:, 2] < floor-CONTACT)):
        issues["skin / rim"] += 1
    prop = bvh(p, gift)
    if prop.overlap(surface):
        issues["gift"] += 1
    if quick:
        print(t, issues, flush=True)
drift = np.ptp(measurements, axis=0)
print(f"Face: eye separation drift {drift[0, 1]:.4f} px, max landmark drift {drift.max():.4f} px")
assert drift.max() < .1, "Facial proportions changed during head lift"
print("Desktop mesh:", nk, "keys; closed tail swish and yawn, stationary gifts", issues)
assert not issues
