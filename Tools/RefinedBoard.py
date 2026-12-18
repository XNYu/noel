"""uv run --no-project -p 3.12 --with pillow python Tools/RefinedBoard.py {boards|movie|test}"""

import argparse
import subprocess
from functools import cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build/refined"
PREVIEW = ROOT / "Preview"
KEYS = (1, 49, 75, 101, 146)
PLATE = (1280, 860)
VIDEO = (1920, 1080)
VIEWS = (("close", "Close-up"), ("side", "Profile"))
VERSIONS = (("old", "Before"), ("new", "After"))
PAPER, INK, MUTED = "#FFFAF1", "#593B2E", "#886850"


@cache
def background(size, gray):
    tones = ("#F6F3EE", "#E4DED6") if gray else ("#FFF6E5", "#F0DFC7")
    return ImageOps.colorize(Image.linear_gradient("L").resize(size), *tones)


def composite(path, size, gray=False):
    with Image.open(path) as image:
        if image.size != size or image.mode != "RGBA":
            raise ValueError(f"Expected {size} RGBA, got {image.size} {image.mode}: {path}")
        panel = background(size, gray).copy()
        panel.paste(image, mask=image.getchannel("A"))
        return panel


def plates(frame, gray):
    finish = "gray" if gray else ""
    return [BUILD / "plates" / f"{version}{finish}-{view}-{frame:04d}.png"
            for view, _ in VIEWS for version, _ in VERSIONS]


def sheet(rows):
    """Keep each camera pair at native resolution, with all type in the margins."""
    w, h = PLATE
    left, top, margin = 180, 192, 32
    gutter, pair_gap, row_gap = 12, 52, 22
    pair_width = 2 * w + gutter
    width = left + 2 * pair_width + pair_gap + margin
    height = top + len(rows) * (h + row_gap) - row_gap + margin
    page = Image.new("RGB", (width, height), PAPER)
    draw = ImageDraw.Draw(page)
    title = ImageFont.truetype("/System/Library/Fonts/Supplemental/Georgia.ttf", 60)
    label = ImageFont.truetype("/System/Library/Fonts/Avenir Next.ttc", 44)
    small = label.font_variant(size=32)

    columns = []
    for pair, (_, camera) in enumerate(VIEWS):
        x = left + pair * (pair_width + pair_gap)
        draw.text((x + pair_width // 2, 58), camera, INK, font=title, anchor="mm")
        draw.line((x, 106, x + pair_width - 1, 106), "#D5BEA5", width=3)
        for index, (_, caption) in enumerate(VERSIONS):
            start = x + index * (w + gutter)
            columns.append(start)
            draw.text((start + w // 2, 148), caption, INK, font=label, anchor="mm")

    draw.text((left // 2, 148), "Frame", MUTED, font=small, anchor="mm")
    for row, (frame, gray) in enumerate(rows):
        y = top + row * (h + row_gap)
        center = y + h // 2
        draw.text((left // 2, center - 22), f"{frame:03d}", INK, font=label, anchor="mm")
        draw.text((left // 2, center + 28), "Clay" if gray else "Color", MUTED,
                  font=small, anchor="mm")
        for x, path in zip(columns, plates(frame, gray), strict=True):
            page.paste(composite(path, PLATE, gray), (x, y))
    return page


def movie(target):
    paths = [BUILD / "movie" / f"{frame:04d}.png" for frame in range(1, 181)]
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(path)
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", "%dx%d" % VIDEO,
        "-framerate", "30", "-i", "pipe:0", "-an",
        "-vf", "scale=out_color_matrix=bt709", "-colorspace", "bt709",
        "-color_primaries", "bt709", "-color_trc", "bt709",
        "-c:v", "libx264", "-preset", "medium", "-crf", "15", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(target),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        for path in paths:
            encoder.stdin.write(composite(path, VIDEO).tobytes())
    if encoder.returncode:
        raise subprocess.CalledProcessError(encoder.returncode, command)
    print(target, flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("boards", "movie", "test"))
    mode = parser.parse_args().mode
    if mode == "test":
        rows = [(frame, gray) for gray in (False, True) for frame in (1, 101)
                if all(path.is_file() for path in plates(frame, gray))]
        if not rows:
            parser.error(f"No complete comparison rows for frames 1 or 101 in {BUILD / 'plates'}")
        target = BUILD / "look.png"
        sheet(rows).save(target)
        print(target, flush=True)
        return

    PREVIEW.mkdir(exist_ok=True)
    if mode == "movie":
        movie(PREVIEW / "Refined.mp4")
    else:
        for gray, name in ((False, "Refined.png"), (True, "RefinedGray.png")):
            target = PREVIEW / name
            sheet([(frame, gray) for frame in KEYS]).save(target)
            print(target, flush=True)


if __name__ == "__main__":
    main()
