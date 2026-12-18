# Noel / Rhythm

Watch `Preview/RhythmCompare.mp4` at normal speed. The left panel is the
previous Flow movie, the right is a fresh Rhythm render at the same time
and camera. The panels are not aligned by pose: the difference is timing.
`Preview/Rhythm.mp4` is the clean 1920x1080 version. The editable scene
is `Art/Noel-Rhythm.blend`, not installed in the desktop app.

## What was reused

* [Desktop Cat](https://github.com/Sadat-Rakib/desktop-cat) ships Blender
  animation code with 23 named clips. Its [Play sequence](https://github.com/Sadat-Rakib/desktop-cat/blob/9e27a2afcd10a5fa8a28e5f30eece1a81948d071/scripts/blender/animate_cat.py#L443-L465)
  layers strokes over a crouch. `RhythmBuild.play()` adapts the overlapping
  lift and delayed strike pulses, paw curl and head nod of one swat. It
  doubles the time scale, reduces the gesture and drives local angles
  on the already reaching limb instead of the original paw IK target.
  See `RhythmLicense.txt` for the pinned revision, copyright and MIT terms.
  No geometry or baked animation from its SketchUp-derived model is used.
* [Vuena CC0 cat](https://github.com/Vuena/free-low-poly-animals-cc0):
  the GLB contains 12 clips, 19 joints, two front-leg links per side
  and no independent wrist or toes. No prone reaching clip.
* [Quaternius cat via the AVEngine mirror](https://github.com/USTB-AVEngine/AVEngine/tree/8f15c6470be4f7aff7b1a856a6ab35176760ea48/assets/mesh_library):
  the inspected Cat.glb contains only Idle and Walking. Both evaluation
  GLBs are local references under `build/rhythm`, not dependencies.

This is code reuse and original staging, not a motion-capture clip or a
replacement rig. Flow already has the correct reach radius, an independent
scapula on each side, a constrained elbow and a very particular deck height.
Its 131 animated shape-key channels and weight-bearing chain share a monotone
time map. The left arm rounds the turning poses while in the air; the distal
fold and return arc differ from the outward sweep. Neck tilt and head pitch
are authored separately. The paw dips around F78, takes a little weight
back around F90, tries again around F96-100, and is planted by F149. The
chin settles after that. This is still the same repeating six-second take.
For edits use the source timing controls in `RhythmBuild.py`; Blender stores
the resulting 120 Hz curves on the rig and the relative shape keys.

## Reproduction

Use Blender 5.3.1, uv (Python 3.12, Pillow and NumPy), ffmpeg with libx264,
ffprobe and the macOS Avenir Next/Georgia fonts. Run from the project root
with `Art/Noel-Flow.blend` and `Preview/Flow.mp4` present (materialize
Git LFS assets first on fresh clones). For pointer-only worktrees the
scripts can also read a matching local Flow build and cached movie after
checking both object IDs. No external animation downloads are needed.
Override `BLENDER` if necessary.

```bash
bash Tools/Rhythm.sh look   # build, quick geometry/coat checks, sample poses
bash Tools/Rhythm.sh check  # build and run full geometry/coat/face tests
bash Tools/Rhythm.sh full   # also render, encode, decode and compare
```

The scripts refresh `build/rhythm`. A full rerun puts published materials
in a new `build/rhythm/output.*` directory rather than writing over Preview
or Art. The delivered Art file is a byte copy of the validated build.

## Reading the tests

`RhythmTiming.py` measures the head and toe bone tails in armature space.
At the first displacement of the toe over 0.01 BU, head height has covered
98.9% of the initial rise in Flow and 50.7% in Rhythm. Before the first
head height peak, simultaneous head/foretoe movement (each step above 12%
of that joint's own maximum) goes from one frame interval to eleven.
These are motion diagnostics, not an aesthetic score or toe contact times.

`RhythmAudit.py` checks the 37-bone rest pose, weights, armature placement,
and 1,060 set meshes against Flow. It does **not** require the animated
pose to match Flow or the app. It evaluates 721 quarter-frame body samples,
including three-direction bone containment, stage collisions, non-neighbor
skin intersections and fixed sole contacts. The reaching paw must support
F1-22 and F149-181; the others must support throughout. F181 closes the
loop and is not encoded. Fiber checks cover roots, length, set collisions
and framing at 181 integer frames. No continuous collision or strand-to-
strand guarantee. The faster return increases some inter-frame fur motion.
`RhythmPreview.py` validates presentation timestamps and compares all 180
decoded frames of each video at quarter resolution. `RhythmProof.py` checks
the hashes and combines the measured results in `RhythmChecks.json`.
