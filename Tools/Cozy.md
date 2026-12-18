# Noël / Cozy

Independent Blender study, not a replacement for the macOS renderer. Open
`Preview/Cozy.html` directly in a browser with H.264 support. All six videos
are embedded. `Tools/Cozy.html` is the build template, not the player.
Tap the picture to rub cheeks; press 1-6 or use the six selectors to preview
any clip immediately. Manual selections restart that clip, not a simulated
blend from an arbitrary pose. Turn off the green automatic control to play
one gesture and stop. Auto mode sleeps for 1-3 cycles between actions and
never repeats the previous spontaneous gesture. Rubbing is by request.
Reduced motion starts paused. Returning from a hidden tab requires Play.

## Timeline

`Art/Noel-Cozy.blend` has one editable time line with matching armature and
shape-key tracks. In Blender use a marker range as a preview range and play
at 30 fps. Ranges below include both endpoints. The next frame returns to
the shared resting pose. F781 is the closure sample, not another movie frame.

| Clip | Frames | Start | Gesture |
| --- | --- | --- | --- |
| Sleep | 1-180 | 0 s | Two breaths, asymmetric ear flicks and a tail-tip response |
| Rub | 181-270 | 6 s | Chin lift, neck lean and cheek turn |
| Wash | 271-420 | 9 s | Two licking intervals separated by a cheek wipe |
| Yawn | 421-510 | 14 s | Ear fold, jaw drop, open mouth and lip lick |
| Stretch | 511-630 | 17 s | Staggered pad slides, shoulder glide, delayed tail |
| Belly | 631-780 | 21 s | Tuck, roll onto the side, show pads, rock back |

Starts from the Rhythm armature, continuous skin and live groom. Its original
reach movie stays separate. No changes to the 37-bone rest skeleton. Cozy
relaxes local head/neck twist and distal tail limits. The stretch solves the
limbs on the scapular rail and compensates skin deformation with editable
keys. The roll is about 108 degrees, not a full inversion. To fit under the
original branches on the circular lid, the study uses a constant rig scale
of 0.625 instead of 0.78 and a slightly different resting position. The root
travels during the roll; support height comes from the deformed skin, not
from a physics simulation. The tail is still part of the joined silhouette.

## Reproduction

Use macOS, Blender 5.3 (tested with 5.3.1), uv, Python 3.12, Pillow, NumPy,
ffmpeg with libx264, ffprobe and the macOS Hiragino Sans GB font. Set
`BLENDER` to override the Blender executable. The Rhythm source must be real
Blender data, not an LFS pointer. Keep `Tools/RhythmLicense.txt` with these
scripts. Run from the repository root:

```sh
bash Tools/Cozy.sh build
bash Tools/Cozy.sh study
bash Tools/Cozy.sh body quick
bash Tools/Cozy.sh coat quick
bash Tools/Cozy.sh body
bash Tools/Cozy.sh coat
bash Tools/Cozy.sh movie
bash Tools/Cozy.sh pack
```

`bash Tools/Cozy.sh full` runs build, both full audits, movie and pack. Use a
fresh output workspace: build intermediates in `build/cozy` are regenerated;
pack refuses to overwrite any existing delivery in `Art` or `Preview`. The
movie command with two optional inclusive frame numbers renders diagnostics;
packing requires a complete 1-780 manifest from one full render.

## Checks and limits

- Body and fur use separate evaluated scene passes, every integer frame
  1-781, not subframe simulation. Body checks nonadjacent triangle pairs,
  smile/whisker versus limb, 1,060 environment meshes, clipped lid support,
  segment crossings and inside votes at head, midpoint and tail of each bone.
  The roll needs a supporting surface, not four fixed feet. Wash releases
  the near forepaw. Contact tolerance is 0.001 world units.
- Mouth and tongue are curved toon detail geometry with a jaw corrective,
  not a cut-open mouth or dental rig. They intentionally overlap the muzzle;
  tongue-to-paw proximity is sampled during both licking intervals. This
  does not measure tongue pressure or exclude local tongue/pad overlap.
- Fur checks 106,000 live brush anchors, length growth, framing, loop and
  environment overlap. Tips can compress at the lid plane. It does not check
  brush-to-brush or brush-to-skin collision. Support is not a balance solver.
- `build/cozy/body.json`, `coat.json` and `movie/frames-1-780.json` must
  match the same Blender digest. Packing verifies PNG hashes and decodes
  every frame of the 1280x720 master and each embedded clip against the
  composited PNGs (maximum per-frame RGB MAE below 5/255). `Preview/CozyChecks.json`
  records the output hashes. Study sheets are iteration evidence only.

The timing for Sleep, PetLie, Groom and Yawn adapts
[Desktop Cat](https://github.com/Sadat-Rakib/desktop-cat/blob/9e27a2afcd10a5fa8a28e5f30eece1a81948d071/scripts/blender/animate_cat.py)
by Mir Sadat Bin Rakib (MIT; see `RhythmLicense.txt`). No third-party mesh,
texture, rig or baked animation is bundled. Stretch and Belly are adapted
from the beats of this project's `Sources/CatMotion.swift`. This attribution
does not grant a license to the Noël artwork.
