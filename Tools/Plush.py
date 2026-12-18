"""Shape the desktop cat in lid coordinates, paint its coat and drape its tail over the lid."""
import numpy as np

from FrontFit import EYES, HEAD, HEAD_LINE, ROLL
from SkinGeometry import smooth, unit


# The original pose faces the film camera, diagonally into the tree.
NECK_TURN = .68
FACE_TURN = .34
# How much of the yawn's lift the fitted head takes. Lifted the full
# Cozy amount the head bares a tall flat slab of jaw underside that
# Front.jpg never drew, and the chin hangs a beak above the mitts; the design's
# yawning chin stays close over the paws. Much lower and the refitted chin
# would cross the mitts (.7 does).
LIFT = .8


def settle(points):
    # Turn the muzzle and the supporting paw towards the desktop camera.
    # Ease the far shoulder out of the turn near the lowest bough.
    dx, dy = points[:, 0]+.94, points[:, 1]+1.63
    angle = NECK_TURN*smooth(.97, .45, np.hypot(dx, dy))
    for _ in range(6):
        step = angle*smooth(.55, .13, dy)/6
        c, s = np.cos(step), np.sin(step)
        dx, dy = dx*c-dy*s, dx*s+dy*c
    points[:, 0], points[:, 1] = dx-.94, dy-1.63
    # Work in desktop pixels above the wood.
    x, y, h = (points*100 - [0, -160, 216]).T
    face = smooth(-22, -78, x)
    turn = FACE_TURN*face*smooth(-1, 32, h)
    c, s = np.cos(turn), np.sin(turn)
    x, y = (x+91)*c - y*s - 91, (x+91)*s + y*c
    # Move the paws under the chin. Flare the cheeks below eye level,
    # then sweep the chest and rump into a higher, continuous arch.
    paws = smooth(33, 9, h)*smooth(-10, -70, x)
    ruff = smooth(17, 34, h)*smooth(60, 39, h)*face
    x = 1.39*x + 25 - 14*paws + .19*(x+88)*ruff
    y = y*.92 - 146 - 21*paws + 17*smooth(-60, 25, x)
    # Leave space for the low fir branches behind the shoulders.
    y = -114 - 15*np.logaddexp(0, (-y-114)/15)
    h *= 1.45 - .16*face
    h += 5*face*smooth(78, 110, h)
    h += 9*smooth(57, 99, h)*np.exp(-((x-30)/57)**2)
    h += .105*(x+104)*face*smooth(18, 45, h)
    h += 4*paws*smooth(0, 12, h)
    h -= 6*face*smooth(12, 33, h)*smooth(83, 45, h)
    # Fan the ruff out from the muzzle and bring the ears farther apart.
    # The paws widen together under the chin, anchored on the wood.
    cheek = smooth(12, 28, h)*smooth(96, 67, h)
    outer = smooth(17, 54, abs(x+107))
    x += 6*face*smooth(18, 42, h) + (x+107)*outer*face*(.28*cheek + .20*smooth(61, 92, h))
    x -= (6+5*np.sin(np.pi*np.clip(h/20, 0, 1)))*paws
    h += 7*smooth(0, 19, h)*smooth(66, 32, h)*face
    h -= 6*outer*face*cheek
    h += 10*face*smooth(40, 57, h)*smooth(90, 70, h)*smooth(10, 41, abs(x+101))
    h += 2*smooth(35, 77, h)*smooth(10, -70, x)
    h += 4*smooth(85, 142, h)*smooth(-50, 10, x)
    points[:] = np.column_stack((x, y, h+216)) / 100


def fit_head(points, weights, motion, pivot, bind, rest, fit):
    # Undo the Head bone before rounding the cheeks. Expression keys
    # (jaw, tongue, ears) stay in this frame and share the same fit.
    mask = weights > 0
    rot, shift = motion[:3, :3], motion[:3, 3]
    local = (points[mask]-shift) @ rot
    settle(points)
    points += fit.offset

    # Carry the fitted face as one piece, in the desktop camera's axes.
    # Only the transition into the neck blends with the moving body.
    c, s = np.cos(NECK_TURN+FACE_TURN), np.sin(NECK_TURN+FACE_TURN)
    turn = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    rotation = turn @ rot @ turn.T
    anchors = np.stack([pivot, pivot @ rot.T + shift])
    settle(anchors)
    anchors += fit.pivot
    anchors[1] = anchors[0]+LIFT*(anchors[1]-anchors[0])
    # A fixed local scale lets the jaw drop without dragging it back
    # into the tucked-paw region as it crosses the chin.
    expression = (local-bind[mask]) @ turn.T * [1.39, .92, 1.29]
    head = (rest[mask]+expression-anchors[0]) @ rotation.T + anchors[1]
    points[mask] += weights[mask, None]*(head-points[mask])


def head_line(sx, sy):
    """Distance from each point to the head line in Front.jpg pixels, the
    nearest point on the line and its normal there, towards the face."""
    ends = HEAD_LINE[1:]-HEAD_LINE[:-1]
    off = np.column_stack([sx, sy])[:, None]-HEAD_LINE[:-1]
    at = np.clip(np.einsum("vsk,sk->vs", off, ends)/(ends**2).sum(1), 0, 1)
    gap = np.linalg.norm(off-at[..., None]*ends, axis=2)
    k, i = gap.argmin(1), np.arange(len(sx))
    along = ends[k]/np.linalg.norm(ends[k], axis=1)[:, None]
    return gap[i, k], HEAD_LINE[k]+at[i, k, None]*ends[k], np.column_stack([-along[:, 1], along[:, 0]])


def front_paint(points, faces, skin, paint, part, bands):
    """Front.jpg colour, band and weight for each skin vertex, projected through
    the desktop camera. Hidden or edge-on vertices keep the procedural coat;
    bands are its ginger and rust. The last weight lets the app draw
    Front.jpg's hair per pixel instead."""
    x, y, h = (points*100 - [0, 0, 216]).T
    # Orthographic desktop camera; Front.jpg sits 6.3 px above the app.
    sx, sy = 341 + x, 796.6 - .14433*y - .98953*h
    depth = .98953*y - .14433*h
    a, b, c = points[faces].transpose(1, 0, 2)
    n = np.cross(b-a, c-a)
    normals = np.column_stack([np.bincount(faces.ravel(), np.repeat(v, 3), minlength=len(points))
                               for v in n.T])
    facing = unit(normals) @ [0, -.98953, .14433]
    rows, cols = paint.shape[:2]
    # A z-buffer of the skin triangles at twice the paint resolution.
    scale = 2
    inside = np.zeros(len(points), bool)
    inside[skin] = True
    tris = faces[inside[faces].all(1)]
    screen = np.column_stack([sx, sy])*scale
    span = np.ptp(screen[tris], axis=1).max(1)
    buffer = np.full((rows*scale, cols*scale), np.inf)
    for steps in np.unique(np.clip(np.ceil(1.5*span), 1, 24).astype(int)):
        group = tris[np.clip(np.ceil(1.5*span), 1, 24).astype(int) == steps]
        u, v = np.meshgrid(np.linspace(0, 1, steps+1), np.linspace(0, 1, steps+1))
        keep = u+v <= 1
        weights = np.column_stack([1-u[keep]-v[keep], u[keep], v[keep]])
        at = np.einsum("sk,tkd->tsd", weights, np.column_stack([screen, depth])[group]).reshape(-1, 3)
        col = np.clip(np.floor(at[:, 0]), 0, cols*scale-1).astype(int)
        row = np.clip(np.floor(at[:, 1]), 0, rows*scale-1).astype(int)
        np.minimum.at(buffer, (row, col), at[:, 2])
    near = buffer.copy()
    for axis in (0, 1):
        near = np.minimum(near, np.minimum(np.roll(near, 1, axis), np.roll(near, -1, axis)))
    col = np.clip(np.floor(screen[:, 0]), 0, cols*scale-1).astype(int)
    row = np.clip(np.floor(screen[:, 1]), 0, rows*scale-1).astype(int)
    # Grazing skin changes depth fast across a pixel; allow for that slope.
    slope = np.minimum(np.sqrt(1-np.clip(facing, -1, 1)**2)/np.maximum(facing, .05), 15)
    seen = smooth(3.5, 1, depth - near[row, col] - .8*slope)
    # The far side of a fold shows by a pixel or so, too close to the nearer
    # surface to take the drawing at its own pixel.
    fold = smooth(3.5, 1, depth - buffer[row, col] - .8*slope)*(1-seen)
    # Per-pixel hair needs skin that faced the camera, or the drawing
    # stretches across it once the cat turns. It also stays a few pixels
    # inside this z-buffer's silhouette and depth steps, where a small misfit
    # would paint one surface's strokes onto another.
    edge = ~np.isfinite(near)
    with np.errstate(invalid="ignore"):
        for axis in (0, 1):
            step = np.abs(np.diff(near, axis=axis)) > 3
            edge |= np.insert(step, 0, False, axis) | np.insert(step, step.shape[axis], False, axis)
    away = np.zeros(edge.shape)
    for _ in range(3*scale):
        away += ~edge
        for axis in (0, 1):
            edge = edge | np.roll(edge, 1, axis) | np.roll(edge, -1, axis)
    hair = seen*smooth(.25, .55, facing)*smooth(1, 3, away[row, col]/scale)
    ix, iy = np.clip(np.floor(sx), 0, cols-1).astype(int), np.clip(np.floor(sy), 0, rows-1).astype(int)
    # Front.jpg draws the ears wider and lower than the mesh, so body skin
    # beside them and head skin under them take the nearest coat that is not
    # the ears' pink; seen from the side it would sit on the skull. The nose
    # below the eyes keeps its own.
    group = np.where(np.isin(part, [36, 37]), 1, part)
    r, g, b = paint[..., :3].astype(float).transpose(2, 0, 1)
    # Only where the drawing is: its clear pixels bleed a pinkish brown.
    pink = (g < .7*r) & (g-b < 45) & (b > .35*r) & (paint[..., 3] > 127)
    under = (group == 1) | ((group == 3) & (sy < 770))
    # Its blended edge, a few pixels wide, is pink enough to show too.
    pinkish = pink.copy()
    for _ in range(3):
        for axis in (0, 1):
            pinkish = pinkish | np.roll(pinkish, 1, axis) | np.roll(pinkish, -1, axis)
    move = np.flatnonzero(under & pinkish[iy, ix])
    # Its per-pixel hair would sample the same pink.
    hair[move] = 0
    dy, dx = np.mgrid[-16:17, -16:17].reshape(2, -1)
    order = np.argsort(np.hypot(dy, dx), kind="stable")
    dy, dx = dy[order], dx[order]
    ty = np.clip(iy[move, None]+dy, 0, rows-1)
    tx = np.clip(ix[move, None]+dx, 0, cols-1)
    good = ~pinkish[ty, tx] & (paint[ty, tx, 3] > 127)
    first = good.argmax(1)
    found = good.any(1)
    iy[move[found]], ix[move[found]] = ty[found, first[found]], tx[found, first[found]]
    drawn = np.column_stack([paint[iy, ix, :3], paint[iy, ix, 4]]).astype(float)
    # The ears' sides are edge-on to the drawing and take its inner pink, which
    # smears across them once the cat turns: they keep the plain coat.
    weight = seen*np.where(np.isin(group, [4, 5]), smooth(.15, .4, facing), smooth(.02, .15, facing))
    # A fold takes the drawing from the seen skin of its own part around it,
    # spread over a few rings of the mesh.
    pairs = faces[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)
    pairs = pairs[inside[pairs].all(1) & (group[pairs[:, 0]] == group[pairs[:, 1]])]
    pairs = np.vstack([pairs, pairs[:, ::-1]])
    count = np.maximum(np.bincount(pairs[:, 0], minlength=len(points)), 1)
    for _ in range(3):
        around = np.bincount(pairs[:, 0], weight[pairs[:, 1]], len(points))
        mean = np.column_stack([np.bincount(pairs[:, 0], (weight*v)[pairs[:, 1]], len(points))
                                for v in drawn.T])/np.maximum(around, 1e-6)[:, None]
        gain = np.maximum(fold*around/count - weight, 0)
        drawn += (mean-drawn)*(gain/np.maximum(weight+gain, 1e-6))[:, None]
        weight = weight + gain
    # Beside the head line the drawing sees neither the rim of the head that
    # wraps behind the line nor the chest under it, and on the line itself
    # it has only the coat filled in from both sides. Once the cat turns
    # these open into a band of flat ginger and pale streaks between the
    # cheek and the chest. Each takes the drawing a few pixels square off the
    # line on its own side instead: the cheek for the head, the chest for
    # the body; on the line it takes no hair strokes.
    line, foot, normal = head_line(sx, sy)
    across = normal*np.where(group == 3, 9, -5)[:, None]
    tx, ty = np.floor(foot+across).astype(int).T
    tx, ty = np.clip(tx, 0, cols-1), np.clip(ty, 0, rows-1)
    beside = smooth(12, 8, line)*smooth(726, 732, sy)*inside*np.isin(group, [1, 3])
    ink = beside*smooth(7, 4, line)
    take = np.maximum(beside*(1-weight), ink)
    drawn += (np.column_stack([paint[ty, tx, :3], paint[ty, tx, 4]])-drawn)*take[:, None]
    weight += (1-weight)*take
    hair *= 1-ink
    # The chest hidden behind the chin, mitts and tail, and the creases in
    # its front, take the drawing from the nearest painted skin around them
    # too, or they show as stripes of the plain coat once the cat turns. The
    # haunch behind the tail keeps its own bands.
    hidden = np.maximum((1-seen)*smooth(.2, .4, facing), smooth(-180, -195, y))*((group == 1) & (x < 75))
    for _ in range(6):
        around = np.bincount(pairs[:, 0], weight[pairs[:, 1]], len(points))
        mean = np.column_stack([np.bincount(pairs[:, 0], (weight*v)[pairs[:, 1]], len(points))
                                for v in drawn.T])/np.maximum(around, 1e-6)[:, None]
        best = np.zeros(len(points))
        np.maximum.at(best, pairs[:, 0], weight[pairs[:, 1]])
        gain = np.maximum(hidden*best - weight, 0)
        drawn += (mean-drawn)*(gain/np.maximum(weight+gain, 1e-6))[:, None]
        weight = weight + gain
    # Within a few pixels of a silhouette the drawing is blurred into what
    # lies beyond it, so the haunch's right rim and the end of the tail's
    # root, which open up as the cat turns to -42 degrees, take muddy browns
    # there. That skin takes the band of the hair drawn just inside it
    # instead, in the coat's clean ginger or rust. Only the root of the tail:
    # its top edge, left of it, keeps the drawing.
    right = np.where(group == 6, smooth(462, 470, sx), smooth(436, 444, sx))*smooth(508, 500, sx)
    rim = seen*(1-hair)*np.isin(group, [1, 6])*right*smooth(706, 714, sy)*smooth(834, 826, sy)
    band, sure = drawn[:, 3].copy(), hair.copy()
    for _ in range(8):
        around = np.bincount(pairs[:, 0], sure[pairs[:, 1]], len(points))
        mean = np.bincount(pairs[:, 0], (sure*band)[pairs[:, 1]], len(points))/np.maximum(around, 1e-6)
        best = np.zeros(len(points))
        np.maximum.at(best, pairs[:, 0], sure[pairs[:, 1]])
        gain = np.maximum(rim*best - sure, 0)
        band += (mean-band)*gain/np.maximum(sure+gain, 1e-6)
        sure = sure + gain
    fill = sure-hair
    clean = bands[0] + (bands[1]-bands[0])*band[:, None]/255
    drawn[:, :3] += (clean-drawn[:, :3])*fill[:, None]
    drawn[:, 3] = band
    weight = np.maximum(weight, fill)
    return drawn[:, :3], drawn[:, 3]/255, weight, hair


def drawn_on(x, y, h, skin, lines):
    # The front-most skin vertex in each line vertex's 3 px cell of the
    # desktop view, or in the nearest cells around it where skin is sparse.
    cells = np.floor(np.c_[x, .14433*y+.98953*h]/3).astype(int)
    depth = .98953*y-.14433*h
    front = {}
    for i in skin[np.argsort(-depth[skin])]:
        front[tuple(cells[i])] = i
    found = np.full(len(lines), -1)
    for k, i in enumerate(lines):
        cx, cy = cells[i]
        for r in (0, 1, 2):
            near = [front[c] for c in ((cx+a, cy+b) for a in range(-r, r+1) for b in range(-r, r+1))
                    if c in front]
            if near:
                found[k] = min(near, key=depth.__getitem__)
                break
    return found


def tail_rings(t, weight, band, sides):
    """The rust rings of the tail tube, `sides` vertices round each ring
    from its root, at distance t along it: Front.jpg's bands where it sees
    the tail, weight, carried on round the side it never saw."""
    n = len(t)//sides
    t, weight, band = (a.reshape(n, sides) for a in (t, weight, band))
    # t climbs round each ring as the vertices are numbered and drops back at
    # the seam; one distance per ring keeps the rings from becoming a helix.
    t = np.repeat(t.mean(1, keepdims=True), sides, 1)
    # Ring phase and spacing as Front.jpg draws them along the brush.
    phase = 2*np.pi*(4.85*t - .56)
    # The drawn band's own phase against them: demodulate it at the rings'
    # frequency, averaging along the tail over about a ring spacing, where
    # the drawing sees the tail.
    def along(a):
        k = np.exp(-.5*(np.arange(-15, 16)/5)**2)
        a = np.pad(a, ((15, 15), (0, 0)))
        return np.stack([np.convolve(a[:, j], k/k.sum(), "valid") for j in range(sides)], 1)
    seen = along(weight)
    mean = along(weight*band)/np.maximum(seen, 1e-6)
    shift = along(weight*(band-mean)*np.exp(-1j*phase))/np.maximum(seen, 1e-6)
    sure = np.clip(seen/along(np.ones_like(weight)), 0, 1)*smooth(0, .15, np.abs(shift))
    # A ring lying in a plane slanted across the tube meets each ring of
    # vertices at a phase of a + b cos + c sin of the angle round it. Fit
    # those to the drawn bands across the arc the drawing sees, ring by
    # ring, unwrapped round the arc from the widest gap in it, smooth them
    # along the tail and let the rings the drawing never sees take their
    # neighbours'. Laid by distance alone, or bent towards the drawn bands
    # only beside them, the rings meet the bands out of step on the unseen
    # side and run together into one blotch.
    angle = 2*np.pi*np.arange(sides)/sides
    fit, mass = np.zeros((n, 3)), np.zeros(n)
    for i in range(n):
        held = np.flatnonzero(sure[i] > .3)
        if len(held) < 6:
            continue
        held = np.roll(held, -np.diff(np.r_[held, held[0]+sides]).argmax()-1)
        c = sure[i, held]
        basis = np.column_stack([np.ones(len(held)), np.cos(angle[held]), np.sin(angle[held])])
        fit[i] = np.linalg.lstsq(basis*c[:, None], np.unwrap(np.angle(shift[i, held]))*c, rcond=None)[0]
        mass[i] = c.sum()
    k = np.exp(-.5*(np.arange(-12, 13)/4)**2)
    total = np.convolve(mass, k, "same")
    have = np.flatnonzero(total > 1e-3)
    if not len(have):
        return (smooth(-.05, .3, np.cos(phase))*smooth(.14, .22, t)).ravel()
    lead = np.unwrap(np.angle(np.convolve(np.exp(1j*fit[:, 0])*mass, k, "same")[have]))
    slant = [np.convolve(fit[:, q]*mass, k, "same")[have]/total[have] for q in (1, 2)]
    a, b, c = (np.interp(np.arange(n), have, v)[:, None] for v in [lead]+slant)
    return (smooth(-.05, .3, np.cos(phase+a+b*np.cos(angle)+c*np.sin(angle)))*smooth(.14, .22, t)).ravel()


def tabby(points, tags, faces, paint, sides):
    """Paint Front.jpg's ginger coat: broad bands, cream face, chest and mitts.
    The front is projected from the drawing; the rest follows its palette.
    The tail is a tube of `sides` vertices round each ring."""
    part = tags[:, 3]
    x, y, h = (points*100 - [0, 0, 216]).T
    rgb = tags[:, :3].astype(float)
    ginger = np.array([246, 166, 70])
    honey = np.array([250, 196, 116])
    rust = np.array([206, 100, 22])
    cream = np.array([250, 214, 152])
    # Skin only, as on the face and mitts, so no line drawn on it loses its ink.
    body = np.isin(part, [1, 36, 37]) & (tags[:, 8] == 0)
    # Bands ring the folded haunch, about 37 px apart, as in the drawing.
    hip = np.hypot(x-136, 1.08*(h-11)) + 3*np.sin(.06*x+.05*h)
    band = smooth(-.05, .3, np.cos(2*np.pi*(hip-40)/37))*smooth(28, 44, hip)
    # Cream lap along the front, under the face and between the paws.
    lap = smooth(-188, -204, y)*smooth(40, 22, h)*smooth(96, 58, x)
    lap = np.maximum(lap, smooth(-8, -30, x)*smooth(-160, -190, y)*smooth(60, 40, h))
    coat = ginger + (honey-ginger)*smooth(40, 110, h)[:, None]*.3
    coat += (rust-coat)*(band*(1-lap))[:, None]
    coat += (cream-coat)*lap[:, None]
    rgb[body] = coat[body]
    # How far into a rust band each vertex lies; the shader cuts bands there.
    stripes = np.zeros(len(part))
    stripes[body] = (band*(1-lap))[body]

    # Face in head coordinates: u across, v up from the closed eyes.
    c, s = np.cos(ROLL), np.sin(ROLL)
    dx, dz = x-HEAD[0], h-HEAD[2]
    eyes = (EYES - [HEAD[0], HEAD[2]]) @ [[c, -s], [s, c]]
    u = dx*c + dz*s - eyes[:, 0].mean()
    v = -dx*s + dz*c - eyes[:, 1].mean()
    face = (part == 3) & (tags[:, 8] == 0)
    # Behind the cheeks the head has no muzzle: its cream and cheek stripes
    # stay in front, and the forehead bars run on over the crown and down
    # the back of the head, broader there, as the turnaround draws them.
    back = smooth(-15, 10, y-HEAD[1])
    blaze = 14*np.exp(-(u/11)**2)
    white = smooth(7, -5, v-blaze)*smooth(64, 46, abs(u))*(1-back)
    white = np.maximum(white, smooth(-24, -34, v))
    # Under the jaw, which only the yawn shows, the chin's cream runs on and
    # the cheek stripes stop.
    p0, p1, p2 = points[faces].transpose(1, 0, 2)
    n = np.cross(p1-p0, p2-p0)
    down = unit(np.column_stack([np.bincount(faces.ravel(), np.repeat(k, 3), minlength=len(points))
                                 for k in n.T]))[:, 2]
    under = smooth(-.6, -.85, down)*(1-back)
    # Past the muzzle the sides of the jaw keep the cheek's coat, so turned
    # to the front no thin cream edge runs between cheek and neck.
    white = np.maximum(white, under*smooth(74, 58, abs(u)))
    bars = sum(np.exp(-((u-k*(1-.25*(v-18)/30))/(3.3+3*back))**2)*(1 if abs(k) < 20 else back)
               for k in (-39, -26, -13, 0, 13, 26, 39))
    forehead = bars*smooth(16-46*back, 22-46*back, v)*smooth(50+15*back, 42+15*back, v)
    cheeks = sum(np.exp(-((v-k+.18*(abs(u)-38))/2.6)**2) for k in (-4, -14))*smooth(36, 44, abs(u))*(1-back)*(1-under)
    stripe = np.clip(forehead + cheeks, 0, 1)
    tint = ginger + (honey-ginger)*smooth(10, 40, v)[:, None]*.4
    tint += (rust-tint)*stripe[:, None]
    tint += (cream-tint)*(white*(1-stripe))[:, None]
    rgb[face] = tint[face]
    stripes[face] = stripe[face]
    # The back of the head meets the shoulders in a few long triangles. A
    # pattern across them would stretch into streaks once the cat turns, so
    # they keep the plain coat.
    corners = points[faces]*100
    edge = np.linalg.norm(corners-np.roll(corners, 1, axis=1), axis=2).max(1)
    longest = np.zeros(len(part))
    np.maximum.at(longest, faces.ravel(), np.repeat(edge, 3))
    plain = smooth(7, 16, longest)*(body | face)
    rgb += (ginger-rgb)*plain[:, None]
    stripes *= 1-plain
    # Only those at the neck take its rings; the few long ones at the cheek's
    # rim and by the mitts stay plain.
    neck = plain*np.where(face, back, smooth(-160, -145, y))

    # Skin only: the mitten line decals on these parts keep their ink.
    paws = np.isin(part, [8, 11]) & (tags[:, 8] == 0)
    rgb[paws] = cream

    tail = part == 6
    t = tags[tail, 7]/255

    # The mitts now lie under the drawn ones, so they take its shading too.
    skin = (tags[:, 8] == 0) & np.isin(part, [1, 3, 4, 5, 6, 8, 11, 36, 37])
    drawn, drawn_band, weight, hair = front_paint(points, faces, np.flatnonzero(skin), paint, part, (ginger, rust))
    weight *= skin
    # The drawing's bands lean across the tail rather than ring it at fixed
    # distances along it: where the tail shows skin the drawing never saw,
    # its rings carry on those bands round it (tail_rings).
    rings = tail_rings(t, weight[tail], drawn_band[tail], sides)
    tint = ginger + (rust-ginger)*rings[:, None]
    rgb[tail] = tint + (cream-tint)*smooth(.74, .8, t)[:, None]
    stripes[tail] = rings*smooth(.8, .74, t)
    # Turned away from Front.jpg's view, the skin it saw edge-on, down the
    # tail's sides, shows its bands foreshortened out of shape: the shader
    # turns that skin to these rings as the cat turns (byte 14).
    turned = np.zeros(len(part))
    turned[tail] = stripes[tail]
    # Where the drawing does not see the tail tip, the tip takes the
    # drawing's own cream rather than the palette's, so the two do not mottle.
    end = np.zeros(len(part))
    end[tail] = smooth(.74, .8, t)
    if (end*weight).sum() > 0:
        tip = (drawn*(end*weight)[:, None]).sum(0)/(end*weight).sum()
        rgb += (tip-cream)*end[:, None]
    rgb += (drawn-rgb)*weight[:, None]
    coat = skin & np.isin(part, [1, 3, 6, 36, 37])
    stripes = np.where(coat, stripes+(drawn_band-stripes)*weight, 0)
    # The chest the drawing never sees behind the mitts shows between them
    # and the chin once the yawn parts them: it is the drawn lap's cream.
    sx, sy = 341+x, 796.6-.14433*y-.98953*h
    behind = (part == 1)*skin*smooth(236, 246, sx)*smooth(336, 326, sx)*smooth(790, 796, sy)*(1-weight)
    rgb += (cream-rgb)*behind[:, None]
    stripes *= 1-behind

    # The other coats keep their white where this one is cream, not on the
    # pale bands the drawing adds: the white face over its stripes, the chest
    # under the chin but not the hind foot, the mitts up to the near wrist,
    # and the tail tip.
    milk = np.zeros(len(part))
    chest = part == 1
    # Their face mask reaches a few pixels above the closed eyes, so neither
    # eye lies along its edge.
    mask = np.maximum(white, smooth(13, 1, v-blaze)*smooth(64, 46, abs(u))*(1-back))
    milk[chest], milk[face], milk[paws] = (lap*smooth(40, 8, x))[chest], mask[face], 1
    near = paws & (part == 11)
    # Across the forearm, square to it, so it ends in no point at the top.
    milk[near] = smooth(39, 31, x+.65*h)[near]
    milk[tail] = smooth(.66, .86, t)
    # The face lines take the milk of the skin they are drawn on at rest,
    # so on the tuxedo they can turn cream past its white mask.
    milk *= skin
    lines = np.flatnonzero((tags[:, 8] == 1) & np.isin(part, [3, 9, 10]))
    beneath = drawn_on(x, y, h, np.flatnonzero(skin), lines)
    milk[lines] = np.where(beneath >= 0, milk[beneath], 0)

    # Under the chin Front.jpg's lines are the mitten decals. At rest the
    # chin, the mitts and the chest behind them lie a few pixels apart in
    # depth, which would ink a second, fainter line beside each, so this
    # skin asks the renderer for the coarser steps of painted surfaces. So
    # does the far mitten beside the near one: the gap between them is a
    # decal too, and their step would scribble a grey line across it.
    quiet = smooth(214, 222, sx)*smooth(376, 368, sx)*smooth(786, 792, sy)
    quiet *= np.isin(part, [1, 3, 8, 11, 36, 37])

    tags[:, :3] = np.rint(np.clip(rgb, 0, 255))
    tags[:, 11] = np.rint(255*stripes)
    tags[:, 12] = np.rint(255*hair*skin)
    tags[:, 13] = np.rint(255*milk)
    tags[:, 14] = np.rint(255*np.where(tail, turned, neck*(1-weight))*skin)
    # Beside the head line, between the cheek and the chest, the small steps
    # of the skin would ink faint lines along the drawn one once the cat
    # turns, so that skin asks for the coarser steps at every angle, and
    # keeps its rim. The top bit carries that; the chin's quiet, which also
    # greys no rim, fades as the cat turns.
    line, _, _ = head_line(sx, sy)
    steady = (line < 10) & (sy > 728) & np.isin(part, [1, 3])
    tags[:, 15] = (np.rint(127*quiet) + 128*steady)*skin


def brush(rings, phase):
    # Leave the haunch from behind, wrap its lower right side, lean on its
    # front, then drape over the rim and down the walnut wall. Control
    # points are desktop x, y and height, fitted to the concept front view.
    count, sides, _ = rings.shape
    t = np.linspace(0, 1, count)
    knots = np.array([[118,-149,26], [139,-160,19], [143,-185,24], [140,-203,24],
                      [120,-217,24], [91,-215,11], [75,-234,2], [57,-243,-16],
                      [52,-246,-40], [57,-239,-69], [59,-233,-74]], float)
    # A clamped uniform cubic B-spline keeps the bends wider than the brush,
    # sampled by arc length so rings and painted bands stay evenly spaced.
    ends = np.vstack([knots[:1], knots[:1], knots, knots[-1:], knots[-1:]])
    s = np.linspace(0, 1, 30, endpoint=False)[:, None]
    basis = [(1-s)**3/6, (3*s**3-6*s**2+4)/6, (-3*s**3+3*s**2+3*s+1)/6, s**3/6]
    path = np.vstack([sum(b*ends[i+k] for k, b in enumerate(basis))
                      for i in range(len(ends)-3)] + [knots[-1:]])
    arc = np.r_[0, np.linalg.norm(np.diff(path, axis=0), axis=1).cumsum()]
    center = np.column_stack([np.interp(t*arc[-1], arc, axis) for axis in path.T])
    # Curl the hanging end out from the wall with a small second flick,
    # swaying it far enough along the wall that its cap turns past the
    # desktop camera instead of facing it. Keep segment lengths fixed.
    beat = np.clip((phase-.145*t)/.85, 0, 1)
    wave = np.sin(beat*np.pi)**2
    bend = smooth(.5, 1, t)*wave
    curl = bend*(1.25+.3*np.cos(beat*5*np.pi-.25))
    sway = -bend*(.75+.2*np.sin(beat*4*np.pi))
    segments = np.diff(center, axis=0)
    along = unit(segments)
    out = center[1:, :2]/np.linalg.norm(center[1:, :2], axis=1, keepdims=True)
    out = np.column_stack([out, np.zeros(len(out))])
    out = unit(out - np.sum(out*along, axis=1, keepdims=True)*along)
    across = np.cross(along, out)
    direction = along*np.cos(curl[1:, None]) + out*np.sin(curl[1:, None])
    direction = direction*np.cos(sway[1:, None]) + across*np.sin(sway[1:, None])
    lengths = np.linalg.norm(segments, axis=1, keepdims=True)
    center[1:] = center[0] + np.cumsum(direction*lengths, axis=0)
    # Thicken towards the fluffy hanging end, as Front.jpg draws it.
    radius = 12 + 6*np.clip(t/.4, 0, 1) + 12*np.clip((t-.4)/.37, 0, 1)
    # Round both ends. Keep the caps wide enough to survive 1/128-pixel
    # quantization.
    radius *= np.sqrt(1-np.clip((t-.84)/.16, 0, .99)**2)
    radius *= np.sqrt(1-np.clip((.04-t)/.04, 0, .99)**2)
    # Carry the ring frame along the curve so the hanging end, which runs
    # almost vertically, does not spin around the tube.
    tangent = unit(np.gradient(center, axis=0))
    side = np.empty_like(tangent)
    side[0] = unit(np.cross(tangent[0], [0,0,1]))
    for i in range(1, count):
        side[i] = unit(side[i-1] - (side[i-1] @ tangent[i])*tangent[i])
    normal = np.cross(tangent, side)
    theta = np.arange(sides)[:, None]*2*np.pi/sides
    ring = np.cos(theta)*side[:, None] + np.sin(theta)*normal[:, None]
    rings[:] = (center[:, None]+radius[:,None,None]*ring + [0, 0, 216])/100
