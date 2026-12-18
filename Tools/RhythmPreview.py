"""uv run --no-project -p 3.12 --with pillow --with numpy python Tools/RhythmPreview.py"""

from contextlib import contextmanager
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.dont_write_bytecode = True
from RefinedBoard import INK, MUTED, PAPER, PREVIEW, ROOT, VIDEO, composite
from RefinedProof import digest
from RhythmSource import resolve


BUILD = ROOT / "build/rhythm"
FLOW = resolve("Preview/Flow.mp4")
FPS, COUNT = 30, 180
KEYS = (32, 44, 68, 96, 120, 144)
PANEL = (960, 540)
COMPARE = (1920, 600)


def probe(path, size):
    """Check actual presentation times, not just the container's nominal rate."""
    data = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
        "-show_entries", "frame=pts:stream=codec_name,width,height,pix_fmt,color_space,"
        "avg_frame_rate,time_base,duration,nb_read_frames", "-of", "json", str(path),
    ]))
    stream, = data["streams"]
    if not (stream["codec_name"] == "h264" and stream["pix_fmt"] == "yuv420p"
            and stream["color_space"] == "bt709" and (stream["width"], stream["height"]) == size
            and Fraction(stream["avg_frame_rate"]) == FPS and float(stream["duration"]) == COUNT / FPS
            and int(stream["nb_read_frames"]) == COUNT):
        raise ValueError(f"Unexpected stream in {path}: {stream}")
    tick = Fraction(stream["time_base"])
    if [frame["pts"] * tick for frame in data["frames"]] != [Fraction(i, FPS) for i in range(COUNT)]:
        raise ValueError(f"Expected {COUNT} consecutive frames starting at zero: {path}")
    return dict(stream, sha256=digest(path))


@contextmanager
def decoder(path, size):
    cmd = [
        "ffmpeg", "-v", "error", "-xerror", "-i", str(path), "-map", "0:v:0",
        "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1",
    ]
    length = size[0] * size[1] * 3
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as process:
        def read():
            pixels = process.stdout.read(length)
            if len(pixels) != length:
                raise ValueError(f"Short decoded frame: {path}")
            return Image.frombytes("RGB", size, pixels)

        yield read
        if process.stdout.read(1):
            raise ValueError(f"Extra decoded frame: {path}")
    if process.returncode:
        raise subprocess.CalledProcessError(process.returncode, cmd)


@contextmanager
def encoder(path, size):
    cmd = [
        "ffmpeg", "-v", "error", "-n", "-f", "rawvideo", "-pixel_format", "rgb24",
        "-video_size", "%dx%d" % size, "-framerate", str(FPS), "-i", "pipe:0", "-an",
        "-vf", "scale=out_color_matrix=bt709", "-colorspace", "bt709",
        "-color_primaries", "bt709", "-color_trc", "bt709",
        "-c:v", "libx264", "-preset", "medium", "-crf", "15", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(path),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as process:
        yield process.stdin
    if process.returncode:
        raise subprocess.CalledProcessError(process.returncode, cmd)


def verify(path, size, references):
    """Compare every decoded frame to its pre-encode RGB source at quarter scale."""
    stream = probe(path, size)
    errors = {}
    with decoder(path, size) as read:
        for frame, source in enumerate(references, 1):
            decoded = np.asarray(read().reduce(4), dtype=np.int16)
            diff = np.abs(decoded - source)
            # Don't allow a correct panel to dilute an error on the other side.
            panels = np.hsplit(diff, 2) if size == COMPARE else (diff,)
            errors[frame] = max(float(panel.mean()) for panel in panels)
    if len(errors) != COUNT or max(errors.values()) >= 5:
        raise ValueError(f"Decode mismatch: {path}, worst frame {max(errors, key=errors.get)}")
    return dict(stream, decodedFrames=len(errors), rgbMAE255=errors,
                maxMAE255=max(errors.values()), verificationScale="1/4")


def render(paths, movie, compare, board):
    label = ImageFont.truetype("/System/Library/Fonts/Supplemental/Georgia.ttf", 28)
    small = ImageFont.truetype("/System/Library/Fonts/Avenir Next.ttc", 20)
    template = Image.new("RGB", COMPARE, PAPER)
    draw = ImageDraw.Draw(template)
    for x, title in ((480, "Flow  /  Before"), (1440, "Rhythm  /  After")):
        draw.text((x, 30), title, INK, font=label, anchor="mm")
    sheet = Image.new("RGB", (COMPARE[0], COMPARE[1] * len(KEYS)), PAPER)
    originals, pairs = [], []
    with (decoder(FLOW, VIDEO) as read_flow,
          encoder(movie, VIDEO) as full, encoder(compare, COMPARE) as split):
        for frame, path in enumerate(paths, 1):
            rhythm = composite(path, VIDEO)
            full.write(rhythm.tobytes())
            row = template.copy()
            row.paste(read_flow().resize(PANEL, Image.Resampling.LANCZOS), (0, 60))
            row.paste(rhythm.resize(PANEL, Image.Resampling.LANCZOS), (960, 60))
            ImageDraw.Draw(row).text((960, 30), f"F{frame:03d} / {COUNT}", MUTED,
                                     font=small, anchor="mm")
            split.write(row.tobytes())
            if frame in KEYS:
                sheet.paste(row, (0, KEYS.index(frame) * COMPARE[1]))
            originals.append(np.asarray(rhythm.reduce(4)))
            pairs.append(np.asarray(row.reduce(4)))
    sheet.save(board)
    return originals, pairs


def main(build=BUILD, preview=PREVIEW):
    paths = [build / "movie" / f"{frame:04d}.png" for frame in range(1, COUNT + 1)]
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(path)
    targets = (preview / "Rhythm.mp4", preview / "RhythmCompare.mp4",
               preview / "Rhythm.png", preview / "video.json" if preview != PREVIEW else build / "video.json")
    for target in targets:
        if target.exists():
            raise FileExistsError(target)

    report = dict(flow=probe(FLOW, VIDEO), crf=15,
                  sourceSHA256={path.name: digest(path) for path in paths})
    # Publish only verified artifacts; hard links cannot clobber another run.
    with TemporaryDirectory(dir=build) as staging:
        movie, compare, board, manifest = [Path(staging) / target.name for target in targets]
        originals, pairs = render(paths, movie, compare, board)
        report["movie"] = verify(movie, VIDEO, originals)
        report["compare"] = verify(compare, COMPARE, pairs)
        with Image.open(board) as sheet:
            sheet.verify()
            report["board"] = dict(size=sheet.size, frames=KEYS, sha256=digest(board))
        report["ok"] = True
        manifest.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
        for target in targets:
            target.hardlink_to(Path(staging) / target.name)
            print(target, flush=True)


if __name__ == "__main__":
    main(preview=Path(sys.argv[1]) if len(sys.argv)>1 else PREVIEW)
