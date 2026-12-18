"""Clean Art/Front.jpg into a front-projection paint for the desktop cat.

Ink and whiskers are lifted out (the app draws its own from depth and the
face strokes) and the coat is extended past the silhouette, so vertices
that land just outside the drawn cat still take its edge colour.
"""
from pathlib import Path
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd

from FrontFit import EAR_LINE


def hsv(a):
    mx, mn = a.max(-1), a.min(-1)
    d = mx - mn + 1e-9
    r, g, b = np.moveaxis(a, -1, 0)
    h = np.where(mx == r, ((g-b)/d) % 6, np.where(mx == g, (b-r)/d + 2, (r-g)/d + 4))*60
    return h, np.where(mx > 0, d/(mx+1e-9), 0), mx


def cat_mask(a, shade=True):
    # Ginger, cream and pink fur, kept above the lid edge except the tail.
    h, s, v = hsv(a)
    fur = ((h > 12) & (h < 52) & (s > .30) & (v > .60)) | ((h > 15) & (h < 58) & (s > .10) & (s <= .30) & (v > .84)) \
        | (((h < 22) | (h > 320)) & (s > .12) & (s < .65) & (v > .75))
    yy, xx = np.mgrid[:a.shape[0], :a.shape[1]]
    keep = (yy <= 828) | ((xx >= 355) & (xx <= 445) & (yy <= 925) & (v > .74))
    m = fur & keep & (xx >= 212) & (yy >= 640)
    m = nd.binary_closing(nd.binary_opening(m), iterations=4)
    # Under the tree the coat falls into shade: grow the lit fur up to 20 px
    # into the darker warm pixels around it, above the lid.
    if shade:
        dim = (h > 12) & (h < 38) & (s > .45) & (v > .33) & (yy < 795) & (xx >= 212)
        m = nd.binary_dilation(m, iterations=20, mask=m | dim)
        m = nd.binary_fill_holes(nd.binary_opening(m, iterations=2))
    else:
        m = nd.binary_fill_holes(m)
    label, n = nd.label(m)
    return label == 1 + np.argmax(nd.sum(m, label, range(1, n+1)))


def lift(a):
    """Front.jpg's coat without its ink and whiskers, carried past the
    silhouette. Also the drawn cat, the coat pixels taken as drawn and how
    far into a rust band each pixel lies."""
    cat = cat_mask(a)
    lit = cat_mask(a, shade=False)
    # Thin dark strokes: a black top-hat finds dark ink narrower than 7 px,
    # which leaves the rust bands and fur strokes alone.
    lum = a @ [.299, .587, .114]
    coat = nd.grey_closing(lum, size=(7, 7))
    hat = coat - lum
    # Ink and whiskers are brown with a low red channel; the rust bands keep
    # theirs above .7.
    # On the cream, light whisker tips keep their red but not its orange.
    _, sat, _ = hsv(a)
    _, around, _ = hsv(np.stack([nd.grey_closing(a[..., k], size=(7, 7)) for k in range(3)], -1))
    ink = (hat > .05) & ((a[..., 0] < .65) | ((coat > .75) & (sat < around + .02))) & cat
    # Their faint anti-aliased ends: weakly darker and no more orange than
    # the coat around them, and joined to a stroke (hysteresis, as in Canny).
    weak = ink | ((hat > .02) & (sat < around + .02) & cat)
    label, _ = nd.label(weak, np.ones((3, 3)))
    ink = np.isin(label, np.unique(label[ink]))
    # On the cream, lift two pixels past them as well, so the fill takes no
    # fringe; the bands keep their edges.
    ink = nd.binary_dilation(ink, iterations=2) | (nd.binary_dilation(ink, iterations=4) & (coat > .75))
    # Under the tree the coat keeps its stripes up to the silhouette but only
    # half its shadow, so the painted shade does not darken the back once the
    # cat turns.
    shade = cat & ~lit
    keep = (cat & ~ink).astype(float)
    light = nd.gaussian_filter(lum*keep, 8)/np.maximum(nd.gaussian_filter(keep, 8), 1e-6)
    gain = np.clip(np.median(light[lit])/np.maximum(light, 1e-6), 1, 1.6)**.5
    gain = 1+(gain-1)*np.clip(nd.distance_transform_edt(~lit)/4, 0, 1)
    a = np.where(shade[..., None], np.clip(a*gain[..., None], 0, 1), a)
    drawn = nd.binary_erosion(cat, iterations=3)
    inside = drawn & ~ink
    # Fill ink by normalized convolution, then carry the coat outwards.
    paint, weight = a*inside[..., None], inside.astype(float)
    for sigma in (1.5, 3, 6):
        blur = np.stack([nd.gaussian_filter(paint[..., k], sigma) for k in range(3)], -1)
        cover = nd.gaussian_filter(weight, sigma)
        fill = (weight < 1) & (cover > .05)
        paint[fill] = blur[fill]/cover[fill, None]
        weight[fill] = 1
    _, (iy, ix) = nd.distance_transform_edt(weight < 1, return_indices=True)
    paint = paint[iy, ix]
    # How far into a rust band each pixel lies. The rim takes the band from
    # further in, past the ink and the painted edge shade.
    soft = nd.gaussian_filter(paint @ [.299, .587, .114], 2)
    _, (iy, ix) = nd.distance_transform_edt(~nd.binary_erosion(cat, iterations=6), return_indices=True)
    band = np.clip((.68-soft[iy, ix])/.16, 0, 1)
    # At the root of the tail the drawing shades the coat into the box's
    # shadow beside it in dull browns. At rest they read as its rim, but
    # turned to -42 degrees that skin faces the camera and they spread into
    # a grey smudge. Near that silhouette the coat keeps their lightness and
    # hue but takes the saturation of the clean rust and ginger further in.
    yy, xx = np.mgrid[:a.shape[0], :a.shape[1]]
    h, s, v = hsv(paint)
    zone = np.clip((xx-476)/8, 0, 1)*np.clip((508-xx)/4, 0, 1)*np.clip((yy-780)/8, 0, 1)*np.clip((834-yy)/6, 0, 1)
    near = np.clip((12-nd.distance_transform_edt(cat))/6, 0, 1)
    s = s + zone*near*((h > 10) & (h < 40))*np.clip(np.interp(v, [.6, .8, .95], [.88, .86, .76])-s, 0, None)
    low = v*(1-s)
    paint = np.where((zone*near > 0)[..., None], np.stack([v, low+(v-low)*h/60, low], -1), paint)
    return paint, cat, drawn, band


def tufts(a, cat):
    """The near ear's pink and the cream tufts that fan over it, up to its
    line. Lifting their dark strokes as ink, two to four pixels wide on the
    cream, would blur the tufts into the pink. The line itself the app draws,
    so it stays lifted."""
    h, s, v = hsv(a)
    yy, xx = np.mgrid[:a.shape[0], :a.shape[1]]
    pink = ((h < 22) | (h > 320)) & (s > .12) & (s < .65) & (v > .75) & (yy < 760)
    label, n = nd.label(nd.binary_fill_holes(nd.binary_closing(pink, iterations=3)))
    sizes = np.bincount(label.ravel())
    ears = [i for i in range(1, n+1) if sizes[i] > 300]
    near = min(ears, key=lambda i: xx[label == i].mean())
    # Out from inside the pink over the tufts and the strokes between them,
    # but not to the silhouette nor down to the eye.
    zone = nd.binary_dilation(nd.binary_erosion(label == near, iterations=2), iterations=12)
    step = np.r_[0, np.cumsum(np.linalg.norm(np.diff(EAR_LINE, axis=0), axis=1))]
    along = np.linspace(0, step[-1], int(4*step[-1])+2)
    line = np.zeros(cat.shape, bool)
    line[np.floor(np.interp(along, step, EAR_LINE[:, 1])).astype(int),
         np.floor(np.interp(along, step, EAR_LINE[:, 0])).astype(int)] = True
    return zone & ~nd.binary_dilation(line, iterations=2) & nd.binary_erosion(cat, iterations=3) & (yy < 754)


def main(source, destination):
    a = np.asarray(Image.open(source).convert("RGB"), float)/255
    paint, cat, drawn, band = lift(a)
    Path(destination).parent.mkdir(parents=True, exist_ok=True)
    if destination.endswith(".png"):
        # The app samples this per pixel, so it keeps every hair stroke.
        # Alpha keeps it to the coat as drawn, feathered over two pixels; the
        # coat carried past the silhouette stays with the vertex paint.
        # Past a few pixels nothing reads it: a flat coat keeps the PNG small.
        alpha = np.clip((nd.distance_transform_edt(drawn)-.5)/2, 0, 1)
        # The ginger coat draws the near ear's tufts as Front.jpg does.
        keep = tufts(a, cat)
        paint[keep] = a[keep]
        paint[~nd.binary_dilation(drawn, iterations=8)] = paint[drawn].mean(0)
        rgba = np.dstack([paint, alpha])
        Image.fromarray(np.rint(rgba*255).astype(np.uint8), "RGBA").save(destination, optimize=True)
        return
    # Each app vertex takes one sample and they sit about 2 px apart, so
    # low-pass the coat to that spacing or single hair strokes land as specks.
    paint = np.stack([nd.gaussian_filter(paint[..., k], 1.2) for k in range(3)], -1)
    out = np.dstack([np.rint(paint*255), cat*255, np.rint(band*255)]).astype(np.uint8)
    np.save(destination, out)


if __name__ == "__main__":
    main(*sys.argv[1:3])
