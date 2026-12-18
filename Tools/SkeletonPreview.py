"""Five locked orthographic views of the evaluated 120 Hz reach study.

uv run --no-project -p 3.12 --with pillow --with numpy python Tools/SkeletonPreview.py
"""

import json
import subprocess
from contextlib import ExitStack
from dataclasses import dataclass
from functools import lru_cache
from math import cos, sin, sqrt, tau
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "build/skeleton/evaluated.json"
OUTPUT = ROOT / "Preview"
VIDEO_SIZE = (1920, 1080)
SS = 2  # supersample the plates, including small joint markers
INK, MUTED, RULE = "#193348", "#526E80", "#D1DFE6"
REACH, SUPPORT = "#D34C2F", "#027D91"
HIND, SPINE, TAIL = "#7752A9", "#294E76", "#B27916"
FRONT_BONES = {"Scapula", "UpperArm", "Forearm", "Wrist", "Metacarpus", "Toe"}
KEYS = [(1, "趴卧"), (30, "移重"), (49, "抬爪"), (75, "越沿"), (97, "下探"),
        (105, "低位"), (127, "回越"), (146, "折腕"), (164, "落爪"), (181, "趴卧")]
FLOOR = -1.54
GIFT = 26
FPS, STRIDE = 30, 4
# Screen right, screen down, then depth towards the observer. The oblique
# camera is halfway from front to side, looking down at 45 degrees.
Q = sqrt(.5)
SIDE = np.array([[1, 0, 0], [0, 0, -1], [0, -1, 0]])
FRONT = np.array([[0, -1, 0], [0, 0, -1], [-1, 0, 0]])
TOP = np.array([[1, 0, 0], [0, -1, 0], [0, 0, 1]])
DIAGONAL = np.array([[Q, -Q, 0], [-.5, -.5, -Q], [-.5, -.5, Q]])
VIEWS = [
    ("侧视   /   -Y", SIDE, (24, 94, 655, 499)),
    ("正视   /   -X", FRONT, (669, 94, 1226, 499)),
    ("俯视   /   +Z", TOP, (24, 513, 655, 918)),
    ("前侧 45°   /   俯角 45°", DIAGONAL, (669, 513, 1226, 918)),
    ("左前肢   /   台沿局部剖视", SIDE, (1240, 94, 1896, 918)),
]
THETA = np.linspace(0, tau, 48, endpoint=False)
UNIT_CIRCLE = np.stack((np.cos(THETA), np.sin(THETA)), axis=1)
GIFT_COLOR = "#287456"


@lru_cache(None)
def font(size, bold):
    return ImageFont.truetype("/System/Library/Fonts/Hiragino Sans GB.ttc",
                              size * SS, index=2 if bold else 0)


def text(draw, x, y, value, size=21, color=INK, bold=False, anchor="lm"):
    draw.text((x * SS, y * SS), value, font=font(size, bold), fill=color, anchor=anchor)


def line(draw, x1, y1, x2, y2, color=RULE, width=1):
    draw.line((x1 * SS, y1 * SS, x2 * SS, y2 * SS), color, width * SS)


def marker(draw, p, r, color, kind="joint"):
    x, y = p
    box = (x - r, y - r, x + r, y + r)
    if kind == "Wrist":
        draw.rectangle(box, "white", color, max(SS, int(r * .39)))
    elif kind == "Metacarpus":
        draw.polygon([(x - r, y), (x, y - r), (x + r, y), (x, y + r)], color)
    elif kind == "Toe":
        draw.ellipse(box, color)
    else:
        draw.ellipse(box, "white", color, max(SS, int(r * .34)))
        if kind == "elbow":
            marker(draw, p, r * .34, color, "Toe")


def group(name):
    part, _, side = name.partition(".")
    if part in FRONT_BONES:
        return REACH if side == "L" else SUPPORT
    if side:
        return HIND
    return TAIL if name.startswith("Tail") else SPINE


def box_vertices(box):
    """Eight corners in the export's world units, with yaw about the box centre."""
    c, s = cos(box["angle"]), sin(box["angle"])
    signs = np.array([(x, y, z) for z in (-1, 1)
                      for x, y in [(-1, -1), (1, -1), (1, 1), (-1, 1)]])
    return box["center"] + (signs * box["size"] / 2) @ [[c, s, 0], [-s, c, 0], [0, 0, 1]]


def profiles(stage):
    # The exported profile is the outer wall, not the two planar caps.
    profile = list(stage["profile"])
    if profile[0][0]:
        profile.insert(0, (0, profile[0][1]))
    if profile[-1][0]:
        profile.append((0, profile[-1][1]))
    yield profile, (205, 216, 227)
    for radius, z, tube in stage["rings"]:
        # Counterclockwise tube cross-section, starting at its outer equator.
        yield [(radius + tube*cos(t), z + tube*sin(t))
               for t in np.linspace(0, tau, 17)], (173, 142, 93)


def stage_faces(stage, detail):
    """Convex planar faces, outward normals, colour and contour group."""
    if not detail:
        t = np.linspace(0, tau, 193)
        circle = np.stack([np.cos(t), np.sin(t), np.zeros_like(t)], axis=1)
        for layer, (profile, color) in enumerate(profiles(stage), 1):
            rows = [circle*r + [*stage["center"], z] for r, z in profile]
            for a, b in zip(rows, rows[1:]):
                # One polygon for a full disc, not a fan of thin triangles.
                if np.array_equal(b[0], b[1]):
                    yield a[:-1], np.array([0, 0, 1]), color, layer
                elif np.array_equal(a[0], a[1]):
                    yield b[:-1], np.array([0, 0, -1]), color, layer
                else:
                    normals = np.cross(np.diff(a, axis=0), (b-a)[:-1])
                    for j, n in enumerate(normals):
                        yield np.array([a[j], a[j+1], b[j+1], b[j]]), n, color, layer
    for i, box in enumerate(stage["boxes"]):
        target = box["id"] == GIFT
        if detail and not target:
            continue
        bow = box["part"] == "bow"
        color = ((80, 161, 121) if bow else (147, 210, 170)) if target else (
            (145, 158, 177) if bow else (193, 201, 215))
        v = box_vertices(box)
        for face in [[3, 2, 1, 0], [4, 5, 6, 7], [0, 1, 5, 4],
                     [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]:
            p = v[face]
            yield p, np.cross(p[1]-p[0], p[2]-p[0]), color, 100+i


def solids(background, stage, camera, origin, scale, detail):
    """Rasterize once per view. A per-pixel z-buffer handles overlapping gifts,
    piping and the curved plinth; sorting polygons by centre would not."""
    w, h = background.size
    image = np.array(background)
    depth = np.full((h, w), -np.inf, dtype=np.float32)
    labels = np.zeros((h, w), dtype=np.int32)
    for face, normal, color, tag in stage_faces(stage, detail):
        nx, ny, nz = camera @ normal
        if nz <= 1e-12:
            continue
        p = scale * (face @ camera.T)
        p[:, :2] += origin
        xy = np.rint(p[:, :2]).astype(int)
        x0, y0 = np.maximum(xy.min(axis=0), 0)
        x1, y1 = np.minimum(xy.max(axis=0)+1, [w, h])
        if x1 <= x0 or y1 <= y0:
            continue
        mask = Image.new("L", (int(x1-x0), int(y1-y0)))
        ImageDraw.Draw(mask).polygon((xy - [x0, y0]).ravel().tolist(), 1)
        region = np.s_[y0:y1, x0:x1]
        # Solve n·(pixel-p0) = 0 only inside this face's bounding rectangle.
        x, y, z = p[0]
        dz = (np.arange(x0, x1)-x)*nx + (np.arange(y0, y1)[:, None]-y)*ny
        surface = z - dz/nz
        keep = (surface > depth[region]) & (np.asarray(mask) != 0)
        light = (-.35*nx - .72*ny + .49*nz) / np.linalg.norm(normal)
        image[region][keep] = np.clip(np.array(color)*(.90 + .19*light), 0, 255)
        depth[region][keep] = surface[keep]
        labels[region][keep] = tag
    # Only outline visible silhouettes, not the tessellation.
    edge = np.zeros_like(labels, dtype=bool)
    edge[1:] |= labels[1:] != labels[:-1]
    edge[:, 1:] |= labels[:, 1:] != labels[:, :-1]
    image[edge] = (98, 122, 140)
    result = Image.fromarray(image)
    if detail:
        result.putalpha(Image.fromarray(((labels != 0) | edge).astype("uint8") * 255))
    return result


def section(draw, stage, y, origin, scale, width):
    """Intersect the near half of each lathed solid with the paw's Y plane.
    A full side silhouette would place the lip at the wrong X for this paw."""
    cx, cy = stage["center"]
    offset = abs(y-cy)
    for layer, (profile, _) in enumerate(profiles(stage)):
        contour = []
        for (ra, za), (rb, zb) in zip(profile, profile[1:]):
            if max(ra, rb) < offset:
                continue
            if min(ra, rb) < offset:
                hit = za + (zb-za)*(offset-ra)/(rb-ra)
                if ra < offset:
                    ra, za = offset, hit
                else:
                    rb, zb = offset, hit
            for r, z in ((ra, za), (rb, zb)):
                x = cx - sqrt(max(0, r*r-offset*offset))
                contour.append((origin[0]+scale*x, origin[1]-scale*z))
        if contour:
            fill, outline = ("#DCE6EF", "#829DAF") if not layer else ("#D9B473", "#967338")
            draw.polygon(contour, fill, outline, SS)
    for z in (0, FLOOR):
        v = origin[1]-z*scale
        for u in range(0, width, 13*SS):
            draw.line((u, v, u+7*SS, v), "#899DAB", SS)


@dataclass
class View:
    camera: np.ndarray
    origin: np.ndarray
    scale: float
    order: list
    detail: bool
    gift: Image.Image | None = None
    corner: tuple = (0, 0)


def prepare_view(image, data, title, camera, rect, detail):
    """Fit to the entire motion and #26, never to individual poses."""
    left, top, right, bottom = rect
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(tuple(x*SS for x in rect), 14*SS, "white", RULE, SS)
    text(draw, left+20, top+26, title, 21, bold=True)
    x, y = left+3, top+50
    width, height = (right-x-3)*SS, (bottom-y-(81 if detail else 14))*SS
    bones, frames, stage = data["bones"], data["frames"], data["stage"]
    order = [i for i, b in enumerate(bones) if b["name"] != "Root"
             and (not detail or group(b["name"]) == REACH)]
    matrix = camera[:2]
    points = np.asarray([f["points"] for f in frames])[:, order] @ matrix.T
    radii = np.array([bones[i]["radius"] for i in order])[None, :, None, None]
    lo = (points-radii).min(axis=(0, 1, 2))
    hi = (points+radii).max(axis=(0, 1, 2))
    bodies = [v for f in frames for v in f["volumes"] if not detail or v["name"] == "Paw.L"]
    centers = np.array([v["center"] for v in bodies]) @ matrix.T
    axes = np.array([v["radii"] for v in bodies])
    extents = np.sqrt(axes**2 @ (matrix**2).T)
    gift = np.concatenate([box_vertices(b) for b in stage["boxes"] if b["id"] == GIFT])
    projected = gift @ matrix.T
    lo = np.minimum(lo, np.minimum((centers-extents).min(axis=0), projected.min(axis=0)))
    hi = np.maximum(hi, np.maximum((centers+extents).max(axis=0), projected.max(axis=0)))
    if camera is SIDE or camera is FRONT:
        hi[1] = max(hi[1], -FLOOR)
    scale = min((np.array([width, height]) - 36*SS) / (hi-lo))
    origin = (np.array([width, height]) - scale*(lo+hi))/2
    bg = Image.new("RGB", (width, height), "#F9FBFC")
    if not detail and (camera is SIDE or camera is FRONT):
        floor = origin[1]-FLOOR*scale
        ImageDraw.Draw(bg).line((0, floor, width, floor), RULE, 2*SS)
    bg = solids(bg, stage, camera, origin, scale, detail)
    if detail:
        text(draw, left+20, bottom-56, "绿色  #26 礼盒侧投影", 17, GIFT_COLOR, True)
        text(draw, right-20, bottom-56, "台面 Z = 0    /    地面 Z = -1.54", 17, MUTED, anchor="rm")
    else:
        image.paste(bg, (x*SS, y*SS))
        # Same world-space reference in all four views, despite different fits.
        end = right-20
        start = end-.5*scale/SS
        line(draw, start, top+26, end, top+26, MUTED, 2)
        for u in (start, end):
            line(draw, u, top+21, u, top+31, MUTED)
        text(draw, start-9, top+26, "0.5", 15, MUTED, anchor="rm")
    corner = (x*SS, y*SS)
    return View(camera, origin + corner, scale, order, detail, bg if detail else None, corner)


def volumes(draw, frame, matrix, origin, scale, detail):
    for v in frame["volumes"]:
        if detail and v["name"] != "Paw.L":
            continue
        x, y = origin + scale * (matrix @ v["center"])
        # An oblique projection of an ellipsoid is a rotated ellipse.
        basis = scale * matrix * v["radii"]
        if v["name"] == "Chest":
            roll = np.deg2rad(v["bank"])
            basis = scale * (matrix @ [[1,0,0], [0,cos(roll),-sin(roll)],
                                       [0,sin(roll),cos(roll)]]) * v["radii"]
        cov = basis @ basis.T
        w, h = np.sqrt(cov.diagonal())
        fill, edge = (140, 177, 193, 43), (100, 144, 166, 117)
        if v["name"] == "Paw.L":
            fill, edge = (217, 85, 42, 35), (197, 67, 39, 201)
        elif v["name"] == "Paw.R":
            fill, edge = (2, 125, 145, 32), (2, 125, 145, 176)
        if v["name"].startswith("Ear"):
            if matrix[1, 2]:
                triangle = [(x - w, y + h), (x, y - h), (x + w, y + h)]
            else:
                triangle = [(x + w, y - h), (x - w, y), (x + w, y + h)]
            draw.polygon(triangle, fill, edge, SS)
        elif abs(cov[0, 1]) > 1e-7:
            poly = UNIT_CIRCLE @ np.linalg.cholesky(cov).T + [x, y]
            draw.polygon(poly.ravel().tolist(), fill, edge, SS)
        else:
            draw.ellipse((x - w, y - h, x + w, y + h), fill, edge, SS)


def skeleton(draw, frame, bones, view):
    camera, origin, scale = view.camera, view.origin, view.scale
    world = np.asarray(frame["points"])
    points = origin + scale * (world @ camera[:2].T)
    depth = world.mean(axis=1) @ camera[2]
    order = sorted(view.order, key=depth.__getitem__)
    unit = SS if view.detail else SS * .55
    volumes(draw, frame, camera[:2], origin, scale, view.detail)
    # Orthographic projection of the wire ellipsoids attached to the bones.
    for i in order:
        b = bones[i]
        if b["name"].startswith(("Spine", "Chest", "Pelvis", "Head")):
            continue
        a, z = points[i]
        r, h = b["radius"], b["length"]/2
        axis = (z-a)/(2*h*scale)
        length = np.linalg.norm(axis)
        u = axis/length if length > 1e-5 else np.array([1., 0.])
        major = np.sqrt(r*r+(axis@axis)*((r+h)**2-r*r))
        poly = (a+z)/2 + scale * (UNIT_CIRCLE @ [major*u, r*np.array([-u[1], u[0]])])
        color = (221, 144, 66, 26) if b["name"].startswith("Tail") else (90, 140, 166, 26)
        draw.polygon(poly.ravel().tolist(), color, (205, 89, 50, 122) if view.detail else None, SS)
    # Dotted guides show the muscular sling and pelvic attachments, not bones.
    for i in ([] if view.detail else order):
        b = bones[i]
        if not b["name"].startswith(("Hip.", "Scapula.")):
            continue
        anchor = points[b["parent"], int(b["name"].startswith("Hip."))]
        axis = points[i,0]-anchor
        for t in np.arange(0,1,.1):
            draw.line([tuple(anchor+axis*t),tuple(anchor+axis*(t+.05))],MUTED,round(2*unit))
    # A wider far limb retains a visible rim when the two sides coincide.
    for i in order:
        bone = bones[i]
        name = bone["name"]
        part = name.split(".")[0]
        color = group(name)
        a, b = points[i]
        far = name.endswith(".R") and camera is SIDE
        width = np.clip(2 * scale * bone["radius"], 5 * unit, 12 * unit)
        if part in ("Wrist", "Metacarpus", "Toe", "HindToe") or color == TAIL:
            width = 4.5 * unit
        if far:
            width += 5 * unit
        draw.line([tuple(a), tuple(b)], color, round(width))
        if part == "Scapula":
            dx, dy = b - a
            normal = np.array([-dy, dx]) / max(np.hypot(dx, dy), 1)
            edge = normal * max(width, 13 * unit)
            base = a + .16 * (b - a)
            draw.polygon([tuple(a), tuple(base + edge), tuple(b), tuple(base - edge)], color)
            draw.line([tuple(base), tuple(a + .67 * (b - a))], "white", max(1, round(unit * 2)))

        r = max(width * .61, unit * (3.7 if color == TAIL else 5.8))
        marker(draw, a, r, color)
        marker(draw, b, r, color)

    # Draw the forelimb landmarks last so tiny adjacent segments don't bury them.
    for i in order:
        name = bones[i]["name"]
        part, _, side = name.partition(".")
        if part not in FRONT_BONES or part == "Scapula":
            continue
        a, b = points[i]
        color = group(name)
        if part == "UpperArm":
            marker(draw, b, unit * 11, color, "elbow")
        elif part == "Wrist":
            marker(draw, a, unit * 6.5, color, part)
        elif part == "Metacarpus":
            marker(draw, (a + b) / 2, unit * 8, color, part)
        elif part == "Toe":
            marker(draw, b, unit * 5.8, color, part)


def timeline(number):
    return 90 + (number-1)*1740/180


def backdrop(data, ids):
    image = Image.new("RGB", tuple(s * SS for s in VIDEO_SIZE), "#EFF4F7")
    views = [prepare_view(image, data, title, camera, rect, i == 4)
             for i, (title, camera, rect) in enumerate(VIEWS)]
    draw = ImageDraw.Draw(image, "RGBA")
    text(draw, 30, 47, "猫科骨架   /   越沿下探", 32, bold=True)
    for x, color, label in [(440, REACH, "主动  .L  (-Y)"), (675, SUPPORT, "支撑  .R  (+Y)"),
                            (914, HIND, "后肢"), (1060, SPINE, "中轴"), (1206, TAIL, "尾椎")]:
        line(draw, x, 47, x+33, 47, color, 8)
        text(draw, x+46, 47, label, 21, bold=True)
    draw.polygon([(40*SS, 942*SS), (40*SS, 964*SS), (66*SS, 953*SS)], REACH)
    text(draw, 83, 953, "肩胛骨", 19)
    for i, (kind, caption) in enumerate([("elbow", "肘关节"), ("Wrist", "腕关节"),
                                        ("Metacarpus", "掌骨"), ("Toe", "趾端")]):
        x = 223 + i*177
        marker(draw, (x*SS, 953*SS), 8*SS, REACH, kind)
        text(draw, x+20, 953, caption, 19)
    text(draw, 1888, 953, "固定正交投影    /    骨架透视显示    /    虚线为附着关系", 18, MUTED, anchor="rm")
    line(draw, timeline(1), 997, timeline(181), 997, RULE, 5)
    for k, label in KEYS:
        marker(draw, (timeline(k)*SS, 997*SS), 7*SS, MUTED)
        # Stagger the two low-pose labels, only eight logical frames apart.
        offset = -20 if k == 97 else 20 if k == 105 else 0
        text(draw, timeline(k)+offset, 1040, f"{k:03d}  {label}", 18, MUTED, True, "mm")
    return image, views


def render(data, ids, background, views, sample):
    image = background.copy()
    draw = ImageDraw.Draw(image, "RGBA")
    frame = data["frames"][sample]
    number = 1 + sample/STRIDE
    toe = np.asarray(frame["points"][ids["Toe.L"]][1])
    stage = data["stage"]
    for view in views:
        if view.detail:
            # The active paw moves laterally. Recut only the section, keeping
            # the true side projection of the gift fixed for comparison.
            panel = Image.new("RGB", view.gift.size, "#F9FBFC")
            section(ImageDraw.Draw(panel), stage, toe[1], view.origin-view.corner, view.scale, panel.width)
            panel.paste(view.gift, mask=view.gift)
            image.paste(panel, view.corner)
            text(draw, 1876, 120, f"沿趾端剖切  Y = {toe[1]:+.3f}", 17, MUTED, anchor="rm")
        skeleton(draw, frame, data["bones"], view)
    phase = next(label for key, label in [(8,"趴卧"), (31,"移重"), (51,"抬爪"), (75,"越沿"),
                 (99,"下探"), (105,"低位"), (129,"回越"), (148,"折腕"), (165,"落爪"),
                 (181,"回位")] if number <= key)
    text(draw, 1510, 47, phase, 26, REACH, True)
    text(draw, 1885, 47, f"帧   {number:06.2f}   /   181", 25, INK, True, "rm")
    elbow = 180-frame["angles"][ids["Forearm.L"]]
    radius = max(r for r, z in stage["profile"] if abs(z) < 1e-6)
    radial = np.linalg.norm(toe[:2]-stage["center"]) - radius
    wrist = frame["points"][ids["Wrist.L"]][0]
    pad = np.asarray(frame["points"][ids["Toe.R"]][0])
    margin = radius-np.linalg.norm(pad[:2]-stage["center"])
    roll = frame["planes"][ids["Chest"]][0]
    text(draw, 868, 120, f"胸倾  {abs(roll):.1f}°", 17, INK, True)
    text(draw, 240, 539, f"右爪垫内余量  {margin:.3f}", 17, SUPPORT, True)
    text(draw, 1260, 894, f"左肘 {elbow:.1f}°", 17, INK, True)
    text(draw, 1390, 894, f"腕 Z {wrist[2]:+.3f}", 17, REACH, True)
    text(draw, 1540, 894, f"趾 Z {toe[2]:+.3f}", 17, REACH, True)
    text(draw, 1876, 894, f"趾端越沿 {radial:+.3f}", 17, REACH, True, "rm")
    line(draw, timeline(1), 997, timeline(number), 997, REACH, 5)
    for k, _ in KEYS:
        if k <= number:
            marker(draw, (timeline(k)*SS, 997*SS), 7*SS, REACH)
    marker(draw, (timeline(number)*SS, 997*SS), 10*SS, REACH, "Toe")
    return image.resize(VIDEO_SIZE, Image.Resampling.LANCZOS)


def encoder(filename):
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", "%dx%d" % VIDEO_SIZE,
        "-framerate", str(FPS), "-i", "pipe:0", "-an",
        "-c:v", "libx264", "-preset", "fast", "-crf", "15", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(OUTPUT / filename),
    ]
    return subprocess.Popen(command, stdin=subprocess.PIPE)


def main():
    data = json.loads(SOURCE.read_text())
    if data["fps"] != FPS*STRIDE or len(data["frames"]) != 721:
        raise ValueError("Expected 721 evaluated samples at 120 Hz, including loop closure")
    ids = {b["name"]: i for i, b in enumerate(data["bones"])}
    for frame in data["frames"]:
        chest = next(v for v in frame["volumes"] if v["name"] == "Chest")
        chest["bank"] = frame["planes"][ids["Chest"]][0]
    background, views = backdrop(data, ids)
    OUTPUT.mkdir(exist_ok=True)
    # Use the same plates in the contact sheet and both movies. Sample 720 is
    # the duplicate closing pose: include it in the sheet only.
    keys = {(k-1)*STRIDE: i for i, (k, _) in enumerate(KEYS)}
    sheet = Image.new("RGB", (2*1920, (len(KEYS)//2)*975))
    with ExitStack() as stack:
        normal = stack.enter_context(encoder("Skeleton.mp4"))
        slow = stack.enter_context(encoder("SkeletonSlow.mp4"))
        for sample in range(len(data["frames"])):
            plate = render(data, ids, background, views, sample)
            if sample in keys:
                row, col = divmod(keys[sample], 2)
                sheet.paste(plate.crop((0, 0, 1920, 975)), (col*1920, row*975))
            if sample < len(data["frames"])-1:
                pixels = plate.tobytes()
                slow.stdin.write(pixels)
                if sample % STRIDE == 0:
                    normal.stdin.write(pixels)
    for process in (normal, slow):
        if process.returncode:
            raise subprocess.CalledProcessError(process.returncode, process.args)
    sheet.save(OUTPUT / "Skeleton.png")


if __name__ == "__main__":
    main()
