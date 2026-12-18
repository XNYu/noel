"""Pack the four rendered coats into a portable, offline progress journal."""

from base64 import b64encode
from io import BytesIO
from pathlib import Path

from PIL import Image


root = Path(__file__).resolve().parents[1]
page = (root / "Tools/Noel.template.html").read_text()
for i in range(4):
    image = Image.open(root / f"build/Coat{i}.png")
    for name, region, width in [("tree", image, 520), ("face", image.crop((208, 678, 377, 847)), 100)]:
        asset = BytesIO()
        region.thumbnail((width, 1000), Image.Resampling.LANCZOS)
        region.save(asset, "WEBP", quality=89)
        page = page.replace(f"@{name}{i}@", "data:image/webp;base64," + b64encode(asset.getvalue()).decode())
(root / "Noel.html").write_text(page)
