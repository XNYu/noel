"""Extract the inked silhouette and describe the relief in reference pixels."""

import plistlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
PAPER = np.array([253, 246, 228])
Y, X = np.mgrid[:1024, :682]
BULBS = [
    (283, 247), (333, 279), (381, 300), (424, 314), (471, 311),
    (225, 378), (462, 387), (422, 420), (382, 447), (336, 475),
    (293, 494), (243, 508), (194, 510), (158, 498),
    (255, 581), (289, 605), (343, 626), (404, 641), (461, 650),
]


def cutout(rgb):
    red, green, blue = rgb.transpose(2, 0, 1)
    # Follow connected paper, not just light pixels: the brightest fur and
    # speculars inside the drawing are nearly the same colour as the paper.
    light = (green > 132) & (blue > 117) & (red > 147)
    regions, _ = ndimage.label(np.where(Y > 933, green > 72, light), np.ones((3, 3)))
    paper = np.isin(regions, regions[(0, 260, 854, 891), (0, 244, 590, 590)])
    band = ndimage.binary_dilation(paper)
    ink = (PAPER - rgb) / [215, 219, 212]
    coverage = np.max(ink, axis=2)
    alpha = np.where(band, np.clip((coverage - .046) / .89, 0, 1), 1)
    for x, y, r in [(471, 311, 5.4), (148, 489, 5.6), (158, 498, 8)]:
        alpha = np.maximum(alpha, np.clip(r + .5 - np.hypot(X - x, Y - y), 0, 1))

    # The feet sit in a light wash with no ink outline along its outer edge.
    # Separate the wash from the paper with a lower-density pigment model.
    wash = (Y > 933) & paper
    density = np.maximum((246 - green) / 207, (228 - blue) / 208)
    alpha[wash] = np.clip((density[wash] - .023) * 1.09, 0, .94)
    alpha[(alpha < .08) & (red > 245) & (green > 237)] = 0
    colour = PAPER + (rgb - PAPER) / np.maximum(alpha[..., None], 1 / 255)
    colour[alpha < .5 / 255] = 0
    return np.dstack((colour, alpha * 255)).clip(0, 255).round().astype("uint8")


def polygon(points):
    shape = Image.new("1", (682, 1024))
    ImageDraw.Draw(shape).polygon(points, fill=1)
    return np.asarray(shape)


def dome(cx, cy, rx, ry):
    return np.sqrt(np.maximum(0, 1 - ((X - cx) / rx)**2 - ((Y - cy) / ry)**2))


def relief(alpha):
    ids = np.zeros(alpha.shape, dtype=np.uint8)
    height = np.zeros(alpha.shape, dtype=np.float32)
    names = ["Air"]

    def layer(name, mask, depth):
        ids[mask] = len(names)
        height[mask] = np.broadcast_to(depth, alpha.shape)[mask]
        names.append(name)

    for i, (top, width, lip) in enumerate([
        (0, 155, 254), (250, 197, 380), (364, 236, 491),
        (472, 275, 598), (581, 309, 788)
    ]):
        arc = np.sqrt(np.maximum(0, 1 - ((X - 341) / width)**2))
        seam = top - 67 * (1 - arc) - 17 * np.cos((X - 341) / 24)
        depth = 15 + arc * (width * .38 + .28 * np.clip(Y - top, 0, lip - top))
        layer(f"Fir | tier {i + 1}", (Y > seam) & (Y < 801), depth)

    layer("Fir | ribbon", polygon([
        (150, 92), (527, 92), (524, 286), (430, 293), (422, 252),
        (390, 222), (361, 179), (341, 161), (293, 222), (250, 249),
        (228, 287), (157, 282)
    ]), 120 + 27 * np.maximum(dome(281, 149, 60, 49), dome(398, 149, 62, 49)))
    star = [(275, 84), (317, 59), (335, 17), (366, 48), (403, 45),
            (382, 76), (398, 109), (355, 103), (322, 134), (318, 94)]
    facets = np.full(alpha.shape, 169.0)
    for (ax, ay), (bx, by) in zip(star, star[1:] + star[:1]):
        triangle = polygon([(344, 75), (ax, ay), (bx, by)])
        distance = (X[triangle] - ax) * (by - ay) - (Y[triangle] - ay) * (bx - ax)
        facets[triangle] += 33 * distance / ((344 - ax) * (by - ay) - (75 - ay) * (bx - ax))
    layer("Fir | folded gold star", (Y < 95) | polygon(star), facets)
    for i, (x, y) in enumerate([(288, 311), (465, 458), (209, 625)]):
        sphere = dome(x, y, 36, 36)
        layer(f"Ornaments | bauble {i + 1}", sphere > 0, 170 + 35 * sphere)
    for i, (x, y, tilt) in enumerate([(222, 439, .25), (491, 594, -.22)]):
        h = Y - y
        u = X - x + h * tilt
        radius = 26 + .32 * h + 4 * np.cos(h / 5)
        bell = (np.abs(u) < radius) & (h > -33) & (h < 28 + tilt * u)
        layer(f"Ornaments | bell {i + 1}", bell, 168 + np.sqrt(np.maximum(0, radius**2 - u**2)))
    for i, (x, y) in enumerate(BULBS):
        bulb = dome(x, y, 10, 10)
        layer(f"Lights | {i + 1:02}", bulb > 0, 211 + 9 * bulb)

    layer("Box | walnut", Y >= 795, 40 + 125 * dome(325, 881, 219, 470))
    layer("Box | shadow", (Y >= 934) & (alpha < 244), 0)
    layer("Box | brass key", (X > 541) & (Y > 820) & (Y < 923), 45 + 6 * dome(587, 873, 33, 49))
    layer("Box | parcel", polygon([(138, 767), (151, 731), (211, 731), (223, 760),
                                   (221, 812), (192, 825), (137, 818)]), 160 + (X - 140) * .18)
    body = dome(395, 777, 107, 87)
    layer("Kitten | back", (body > 0) & (Y < 824), 154 + 61 * body)
    layer("Kitten | face and paws", polygon([
        (215, 707), (254, 722), (293, 714), (325, 683), (335, 728),
        (356, 759), (350, 786), (374, 811), (362, 826), (247, 829), (220, 814)
    ]), 212 + 50 * dome(286, 770, 75, 66))
    tail = polygon([(363, 882), (368, 845), (392, 812), (420, 794), (472, 785),
                    (491, 771), (502, 794), (491, 824), (435, 860), (422, 899),
                    (397, 916), (373, 902)])
    layer("Kitten | tail", tail, 214 + ndimage.distance_transform_edt(tail))
    ids[alpha == 0] = 0
    assert not np.any((ids == 0) & (alpha > 0)), "Unassigned pigment"
    np.savez_compressed(BUILD / "relief.npz", ids=ids, depth=height, names=names)


def app_icon(image):
    folder = BUILD / "Xmas.iconset"
    folder.mkdir(exist_ok=True)
    icon = Image.new("RGBA", (1024, 1024), (19, 54, 44))
    mask = Image.new("L", icon.size)
    ImageDraw.Draw(mask).rounded_rectangle((96, 96, 928, 928), radius=193, fill=255)
    closeup = image.crop((88, 516, 548, 976)).resize((900, 900), Image.Resampling.LANCZOS)
    icon.alpha_composite(closeup, (62, 66))
    icon.putalpha(mask)
    for size in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            pixels = size * scale
            suffix = "@2x" if scale == 2 else ""
            icon.resize((pixels, pixels), Image.Resampling.LANCZOS).save(
                folder / f"icon_{size}x{size}{suffix}.png")


if __name__ == "__main__":
    BUILD.mkdir(exist_ok=True)
    pixels = cutout(np.asarray(Image.open(ROOT / "Art/Front.jpg"), dtype=float))
    texture = Image.fromarray(pixels)
    texture.save(BUILD / "paint.png")
    app_icon(texture)
    relief(pixels[:, :, 3])
    (ROOT / "Art/Bulbs.plist").write_bytes(plistlib.dumps(BULBS))
