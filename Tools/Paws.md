# Noel / Paws

Independent Blender study based on `Art/Noel-Cozy.blend`. No runtime
changes. The editable scene uses the original 37-bone rig at 30 fps.

- `Preview/PawsGift.mp4`: F1-120. The left paw brushes the bow of gift
  26, now on a second wrapped parcel. F44 is the nearest approach, not a
  penetration; a damped keyframed response starts at F45. This is not a
  rigid-body simulation.
- `Preview/PawsBelly.mp4`: F121-300. F196 is 2.5 seconds into this clip.
  The shoulder leads the pelvis. The cheek and flank rest on the lid at
  F180-227; the right foreleg braces on recovery. F301 is the closure
  sample, not an extra movie frame.
- `Preview/PawsGray.png`: six orthographic studies of the same foreleg
  with fur and colour removed. `PawsRender.py` switches the colour camera
  framing at F121; the saved scene opens with the gift framing.

## Geometry

The front legs, wrists, pads and toes are part of the connected body, not
separate spheres. Pose-space keys reshape the original rings. Loaded paws
flatten and spread; the digital pads and lobed central pad have geometric
relief as well as colour. The contour studies used Sphynx and Vinish as
visual references, plus [a loaded paw](https://commons.wikimedia.org/wiki/File:Miyako%27s_paw_(8726493795).jpg)
and [a sole](https://commons.wikimedia.org/wiki/File:Little_cat%27s_paw.jpg).
No external model, still or motion file was embedded. Keep the inherited
Rhythm / Desktop Cat notice in `Tools/RhythmLicense.txt`.

The old tail was fused to the thigh. The Paws copy redistributes those
weights to the pelvis, reshapes the hip and skins a separate closed brush
to the same eight tail bones. Their old rotation locks are muted for the
baked tracks. The proximal cuff intentionally enters the haunch; the rest
of the tail must clear the body. This is not a single watertight print
mesh. The original 106,000 brushes remain, with 11,400 on the new tail.

## Reproduction and checks

Use the actual Cozy scene (not a pointer), Blender 5.3.1 on macOS, uv,
Python 3.12, Pillow, NumPy, Hiragino Sans GB, ffmpeg/libx264 and ffprobe.
The `BLENDER` environment variable can override the executable. From the
project root in a checkout with no existing Paws delivery:

```sh
bash Tools/Paws.sh build
bash Tools/Paws.sh look
bash Tools/Paws.sh check
bash Tools/Paws.sh coat
bash Tools/Paws.sh gray
bash Tools/Paws.sh movie
bash Tools/Paws.sh pack
```

`full` runs those stages. `pack` refuses to replace delivered files. It
checks scene and frame hashes and decodes both clips against the source
renders. For iterations use `look`, `gray`, `check quick` or `coat quick`
after `build`. Working files are under `build/paws`.

`check.json` and `coat.json` evaluate F1-301 at integer frames. Distances
are in world Blender units relative to the lid at Z=2.16. `Head` is the
minimum of the head region, not a facial landmark. Tail gap is the minimum
height of the skin over the lid plane, not the tip centre or the fur.
`rear` gives hind toe bone endpoints. Edge ratios measure the active wrist
and paw relative to F1, not material strain across the entire body. The
audit tests nonadjacent skin crossings, tail self-intersection, tail/body
overlap beyond the first 18 rooted rings, bone containment, stage and gift
clearance, fur roots, framing and return poses. It does not simulate
pressure, hair-to-hair collision or arbitrary poses outside this timeline.
