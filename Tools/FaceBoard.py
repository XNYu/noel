"""uv run --no-project -p 3.12 --with pillow python Tools/FaceBoard.py {sample|boards|body|movie}"""

import argparse

from PIL import Image, ImageDraw, ImageFont

import RefinedBoard as refined


BUILD = refined.ROOT / "build/face"
PREVIEW = refined.PREVIEW
PORTRAIT = (960, 860)
VIEWS = (("front", "Front"), ("side", "True profile"), ("three", "Three-quarter"))
FINISHES = (("gray", "Clay"), ("", "Fur"))


def portrait_sheet(frame):
    """Keep all twelve portraits at native size, with labels in the margins."""
    w, h = PORTRAIT
    left, top, margin = 240, 128, 32
    gutter, row_gap, pair_gap = 24, 16, 48
    pair_height = 2 * h + row_gap
    width = left + len(VIEWS) * (w + gutter) - gutter + margin
    height = top + 2 * pair_height + pair_gap + margin
    page = Image.new("RGB", (width, height), refined.PAPER)
    draw = ImageDraw.Draw(page)
    title = ImageFont.truetype("/System/Library/Fonts/Supplemental/Georgia.ttf", 62)
    label = ImageFont.truetype("/System/Library/Fonts/Avenir Next.ttc", 48)
    finish_font = title.font_variant(size=56)

    draw.text((left // 2, 58), f"Frame {frame:03d}", refined.MUTED,
              font=label.font_variant(size=36), anchor="mm")
    for column, (_, camera) in enumerate(VIEWS):
        x = left + column * (w + gutter)
        draw.text((x + w // 2, 58), camera, refined.INK, font=title, anchor="mm")
        draw.line((x, 106, x + w - 1, 106), "#D5BEA5", width=3)

    for pair, (suffix, finish) in enumerate(FINISHES):
        pair_top = top + pair * (pair_height + pair_gap)
        for row, (version, caption) in enumerate(refined.VERSIONS):
            y = pair_top + row * (h + row_gap)
            center = y + h // 2
            draw.text((left // 2, center - 34), finish, refined.INK,
                      font=finish_font, anchor="mm")
            draw.text((left // 2, center + 34), caption, refined.MUTED,
                      font=label, anchor="mm")
            for column, (view, _) in enumerate(VIEWS):
                path = BUILD / "portraits" / f"{version}{suffix}-{view}-{frame:04d}.png"
                panel = refined.composite(path, PORTRAIT, gray=(suffix == "gray"))
                page.paste(panel, (left + column * (w + gutter), y))
    return page


def save(page, target):
    page.save(target)
    print(target, flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("sample", "boards", "body", "movie"))
    mode = parser.parse_args().mode
    if mode == "sample":
        save(portrait_sheet(1), BUILD / "sample.png")
        return

    PREVIEW.mkdir(exist_ok=True)
    if mode == "boards":
        save(portrait_sheet(1), PREVIEW / "Face.png")
        save(portrait_sheet(101), PREVIEW / "FaceReach.png")
        return

    refined.BUILD = BUILD
    if mode == "movie":
        refined.movie(PREVIEW / "Refined.mp4")
    else:
        for gray, name in ((False, "Refined.png"), (True, "RefinedGray.png")):
            save(refined.sheet([(frame, gray) for frame in refined.KEYS]), PREVIEW / name)


if __name__ == "__main__":
    main()
