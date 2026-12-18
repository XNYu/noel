"""Fit the settled desktop cat to the gray model traced from Art/Front.jpg."""
import numpy as np
from pathlib import Path


# Desktop pixels: x right, y into the scene (front negative), h above the lid.
# The primitives match the Front.jpg silhouette without its tail, rest on
# the lid, sagging a little over its rim, and stay below the fir fringe
# behind the shoulders.
HEAD, HEAD_RADII, ROLL = (-51.95, -162, 51.3), (68.24, 47, 50.74), .29
CHEEK, CHIN = 1.03, 30
# The jaw hangs lower than the chin the face is placed by, over the mitts,
# and rises to it at the left cheek: its height along x. Over the left
# mitten the cheek hangs low in front of the mitten's top, close to it in
# depth, so the two meet without a line as in Front.jpg; the chin then
# follows the mitten's drawn top down to the gap between the mitts.
JAW = ((-128, -118, -110, -58, -50, -41, -37, -31, -27, -18),
       (CHIN, 24, 10, 10, 21, 21, 20.5, 17, 14, 21))
# Ear tips in Front.jpg: desktop x and height, just behind the face.
EAR_TIPS = ((-124, 112), (-18, 139))
BODY, BODY_RADII = (40.17, -156, 60.67), (96.07, 48, 67.64)
HAUNCH, HAUNCH_RADII = (90.21, -166, 51.69), (63.01, 38, 35.59)
CHEST, CHEST_RADII = (-8.39, -160, 45.98), (50.37, 38, 45.13)
# The two forelegs, left then right: each shoulder, and where the spline
# first carries each paw's tip, with its radius past it. Only the shoulders
# shape the surface; the paw points only steer that first warp, which the
# fit then corrects. Carried to the mitten tips instead, the warp leaves the
# fitted paws further from Front.jpg's outline.
FORELEGS = (((-10, -165, 15), (-100, -198, 16), (13, 16)),
            ((22, -172, 16), (-7, -207, 15.5), (13, 15.5)))
# Each foreleg comes down from its shoulder to a heel and lies along the lid
# from there to its toes as a mitten: heel, toes, mitten across and high,
# forearm radii. The left one is a low loaf under the chin, its slim forearm
# set back so its rounded end reads in front of it.
MITTENS = {8: ((-39, -188, 4), (-102, -169, 4), (14, 18), (10, 9)),
           11: ((8, -199, 13), (-10, -201, 12.5), (13, 13), (11, 13))}
GAP, ROOT = 3, .35
# The lid's rim (SkinAudit.RADIUS) and how far past it a soft underside
# sags over the edge: out to the walnut's edge and down to it, along the
# chamfer, the piping top and the walnut, which all stay below that line.
RIM, SAG = 202, (10, 3)
PAINT = Path(__file__).resolve().parents[1]/"build/paws/FrontPaint.npy"
MUZZLE, MUZZLE_RADII = (-30, -195, 39.6), (22, 14, 14)
# Closed eyes, nose and mouth in Front.jpg, on the same screen as the app.
EYES = np.array([[-62.7, 51.4], [-12.7, 65.0]])
# Their drawn centrelines (x, h), left to right, 3 px thick.
ARCS = (np.array([[-79, 48], [-75, 50], [-71, 51], [-66, 52], [-61, 52], [-56, 50.5], [-52, 48]]),
        np.array([[-21, 57.7], [-17, 62.3], [-13, 65.3], [-9, 67.3], [-5, 68.3]]))
# Front.jpg's whiskers, bottom to top on the left then the right, and the
# two halves of its mouth down from the nose, in its own pixels, by strand.
LINES = {1: np.array([[273, 810], [278, 806], [288, 802]]),
         2: np.array([[250, 810], [255, 803], [261, 800], [271, 797], [284, 796]]),
         3: np.array([[232, 801], [242, 796], [254, 791], [266, 789], [282, 788]]),
         4: np.array([[336, 783], [350, 784], [360, 785], [371, 789]]),
         5: np.array([[336, 779], [348, 776], [360, 775], [375, 776]]),
         6: np.array([[331, 775], [340, 771], [355, 764], [364, 761], [378, 759]]),
         8: np.array([[294, 794.5], [296, 795.5], [299, 797.5], [303, 798], [307, 797], [310, 794.5],
                      [311.5, 791], [311.5, 788], [311, 785.5]]),
         9: np.array([[311.5, 785.5], [311.5, 788], [312, 791.5], [315, 793], [319, 793.3], [322, 792.5],
                      [325, 790.5]])}
NOSE = np.array([-29.3, 47.4])
# Its line where the head overlaps the body, from the ear down round the
# cheek to where it meets the whiskers over the near mitten, at pixel centres.
HEAD_LINE = np.array([[333, 724], [337, 732], [341, 736], [344, 740], [347, 744], [349, 748], [352, 752],
                      [354, 756], [355, 760], [356, 764], [356, 768], [355, 772], [354, 776], [352, 780],
                      [350, 784], [347.5, 788]]) + .5
# Its line inside the near ear, between the pink and the fur, from the tip.
EAR_LINE = np.array([[223.4, 711.5], [227.3, 713.5], [230.8, 715.5], [233.9, 717.5], [236.7, 719.5], [239.2, 721.5],
                     [241.7, 723.5], [243.9, 725.5], [246, 727.5], [247.8, 729.5], [249.5, 731.5], [250.9, 733.5],
                     [252.1, 735.5], [252.8, 737]])


def ellipsoid(p, center, radii, roll=0):
    d = p - center
    if roll:
        c, s = np.cos(roll), np.sin(roll)
        d = np.stack([d[:, 0]*c + d[:, 2]*s, d[:, 1], d[:, 2]*c - d[:, 0]*s], 1)
    radii = np.asarray(radii, float)
    k0 = np.linalg.norm(d/radii, axis=1)
    k1 = np.linalg.norm(d/radii**2, axis=1)
    return k0*(k0-1)/(k1+1e-9)


def capsule(p, a, b, ra, rb):
    ba, pa = b-a, p-a
    t = np.clip(pa @ ba / (ba @ ba), 0, 1)
    return np.linalg.norm(pa - t[:, None]*ba, axis=1) - (ra + (rb-ra)*t)


def loaf(p, a, b, across, high):
    """A capsule whose section is an ellipse, across by high."""
    ba, pa = b-a, p-a
    t = np.clip(pa @ ba / (ba @ ba), 0, 1)
    return ellipsoid(pa - t[:, None]*ba, 0, (across, across, high))


def rest(p, spare):
    """How high each point must stay, and the floor's slope there: on the
    lid, sagging over its rim onto the piping and walnut, then rising at 45°."""
    over = np.maximum(np.hypot(p[:, 0], p[:, 1]) - RIM, 0)
    beyond = np.maximum(over - SAG[0], 0)
    return spare - SAG[1]/SAG[0]*np.minimum(over, SAG[0]) + beyond, np.where(beyond > 0, 1, np.where(over > 0, SAG[1]/SAG[0], 0))


def smin(a, b, k):
    h = np.clip(.5 + .5*(b-a)/k, 0, 1)
    return b*(1-h) + a*h - k*h*(1-h)


def on_head(x, y, z):
    c, s = np.cos(ROLL), np.sin(ROLL)
    return np.array([HEAD[0] + x*c - z*s, HEAD[1] + y, HEAD[2] + x*s + z*c])


def ear_axis(side):
    # Base on the skull; the capsule tip stops 3 px short of the drawn tip.
    rx, _, rz = HEAD_RADII
    base = on_head(side*.56*rx, -10, .62*rz)
    x, h = EAR_TIPS[side > 0]
    tip = np.array([x, base[1] + 4, h])
    return base, tip - 3*(tip-base)/np.linalg.norm(tip-base), tip


def ear(p, side):
    base, tip, _ = ear_axis(side)
    # A broad triangle, thin from front to back, with a rounded tip.
    q = p.copy()
    q[:, 1] = (q[:, 1]-base[1])*2.2 + base[1]
    return capsule(q, base, tip, 22, 2)


def target(p):
    rx, ry, rz = HEAD_RADII
    head = ellipsoid(p, HEAD, HEAD_RADII, ROLL)
    # Cheeks stop above the mitts so the paws show under the chin.
    cheeks = ellipsoid(p, on_head(0, -8, -.25*rz), (1.08*CHEEK*rx, .92*ry, .5*rz), ROLL)
    head = smin(smin(head, cheeks, 12), ellipsoid(p, MUZZLE, MUZZLE_RADII), 8)
    # The chin rests on the paws instead of reaching down to the lid.
    # It hangs in front of them down to the jaw, so its edge reads over them.
    face = -smin(-head, p[:, 2] - CHIN, 6)
    jaw = np.interp(p[:, 0], *JAW)
    head = -smin(-head, p[:, 2] - jaw, 6)
    # The chest stops above the mitts, like the chin.
    chest = -smin(-ellipsoid(p, CHEST, CHEST_RADII), p[:, 2] - 28, 6)
    body = smin(smin(ellipsoid(p, BODY, BODY_RADII), ellipsoid(p, HAUNCH, HAUNCH_RADII), 16), chest, 20)
    # Everything rests on the lid instead of sinking into it.
    body = -smin(-body, p[:, 2] - .5, 4)
    # Behind the right cheek the chest and flank stand back from the face,
    # so its outline reads as a step in depth.
    beside = np.clip((45-p[:, 0])/15, 0, 1)*np.clip((p[:, 0]+40)/15, 0, 1)*np.clip((p[:, 2]-30)/10, 0, 1)
    body = -smin(-body, p[:, 1] + 184 + 80*(1-beside), 4)
    def mitten(key, grow):
        heel, toes, (across, high), _ = MITTENS[key]
        return loaf(p, np.array(heel, float), np.array(toes, float), across + grow, high + grow)
    legs = [smin(capsule(p, np.array(shoulder, float), np.array(MITTENS[key][0], float), *MITTENS[key][3]),
                 mitten(key, 0), 4) for (shoulder, _, _), key in zip(FORELEGS, (8, 11))]
    floor, slope = rest(p, .5)
    paws = [-smin(-leg, (p[:, 2] - floor)/np.sqrt(1 + slope**2), 2) for leg in legs]
    # Past their shoulders the forelegs keep a gap to the chin and chest,
    # so the two surfaces never fold into each other.
    # Their roots belong to the trunk, so the chest wraps over them.
    root = reach = np.inf
    for (a, _, _), key in zip(FORELEGS, (8, 11)):
        a, heel, (ra, rb) = np.array(a, float), np.array(MITTENS[key][0], float), MITTENS[key][3]
        m, rm = a + ROOT*(heel-a), ra + ROOT*(rb-ra)
        root = np.minimum(root, capsule(p, a, m, ra, rm))
        reach = np.minimum(reach, np.minimum(capsule(p, m, heel, rm + GAP, rb + GAP), mitten(key, GAP)))
    trunk = -smin(-smin(smin(body, head, 10), root, 4), reach, 3)
    return {"trunk": trunk, "head": head, "face": face, "body": body, 8: paws[0], 11: paws[1],
            4: ear(p, -1), 5: ear(p, 1)}


def field(points, values, weights, queries, sigma):
    """Gaussian-weighted average of point values, sampled as a smooth spatial field."""
    cell = sigma/2
    lo = np.minimum(points.min(0), queries.min(0)) - 3*sigma
    shape = np.ceil((np.maximum(points.max(0), queries.max(0)) + 3*sigma - lo)/cell).astype(int) + 2

    def corners(p):
        u = (p-lo)/cell
        i = np.floor(u).astype(int)
        f = u-i
        for corner in np.ndindex(2, 2, 2):
            w = np.prod(np.where(corner, f, 1-f), axis=1)
            yield np.ravel_multi_index((i + corner).T, shape), w

    data = np.c_[values*weights[:, None], weights]
    grid = np.zeros((np.prod(shape), data.shape[1]))
    for index, w in corners(points):
        np.add.at(grid, index, data*w[:, None])
    grid = grid.reshape(*shape, -1)
    # Three standard deviations; the padding keeps np.roll from wrapping.
    kernel = np.exp(-.5*(np.arange(-6, 7)*cell/sigma)**2)
    kernel /= kernel.sum()
    for axis in range(3):
        grid = sum(k*np.roll(grid, s, axis) for k, s in zip(kernel, range(-6, 7)))
    grid = grid.reshape(-1, data.shape[1])
    out = sum(grid[index]*w[:, None] for index, w in corners(queries))
    return out[:, :-1]/np.maximum(out[:, -1:], 1e-9)


def depths(s, faces, shape, steps=6):
    """Depth of the nearest projected triangle in each pixel; s is (x, y, depth)."""
    u, v = np.meshgrid(np.linspace(0, 1, steps+1), np.linspace(0, 1, steps+1))
    keep = u+v <= 1
    w = np.c_[1-u[keep]-v[keep], u[keep], v[keep]]
    at = np.einsum("sk,tkd->tsd", w, s[faces]).reshape(-1, 3)
    col, row = np.floor(at[:, :2]).astype(int).T
    ok = (row >= 0) & (row < shape[0]) & (col >= 0) & (col < shape[1])
    out = np.full(shape, np.inf)
    np.minimum.at(out, (row[ok], col[ok]), at[ok, 2])
    return out


def screen(p):
    """Front.jpg pixels and depth from the camera."""
    return np.c_[341 + p[:, 0], 796.6 - .14433*p[:, 1] - .98953*p[:, 2], .98953*p[:, 1] - .14433*p[:, 2]]


def outline(p, part, mask, parts, rounds=10, sigma=4, reach=12, faces=None, above=0, grip=3.):
    """Silhouette chamfer against Front.jpg's cat mask: every outline pixel of
    the drawing drags the nearest projected vertex out to it, and vertices
    of these parts that project outside it are drawn back to its edge. Given
    faces, so do the drawing's pixels above row `above` that no triangle covers."""
    inside = mask.copy()
    for axis in (0, 1):
        inside &= np.roll(mask, 1, axis) & np.roll(mask, -1, axis)
    edge = np.argwhere(mask & ~inside)[:, ::-1] + .5
    allowed = np.isin(part, parts)
    for _ in range(rounds):
        s = np.c_[341 + p[:, 0], 796.6 - .14433*p[:, 1] - .98953*p[:, 2]]
        lo, hi = s[allowed].min(0) - reach, s[allowed].max(0) + reach
        near = edge[np.all((edge > lo) & (edge < hi), axis=1)]
        if faces is not None:
            holes = mask & ~np.isfinite(depths(np.c_[s, np.zeros(len(s))], faces, mask.shape))
            holes[above:] = False
            near = np.vstack([near, np.argwhere(holes)[:, ::-1] + .5])
        pull, count = np.zeros((len(p), 2)), np.zeros(len(p))
        nearest, gap = np.zeros(len(near), int), np.full(len(near), np.inf)
        for chunk in np.array_split(np.arange(len(p)), max(1, len(p)//2048)):
            d = np.hypot(*(near[:, None]-s[chunk][None]).transpose(2, 0, 1))
            i = d.argmin(1)
            better = d[np.arange(len(near)), i] < gap
            nearest[better], gap[better] = chunk[i[better]], d[np.arange(len(near)), i][better]
        keep = allowed[nearest] & (gap > 1.5) & (gap < reach)
        # The chin rests on the paws, so the head is never pulled down to them.
        down = (near[:, 1]-s[nearest, 1]) > .5*gap
        keep &= ~(down & (part[nearest] == 3))
        np.add.at(pull, nearest[keep], near[keep]-s[nearest[keep]])
        np.add.at(count, nearest[keep], 1)
        col, row = np.floor(s[allowed]).astype(int).T
        out = np.flatnonzero(allowed)[~mask[np.clip(row, 0, mask.shape[0]-1), np.clip(col, 0, mask.shape[1]-1)]]
        if len(out):
            d = np.hypot(*(s[out][:, None]-edge[None]).transpose(2, 0, 1))
            j = d.argmin(1)
            pull[out] += edge[j]-s[out]
            count[out] += 1
        hit = count > 0
        pull[hit] /= count[hit, None]
        move = pull[:, 0, None]*[1, 0, 0] + pull[:, 1, None]*[0, -.14433, -.98953]
        weight = np.where(hit, grip, 1.)
        p = p + field(p, move, weight, p, sigma)
    return p


def cheek(p, part, line=HEAD_LINE, lead=1.6, rounds=8, sigma=3, grip=20):
    """Bring the head's edge where it overlaps the body out to the drawn head
    line, lead px past its centre, so the whole line lies on the cheek and
    moves with it. Across each step of the line, the head's outermost points
    move along its normal, and the field carries their neighbours."""
    length = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    at = np.linspace(0, length[-1], int(length[-1]/.5)+1)
    centre = np.stack([np.interp(at, length, line[:, i]) for i in range(2)], 1)
    tangent = np.gradient(centre, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    # Out of the head: right of the line as it runs down.
    out = np.c_[tangent[:, 1], -tangent[:, 0]]
    head = np.flatnonzero(part == 3)
    for _ in range(rounds):
        s = screen(p)[head, :2]
        pull, count = np.zeros((len(p), 2)), np.zeros(len(p))
        for c, t, n in zip(centre, tangent, out):
            rel = s-c
            band = np.flatnonzero((np.abs(rel @ t) < .5) & (np.abs(rel @ n) < 8))
            if not len(band):
                continue
            across = rel[band] @ n
            rim = head[band[across > across.max()-.75]]
            pull[rim] += np.clip(lead-across.max(), -3, 6)*n
            count[rim] += 1
        hit = count > 0
        pull[hit] /= count[hit, None]
        move = pull[:, 0, None]*[1, 0, 0] + pull[:, 1, None]*[0, -.14433, -.98953]
        p = p + field(p, move, np.where(hit, grip, 1.), p, sigma)
    return p


def bare(s, faces, at):
    """Which of the query points no projected triangle covers."""
    tri = s[faces][..., :2]
    lo, hi = tri.min(1), tri.max(1)
    tri = tri[np.all((hi > at.min(0)) & (lo < at.max(0)), axis=1)]
    a, b, c = tri[:, 0][None], tri[:, 1][None], tri[:, 2][None]
    q = at[:, None]
    cross = lambda u, v, w: (v[..., 0]-u[..., 0])*(w[..., 1]-u[..., 1]) - (v[..., 1]-u[..., 1])*(w[..., 0]-u[..., 0])
    e0, e1, e2 = cross(a, b, q), cross(b, c, q), cross(c, a, q)
    inside = ((e0 >= 0) & (e1 >= 0) & (e2 >= 0)) | ((e0 <= 0) & (e1 <= 0) & (e2 <= 0))
    return ~inside.any(axis=1)


def notch(p, part, mask, faces, box=(246, 262, 716, 728), rounds=12, sigma=1.5):
    """Where the near ear's back edge meets the crown, the outline above
    leaves the pixel or two its tolerance allows uncovered: a crack the
    background shows through. Every point of the drawing there that no
    triangle covers, at a quarter-pixel spacing, draws the nearest point of
    the ear or crown out past it."""
    x0, x1, y0, y1 = box
    sub = (np.arange(4)+.5)/4
    u, v = np.meshgrid(np.arange(x0, x1)[:, None] + sub, np.arange(y0, y1)[:, None] + sub)
    at = np.c_[u.ravel(), v.ravel()]
    at = at[mask[at[:, 1].astype(int), at[:, 0].astype(int)]]
    near = np.flatnonzero(np.isin(part, (3, 4)))
    window = np.zeros_like(mask)
    window[y0:y1, x0:x1] = True
    inside = mask.copy()
    for axis in (0, 1):
        inside &= np.roll(mask, 1, axis) & np.roll(mask, -1, axis)
    edge = np.argwhere(mask & ~inside & window)[:, ::-1] + .5
    for _ in range(rounds):
        s = screen(p)
        hole = at[bare(s, faces, at)]
        if not len(hole):
            break
        d = np.hypot(*(hole[:, None]-s[near, :2][None]).transpose(2, 0, 1))
        nearest = near[d.argmin(1)]
        gap = hole-s[nearest, :2]
        gap *= 1 + .25/np.maximum(np.linalg.norm(gap, axis=1), .25)[:, None]
        pull, count = np.zeros((len(p), 2)), np.zeros(len(p))
        np.add.at(pull, nearest, gap)
        np.add.at(count, nearest, 1)
        # Nor does the ear or crown spill past the drawing there.
        col, row = np.floor(s[near, :2]).astype(int).T
        out = near[window[row, col] & ~mask[row, col]]
        if len(out):
            d = np.hypot(*(s[out, None, :2]-edge[None]).transpose(2, 0, 1))
            pull[out] += edge[d.argmin(1)]-s[out, :2]
            count[out] += 1
        hit = count > 0
        pull[hit] /= count[hit, None]
        move = pull[:, 0, None]*[1, 0, 0] + pull[:, 1, None]*[0, -.14433, -.98953]
        p = p + field(p, move, np.where(hit, 20., 1.), p, sigma)
    return p


def close(mask, r):
    """Morphological closing by a disc of radius r px."""
    disc = [(i, j) for i in range(-r, r+1) for j in range(-r, r+1) if i*i + j*j <= r*r]
    grown = np.zeros_like(mask)
    for shift in disc:
        grown |= np.roll(mask, shift, (0, 1))
    out = np.ones_like(mask)
    for shift in disc:
        out &= np.roll(grown, shift, (0, 1))
    return out


def inflate(points, faces, weight, amount, steps=12):
    """Fatten a thin part along its normals, smoothing it as it grows."""
    p = points.copy()
    edges = np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    count = np.bincount(edges[:, 0], minlength=len(p))[:, None]
    for _ in range(steps):
        p += (weight*amount/steps)[:, None]*normals(p, faces)
        ring = np.zeros_like(p)
        np.add.at(ring, edges[:, 0], p[edges[:, 1]])
        p += .3*weight[:, None]*(ring/np.maximum(count, 1) - p)
    return p


def normals(p, faces):
    a, b, c = p[faces].transpose(1, 0, 2)
    n = np.cross(b-a, c-a)
    out = np.zeros_like(p)
    for i in range(3):
        np.add.at(out, faces[:, i], n)
    return out/np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-12)


def surfaces(keys, lo=(-240, -250, -10), hi=(220, -90, 210), step=1.5):
    grid = np.mgrid[lo[0]:hi[0]:step, lo[1]:hi[1]:step, lo[2]:hi[2]:step].reshape(3, -1).T
    sdf = target(grid)
    return [grid[np.abs(sdf[key]) < .6*step] for key in keys]


def extreme(points, axis, sign, share=.02):
    order = np.argsort(sign*points[:, axis])
    return points[order[-max(3, int(share*len(points))):]].mean(0)


def front(sdf, x, h):
    """Where a ray from the camera side first meets the surface at (x, h)."""
    y = np.arange(-260, -120, .25)
    inside = sdf(np.column_stack([np.full_like(y, x), y, np.full_like(y, h)])) < 0
    assert inside.any(), f"No surface in front of ({x}, {h})"
    return np.array([x, y[np.argmax(inside)], h])


def behind(sdf, x, h):
    """Where a ray from behind the cat first meets the surface at (x, h)."""
    y = np.arange(40, -260, -.25)
    inside = sdf(np.column_stack([np.full_like(y, x), y, np.full_like(y, h)])) < 0
    assert inside.any(), f"No surface behind ({x}, {h})"
    return np.array([x, y[np.argmax(inside)], h])


def trace(stroke, arc, width=3):
    """Lay a ribbon stroke (x, h) along a drawn centreline."""
    centre = stroke.mean(0)
    axis = np.linalg.svd(stroke-centre, full_matrices=False)[2][0]
    axis *= np.sign(axis[0])
    u, v = (stroke-centre) @ axis, (stroke-centre) @ [-axis[1], axis[0]]
    u = (u-u.min())/np.ptp(u)
    bins = np.minimum((u*12).astype(int), 11)
    mid = np.array([v[bins == i].mean() for i in range(12)])
    v = v - np.interp(u, (np.arange(12)+.5)/12, mid)
    v *= width/2/np.percentile(abs(v), 95)
    length = np.r_[0, np.cumsum(np.linalg.norm(np.diff(arc, axis=0), axis=1))]
    at = u*length[-1]
    point = np.stack([np.interp(at, length, arc[:, i]) for i in range(2)], 1)
    tangent = np.stack([np.interp(at, length[1:]-np.diff(length)/2, np.diff(arc[:, i])) for i in range(2)], 1)
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    return point + v[:, None]*np.stack([-tangent[:, 1], tangent[:, 0]], 1)


def tube(stroke, line, root, tip, count=24, sides=7):
    """Lay a tube of rings (x, h) along a drawn line, root to tip wide.

    FaceBuild draws each whisker as 24 rings of 7. Every ring keeps its own
    shape and its width tapers from the end nearer the nose; the paint pass
    samples each pixel twice across, so a tip over half a pixel wide keeps
    every column.
    """
    assert stroke.shape == (count*sides, 2)
    rings = stroke.reshape(count, sides, 2)
    centre = rings.mean(1)
    if line[-1, 0] < line[0, 0]:
        line = line[::-1]
    if centre[-1, 0] < centre[0, 0]:
        return tube(rings[::-1].reshape(-1, 2), line, root, tip, count, sides
                    ).reshape(-1, sides, 2)[::-1].reshape(-1, 2)
    step = np.r_[0, np.cumsum(np.linalg.norm(np.diff(centre, axis=0), axis=1))]
    u = step/step[-1]
    d = np.gradient(centre, axis=0)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    v = np.einsum("rkj,rj->rk", rings-centre[:, None], np.c_[-d[:, 1], d[:, 0]])
    lo, hi = v.min(1, keepdims=True), v.max(1, keepdims=True)
    v = (v-(lo+hi)/2)/np.maximum(hi-lo, 1e-9)
    t = u if abs(line[0, 0]-NOSE[0]) < abs(line[-1, 0]-NOSE[0]) else 1-u
    v *= (root+(tip-root)*t)[:, None]
    length = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    at = u*length[-1]
    point = np.stack([np.interp(at, length, line[:, i]) for i in range(2)], 1)
    tangent = np.stack([np.interp(at, length[1:]-np.diff(length)/2, np.diff(line[:, i])) for i in range(2)], 1)
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    normal = np.c_[-tangent[:, 1], tangent[:, 0]]
    return (point[:, None] + v[..., None]*normal[:, None]).reshape(-1, 2)


def spline(source, target, stiffness=2.):
    """Biharmonic (r) spline in 3D through landmark pairs, with an affine part."""
    n = len(source)
    k = np.linalg.norm(source[:, None]-source, axis=2) + stiffness*np.eye(n)
    affine = np.c_[source, np.ones(n)]
    system = np.block([[k, affine], [affine.T, np.zeros((4, 4))]])
    coef = np.linalg.solve(system, np.r_[target, np.zeros((4, 3))])
    return lambda q: (np.linalg.norm(q[:, None]-source, axis=2) @ coef[:n]
                      + np.c_[q, np.ones(len(q))] @ coef[n:])


def landmarks(skin, part, ears, strokes, tags):
    """Matching points on the settled cat and on the Front.jpg primitives."""
    sdf = lambda q: target(q)["face"]
    head, body = surfaces(("face", "body"))
    pairs = []
    for i, part_id in enumerate((9, 10)):
        eye = strokes[tags[:, 3] == part_id].mean(0)
        pairs.append((eye, front(sdf, *EYES[i])))
    nose = strokes[(tags[:, 3] == 3) & (tags[:, 0] > 200)].mean(0)
    pairs.append((nose, front(sdf, *NOSE)))
    face = skin[part == 3]
    pairs += [(extreme(face, 0, -1), extreme(head, 0, -1)), (extreme(face, 2, 1), extreme(head, 2, 1)),
              (extreme(face, 2, -1), extreme(head[head[:, 1] < -190], 2, -1))]
    for side, part_id in ((-1, 4), (1, 5)):
        base, _, tip = ear_axis(side)
        lobe = skin[part == part_id]
        pairs += [(extreme(lobe, 2, 1, .04), tip), (lobe[ears[part == part_id] < .35].mean(0), base)]
    for (shoulder, paw, radii), part_id in zip(FORELEGS, (8, 11)):
        leg = skin[part == part_id]
        ends = np.array([shoulder, paw], float)
        # The paw end along the leg's own axis, and its shoulder.
        axis = np.linalg.svd(leg-leg.mean(0), full_matrices=False)[2][0]
        axis *= np.sign(axis @ (ends[1]-ends[0]))
        reach = (ends[1]-ends[0])/np.linalg.norm(ends[1]-ends[0])
        tip = leg[(leg-leg.mean(0)) @ axis >= np.quantile((leg-leg.mean(0)) @ axis, .98)].mean(0)
        pairs += [(tip, ends[1] + radii[1]*reach), (extreme(leg, 0, 1, .03), ends[0])]
    trunk = skin[np.isin(part, [1, 36, 37])]
    pairs += [(extreme(trunk, axis, sign), extreme(body, axis, sign)) for axis, sign in
              ((0, 1), (2, 1), (1, 1), (1, -1))]
    return np.array([a for a, _ in pairs]), np.array([b for _, b in pairs])


class Fit:
    """Coarse-to-fine non-rigid ICP. Each step moves the skin towards its own
    primitives by a Gaussian-smoothed displacement field (motion coherence),
    so details narrower than the final width survive. The facial strokes
    are pinned where Front.jpg draws them and the head pivot rides along."""

    SCHEDULE = (30, 30, 30, 22, 22, 22, 16, 16, 16, 12, 12, 12, 9, 9, 9)

    def __init__(self, points, skin, tags, pivot):
        ids = np.unique(skin)
        others = np.setdiff1d(np.arange(len(points)), ids)
        remap = np.full(len(points), -1)
        remap[ids] = np.arange(len(ids))
        faces = remap[skin]
        part, ears = tags[ids, 3], tags[ids, 5]/255
        desk = lambda q: q*100 - [0, 0, 216]
        start = desk(points[ids])
        strokes = desk(points[others])
        # Each foreleg runs from its paw (t = 0) to its shoulder (t = 1).
        along = np.zeros(len(start))
        for key in (8, 11):
            mask = part == key
            leg = start[mask]
            axis = np.linalg.svd(leg-leg.mean(0), full_matrices=False)[2][0]
            t = (leg-leg.mean(0)) @ axis
            t = (t-t.min())/np.ptp(t)
            if leg[t > .9, 0].mean() < leg[t < .1, 0].mean():
                t = 1-t
            along[mask] = t
        # The far foreleg is a flat sliver behind the near one in the
        # settled shape; round its forearm out before fitting it.
        far = (part == 8)*np.clip((along-.12)/.1, 0, 1)*np.clip((.7-along)/.15, 0, 1)
        source = inflate(start, faces, far, 7)
        marks, goals = landmarks(source, part, ears, strokes, tags[others])
        warp = spline(marks, goals)
        p = warp(source)
        # Nothing above holds the back of the head, so the spline draws it
        # forward into the skull. The fit below then pulls the tight skin
        # under it apart, over the back of the head and under the jaw, and
        # a few triangles stretch flat across the gap, which shows once the
        # cat turns. Around the back of the head, a second spline that also
        # holds it on the head primitive behind it takes over.
        back = extreme(source[part == 3], 1, 1)
        held = spline(np.vstack([marks, back]),
                      np.vstack([goals, behind(lambda q: target(q)["face"], back[0], back[2])]))
        near = np.exp(-(np.linalg.norm(source-back, axis=1)/30)**2)
        p += near[:, None]*(held(source)-p)
        # The spline bunches each forearm behind its paw; lay the leg along
        # its mitten and forearm, ring by ring, before fitting it.
        kernel = np.exp(-.5*((np.arange(20)[:, None]-np.arange(20))/2)**2)
        for (shoulder, _, _), key in zip(FORELEGS, (8, 11)):
            heel, toes, (across, _), _ = MITTENS[key]
            line = np.array([toes, heel, shoulder], float)
            line = np.vstack([line[0] + across*(line[0]-line[1])/np.linalg.norm(line[0]-line[1]), line])
            length = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
            leg = np.flatnonzero(part == key)
            bins = np.minimum((along[leg]*20).astype(int), 19)
            # A ring no vertex falls in takes its neighbours' place.
            filled = np.flatnonzero(np.bincount(bins, minlength=20))
            ring = np.array([p[leg[bins == i]].mean(0) for i in filled])
            ring = np.stack([np.interp(np.arange(20), filled, ring[:, i]) for i in range(3)], 1)
            goal = np.stack([np.interp((np.arange(20)+.5)/20*length[-1], length, line[:, i]) for i in range(3)], 1)
            step = kernel @ (goal-ring)/kernel.sum(1, keepdims=True)
            shift = np.stack([np.interp(along[leg], (np.arange(20)+.5)/20, step[:, i]) for i in range(3)], 1)
            p[leg] += np.clip((.9-along[leg])/.3, 0, 1)[:, None]*shift
        # The strokes keep the face's layout where Front.jpg draws it.
        pinned = warp(strokes)
        # The closed eyes follow their drawn arcs.
        for part_id, arc in zip((9, 10), ARCS):
            eye = tags[others, 3] == part_id
            pinned[eye, ::2] = trace(strokes[eye, ::2], arc)
        # So do the whiskers and mouth, each strand on its drawn line at its
        # own depth. The fit sees the whiskers as wide as before; they end
        # up as fine as Front.jpg's, each vertex on its drawn row.
        drawn = np.full((len(others), 2), np.nan)
        for strand, line in LINES.items():
            hair = (tags[others, 3] == 3) & (tags[others, 10] == strand)
            depth = pinned[hair, 1].mean()
            line = np.c_[line[:, 0]-341, (796.6 - .14433*depth - line[:, 1])/.98953]
            pinned[hair, ::2] = (tube(strokes[hair, ::2], line, 1.7, 1.1) if strand < 7
                                 else trace(strokes[hair, ::2], line, 1.6))
            fine = tube(strokes[hair, ::2], line, 1, .6) if strand < 7 else pinned[hair, ::2]
            drawn[hair] = np.c_[fine[:, 0], 796.6 - .14433*depth - .98953*fine[:, 1]]
        anchor = desk(pivot[None])
        carry = np.vstack([pinned, warp(anchor)])
        # Whiskers, the mouth and undrawn strokes do not steer the face.
        pins = (tags[others, 3] != 13) & ~((tags[others, 3] == 3) & (tags[others, 10] > 0))
        # Ears and forelegs follow their own primitives with their own field,
        # so the head and chest around them do not average them away. Each
        # leg hands over to the body field near its shoulder.
        local = np.where(np.isin(part, [8, 11]), np.clip((.85-along)/.35, 0, 1), ears)
        for sigma in self.SCHEDULE:
            f = self.pick(target(p), part)
            g = np.stack([self.pick(target(p+e), part) - self.pick(target(p-e), part)
                          for e in .5*np.eye(3)], 1)
            g /= np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)
            # Project onto the nearest primitive surface; trust points whose
            # normal agrees with the target so folds are not pulled across.
            move = -f[:, None]*g
            trust = np.clip((normals(p, faces)*g).sum(1), .05, 1)*np.exp(-(f/40)**2)
            held = carry[:len(others)]
            data = np.vstack([p, held[pins]])
            values = np.vstack([move, pinned[pins]-held[pins]])
            weight = np.r_[trust*(1-local), np.full(pins.sum(), 2.)]
            shift = field(data, values, weight, np.vstack([p, carry]), sigma)
            body = shift[:len(p)]*(1-local[:, None])
            for key in (4, 5, 8, 11):
                mask = part == key
                body[mask] += local[mask, None]*field(p[mask], move[mask], trust[mask]*local[mask],
                                                      p[mask], min(sigma, 12))
            p = p + body
            carry = carry + shift[len(p):]
        # The head, ears and paws then take Front.jpg's outline.
        mask = np.load(PAINT)[..., 3] > 127
        p = outline(p, part, mask, (3, 4, 5, 8, 11))
        # The head and ears settle into it more closely, without the notches
        # its fur leaves between the ears and the crown, and fill it there.
        p = outline(p, part, close(mask, 3), (3, 4, 5), rounds=10, sigma=2.5, faces=faces, above=745, grip=20)
        p = notch(p, part, mask, faces)
        # Its edge over the body follows the head line Front.jpg draws.
        p = cheek(p, part)
        # Nothing sinks through the lid or sags below the drape over its rim,
        # with a quarter pixel to spare for untangling later; its neighbours
        # ease up with it.
        lift = np.maximum(rest(p, .25)[0]-p[:, 2], 0)
        p[:, 2] += np.maximum(lift, field(p, lift[:, None], np.ones(len(p)), p, 4)[:, 0])
        held = carry[:len(others)]
        held[:, [0, 2]] = pinned[:, [0, 2]]
        # The strands keep their drawn rows at whatever depth they ended up.
        lines = np.isfinite(drawn[:, 0])
        held[lines, 0] = drawn[lines, 0]
        held[lines, 2] = (796.6 - .14433*held[lines, 1] - drawn[lines, 1])/.98953
        offset = np.zeros_like(points)
        offset[ids] = (p - start)/100
        offset[others] = (held - strokes)/100
        self.offset = offset
        self.pivot = (carry[-1] - anchor[0])/100

    @staticmethod
    def pick(sdf, part):
        out = sdf["trunk"].copy()
        for key in (4, 5):
            out[part == key] = smin(sdf["head"][part == key], sdf[key][part == key], 20)
        for key in (8, 11):
            out[part == key] = smin(sdf["trunk"][part == key], sdf[key][part == key], 3)
        return out
