"""Validate native Core Animation output, not just the Blender texture."""

import os
from pathlib import Path

import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
PROOF = Path(os.environ.get("NOEL_PROOF_DIR", ROOT / "Preview"))
PROOF.mkdir(parents=True, exist_ok=True)


def composite(image, color):
    background = Image.new("RGB", image.size, color)
    background.paste(image, mask=image.getchannel("A"))
    return background


def pair(left, right, path):
    result = Image.new("RGB", (left.width + right.width, left.height))
    result.paste(left)
    result.paste(right, (left.width, 0))
    result.save(PROOF / path)


def verify_illustration():
    source = Image.open(ROOT / "Art/Front.jpg")
    render = Image.open(ROOT / "Art/Tree.png")
    app = Image.open(ROOT / "build/App-1024.png")
    assert source.size == render.size == app.size == (682, 1024)
    alpha = np.asarray(app.getchannel("A"))
    assert np.array_equal(alpha, np.asarray(render.getchannel("A")))
    assert alpha[854, 590] == alpha[891, 590] == alpha[0, 0] == 0
    assert 0 < alpha[972, 330] < 255
    assert alpha[498, 158] == alpha[510, 194] == 255
    solid = alpha == 255
    assert solid.sum() > 345000
    assert np.array_equal(np.asarray(source)[solid], np.asarray(app)[solid, :3])
    cream = composite(app, (253, 246, 228))
    errors = np.abs(np.asarray(cream, dtype=int) - np.asarray(source))
    assert errors.mean() < .5
    print(f"Exact opaque pixels: {solid.sum()}; full frame mean channel error: {errors.mean():.3f}/255")
    for height in (256, 384, 512):
        scaled = Image.open(ROOT / f"build/App-{height}.png")
        expected = render.resize(scaled.size, Image.Resampling.LANCZOS)
        diff = np.abs(np.asarray(composite(scaled, "#263349"), dtype=int)
                      - np.asarray(composite(expected, "#263349")))
        print(f"{scaled.size}: mean deviation from Lanczos: {diff.mean():.3f}")
        assert diff.mean() < 4
    pair(source, cream, "Comparison.png")
    pair(composite(app, "#f3ecdf"), composite(app, "#122339"), "Wallpapers.png")


def verify_model():
    def frame(name):
        image = Image.open(ROOT / f"build/{name}.png")
        assert image.size == (682, 1024)
        left, top, right, bottom = image.getbbox()
        assert 0 < left < right < image.width and 0 < top < bottom < image.height
        assert (np.asarray(image)[:, :, 3] == 255).sum() > 300000
        return composite(image, "#fff7e6")

    front = frame("View0")
    pixels = np.asarray(front, dtype=int)
    # One sleeping breath: the back rises, then settles to the same silhouette.
    cat = (141, 669, 527, 836)
    back = (315, 680, 405, 759)
    rest = frame("rest")
    sleep, yawn, swish = (frame(name) for name in ("sleep", "yawn", "swish"))

    def change(pose, region):
        return np.abs(np.asarray(rest.crop(region), dtype=int) - np.asarray(pose.crop(region))).mean()

    assert change(sleep, back) > .5, "No visible breath"
    assert change(frame("exhale"), cat) < .1, "Breathing did not loop"
    face = (180, 713, 279, 802)
    assert change(yawn, face) > 5, "No visible yawn"
    assert change(swish, (350, 800, 480, 940)) > 5, "No visible tail lift"
    assert change(swish, face) < 1, "Tail motion moved the sleeping face"
    print("Sleeping breath, yawn and tail swish passed")

    # Keep the face, paws and tail at the same scale across all three panels.
    tiles = [pose.crop((135, 654, 535, 945)) for pose in (sleep, yawn, swish)]
    width, height = tiles[0].size
    gap = 10
    poses = Image.new("RGB", (3*width + 4*gap, height + 2*gap), "#fff7e6")
    for i, tile in enumerate(tiles):
        poses.paste(tile, (gap + i*(width + gap), gap))
    poses.save(PROOF / "CatActions.png")
    assert np.abs(pixels[890:] - np.asarray(frame("NoGifts"))[890:]).mean() > 10
    for i, x in enumerate([91, 150, 215, 500, 589]):
        lift = np.abs(pixels - np.asarray(frame(f"Lid{i}")))
        # The center box rests on a second parcel; only its top moves.
        if i == 2:
            assert lift[830:890,195:271].mean() > 2
            assert lift[920:975,215:251].mean() < .1
        else:
            assert lift[850:975,x-34:x+34].mean() > 2
    assert np.abs(pixels - np.asarray(frame("View360"))).mean() < .1
    for angle in [-65, -27, 35, 90, 180]:
        assert np.abs(pixels - np.asarray(frame(f"View{angle}"))).mean() > 15
    winding = np.abs(pixels - np.asarray(frame("Wound")))
    assert winding[825:910, 576:642].mean() > 10
    assert winding[290:350, 386:440].mean() > 1
    coats = [frame(f"Coat{i}") for i in range(4)]
    assert np.array_equal(pixels, np.asarray(coats[0]))
    sheet = Image.new("RGB", (800, 500))
    for index, coat in enumerate(coats):
        assert np.array_equal(pixels[:650], np.asarray(coat)[:650])
        crop = coat.crop((140, 675, 540, 925))
        sheet.paste(crop, (400*(index % 2), 250*(index // 2)))
        for other in coats[:index]:
            assert np.abs(np.asarray(coat, dtype=int)[720:815, 240:470] -
                          np.asarray(other)[720:815, 240:470]).mean() > 10
    sheet.save(PROOF / "Coats.png")
    swing = np.abs(pixels - np.asarray(frame("Ornaments")))
    assert swing[270:350, 235:330].mean() > 1 and swing[550:630, 442:530].mean() > 1
    assert swing[420:480, 430:490].mean() < .1
    assert swing[745:800, 235:341].mean() < .1
    fling = np.abs(pixels - np.asarray(frame("Fling")))
    assert fling[50:150].mean() > 2 and fling[950:970].mean() < .1
    print("Four coats, independent bell and bauble, drag and pinned base passed")
    front.save(PROOF / "Noel.png")
    design = Image.open(ROOT / "Art/Front.jpg")
    pair(design, front, "DesignVsModel.png")
    crop = (125, 657, 519, 928)
    pair(design.crop(crop).resize((788, 542)), front.crop(crop).resize((788, 542)), "Kitten.png")
    pair(frame("View-27"), frame("View35"), "Turntable.png")
    print("Metal: front, sides, back, 360-degree wrap, winding key and lights passed")


if __name__ == "__main__":
    verify_illustration()
    verify_model()
