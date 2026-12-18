# Noel | final face and velvet study

Open `Art/Noel-Refined.blend` in Blender 5.3.1, use Cycles Rendered view
and play F1-181 at 30 fps. The delivery is self-contained. The desktop
application, the old Skin project, the approved Feline skeleton, the tree
and the presents have not been replaced. The active paw probes below the
rim toward gift 26, stops short and folds back. F181 repeats F1.

## What to inspect

- `Preview/Face.png` and `Preview/FaceReach.png`: V3 vs final at F1 and
  F101. Front, true side and 45-degree cameras are relative to the animated
  Head bone and the face's additional 0.43 rad yaw, not to the torso.
  Upper rows show only the continuous skin, without hair or expression.
  Lower rows include the actual expression mesh and groom. The stage is
  excluded only for the isolated diagnostic plates, never in the saved scene.
- `Preview/RefinedGray.png` and `Preview/Refined.png`: original Skin vs
  final, F1/49/75/101/146. Matched cameras; profiles here refer to the body.
  `Preview/Refined.mp4` uses the same final face and stage, one close camera.
- `build/refined/Shape.blend` is the pre-groom body, `build/refined/Velvet.blend`
  the groomed pre-face character. The initial pointed-face experiment is
  `build/face/Study01.blend`. The final pipeline never consumes the incomplete
  pre-face movie sequence. `build/face/movie` is a separate set of 180 frames.

### Editability

On `Tabby | Skin`, keep the Armature with preserve volume and 36 deform
groups. The 49 original keys are joined by 29 additive `Mochi` modes and
one `Kitten | facial planes` key. The latter displaces only head vertices.
Its value is 1; turning it off is for inspecting the underlying body only.
The expression and grooming were fitted to the finished head, not driven
by the slider. For new edits rerun the projection and comb in `FaceBuild.py`.
Retiming requires retiming the corrective action too.

`RefinedShape.py` follows the sliding blades and shoulder sockets, adds
triceps and olecranon relief, and moves the forearm belly proximally on
flexion. Each limb uses its own joint axes and loading. Width and depth
change independently, the wrist tapers and the palm spreads into three
soft lobes. The shoulder by the tree expands less laterally than the free
one. A shallow saddle separates the thigh from the curl: they still share
a surface, so free tail uncurling would need new topology.

`Tabby | Velvet` uses 106,000 pointed four-vertex ribbons, not a noise
filter. Geometry Nodes evaluate each root on an actual skin edge and use
an adjacent vertex and interpolated normals to transport the comb. Edit
`Sweep`, `Loft`, `Breadth`, `Comb U/V`, or the point colors. Do not reorder
skin vertices without regenerating the binding. The seed is fixed. Dark
roots, pale tips and a warm normal-based side/back light give a painterly
coat; the eyelids, nose, lip line and soles have reduced or no pile.

## Photo study

Viewed these real cats, for proportions and planes only. No photo texture
or reference asset is embedded in the delivery.

- [European shorthair, Javier Perez Montes](https://commons.wikimedia.org/wiki/File:Gato_Comun_Europeo_mirando_directamente.jpg):
  broad orbital level, gradual narrowing toward a small mandible, paired pads.
- [Katzen Bayern, side view](https://commons.wikimedia.org/wiki/File:2020-06-29_Katzen_Bayern_102.jpg):
  forehead to brow to shallow stop, short nasal slope, chin behind the nose.
- [Jordi, three-quarter](https://commons.wikimedia.org/wiki/File:Jordi_cat_portrait.jpg):
  cheek plane wrapping behind the whisker roots, ear bases blended into the skull.

The old broad ellipsoid is still the editable Basis, not the rendered
surface. The additive sculpt affects 6,193 vertices. At F1, head-local
horizontal intersections at heights 0, -0.14, -0.28 and -0.35 change from
1.353/1.278/1.092/0.929 to 1.294/1.177/0.937/0.734 BU. The maximum in the
measured band (-0.38 through +0.20) drops from 1.364 to 1.316. This includes
the back of the skull, not just the front cheek. The maximum stays at +0.16.
The earlier sharp cheek ridge was removed rather than displaced sideways.
The nose projects 0.744 local BU from the head origin; the two pad samples
project 0.693 and 0.694, chin 0.600. The clean pink nose follows the surface.
To retain topology the old six-point black outline is recessed inside the
head; its vertices stay at least 0.0299 local BU behind the surface.

## Asset comparison: what transfers

**Orange Tabby by [vinish.dev](https://vinish.dev/free-3d-models/cats),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).** Inspected
the supplied Idle and Walk images and imported the supplied GLB into a
separate factory scene. No model, animation, weights or materials were
copied. Its 32-bone rig has Idle, Walk, Trot, Run, Sit and Meow. Neither
the standing Idle nor the cycling Walk is the supported prone reach.

`FaceReference.py` takes 25 evenly spaced evaluated samples each for
Vinish Idle and Walk, and nine Noel poses. It measures transverse chords by casting both
ways from the forearm bone at 30%, 55% and 92% of elbow-to-wrist distance.
The rig's lateral axis is projected perpendicular to that bone. Only body
triangles count. This differs from the fixed skin loops in `sections.json`.

| Comparison | Vinish | Noel |
| --- | ---: | ---: |
| Nose width / eye spacing | 0.551 | 0.269 |
| Vertical nose drop / eye spacing | 0.477 | 0.358 |
| Nose protrusion from eye centres / eye spacing | 0.774 | 0.528 |
| Left proximal / distal chord, Idle F0 vs prone F1 | 1.520 | 1.766 |
| Left proximal / distal chord, Walk range vs reach poses | 1.432-1.570 | 1.640-1.809 |
| Left elbow included angle, Walk vs reach poses | 87.4-170.3 deg | 56.4-144.0 deg |

The facial proxies are bounding-box centres for Vinish's gold eyes and
Noel's closed lids, and the pink nose geometry at Idle F0 / Noel F1. They
are not homologous skull landmarks or target values. Keep the shorter
muzzle, small nose and wider-set smile of this kitten. Use the reference
for changes of plane and the forearm-to-wrist taper, not adult standing
proportions. At F101 Noel's active arm still tapers (1.640) while the
loaded opposite side stays fuller (1.794). Shoulder and elbow coverage
comes from the skin, not from hair concealing gaps.

**[Sphynx Cat by Animal Animator](https://sketchfab.com/3d-models/sphynx-cat-rigged-animated-10-anims-0b86bde7a8b64fd7a459035b339a790f)**
and the [author's full rig article](https://animalanimator.com/the-ultimate-sphinx-cat-reference-for-animal-animators/).
The Sketchfab listing says 45 bones, articulated scapulae, nine tail
bones and 10 animations. The linked article describes a different, expanded
107-joint setup with helpers and digit/claw joints; its forelimb table lists
`scapula, upperarm, forearm, hand x2`. These are published descriptions,
not a locally inspected Sphynx binary. Do not conflate those version counts.

- Vinish GLB: `Chest -> Front_Upper -> Front_Lower -> Front_Pastern -> Front_Paw`
  per side. No separate scapula. Its leg swing cannot directly drive Noel's
  blade rail, twist or palm/toe timing. The six-bone tail also differs.
- Noel, inspected on both sides: `Chest -> Scapula -> UpperArm -> Forearm
  -> Wrist -> Metacarpus -> Toe`. The blade is parented but not welded to
  the chest tail, allowing constrained travel. The upper arm is connected
  to the blade tip. The remaining forelimb links are connected. Eight tail
  segments and 37 bones total. Preserve the existing authored limits.
- Transfer the Sphynx principle of a separate moving shoulder and a low
  chest, and observe skin folding against the elbow. Do not copy its stated
  45-degree swing limit, gait phases, helper weights or naked-skin appearance.
  A retarget would require axis/rest mapping, new palm/toe splitting, support
  constraints, corrective re-solving and a fresh groom attachment check.

## Reproduce

Use Blender 5.3.1 (bundled NumPy), uv, Python 3.12, Pillow, macOS Georgia /
Avenir Next and FFmpeg with libx264. `BLENDER` overrides the executable.
From the project root, `make skeleton-check` regenerates the 181-frame
120 Hz sample reference if absent. This needs the matching macOS Metal toolchain.

```bash
bash Tools/Face.sh look           # F1 sample, quick body and hair checks
bash Tools/Face.sh check          # rebuild the head and run full checks
REBUILD_V3=1 bash Tools/Face.sh full  # start at Noel-Skin; render and package
```

Set `VINISH_GLB` to a local Orange Tabby GLB for the optional, separate
reference run. No external asset is required to make the character. To
measure an asset only, without rebuilding any Noel files:

```bash
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup \
  --disable-autoexec --python-exit-code 1 -P "$PWD/Tools/FaceReference.py" \
  -- vinish "$VINISH_GLB"
```

`Face.sh` writes `build/face/Face.blend`, not the Art delivery. Full mode
refreshes the final Preview files. `Refined.sh` is the intermediate V3
pipeline; do not use it to generate the final previews.

## Validation boundaries

`build/face/audit-full/` holds body, containment and placement reports.
The reopened final project was sampled every quarter frame (721 poses).
Non-neighbour body triangles, head vs limbs, the lid contact band and the
1,060 unchanged environment meshes were tested. Shared-vertex pairs and
intentional expression contact are excluded. Each of 37 bone segments gets
nine parity probes and a segment ray. Support checks use a 0.001 world BU
gap threshold; the reaching paw is required planted only F1-31 and F165-181.
No continuous collision, muscle dynamics or arbitrary-pose claim is made.
Relative to the old bind surface, edges span 0.290-2.218 and the left elbow
material band spans 1.074-1.864. These include the added sculpt, not just
temporal strain. The wrist remains narrow in extension.

`profile.json` checks the ring-centre fit of expression marks and the
recessed outline. `fiber.json` checks the evaluated 212,000 brush triangles
against the stage, attachment, length, framing and loop at all 181 integer
frames. Short overlapping locks and skin intersections are allowed; there
is no hair-hair or hair-body simulation. Fine tips can alias when reduced.
`noel.json` and `vinish.json` contain the separate reference measurements.
`Preview/RefinedChecks.json` consolidates results and hashes for the final
build, the boards and the decoded movie.
