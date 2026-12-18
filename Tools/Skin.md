# Noel: skin review

Open `Art/Noel-Skin.blend` and play frames 1-181 at 30 fps. Use Cycles
Rendered view to see the contact shadows. In `Noel | marmalade`, select
`Tabby | Skin` for vertex groups, preserve-volume Armature and corrective
keys. `Tabby | smile` carries the original face strokes on Head; no old
kitten meshes or proxy volumes are in the scene. Select `Feline` and enable
In Front for a bone overlay. Frame 1 is a posed tuck, not edit-mode rest.

The input is **Art/Noel-Skeleton.blend**, not the earlier 121-frame backup
under `build/skeleton/accepted`. The 181-frame study has an unchanged action
and local skeleton. The only placement transform is:

```text
world = Rz(0.073) * (0.78 * armature_local + (-0.52, -1.65, 2.16))
```

The lid is at world Z=2.16. F1 rests, F30 loads the other side, F49 lifts,
F75 clears the lip, F101 dips toward the fixed gift 26 without touching,
F127 clears the rim again, F146 folds and F165 lands. The 6 s movie shows
the same frames in two locked cameras. Only the duplicate F181 is omitted.
The key sheet adds the profile and front oblique views.

## Rebuild

From the project root, use Blender 5.3.1 with its bundled NumPy, Python 3,
uv, Pillow, macOS Avenir Next and FFmpeg with libx264. Set `BLENDER` if the
app is not in `/Applications`. If `build/skeleton/evaluated.json` is
missing, first run `make skeleton-check` with the matching study sources
and macOS Metal/Xcode tools. No check requires a running desktop app.

```bash
bash Tools/Skin.sh check  # build, reopen and audit; refresh SkinChecks.json
bash Tools/Skin.sh full   # same, plus render, board and MP4
```

Both write `build/skin/Skin.blend`, **not** the editable Art delivery.
The three audits run in independent Blender processes. To inspect the
delivered file without rebuilding, run from the root:

```bash
for test in SkinAudit SkinInside SkinProof; do
  /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup \
    --disable-autoexec "$PWD/Art/Noel-Skin.blend" --python-exit-code 1 \
    -P "$PWD/Tools/$test.py" || break
done
```

These commands refresh `build/skin/{audit,inside,proof}.json`. The combined
`Preview/SkinChecks.json` is produced by `SkinReport.py` only when the three
full runs have the same blend hash as the build. `SkinRender.py -- quick`
as Blender script arguments renders poses 1 and 101 in `build/skin/quick`;
the full plates are in `build/skin/frames`. `SkinBoard.py` composites those
plates on paper using their original alpha, without removing any scenery.

## Construction

`SkinGeometry.py` samples the body, neck, ears, folded legs and curled tail
as one field. Dual quads form the shell. The two arm openings are stitched
to rings lofted with separate inner/outer profiles around the real elbow.
Body weights follow regional masks; the sleeves use longitudinal weights
so the forearm cannot drag the nearby belly. `SkinCoat.py` paints pads,
socks and markings in bind space and remaps the old expression.

`SkinBuild.py` applies DQ skinning, then computes a target surface from
the accepted shoulder, elbow, wrist and digit positions. The sternum settles
between the forearms and releases as the paw lifts. Smoothing and strain
limits distribute shortening around the neck and axilla. Inverse blended
rotation converts the residual to pre-Armature shape deltas, compressed
into 49 editable relative shape keys for this clip. The keys have their
own action; retime both actions together. Re-solve the corrections after
substantial weight or pose edits. This is not a general-purpose IK solver.
The lid material in this copy uses local ambient occlusion against the
moving surface, not a painted contact patch or a floating shadow plane.

## What the checks mean

- `SkinAudit.py`: 721 evaluated poses at 120 Hz. Checks normalized bone
  weights, manifold edge pairing, skeleton axes and endpoints, loop drift,
  non-neighbour triangle intersections, complete stage BVH and clipping
  against the real 112-sided lid. Contact tolerance is 0.001 world BU.
  Shared-vertex triangle pairs and intentional facial attachments are
  excluded; face details are still tested against limbs and scenery.
- `SkinInside.py`: main skin only. Three ray directions, majority parity
  at nine points per bone, plus an independent full-segment ray test.
  `Forearm.L@0` is the elbow and `@0.5` is the forearm midpoint. Landmark
  depths are nearest surface distances in world BU, not tube radii.
  Section areas and centroid-capped material-band volumes are relative to
  the unposed bind mesh. They are deformation diagnostics, not tissue volume.
- `SkinProof.py`: compares positions, triangulation and transforms of all
  1,060 environment meshes to the original, checks a single body component,
  actual world bone lengths, and follows the same sole vertex for each
  required contact. The active paw is planted during F1-31 and F165-181.
  Paw-to-head and paw-to-gift distances use distal vertices against triangles
  at nine poses, not a continuous minimum-separation bound.

No sampled bone crossed the body or failed containment. The elbow is the
tightest area: the right elbow has 0.0223 BU of skin clearance. The active
elbow band varies from 0.668 to 1.196 of bind volume as the fold closes
and opens; the mean cross-section stays above 0.898. Local edges under
the chin and between the shoulders range from 0.262 to 2.236 times bind
length. These are residual compression and stretching, not changing bone
lengths. Sampling is not continuous collision detection. No claim is made
about other actions, force balance, the production runtime or its exporter.
