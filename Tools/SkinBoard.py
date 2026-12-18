"""uv run --no-project -p 3.12 --with pillow python Tools/SkinBoard.py [quick]"""

import subprocess
import sys
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont, ImageOps

sys.dont_write_bytecode = True
from SkinRender import BUILD, FPS, FRAMES, KEYS, QUICK, ROOT, SIZES


PAPER = "#FFFAF0"
INK = "#744934"
VIDEO = (1920, 1080)
VIEWS = {"close": "Three-quarter", "side": "Profile", "front": "Front oblique", "full": "Tree"}


@lru_cache(None)
def background(size):
    wash = Image.linear_gradient("L").resize(size)
    return ImageOps.colorize(wash, "#FFF6E5", "#F0DFC7")


def plate(source, name, frame):
    path = source / f"{name}-{frame:04d}.png"
    with Image.open(path) as image:
        if image.size != SIZES[name] or image.mode != "RGBA":
            raise ValueError(f"Expected {SIZES[name]} RGBA, got {image.size} {image.mode}: {path}")
        panel = background(image.size).copy()
        panel.paste(image, mask=image.getchannel("A"))
        return panel


def sheet(source, frames, target):
    """The frame rail and column labels stay completely outside the pictures."""
    gap, left, top = 18, 126, 94
    widths = {name: SIZES[name][0] * 3 // 4 for name in VIEWS}
    height = SIZES["close"][1] * 3 // 4
    width = left + sum(widths.values()) + gap * len(widths)
    page = Image.new("RGB", (width, top + len(frames) * (height + gap)), PAPER)
    draw = ImageDraw.Draw(page)
    font = ImageFont.truetype("/System/Library/Fonts/Avenir Next.ttc", 34)
    x = left
    for name, title in VIEWS.items():
        draw.text((x, top // 2), title, font=font, fill=INK, anchor="lm")
        for row, frame in enumerate(frames):
            y = top + row * (height + gap)
            if name == "close":
                draw.text((left // 2, y + height // 2), f"{frame:03d}",
                          font=font, fill=INK, anchor="mm")
            panel = plate(source, name, frame)
            page.paste(panel.resize((widths[name], height), Image.Resampling.LANCZOS), (x, y))
        x += widths[name] + gap
    page.save(target)
    print(target, flush=True)


def movie(source, target):
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", "%dx%d" % VIDEO,
        "-framerate", str(FPS), "-i", "pipe:0", "-an",
        "-vf", "scale=out_color_matrix=bt709", "-colorspace", "bt709",
        "-color_primaries", "bt709", "-color_trc", "bt709",
        "-c:v", "libx264", "-preset", "fast", "-crf", "15", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(target),
    ]
    canvas = Image.new("RGB", VIDEO, PAPER)
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        for frame in FRAMES:
            canvas.paste(plate(source, "close", frame), (20, 20))
            canvas.paste(plate(source, "full", frame), (40 + SIZES["close"][0], 20))
            encoder.stdin.write(canvas.tobytes())
    if encoder.returncode:
        raise subprocess.CalledProcessError(encoder.returncode, command)
    print(target, flush=True)


if __name__ == "__main__":
    if "quick" in sys.argv[1:]:
        sheet(BUILD / "quick", QUICK, BUILD / "quick/Skin.png")
    else:
        output = ROOT / "Preview"
        output.mkdir(exist_ok=True)
        sheet(BUILD / "frames", KEYS, output / "Skin.png")
        movie(BUILD / "frames", output / "Skin.mp4")
