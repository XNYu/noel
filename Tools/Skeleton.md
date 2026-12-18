# Feline study 01: prone reach over the music box

Review the armature before binding a mesh. `make skeleton` builds a separate
executable and Blender study, reopens it for verification, then produces the
five-view proof. Requires macOS with Metal, Xcode command line tools, Blender
(tested on 5.3.1), uv, the macOS Hiragino Sans GB font and FFmpeg with x264.
`make skeleton-check` skips the plates. Neither command rebuilds Xmas.app,
Noel.blend, CatBind.metal or Noel.mesh. The two Blender builds use different
rigs; do not export this study through the old mesh writer. The editable
delivery is `Art/Noel-Skeleton.blend`. Reproduction deliberately writes a
fresh copy to `build/skeleton/Skeleton.blend`, not over that delivery.

## Review

- `Preview/Skeleton.png`, `Preview/Skeleton.mp4` and `Preview/SkeletonSlow.mp4`:
  ten poses, 6 seconds at normal speed, 24 seconds at quarter speed.
  The latter uses actual quarter-frame samples rather than duplicated frames.
  Orange-red = reaching,
  teal = supporting, purple = hindlimbs. Dotted guides are attachments, not bones.
  Side/front/top, elevated 45-degree view and active limb detail are locked.
  The detail cuts the deck at the instantaneous toe Y. Other joints and the
  green gift are projected, not necessarily in that plane. Overlap on screen
  is not a 3D contact test.
- In Blender select Feline and play frames 1-181 at 30 Hz. Hide Volumes and
  Stage for bones only. The stage meshes have edges only, no skin or materials.
  Slide.L and Slide.R move the dorsal pivots; positive runs toward the tail.
  Frame 1 is a posed tuck, not the armature's unchanged edit/rest position.
- F30: rightward load before lift. F49: folded lift. F75: above lip.
  F101: lowest reach. F127: raised return. F142-149: wrist, metacarpus,
  then toe flex. F165: pad planted. F181 duplicates F1 and is not encoded.

## Coordinate mapping

`Tools/StudyStage.py` reads the original scene, not a replacement plinth.
`build/skeleton/world.json` records the walnut/lid meridian and brass tube
cross sections, five gifts and the sealed parcel. The rigid transform uses
Blender units throughout (100 procedural model units = 1 BU). The study
places the cat, not the tree or the original cat mesh. Forward is -X, the
supporting side is +Y, Z=0 is the flat lid (world Z=2.16, radius 2.02).

```text
study = Rz(yaw) * world + (1.29, 0.695, -2.16)
world = Rz(-yaw) * (study - (1.29, 0.695, -2.16))
yaw = -0.5574691 rad for Noel.blend; box yaw receives the same rotation
```

Gift 26 at (-1.14,-2.48) has a 0.55 x 0.45 lid. Its envelope includes
the ribbon (0.56 x 0.46 x 0.4925, base Z=0.62); bow and knot have a separate
OBB. Wrist travel follows the projected bow direction with elbow flexion
held in reserve. The paw stops short; the gift does not move. This is a
validated motion for this placement, not a general obstacle planner.

## Motion contract

`Sources/FelineStudy.swift` owns the definition. The app's `--skeleton-proof`
path solves two-segment IK in a tilted plane. Two spine bends shift the
rib cage toward the supporting paw before lift. Each link frame is
Rz(yaw) Rx(bank) Ry(accumulated pitch); offsets are relative to parent heads.
The right wrist stays at (-0.35,0.415,0.205), 0.11 BU farther inboard than
the first rim pass. Wrist, palm and toe have independent phase windows.

`Sources/FelineStudy.metal` evaluates the same parent indices, vectors, local
mounts, signed angles and limits. The app compares the endpoints to Swift and
exports `build/skeleton/runtime.json`. `Tools/SkeletonScene.py` builds the
Blender rest rig from that file and applies the solved local angular channels,
not world-space joint keys. The shoulder is the connected tip of the scapula.
One scalar per side drives the dorsal pivot on a thoracic ellipsoid; neither
the IK goal nor a location key can drag the shoulder away independently.
Blender is a constrained playback and inspection rig, not a second IK solver.
The normal desktop animation still uses the old mesh path pending approval.

`Tools/SkeletonAudit.py` checks evaluated Blender endpoints against Metal,
local limits, signed hinges, bone lengths, mounts, connectivity, ground and
support contact, head clearance and loop closure at 721 instants (120 Hz).
`Tools/StageProof.py` reopens the untouched original, casts rays against the
lid triangles under the four pad bottoms and checks heights within 1e-5 BU
and at least 0.02 BU radial inset. Right and hind pads: every sample;
left: F1-31 and F165-181. This is the contact point, not full containment
of the horizontal pad silhouette. The right toes can overhang above the lip.
It also checks active limb capsules against the original box BVH and
the moving pad against a vertically rescaled BVH. The capsule distance bound
subtracts radius and half the axis sample spacing. Pad contact at rest
is allowed within numerical tolerance.

`Tools/StudyClearance.py` independently tests the revolved proxies, gift
OBBs, motion order, landing and head-to-pad bounds. The load proxy weights
head/chest/belly/rump at 20/20/35/25 percent and checks the projected
centroid against the three planted points. This is not force simulation.
`Preview/SkeletonChecks.json` mirrors `build/skeleton/checks.json`.
`Tools/SkeletonPreview.py` projects `evaluated.json`, not IK targets.

## Basis and limits

- [Kappel et al., domestic cat ethogram](https://doi.org/10.3390/pets1030021):
  ventral resting posture and folded limbs.
- [Shoulder X-ray study](https://doi.org/10.1046/j.1460-9568.1999.00507.x):
  substantial blade rotation with little translation of the dorsal fulcrum.
- [Forelimb X-ray study](https://doi.org/10.1046/j.1460-9568.2000.00073.x):
  elbow flexion then extension, wrist lift and subsequent opening.
- [Postural preparation for reaching](https://doi.org/10.1152/jn.00339.2003):
  posture changes before paw lift; wrist and MCP are distinct.
- [Feline hindlimb model](https://pmc.ncbi.nlm.nih.gov/articles/PMC2043500/):
  hip, stifle and ankle are separate articulations.

The reach studies cover sitting or standing animals, not motion capture of
this exact prone action. The study uses their sequence, not their measured
angles. Its ranges are stylized guardrails. Head and paw dimensions follow
the original kitten primitives in body axes. The torso is represented by
overlapping envelopes; the pelvis stays planted while the spine unfolds.
Only the music box and gifts are in scope. The original trunk and branches
overlap study volumes at this placement. Do not transfer the pose directly
into the production scene. Tree clearance, skin deformation, tail animation
and integration with the desktop cat remain untested. The samples do not
constitute a continuous-time collision proof.
