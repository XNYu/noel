"""Bake the full app's motion mesh, not the camera, lighting or video."""
from pathlib import Path
import struct
import sys
from types import SimpleNamespace

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from CozyMotion import START
from FrontFit import EAR_LINE, HEAD_LINE, PAINT, SAG, Fit, field, normals
from PawsShape import foot
from PawsTail import PILE, SIDES, TAIL
from Plush import brush, fit_head, settle, tabby
from RefinedShape import rings_for
from SkinAudit import BODY, CONTACT, RADIUS, TOP, bvh, coords, read, triangles, world
from SkinGeometry import face_space, smooth


ROOT = Path(__file__).resolve().parents[1]
SMILE, MOUTH = "Tabby | smile", "Cozy | painted mouth"
CAT = (BODY, SMILE, MOUTH)
DEST = ROOT / "build/paws/Paws.mesh"


def metadata(obj):
    mesh = obj.data
    data = np.zeros((len(mesh.vertices), 16), dtype=np.uint8)
    rgb, part, flags = data[:, :3], data[:, 3], data[:, 4:8]
    if obj.name == TAIL:
        part[:] = 6
        flags[:, 3] = np.rint(255 * np.linspace(0, 1, len(data)))
    elif obj.name == BODY:
        linear = read(mesh.color_attributes["Marmalade"].data, "color", 4, np.float32)
        rgb[:] = np.rint(255 * np.clip(linear[:, :3], 0, 1)**(1/2.2))
        region = read(mesh.attributes["region"].data, "value", 1).ravel()
        part[:] = np.array([1, 3, 11, 8, 36, 37])[region]
        p = coords(mesh)
        x, y, z = p.T
        u, v, h = face_space(p)
        ear = smooth(.24, .56, h)*smooth(.18, .37, abs(u))*smooth(-.26, -.72, x)
        part[ear > .15] = np.where(u[ear > .15] < 0, 4, 5)
        head = smooth(-.25, -.77, x)*smooth(.23, .50, z)
        head[region >= 2] = 0
        breath = smooth(-.54, .20, x)*smooth(1.55, .83, x)*smooth(.55, 1.2, z)
        flags[:, :3] = np.rint(255*np.c_[head, ear, breath])
        data[:, 9] = np.where(u < 0, 0, 1)
        for side, r in rings_for(obj).items():
            if side == ".L":
                data[r, 10] = np.rint(255*smooth(2, 20, np.arange(len(r))))[:, None]
                data[r.max()+1, 10] = 255
    elif obj.name in (SMILE, MOUTH):
        flags[:, 0] = 255
        part[:] = 3 if obj.name == SMILE else 13
        data[:, 8] = 1  # Unlit facial strokes.
        if obj.name == MOUTH:
            rgb[:] = painted_mouth()
        else:
            for poly in mesh.polygons:
                # Unlit, so these are Front.jpg's ink and nose colours as drawn.
                rgb[list(poly.vertices)] = np.array([[60, 38, 8], [231, 120, 76]])[poly.material_index]
        if obj.name == SMILE:
            for i, start in enumerate((0, 906)):
                eye = data[start:start+198]
                eye[:, 3] = 9+i
                eye[:, 9] = np.repeat(np.rint(255*np.linspace(0, 1, 22)), 9)
                eye[:, 10] = np.tile(np.rint(127.5+127.5*np.cos(np.arange(9)*2*np.pi/9)), 22)
                # Whisker strands, bottom to top, and the mouth halves (8, 9),
                # so the fit lays each on its drawn line; 7 marks the brow
                # ticks Front.jpg does not draw.
                data[start+402:start+906, 10] = np.repeat(np.arange(1, 4)+3*i, 168)
                data[start+258:start+402, 10] = 8+i
                data[start+198:start+258, 10] = 7
    else:
        part[:] = 40 if obj.get("joint") == 40 else 26
        data[:, 8] = 2
        data[:, 9] = {"Pine": 0, "Silk": 2, "Cream": 10, "Star": 5}[mesh.materials[0].name]
    return data


def prepare(scene):
    for name in ("Tabby | Velvet", PILE):
        if name in scene.objects:
            scene.objects[name].hide_viewport = True
    scene.frame_set(1)
    return bpy.context.evaluated_depsgraph_get()


def painted_mouth():
    # Unlit, per vertex of CozyFace.mouth's three discs of 13 rings by 40, as
    # the design's yawn paints them: a red mouth, darker at the throat, in a
    # dark rim with a small fang at each upper corner, over a salmon tongue
    # with a darker edge and a paler bulge.
    ring, angle = np.divmod(np.arange(520), 40)
    r = ring/12
    x, z = r*np.cos(np.pi*angle/20), r*np.sin(np.pi*angle/20)
    def mix(a, b, w):
        return np.asarray(a) + (np.subtract(b, a))*w[:, None]
    mouth = mix([172, 40, 32], [112, 26, 24], .85*np.exp(-(x/.55)**2-((z-.05)/.4)**2))
    fang = (np.isin(angle, [6, 14])*np.array([0, 0, 0, 0, 0, 0, 0, .4, .85, 1, 1, 1, 0])[ring]
            + np.isin(angle, [5, 7, 13, 15])*np.array([0, 0, 0, 0, 0, 0, 0, 0, 0, .3, .75, 1, 0])[ring])
    mouth = mix(mouth, [250, 242, 228], fang)
    mouth = mix(mouth, [66, 24, 20], np.where(ring == 12, 1, .5*(ring == 11)*(1-fang)))
    tongue = mix([240, 118, 100], [186, 62, 56], smooth(.75, 1, r))
    bulge = mix([250, 150, 128], [240, 118, 100], smooth(.5, 1, r))
    return np.rint(np.vstack([mouth, tongue, bulge]))


def under(surface, points):
    # The muzzle's depth below each point, along the camera's depth axis.
    hits = [surface.ray_cast((x, -3, z), (0, 1, 0))[0] for x, _, z in points]
    return np.array([np.nan if hit is None else hit.y for hit in hits])


def fit_mouth(points, surface, smile):
    # CozyFace.mouth builds three matching discs. The aperture and tongue
    # follow the jaw together. The third disc is a separate licking key that
    # bulges on the tongue in the yawn.
    aperture, tongue, lick = np.split(points, 3)
    width = np.ptp(aperture[:, 0])
    opening = smooth(.004, .035, width)
    if opening == 0:
        return smile
    # Keep a rim of chin below the mouth. The design's yawn is an egg about
    # as tall as wide, narrower at the top, below the line from the nose:
    # every disc narrows to it about the aperture's centre and lowers from
    # under the nose. While the mouth is open wide the closed mouth's halves
    # shrink behind it, so they do not show at its sides.
    aperture[:, 2] += .10*width
    tongue[:, 2] += .10*width
    centre = aperture[:40, 0].mean()
    top, foot = aperture[:, 2].max(), aperture[:, 2].min()
    # Opened wide, as in the design's yawn, the discs grow from under the
    # nose to 1.3 times as wide and 1.45 times as tall.
    grow = smooth(.03, .25, width)

    def egg(patch, narrow, grow=grow):
        rise = (patch[:, 2]-foot)/(top-foot)
        patch[:, 0] = centre + (1+.3*grow)*narrow*(1.12-.24*np.clip(rise, 0, 1))*(patch[:, 0]-centre)
        patch[:, 2] = top-.12*width - (1+.45*grow)*(1-rise)*(top-foot-.06*width)
    # The bulge and the halves are not laid on the muzzle; they keep their
    # depth above it.
    for patch, narrow, weight, g in ((lick, .72, 1, grow), (smile, .65, smooth(.05, .15, width), 0)):
        if weight:
            moved = patch.copy()
            before = under(surface, moved)
            egg(moved, narrow, g)
            moved = patch + weight*(moved-patch)
            moved[:, 1] += np.nan_to_num(under(surface, moved)-before)
            patch[:] = moved
    egg(aperture, .72)
    egg(tongue, .72)
    # Below the muzzle's front the jaw turns under, and beside the near mitt
    # it folds back in a crease. The mouth shortens from under the nose so
    # that no column of it reaches skin more than 6 px behind the front; it
    # stays an egg, so it does not shear round the jaw when the cat turns.
    nose = aperture[:, 2].max()
    middle = (nose+aperture[:, 2].min())/2
    rim = aperture[480:][aperture[480:, 2] < middle]
    reach = 1
    for x, low in rim[:, [0, 2]]:
        front = surface.ray_cast((x, -3, middle), (0, 1, 0))[0]
        z = middle
        while z > low and front is not None:
            hit = surface.ray_cast((x, -3, z-.001), (0, 1, 0))[0]
            if hit is None or hit.y-front.y > .06:
                reach = min(reach, (nose-z)/(nose-low))
                break
            z -= .001

    def rise(patch):
        patch[:, 2] = nose-reach*(nose-patch[:, 2])
    rise(aperture)
    rise(tongue)
    before = under(surface, lick)
    rise(lick)
    lick[:, 1] += np.nan_to_num(under(surface, lick)-before)
    # Wrap the two ink layers onto the moving muzzle so the cheeks cannot
    # occlude the strokes.
    for patch, offset in ((aperture, .006), (tongue, .011)):
        for point in patch:
            x, y, z = point
            hit = surface.ray_cast((x, -3, z), (0, 1, 0))[0]
            if hit is None or abs(hit.y-y) > .2:
                raise ValueError("Yawn stroke missed the muzzle")
            point[1] += opening*(hit.y-offset-y)
    return smile


def unhide_smile(points, surface, clear=.003, reach=.05):
    # The yawn brings the muzzle forward over the closed mouth's halves before
    # it opens. They come forward along the view to a third of a pixel clear
    # of it, behind the opening laid over it, but never through skin more
    # than 5 px in front of them.
    for point in points:
        seen = surface.ray_cast((point-4*VIEW).tolist(), VIEW.tolist())[3]
        if seen is not None and -reach < seen-4-clear < 0:
            point += (seen-4-clear)*VIEW
    return points


def crossings(p, skin):
    # Overlapping skin triangles that share no vertex.
    tree = bvh(p, skin)
    pairs = np.array(tree.overlap(tree), dtype=int).reshape(-1, 2)
    pairs = pairs[pairs[:, 0] < pairs[:, 1]]
    a, b = skin[pairs[:, 0]], skin[pairs[:, 1]]
    return pairs[~(a[:, :, None] == b[:, None, :]).any((1, 2))]


def falloff(p, hit, reach):
    # Gaussian of the distance to the nearest crossing vertex.
    lo, hi = p[hit].min(0) - 3*reach, p[hit].max(0) + 3*reach
    near = np.flatnonzero(np.all((p > lo) & (p < hi), axis=1))
    d = np.full(len(near), np.inf)
    # Blocks of a few thousand by 256 keep each distance table small.
    for rows in np.array_split(np.arange(len(near)), max(1, len(near)//2048)):
        q = p[near[rows], None]
        for chunk in np.array_split(hit, max(1, len(hit)//256)):
            d[rows] = np.minimum(d[rows], np.sqrt(((q-p[chunk][None])**2).sum(-1)).min(1))
    w = np.zeros(len(p))
    w[near] = np.exp(-.5*(d/reach)**2)
    return np.where(w > .02, w, 0)


def snap(points):
    # The 1/128 desktop pixel grid that pack stores.
    return (np.rint((points*100-[0, -160, 216])*128)/128+[0, -160, 216])/100


def lid_floor(q):
    # The lowest the skin may sit: the lid's top, and past its rim the drape
    # FrontFit fits to, down to the walnut's edge and then rising at 45°.
    over = np.maximum(np.hypot(*q[:, :2].T) - RADIUS, 0)
    return TOP - SAG[1]/SAG[0]*np.minimum(over, SAG[0]/100) + np.maximum(over - SAG[0]/100, 0)


def lift_onto_lid(q):
    # How far each point rises so nothing sinks into the lid or below its
    # drape. Each point near a sunk patch rises by the deepest sinking around
    # it, fading over a few pixels, so stacked layers move together and keep
    # their order.
    deficit = np.maximum(lid_floor(q)-q[:, 2], 0)
    sunk = np.flatnonzero(deficit)
    if not len(sunk):
        return deficit
    near = np.flatnonzero(falloff(q, sunk, .04))
    lift = deficit.copy()
    for chunk in np.array_split(near, max(1, len(near)//256)):
        d2 = ((q[chunk, None]-q[sunk][None])**2).sum(-1)
        lift[chunk] = np.maximum(lift[chunk], (deficit[sunk]*np.exp(-.5*d2/.04**2)).max(1))
    return lift


def untangle(frames, offset, skin, start, guess=None, floor=False):
    # The unfitted samples should not cross themselves (if one does, the
    # last check fails loudly), so around each crossing the fitted offsets
    # relax towards their average over its neighbours there, widening while
    # crossings persist. Then win back what stays clean. Each sample is
    # tested on the packed grid, as stored, and swollen there by .06 px, so
    # facing sheets keep a gap through the yawn. A guess starts the
    # relaxation elsewhere.
    # With a floor every step is held on the lid and its drape, and the last
    # resort shrinks towards the unfitted sample lifted onto them.
    p, off = frames[0][:start], offset[:start]
    raw = off.copy()
    if guess is not None:
        off[:] = guess[:start]
    base = np.zeros_like(off)
    if floor:
        base[:, 2] = lift_onto_lid(p)

    def on_lid(off):
        if floor:
            off[:, 2] = np.maximum(off[:, 2], lid_floor(p+off)-p[:, 2])
        return off

    on_lid(off)

    def crossing(off):
        hits = []
        for f in frames:
            q = snap(f[:start]+off)
            hits += [crossings(q, skin), crossings(q+.0006*normals(q, skin), skin)]
        return np.vstack(hits)

    # With a floor only the lifted patches need clearing, so stay local.
    sigma, best, stuck, top = .03, None, 0, .06 if floor else .2
    for _ in range(200):
        hits = crossing(off)
        if not len(hits):
            break
        if best is None or len(hits) < best:
            best, stuck = len(hits), 0
        else:
            stuck += 1
        if stuck >= 2:
            sigma, stuck, best = min(sigma*1.4, top), 0, None
        w = falloff(p, np.unique(skin[hits]), 2*sigma)
        region = np.flatnonzero(w)
        w = w[region, None]
        lo, hi = p[region].min(0) - 3*sigma, p[region].max(0) + 3*sigma
        near = np.flatnonzero(np.all((p > lo) & (p < hi), axis=1))
        off[region] += w*(field(p[near], off[near], np.ones(len(near)), p[region], sigma)-off[region])
        if sigma >= top and stuck:
            off[region] = base[region]+(off[region]-base[region])*(1-.3*w)
        on_lid(off)
    else:
        if len(hits := crossing(off)):
            raise ValueError(f"Refitted skin still crosses itself in {len(hits)} places")
    if np.array_equal(off, raw):
        return
    for beta in (1, .75, .5, .25, .125):
        held = np.zeros(start)
        for _ in range(8):
            # Tested in the precision it is stored in.
            trial = on_lid((off + (beta*(1-held))[:, None]*(raw-off)).astype(off.dtype))
            hits = crossing(trial)
            if not len(hits):
                off[:] = trial
                break
            held = np.maximum(held, falloff(p, np.unique(skin[hits]), 2*sigma))


def rest_on_lid(frames, offset, skin, start, guess=None):
    # Untangle freely, then lift whatever sank into the lid or below its
    # drape back up, its neighbours easing up with it, and clear what the
    # lift touched without letting anything sink again.
    untangle(frames, offset, skin, start, guess)
    lift = lift_onto_lid(frames[0][:start]+offset[:start])
    if lift.any():
        offset[:start, 2] += lift
        untangle(frames, offset, skin, start, floor=True)


def lay_strokes(points, offset, skin, start, proud):
    # Keep each facial stroke at the same height above the refitted skin.
    # Whiskers and the mouth, moved onto Front.jpg's lines, instead come
    # forward to a set height wherever the skin there would hide them,
    # along the view so they stay on their drawn rows.
    before = bvh(points[:start], skin)
    after = bvh(points[:start]+offset[:start], skin)
    for i in range(start, len(points)):
        x, y, z = points[i]
        q = points[i]+offset[i]
        if proud[i]:
            seen = after.ray_cast((q-4*VIEW).tolist(), VIEW.tolist())[3]
            if seen is not None:
                offset[i] += (min(4, seen-proud[i])-4)*VIEW
            continue
        moved = after.ray_cast((q[0], -3, q[2]), (0, 1, 0))[0]
        hit = before.ray_cast((x, -3, z), (0, 1, 0))[0]
        if hit is None or moved is None or abs(hit.y-y) > .1 or abs(moved.y-q[1]) > .1:
            continue
        offset[i, 1] = moved.y-(hit.y-y)-y


# Front.jpg's mitten ink in its own pixels, traced from its dark lines:
# each line's centre, its width along it, the paws it lies on and, where
# the fitted paw ends short of the drawn line, the way into the paw to
# follow its edge instead, up to a few pixels. Two toe creases on each
# mitten thicken as they reach the lid.
CREASE = (.5, .7, .85, 1, 1.1, 1.15, 1.05, .8)
MITTEN_INK = (
    (((296.6, 814.8), (298.4, 816.5), (299.9, 818), (300.9, 820), (301.4, 822), (301.5, 823.5), (301.1, 825),
      (300.4, 826.3)), CREASE, (8, 11), None),
    (((306.8, 813), (308.2, 814.5), (309.3, 816), (310.2, 817.5), (310.6, 819.5), (310.7, 821.5), (310.5, 823.2),
      (309.9, 824.8)), CREASE, (8, 11), None),
    (((328.6, 811.3), (327.5, 812.5), (326.6, 813.8), (325.8, 815.5), (325.4, 817.5), (325.25, 819.5), (325.4, 821.5),
      (326.3, 823.5), (327.2, 825.2)), (.5, .65, .8, .9, 1, 1.1, 1.15, 1.05, .8), (8, 11), None),
    (((340.6, 812.3), (339.6, 813.5), (338.6, 814.5), (337.7, 815.5), (336.9, 817), (336.3, 819), (335.8, 821), (336, 823),
      (336.7, 824.8), (337.6, 826)), (.5, .6, .7, .8, .9, 1, 1.1, 1.15, 1.05, .8), (8, 11), None),
    # The far mitten's top under the chin, then the gap between the two. The
    # chin hangs a little lower than Front.jpg draws it, so the line lies
    # just below its edge, as wide as Front.jpg draws it; from x 300 it is
    # drawn a little higher, under the chin, so that it keeps that width
    # below the edge, not just the part of it left in view. About x 287 and
    # past 307 the mitten turns too steeply away for a ribbon that wide,
    # which breaks there, so it narrows.
    (((281, 803.1), (285, 802.9), (289, 802.9), (293, 803.2), (297, 803.7), (300.5, 803.9), (304, 804.5), (307, 806.6),
      (309.6, 807.9), (311.8, 809), (313, 809.9)), (.6, 1.1, .9)+(1.8,)*4+(1.4,)+(1.1,)*3, (8,), (0, 1, 4)),
    (((313, 809.9), (314.4, 811.2), (315.5, 812.8), (316.3, 814.6)), (1.8, 1.8, 1.8, 1.8), (8, 11), None),
    # The near mitten's forearm's far edge.
    (((363.5, 790.5), (364.2, 792.5), (365, 794.5), (365.5, 796.5), (366.5, 798.5), (368, 800.5), (369.5, 802.5),
      (370.5, 804.5), (371, 806.5), (371.5, 808.5), (371.2, 810.5), (370.5, 812.5), (370, 814.5), (368.5, 816.5),
      (366.5, 818.5), (364, 820.5)), (.6, .9)+(1.2,)*12+(1, .7), (11,), (-1, 0, 4)),
    # Where the near mitten meets the lid; the far one lifts off it to yawn.
    (((318, 825.4), (325, 825.9), (335, 826), (345, 825.6), (355, 824.8), (362, 823.5)),
     (1.6,)*4+(1.4, .6), (11,), (0, -1, 4)))
# Lines Front.jpg draws for its own view alone, which fade as the cat turns
# away from it (Paws.metal): the gap between the mitts, filled dark down to
# the lid on the far one up to the near one's edge, which the yawn moves by
# under 4 px, so it stays as the yawn parts them; the near mitten's
# top, which turned away lies inside the paw, the silhouette drawing it
# there, going on past the paw along the head's edge over the chest up to
# the cheek; and the haunch's front edge, broken where the drawing breaks
# it. Beside the near mitten the far one turns away from the camera, too
# steeply for a ribbon much wider than a pixel to lie on it, so there the
# gap is filled by thin ribbons side by side, the last kept just inside the
# far mitten's edge.
GAP = ((317.5, 813.5), (317.75, 814.5), (318, 815.5), (318.25, 816.5), (318.5, 817.5), (318.75, 818.5), (319, 819.5),
       (319.5, 820.5), (319.75, 821.5))
FRONT_INK = (
    (((316.2, 813.5), (316.2, 815.5), (316.1, 817.5), (315.9, 819.5), (315.6, 821.5), (315.4, 823)),
     (1, 1.2, 1.5, 2, 2.6, 3.2), (8,), (-1, 0, 4), 64),
    (tuple((x+.4, y) for x, y in GAP[:-1]), (.9,)*8, (8,), (-1, 0, 2), 64),
    (tuple((x-1.25, y) for x, y in GAP[1:]), (.9,)*8, (8,), None, 64),
    (tuple((x-2.05, y) for x, y in GAP[2:]), (.9,)*7, (8,), None, 64),
    (((318.4, 812.5), (318.6, 810.4), (319.5, 808.4), (320.6, 807.2), (322.5, 805.5), (324.5, 803.5), (326.5, 801.5),
      (328.5, 799.6), (330.5, 798.3), (332.5, 797.3), (334.5, 796.4), (336.5, 795.7), (338.5, 795.1)), (1.2,)*13,
     (11,), (0, 1, 7), 64),
    (((338.5, 795.1), (340.5, 794.6), (342.5, 793.6), (344.5, 792.3), (346.5, 790.8), (348.5, 789.2), (350.5, 787.5),
      (352.5, 785.5)), (1.2,)*5+(1.1, .9, .6), (1,), (0, 1, 7), 64),
    (((386.6, 763), (385.8, 764), (384.9, 766), (384.2, 768), (383.5, 770), (383, 772), (382.4, 774), (381.9, 776),
      (381.6, 778), (381.5, 779)), (.9, 1, 1.05, 1, 1.1, .9, .9, .8, .8, .55), (1, 11, 36), None, 64),
    (((382.1, 782), (381.8, 783), (381.7, 785), (381.9, 786.3), (383, 787.1), (384.1, 787.9), (384.2, 790),
      (384.8, 792), (385.2, 794), (386.6, 796), (388.4, 798), (389.5, 800), (391.2, 802), (392.9, 804), (394.5, 806)),
     (.45, .55, .6, .55, .5, .55, .75, .95, .7, .8, .75, .65, .9, .8, .7), (1, 11, 36), None, 64))
# Where the yawn lifts the chin clear of the far mitten, its yawn draws the
# mitten's top, at rest hidden under the chin: traced on the yawn's own
# sample, the line shows only as the paw moves out of its rest place.
YAWN = 190
YAWN_INK = (
    (((234, 788), (236, 786.3), (239, 786), (243, 785), (248, 785.5), (252, 786), (256, 787.8), (260, 788.3), (264, 789),
      (268, 790), (272, 791), (275, 792), (277, 793), (278.5, 794.5), (280, 796.8), (284, 797), (288, 797),
      (292, 797.3), (296, 798.1), (300, 799.7), (303, 799.2), (306, 799.2), (308, 801), (310, 803.3), (312, 804.8)),
     (.5, .8)+(1.1,)*21+(1, .8), (8,), (0, 1, 4)),)
# The head line is drawn on the cheek rather than as a step in depth, so it
# stays on the cheek as the cat turns; its ink.
HEAD_INK = (88, 42, 10)
# Front.jpg's line inside each ear, between its pink and its fur, and the
# edges that point its nose down to the mouth, in the head line's ink, and
# whether each runs along a fold.
FACE_INK = (
    (EAR_LINE, 1.8, (4,), False),
    # The far ear's line keeps its width down to the fur, as Front.jpg draws it.
    (((317.2, 689.5), (316.4, 691.5), (315.7, 694.5), (315, 696.5), (314.35, 698.5), (313.55, 700.5), (312.75, 702.5),
      (312, 704.5), (311.5, 706.5), (310.75, 708.5), (310.2, 710.5), (309.5, 712.5), (309.3, 714.5), (308.8, 716.5),
      (308.7, 718.5), (308.6, 720.5)),
     (1,)+(1.6,)*15, (5,), True),
    # The nose's two lower edges, from its corners to its point, tucked
    # under the nose itself, which stands further off the skin.
    (((304.8, 781.2), (307.5, 782.7), (309.5, 783.6), (311.5, 784.5), (312.8, 785.4)), (1, 1.8, 2.4, 2.6, 2.4),
     (3,), False),
    (((318.2, 778.4), (317.6, 780), (316.5, 781.7), (315.2, 783.1), (313.9, 784.3), (312.8, 785.4)),
     (1, 1.6, 2, 2.4, 2.6, 2.4), (3,), False))
# Front.jpg's line along the far ear's back edge, over the body, on down
# to the head line. At rest the ear lies too close to the body for finish()
# to ink a step there, so it is drawn just inside the ear's edge. Across the
# ear's ragged foot, where the head shows through, a second ribbon cast on
# the head too carries it on. Turned away, the silhouette inks that edge and
# the line would run beside it, so Paws.metal hides it from its tip down as
# the cat turns from about 9 to 19 degrees.
EAR_EDGE = ((330.4, 699.5), (330.8, 702.5), (331.3, 705.5), (331.9, 708.5), (332.5, 711.5), (333.1, 714.5),
            (333.5, 717.5), (333.6, 720.5), (333.9, 723.5), (333.8, 726.5), (334.6, 728.5))
VIEW = np.array([0, .98953, -.14433])
# A ribbon spans at most 5 px of depth: past that it lies on two skins, or
# on one seen grazing.
STEP = .05


def decals(poses, tags, faces, skin):
    """Cast the mitten, head, ear and nose lines from the desktop camera
    onto the skin. Each ribbon vertex rides its skin triangle, so every sample
    carries it."""
    trees = {0: bvh(poses[0], skin)}
    rows, hits, inks, rims, samples, flags, fades = [], [], [], [], [], [], []
    # Each line, its widths in pixels (traced, or a brush's widest), the parts
    # it is drawn on, the way into the paw or head, its ink, whether it runs
    # along a rim or fold and whether it fades as the cat turns. The head line
    # takes Front.jpg's warmer brown there and lies on the head alone.
    # Some lines are cast on a later sample, and some show only at the front,
    # and of these one only as the yawn moves it (tag byte 14: 64 or 255).
    for line, widths, parts, inward, ink, rim, sample, flag, fade in [
            *((np.array(m), w, p, i, (60, 38, 8), False, 0, 0, False) for m, w, p, i in MITTEN_INK),
            *((np.array(m), w, p, i, (60, 38, 8), False, 0, g, False) for m, w, p, i, g in FRONT_INK),
            *((np.array(m), w, p, i, (60, 38, 8), True, YAWN, 255, False) for m, w, p, i in YAWN_INK),
            (HEAD_LINE, 2.2, (3,), (-1, 0, 3), HEAD_INK, True, 0, 0, False),
            *((np.array(m), w, p, None, HEAD_INK, r, 0, 0, False) for m, w, p, r in FACE_INK),
            (np.array(EAR_EDGE[:10]), (1,)+(1.8,)*9, (5,), (-1, 0, 5), HEAD_INK, True, 0, 0, True),
            (np.array(EAR_EDGE[8:]), (1.8,)*3, (5, 3), (-1, 0, 5), HEAD_INK, True, 0, 0, True)]:
        if sample not in trees:
            trees[sample] = bvh(poses[sample], skin)
        tree = trees[sample]
        step = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
        s = np.linspace(0, step[-1], int(step[-1]/.5)+2)
        centre = np.c_[np.interp(s, step, line[:, 0]), np.interp(s, step, line[:, 1])]
        tangent = np.gradient(centre, axis=0)
        across = np.c_[-tangent[:, 1], tangent[:, 0]]/np.linalg.norm(tangent, axis=1)[:, None]
        # A brush line, thinner where it starts and lifts.
        width = (np.interp(s, step, widths) if np.ndim(widths)
                 else widths*(.4+.6*np.sqrt(np.sin(np.pi*s/s[-1]))))
        *way, reach = inward or (0, 0, 0)
        way = np.array(way)

        def cast(point):
            # The skin first seen through this pixel, if it is one of the parts
            # and stands half a pixel clear of the lid or its drape: the line
            # rides 0.35 px off the skin and would sink into them below that.
            h = (796.6-point[1]+.14433*400)/.98953
            loc, _, index, _ = tree.ray_cast(((point[0]-341)/100, -4, (h+216)/100), VIEW.tolist())
            if (index is not None and tags[skin[index, 0], 3] in parts
                    and loc.z > lid_floor(np.array([loc]))[0]+.005):
                return index, np.array(loc)

        def inside(point, into, w):
            # The first skin a little way in from this point.
            return next((hit for t in np.arange(into, into+w+.01, .25) if (hit := cast(point+t*way))), None)

        row = []
        for k, (mid, w, out) in enumerate(zip(centre, width, across)):
            pair = [cast(mid-.5*w*out), cast(mid+.5*w*out)]
            if reach:
                # Off its part where Front.jpg draws it, the whole line lies
                # just inside the part's edge.
                t = next((t for t in np.arange(0, reach+.01, .25) if cast(mid+t*way)), None)
                into = None if t is None else t+w/2 if t else 0
                pair = [None, None] if into is None else [inside(mid+side*w*out, into, w) for side in (-.5, .5)]
            # Where the line runs along an overlap, its edges would lie on two
            # skins far apart in depth; both move onto the nearer one instead,
            # the line sliding over to it by up to 1.5 px, or it breaks there.
            # A line kept inside its skin's edge slides from there.
            if None not in pair and abs((pair[0][1]-pair[1][1]) @ VIEW) > STEP:
                near = 1 if pair[1][1] @ VIEW < pair[0][1] @ VIEW else -1
                seek = (lambda point: inside(point, into, w)) if reach else cast
                for shift in (.25, .5, .75, 1, 1.25, 1.5, None):
                    pair = [None, None] if shift is None else [seek(mid+(near*shift+side*w)*out) for side in (-.5, .5)]
                    if None in pair or abs((pair[0][1]-pair[1][1]) @ VIEW) <= STEP:
                        break
            for hit in pair:
                row.append(len(hits) if hit else -1)
                if hit:
                    hits.append(hit)
                    inks.append(ink)
                    rims.append(rim)
                    samples.append(sample)
                    flags.append(flag)
                    # The ear's edge fades row by row from its tip, so it
                    # shortens into the line it meets rather than breaking up.
                    fades.append(1+round(126*(EAR_EDGE[-1][1]-mid[1])/(EAR_EDGE[-1][1]-EAR_EDGE[0][1])) if fade else 0)
        rows.append(np.array(row).reshape(-1, 2).T)
    index = np.array([i for i, _ in hits])
    tri = skin[index]
    a, b, c = poses[np.array(samples)[:, None], tri].transpose(1, 0, 2)
    q = np.array([p for _, p in hits])
    # Barycentric weights of each hit on its triangle.
    n = np.cross(b-a, c-a)
    area = np.einsum("ij,ij->i", n, n)
    bary = np.c_[np.einsum("ij,ij->i", np.cross(c-b, q-b), n),
                 np.einsum("ij,ij->i", np.cross(a-c, q-c), n)]/area[:, None]
    bary = np.c_[bary, 1-bary.sum(axis=1)]
    facing = -np.sign(n @ VIEW)
    corners = poses[:, tri]
    normal = np.cross(corners[:, :, 1]-corners[:, :, 0], corners[:, :, 2]-corners[:, :, 0])
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    # A third of a pixel off the skin clears the cap's ridges; far too little for ink.
    lines = np.einsum("fmkd,mk->fmd", corners, bary)+.0035*facing[:, None]*normal
    # Along the cheek's rim and the far ear's fold a ribbon two vertices across
    # would dip under the curve; such a line lies 0.6 px nearer the desktop
    # camera, a fixed shift that turns sideways with the cat.
    lines[:, np.array(rims)] -= .006*VIEW
    decal = np.zeros((len(hits), 16), np.uint8)
    decal[:, :3] = inks
    decal[:, 3] = tags[tri[np.arange(len(tri)), bary.argmax(axis=1)], 3]
    # Same neck, ear, breath and tail weights as the fur under it, and the
    # same ear to twitch with.
    decal[:, 4:8] = np.rint(np.einsum("mkc,mk->mc", tags[tri, 4:8].astype(float), bary))
    decal[:, 8] = 1
    decal[:, 9] = tags[tri[np.arange(len(tri)), bary.argmax(axis=1)], 9]
    decal[:, 14] = flags
    # The line the yawn shows fades in by how far it has moved each vertex
    # of it, against the most it moves it, in tenths of a pixel.
    moves = decal[:, 14] == 255
    reach = 100*np.linalg.norm(lines-lines[0], axis=2).max(axis=0)
    decal[moves, 15] = np.clip(np.rint(10*reach[moves]), 1, 255)
    # A line that fades as the cat turns lies on the far ear alone, its rows'
    # order in its strand byte's top half, which no other decal there uses.
    fades = np.array(fades)
    decal[fades > 0, 3] = 5
    decal[fades > 0, 10] = 127+fades[fades > 0]
    quads = []
    depth = q @ VIEW
    for (left, right) in rows:
        for k in range(left.size-1):
            v = left[k], right[k], left[k+1], right[k+1]
            # Nor does a ribbon bridge a step in depth along the line.
            if min(v) >= 0 and np.ptp(depth[list(v)]) <= STEP:
                quads += [(v[0], v[1], v[2]), (v[1], v[3], v[2])]
    # Only the hits a ribbon uses become vertices, after the skin's.
    quads = np.array(quads, int).reshape(-1, 3)
    used = np.unique(quads)
    renumber = np.full(len(hits), -1)
    renumber[used] = poses.shape[1] + np.arange(len(used))
    return (np.concatenate([poses, lines[:, used].astype(poses.dtype)], axis=1), np.vstack([tags, decal[used]]),
            np.vstack([faces, renumber[quads].astype("<u4")]))


def bake():
    scene = bpy.context.scene
    graph = prepare(scene)
    gift = scene.objects["Paws | Gift 26"]
    parcels = list(gift.children) + [o for o in scene.objects if o.name.startswith("Paws | lower")]
    objects = [scene.objects[n] for n in (*CAT, TAIL)] + parcels
    tags = np.vstack([metadata(o) for o in objects])
    offsets = np.cumsum([0]+[len(o.data.vertices) for o in objects])
    faces = np.vstack([triangles(o.data)+i for i, o in zip(offsets, objects)]).astype("<u4")
    # Front.jpg draws no brow ticks above the closed eyes.
    faces = faces[~((tags[faces, 3] == 3) & (tags[faces, 10] == 7)).any(axis=1)]
    # Use only the sleeping shape from Paws. Keep it separate from the
    # transferred poses so fitting the first frame cannot change the bind.
    bind = np.vstack([world(coords(o.evaluated_get(graph).data), o.matrix_world) for o in objects])
    poses = np.empty((241, len(tags), 3), dtype=np.float32)

    # Cozy has identical skin topology. Transfer front-paw sections in the
    # current wrist frame, not as an unrotated offset on a raised foreleg.
    bpy.ops.wm.open_mainfile(filepath=str(ROOT/"Art/Noel-Cozy.blend"), use_scripts=False)
    scene = bpy.context.scene
    graph = prepare(scene)
    rig = scene.objects["Feline"]
    body = scene.objects[BODY]
    rings = rings_for(body)
    # Fade out before the hip crease so the tucked haunch stays planted.
    transfer = smooth(.29, .05, coords(body.data)[:, 0])
    # Carry the full shoulder socket along with its sleeve on both sides.
    i, j = read(body.data.edges, "vertices", 2).T
    i, j = np.r_[i, j], np.r_[j, i]
    for _ in range(18):
        for r in rings.values():
            transfer[r] = 1
            transfer[r.max()+1] = 1
        transfer = np.maximum(transfer, np.bincount(i, transfer[j])/np.bincount(i))
    transfer = transfer[:, None]
    np.testing.assert_array_equal(faces[:len(triangles(body.data))], triangles(body.data))
    prop = bvh(bind, faces[faces[:, 0] >= offsets[4]])
    skin = faces[faces[:, 0] < offsets[1]]
    rest = bind[:len(body.data.vertices)]
    head = np.ones(offsets[3])
    group = body.vertex_groups["Head"].index
    for vertex in body.data.vertices:
        head[vertex.index] = sum(g.weight for g in vertex.groups if g.group == group)
    head = smooth(.42, .98, head)
    pivot = bind[np.isin(tags[:, 3], [9, 10])].mean(axis=0)
    mouth = slice(offsets[2], offsets[3])
    # The mouth's halves; the closed eyes beside them keep their v in the
    # same byte.
    smile = offsets[1] + np.flatnonzero((tags[offsets[1]:offsets[2], 3] == 3)
                                        & np.isin(tags[offsets[1]:offsets[2], 10], [8, 9]))
    upper = slice(0, offsets[3])
    transforms = []
    for t, target in enumerate(poses[150:]):
        scene.frame_set(START["yawn"]+t)
        bones = rig.evaluated_get(graph).pose.bones
        p = coords(body.evaluated_get(graph).data)
        for side, ring in rings.items():
            load = 1-smooth(.005, .11, bones["Wrist"+side].head.z-.205)
            foot(p, ring, side, bones, load, 1)
        if t == 0:
            offset = rest - world(p, rig.matrix_world)
        target[:len(p)] = rest+transfer*(world(p, rig.matrix_world)+offset-rest)
        for i, name in enumerate(CAT[1:], 1):
            target[offsets[i]:offsets[i+1]] = world(coords(scene.objects[name].evaluated_get(graph).data),
                                                     rig.matrix_world)
        target[offsets[3]:] = bind[offsets[3]:]
        if t in (0, 90):
            assert np.max(abs(target-bind)) < .0001
            target[:] = bind
        transforms.append(np.asarray(rig.matrix_world @ bones["Head"].matrix))
    inverse = np.linalg.inv(transforms[0])
    # Refit the settled sleeping shape once. Every sample carries the same
    # offsets, so the yawn keeps its bones and timing.
    points = poses[150, upper]
    settle(points)
    settled = points.copy()
    anchor = pivot[None].copy()
    settle(anchor)
    fit = Fit(points, skin, tags[upper], anchor[0])
    # The fit brings skin together that the bones move apart, such as the
    # chest over the far forearm. Below the head, the yawn moves the skin
    # by its average over the refitted neighbourhood instead.
    start = offsets[1]
    fitted = points[:start]+fit.offset[:start]
    trunk = 1-head[:start, None]
    for target in poses[151:240]:
        motion = target[:start]-bind[:start]
        target[:start] += trunk*(field(fitted, motion, np.ones(start), fitted, .06)-motion)
    rest_on_lid([points[:start]], fit.offset, skin, start)
    hair = (tags[upper, 3] == 3) & np.isin(tags[upper, 10], [1, 2, 3, 4, 5, 6, 8, 9])
    lay_strokes(points, fit.offset, skin, start, .008*hair)
    # Turned, the flared left cheek meets the underside of the jaw in a
    # point. The skin around that corner smooths out, so the cheek is round.
    rounded = points[:start]+fit.offset[:start]
    crown = tags[:start, 3] == 3
    jaw = crown*np.exp(-np.sum((rounded*100-[-106, -196, 239])**2, axis=1)/16**2)
    edges = skin[np.all(tags[skin, 3] == 3, axis=1)][:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)
    edges = np.unique(np.sort(edges, axis=1), axis=0)
    count = np.bincount(edges.ravel(), minlength=start)
    jaw *= count > 0
    count = np.maximum(count, 1)[:, None]

    def spread(w):
        return np.bincount(edges.T.ravel(), np.r_[w[edges[:, 1]], w[edges[:, 0]]], minlength=start)/count[:, 0]

    def mean(p):
        # Each head vertex's neighbours' mean position.
        return np.column_stack([spread(c) for c in p.T])

    for _ in range(40):
        rounded += .5*jaw[:, None]*(mean(rounded)-rounded)
    fit.offset[:start] = rounded-points[:start]
    points += fit.offset
    fitted = points[:start].copy()
    near = field(fitted, head[:start, None], np.ones(start), fitted, .08)[:, 0]
    seam = np.flatnonzero(near > .01)
    fix = np.zeros_like(fitted)
    unfitted = SimpleNamespace(offset=np.zeros_like(fit.offset), pivot=np.zeros(3))
    carry = ((1-head[seam])*smooth(.01, .05, near[seam]))[:, None]
    # Lifted, the jaw would show the straight crease the rest fit pressed
    # onto the mitts. Under the open mouth it hangs in a round chin instead,
    # and the cheek's corner above the crease draws back. The cheek's flare
    # behind the corner stays, so the face keeps its proportions.
    x, y, z = (fitted*100).T
    chin = crown*np.cos(np.pi/2*np.clip((x+52)/64, -1, 1))**2*smooth(256, 242, z)*smooth(-150, -172, y)
    for _ in range(20):
        chin = crown*(.5*chin+.5*spread(chin))
    chin = .08*chin[:, None]*[0, -.3, -1]
    corner = crown*np.exp(-np.sum((fitted*100-[-116, -185, 239])**2, axis=1)/12**2)*smooth(-160, -184, y)
    corner = .06*corner[:, None]*[0, 1, 0]
    hangs = np.flatnonzero(np.linalg.norm(chin, axis=1) > 1e-5)
    hang, ups, before = np.ones(start), np.zeros(91), {}

    def touching(t, offset):
        return set(map(tuple, crossings(snap(poses[150+t, :start]+offset), skin)))

    def lips(t, target):
        surface = bvh(target[:len(rest)], skin)
        target[smile] = unhide_smile(fit_mouth(target[mouth], surface, target[smile]), surface)
        if prop.overlap(surface):
            raise ValueError(f"Desktop fitting crosses gift at sample {t}")

    # In the yawn the head lifts off the mitts and shows more of the
    # underside of its jaw, so while it is up that corner smooths out further.
    for t, target in enumerate(poses[150:]):
        points = target[upper]
        if t == 90:
            settle(points)
            points += fit.offset
        elif t:
            bare = points.copy()
            fit_head(bare, head, transforms[t] @ inverse, pivot, bind[upper], settled, unfitted)
            fit_head(points, head, transforms[t] @ inverse, pivot, bind[upper], poses[150, upper], fit)
            # Just below the head the skin moves with its neighbours, so
            # the neck does not fold where the fit packed it tight.
            moved = points[seam]-fitted[seam]
            points[seam] = fitted[seam] + moved + carry*(field(fitted[seam], moved, np.ones(len(moved)),
                                                               fitted[seam], .08)-moved)
            # Where the fit would cross itself, its offsets from the same
            # sample without it relax, as at rest. Each sample starts from
            # the last one's fix, so the fix eases in and out with the motion.
            moved = points[:start]-bare[:start]
            rest_on_lid([bare], moved, skin, start, moved+fix)
            fix = bare[:start]+moved-points[:start]
            points[:start] = bare[:start]+moved
            # The jaw's smoothing and the chin's hang below may cross no skin
            # this fit leaves clear.
            before[t] = touching(t, 0)
            weight = .5*smooth(0, 30, 100*(points[:start][crown, 2]-fitted[crown, 2]).mean())*jaw[:, None]
            for _ in range(40 if weight.any() else 0):
                points[:start] += weight*(mean(points[:start])-points[:start])
            # The chin hangs no closer than 3 px to the skin below it, past
            # the head's own.
            ups[t] = smooth(0, 20, 100*(points[:start][crown, 2]-fitted[crown, 2]).mean())
            room = bvh(points[:start], skin)
            for i in hangs if ups[t] else ():
                length = ups[t]*np.linalg.norm(chin[i])
                way = chin[i]/np.linalg.norm(chin[i])
                gone, end = .0005, length+.0305
                while gone < end and (hit := room.ray_cast((points[i]+gone*way).tolist(), way.tolist(),
                                                           end-gone))[2] is not None:
                    gone += hit[3]
                    if tags[skin[hit[2], 0], 3] != 3:
                        hang[i] = min(hang[i], np.clip((gone-.03)/length, 0, 1))
                        break
                    gone += .0005
        else:
            # The rest sample fits its mouth first: the others carry the head
            # from it, and each refits its own once the chin hangs.
            lips(t, target)
    # It hangs by the same share at every sample, so it moves with the lift
    # alone, and eases off wherever it would cross the skin anew.
    for _ in range(12):
        hang = np.minimum(hang, .5*hang+.5*spread(hang))
    for tries in range(11):
        bad = [np.array(sorted(touching(t, ups[t]*hang[:, None]*(chin+corner))-before[t]), dtype=int).reshape(-1, 2)
               for t in np.flatnonzero(ups)]
        bad = np.unique(skin[np.vstack([np.empty((0, 2), int), *bad])])
        if not len(bad):
            break
        if tries == 10:
            raise ValueError(f"The yawn's jaw and chin still cross the skin at {len(bad)} vertices")
        hang *= 1-falloff(fitted, bad, .04)
    for t, target in enumerate(poses[151:], 1):
        target[:start] += ups[t]*hang[:, None]*(chin+corner)
        lips(t, target)
    tail = poses[:, offsets[3]:offsets[4]].reshape(len(poses), -1, SIDES, 3)
    brush(tail[150], 0)
    tail[151:] = tail[150]
    poses[:150] = poses[150]
    for t in range(1, 150):
        brush(tail[t], t/150)
    return decals(poses, tags, faces, skin)


def keyframes(poses, skin, start):
    # Split each clip at the worst chord error in desktop pixels, then
    # wherever the skin blended between two packed keys would cross itself
    # or dip into the lid or below its drape.
    keys = {0, 150, 240}
    def split(a, b):
        if b <= a+1:
            return
        first, delta = poses[a], (poses[b]-poses[a])/(b-a)
        error, i = max((np.max(np.abs(poses[t]-first-delta*(t-a))), t) for t in range(a+1, b))
        if error > .0025:
            keys.add(i)
            split(a, i)
            split(i, b)
    boundaries = sorted(keys)
    for a, b in zip(boundaries, boundaries[1:]):
        split(a, b)
    while True:
        boundaries, crossed = sorted(keys), set()
        for a, b in zip(boundaries, boundaries[1:]):
            first, last = snap(poses[a, :start]), snap(poses[b, :start])
            for t in range(a+1, b):
                q = first+(last-first)*(t-a)/(b-a)
                if (len(crossings(q, skin)) or len(crossings(q+.0006*normals(q, skin), skin))
                        or np.any(q[:, 2] < lid_floor(q)-CONTACT)):
                    crossed.add(t)
                    break
        if not crossed:
            return boundaries
        keys |= crossed


def pack(points, faces):
    # 1/128 desktop pixel; two bytes of octahedral smooth normal.
    a, b, c = points[faces].transpose(1, 0, 2)
    n = np.cross(b-a, c-a)
    normals = np.column_stack([np.bincount(faces.ravel(), np.repeat(v, 3), minlength=len(points))
                               for v in n.T])
    normals /= np.maximum(abs(normals).sum(axis=1, keepdims=True), 1e-14)
    xy = normals[:, :2]
    folded = (1-abs(xy[:, ::-1]))*np.where(xy < 0, -1, 1)
    uv = np.where(normals[:, 2:] < 0, folded, xy)
    xyz = np.rint((points*100-[0, -160, 216])*128)
    assert np.isfinite(xyz).all() and abs(xyz).max() < 32768
    packed = np.empty((len(points), 4), dtype="<i2")
    packed[:, :3] = xyz
    packed.view("u1")[:, 6:] = np.rint(127.5*(uv+1))
    return packed


if __name__ == "__main__":
    assert Path(bpy.data.filepath) == ROOT/"Art/Noel-Paws.blend"
    frames, vertices, indices = bake()
    start = np.flatnonzero(vertices[:, 8] == 1)[0]
    keys = keyframes(frames, indices[indices[:, 0] < start], start)
    # The coat paints the skin's bytes; the decals keep their own fades.
    decal = vertices[:, 8] == 1
    fades = vertices[decal, 14:].copy()
    tabby(frames[0], vertices, indices, np.load(PAINT), SIDES)
    vertices[decal, 14:] = fades
    # Keep the PAW1 lookup table compatible with the original clip clock.
    # Outside tail swish (300..450) and yawn (450..540), clamp to the sleeping pose.
    lut = np.interp(np.arange(661)-300, keys, np.arange(len(keys)))
    DEST.parent.mkdir(parents=True, exist_ok=True)
    with DEST.with_suffix(".tmp").open("wb") as out:
        out.write(struct.pack("<4I", 0x31574150, len(vertices), indices.size, len(keys)))
        lut.astype("<f4").tofile(out)
        vertices.tofile(out)
        for index in keys:
            pack(frames[index], indices).tofile(out)
        indices.tofile(out)
    DEST.with_suffix(".tmp").replace(DEST)
    print(DEST, len(vertices), "vertices,", len(keys), "keys,", DEST.stat().st_size, "bytes")
