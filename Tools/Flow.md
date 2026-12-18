# Noel / Flow: from cheek to elbow

Start with `Preview/FlowGray.png`. The rightmost pair is a shoulder crop,
not a separate pose. Compare F49 (folded), F75 (crossing the rim) and F101
(lowest paw). The shoulder should read as a sloping continuation of the
back, not a ball with a cylinder plugged into the bottom. The crease at
the inside of the bent elbow is intentional. `Preview/Flow.png` repeats
the same geometry and views in color. Both boards use Refined on the left
and Flow on the right. `Preview/Flow.mp4` covers the same 180 unique poses
at normal speed. F181 is reserved for testing the wrap.

## Diagnosis and changes

Refined already had a single connected closed mesh. All 26,230 polygons
were smooth; there were no marked sharp edges or custom normals. But the
48-edge borders between each upper arm and the trunk turned abruptly. The
rest-pose body and the ring sweep also used different parameterizations.
Thin diagonal triangles across the join sheared much more than edge-length
checks alone suggested. The lower cheek pigment stopped at a region label.
Short-range ambient occlusion, the pile comb and the old color break made
the folds read as separate objects.

- `FlowBuild.py` retains the editable Armature modifier and all 36 deform
  groups. It blends chest, neck, scapula and upper-arm weights along actual
  mesh edges. 9,416 vertices have a weight change above 1e-5. No vertices
  tagged as rear feet or tail were repainted. Smaller weight contributions
  from neighboring groups can still occur on the trunk. There are up to
  ten influences, not a four-weight runtime export.
- The old pose is a starting point, not the new target. A lateral ruff
  broadens behind the cheek, the underside lengthens into the sternum on
  lift, and the shoulder follows the animated blade, socket and elbow.
  The outside of the sleeve blends up into the chest. The inside keeps
  a fold and the rear of the elbow retains extra cover. The tree side has
  less lateral displacement. No skeleton, timing or scenery changes.
- Rather than replace the connectivity and invalidate the coat's anchor
  indices, redistribute the material lattice on both sides of the join
  in the posed mesh. Fair over neighboring vertices, then constrain short
  edge compression, long edges, and the deformation of thin triangles'
  altitude vectors. A separate oblique band restores the moving crest.
  The first attempt retracted the skin past the right elbow and folded
  the ear. `build/flow/Study01.blend` is a six-pose diagnostic, NOT a
  playable delivery. `Study02` and `Study03` preserve the next iterations.
- The inverse weighted rotation converts the residual from the new
  Armature deformation into bind space at 66 poses. The fitted additive
  layer has 53 `Flow | collar` keys alongside the original keys. The
  separate `Flow | ear concha and rim` key recesses the ear front and
  rolls the edge without moving the tip through the back. Use the whole
  stack at its authored values; it is fitted to this action, not generic
  muscle simulation or a guarantee for arbitrary new IK poses.
- `FlowGroom.py` carries the cream bib from chin to throat, narrows it on
  the outside of the arm, and combs the pile along the scapula and upper
  arm. The same edge dye reaches the actual geometric ribbons. It softens
  root darkness and local shading, adds pale ear wisps, subtle pad spots
  and lid warmth, and preserves the physical smile and pink nose meshes.
  The 106,000 locks still use the original material edge and wing indices.

## Reference study

- [Jordi](https://commons.wikimedia.org/wiki/File:Jordi_cat_portrait.jpg),
  [front](https://commons.wikimedia.org/wiki/File:Gato_Comun_Europeo_mirando_directamente.jpg)
  and [profile](https://commons.wikimedia.org/wiki/File:2020-06-29_Katzen_Bayern_102.jpg):
  retain cheek fullness and a short chin, with the fur turning rearward
  and down rather than ending at the jaw.
- [Orange Tabby by vinish.dev](https://vinish.dev/free-3d-models/cats),
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): the separate
  GLB measurements in `build/face/vinish.json` give a proximal/distal
  forearm width ratio of 1.43-1.57 in Walk. Keep the taper, not the
  standing proportions or its Chest-to-Upper chain without a scapula.
- [Sphynx Cat by Animal Animator](https://animalanimator.com/the-ultimate-sphinx-cat-reference-for-animal-animators/)
  ([Sketchfab](https://sketchfab.com/3d-models/sphynx-cat-rigged-animated-10-anims-0b86bde7a8b64fd7a459035b339a790f)).
  Inspected sampled frames from the author's [Stalk](https://media.animalanimator.com/the-ultimate-sphinx-cat-reference-for-animal-animators/video/sphinx-cat-stalk-loop.mp4)
  and [Paw Lick](https://media.animalanimator.com/the-ultimate-sphinx-cat-reference-for-animal-animators/video/sphinx-cat-paw-lick-loop.mp4)
  video loops for the low shoulder, sliding crest and opposite-side load.
  The paw-lick example is seated, not prone. These illustrate the requested
  actions; they are not a claim of binary identity with the Sketchfab clips.
  No external skin, weights, images or motion clips are embedded in Flow.

## Reading the checks

`FlowMotion.py` compares both saved projects every quarter frame. At each
seam, measure the angle between vertex normals at opposite ends of edges
crossing the old region labels. Compute the 95th percentile within each
pose and then its maximum over 721 samples. It is not a joint angle.

| Metric | Refined | Flow |
| --- | ---: | ---: |
| Head and chest, 122 edges | 9.43 deg | 4.88 deg |
| Left upper arm, 48 edges | 69.14 deg | 54.48 deg |
| Right upper arm, 48 edges | 61.83 deg | 23.10 deg |
| Peak principal stretch, 13,952 fixed material triangles | 6.742 | 2.962 |
| All body edges, minimum / maximum ratio to bind | 0.290 / 2.218 | 0.358 / 1.907 |

The stretch is the largest singular value of the posed triangle relative
to the same three bind vertices. The worst moves from [7713,7712,7890] at
F79.5 to [9446,9658,9659] at F76. This is different from an individual
edge or a physical measure of muscle deformation. `FlowMeasure.py` uses
12 selected poses and also tracks the old extreme edges: 5846-6011 at
F98 improves from 0.290 to 0.377, 8853-8854 at F75.75 from 2.218 to 1.776.
The neck color step across labeled edges (mean linear RGB distance) drops
from 0.267 to 0.0056. At the arm rim the added gradient increases this
measure from 0.002 to about 0.021. It is not a perceptual image metric.

Not every local measure improves. The peak quarter-frame change of the
edge vector on the left rim rises from 0.00115 to 0.00145 world BU; the
right rises from 0.00052 to 0.00084. This includes rotation and is not
separation of vertices. The folded left axilla is still the sharper side.
Elbow cover is positive but thinner than Refined: minimum 0.0412 left
and 0.0699 right world BU. Inspect F12-18, F75-76 and F135-146 closely.

`FlowAudit.py` checks the original rig/rest, pose samples, weight sums,
connected surface and contacts, full environment, self-overlaps and
containment (37 segments, nine three-direction parity probes per segment
and a ray along each). The body pass unlinks only the coat in memory.
Pairs sharing a vertex and intentional expression attachments are excluded.
The top contact tolerance is 0.001 world BU. Active paw support is required
F1-31 and F165-181. The other three paws are tested throughout.
The separate coat pass checks all integer frames including F181: roots,
length, framing, loop and actual lock triangles against the set. There is
no hair/body or hair/hair rejection and no continuous collision guarantee.
`FlowMotion.py` also runs the existing integer-frame expression checks.

`Preview/FlowDesktop.png` renders the whole set in the 682:1024 canvas
aspect at the desktop panel's 256, 384 and 512 height presets, one pixel
per point for inspection at 100%. It is not the production Metal renderer.
The small preset conveys the paw movement and ginger silhouette better
than fine whiskers. `build/flow/Small.png` is a separate 128/200 px wide
close-up comparison. `build/flow/decoded.png` samples the encoded movie.

## Reproduce

Use Blender 5.3.1 with bundled NumPy, macOS Avenir Next and Georgia,
uv, Python 3.12, Pillow, NumPy, FFmpeg/libx264 and ffprobe. Use `BLENDER`
to override the binary. From the project root with `Art/Noel-Refined.blend`
and the original scene in place, run `make skeleton-check` if the accepted
120 Hz reference `build/skeleton/evaluated.json` is absent.

```bash
bash Tools/Flow.sh look   # rebuild, quick body + coat, 5 poses x 3 views
bash Tools/Flow.sh check  # rebuild and full geometry, motion and fiber tests
bash Tools/Flow.sh full   # add boards, desktop sizes, 180 frames, encode, proof
```

The script writes `build/flow/Flow.blend` and refreshes Flow outputs only.
It does not install over Art, run the formal application, or fetch external
assets. The delivered Art file and rendered build copy were compared byte
for byte. `Preview/FlowChecks.json` collects the measurements and hashes.
