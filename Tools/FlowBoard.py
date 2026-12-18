"""uv run --no-project -p 3.12 --with pillow python Tools/FlowBoard.py {sample|gray|boards|desktop|movie}"""
import argparse
from functools import cache
import sys

from PIL import Image, ImageDraw, ImageFont, ImageOps

sys.dont_write_bytecode = True
import RefinedBoard as refined
from SkinRender import QUICK


BUILD = refined.ROOT / "build/flow"
PREVIEW = refined.PREVIEW
VIEWS = (("close", "Front oblique"), ("side", "Body profile"), ("shoulder", "Shoulder detail"))
VERSIONS = (("old", "Before"), ("new", "After"))
SANS = "/System/Library/Fonts/Avenir Next.ttc"
SERIF = "/System/Library/Fonts/Supplemental/Georgia.ttf"


@cache
def studio():
    # Separate the pale contour from the background even on the lit side.
    wash = Image.linear_gradient("L").resize(refined.PLATE)
    return ImageOps.colorize(wash, "#A2ABB3", "#717A83")


def panel(version, view, frame, gray):
    prefix = version + ("gray" if gray else "")
    path = BUILD / "plates" / f"{prefix}-{view}-{frame:04d}.png"
    if not gray:
        return refined.composite(path, refined.PLATE)
    with Image.open(path) as image:
        if image.size != refined.PLATE or image.mode != "RGBA":
            raise ValueError(f"Expected {refined.PLATE} RGBA: {path}")
        plate = studio().copy()
        plate.paste(image, mask=image.getchannel("A"))
        return plate


def sheet(frames, gray):
    """Each camera has a before/after pair at full plate resolution."""
    w, h = refined.PLATE
    left, top, margin = 260, 248, 40
    gutter, pair_gap, row_gap = 16, 64, 28
    pair_width = 2 * w + gutter
    width = left + len(VIEWS) * (pair_width + pair_gap) - pair_gap + margin
    height = top + len(frames) * (h + row_gap) - row_gap + margin
    paper, ink, muted, line = (("#F6F7F8", "#263748", "#516273", "#B3BFC9") if gray
                               else (refined.PAPER, refined.INK, refined.MUTED, "#D5BEA5"))
    page = Image.new("RGB", (width, height), paper)
    draw = ImageDraw.Draw(page)
    title = ImageFont.truetype(SERIF, 84)
    label = ImageFont.truetype(SANS, 64)
    draw.text((left // 2, 188), "Clay" if gray else "Color", muted, label, anchor="mm")
    for row, frame in enumerate(frames):
        y = top + row * (h + row_gap)
        draw.text((left // 2, y + h // 2), f"F{frame:03d}", ink, label, anchor="mm")
    for pair, (view, name) in enumerate(VIEWS):
        start = left + pair * (pair_width + pair_gap)
        draw.text((start + pair_width // 2, 72), name, ink, title, anchor="mm")
        draw.line((start, 136, start + pair_width - 1, 136), line, width=4)
        for col, (version, caption) in enumerate(VERSIONS):
            x = start + col * (w + gutter)
            draw.text((x + w // 2, 188), caption, muted, label, anchor="mm")
            for row, frame in enumerate(frames):
                y = top + row * (h + row_gap)
                page.paste(panel(version, view, frame, gray), (x, y))
    return page


def small():
    """Actual output pixels, not enlarged insets. Open at 100% to compare."""
    left, top, stride = 132, 68, 220
    page = Image.new("RGB", (left + stride * len(refined.KEYS) + 10, 590), refined.PAPER)
    draw = ImageDraw.Draw(page)
    font = ImageFont.truetype(SANS, 20)
    draw.text((left // 2, 34), "Close-up", refined.MUTED, font, anchor="mm")
    for col, frame in enumerate(refined.KEYS):
        x = left + col * stride + stride // 2
        draw.text((x, 34), f"F{frame:03d}", refined.INK, font, anchor="mm")
        y = top
        for width in (128, 200):
            height = round(width * refined.PLATE[1] / refined.PLATE[0])
            for version, caption in VERSIONS:
                if col == 0:
                    center = y + height // 2
                    draw.text((left // 2, center - 13), caption, refined.INK, font, anchor="mm")
                    draw.text((left // 2, center + 13), f"{width} px", refined.MUTED, font, anchor="mm")
                tile = panel(version, "close", frame, False)
                tile = tile.resize((width, height), Image.Resampling.LANCZOS)
                page.paste(tile, (x - width // 2, y))
                y += height + 12
            y += 16
    return page


def desktop():
    page = Image.new("RGB",(1610,608),"#324248")
    draw = ImageDraw.Draw(page)
    font = ImageFont.truetype(SANS,21)
    x = 18
    for frame in (1,101):
        with Image.open(BUILD/f"desktop-{frame:04d}.png") as source:
            for height in (256,384,512):
                width = round(height*682/1024)
                tile = source.resize((width,height),Image.Resampling.LANCZOS)
                page.paste(tile,(x,534-height),tile)
                draw.text((x+width//2,566),f"F{frame:03d} / {height} px",refined.PAPER,font,anchor="mm")
                x += width+5
        x += 20
    return page


def save(page, target):
    page.save(target)
    print(target, page.size, flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("sample", "gray", "boards", "movie","desktop"))
    mode = parser.parse_args().mode
    if mode in ("sample", "gray"):
        frames = QUICK if mode == "sample" else refined.KEYS
        save(sheet(frames, True), BUILD / f"{mode}.png")
        return

    PREVIEW.mkdir(exist_ok=True)
    if mode == "desktop":
        save(desktop(),PREVIEW/"FlowDesktop.png")
    elif mode == "movie":
        # Reuse the established 30 fps compositor, pointing exclusively at Flow.
        refined.BUILD = BUILD
        refined.movie(PREVIEW / "Flow.mp4")
    else:
        save(sheet(refined.KEYS, True), PREVIEW / "FlowGray.png")
        save(sheet(refined.KEYS, False), PREVIEW / "Flow.png")
        save(small(), BUILD / "Small.png")


if __name__ == "__main__":
    main()
