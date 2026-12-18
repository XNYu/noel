#!/bin/bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
blender="${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}"
build="$root/build/rhythm"
source_scene="$(python3 "$root/Tools/RhythmSource.py")"
scene="$build/Rhythm.blend"
mode="${1:-full}"
case "$mode" in
    look|check|full) ;;
    *) printf 'Usage: bash Tools/Rhythm.sh [look|check|full]\n' >&2; exit 2 ;;
esac
mkdir -p "$build"
run() {
    local input="$1" script="$2"
    shift 2
    "$blender" -b --factory-startup --disable-autoexec "$input" \
        --python-exit-code 1 -P "$root/Tools/$script.py" -- "$@"
}
run "$source_scene" RhythmTiming
run "$source_scene" RhythmBuild
run "$scene" RhythmTiming
if [[ "$mode" == look ]]; then
    for pass in body fiber; do run "$scene" RhythmAudit "$pass" quick; done
    run "$scene" RhythmRender poses
    exit 0
fi
for pass in body fiber; do run "$scene" RhythmAudit "$pass" full; done
"$blender" -b --factory-startup --disable-autoexec "$scene" --python-exit-code 1 \
    --python-expr 'import sys,bpy;from pathlib import Path;sys.path.insert(0,str(Path(bpy.data.filepath).parents[2]/"Tools"));import FaceProfile;from RhythmTiming import OUT;FaceProfile.OUT=OUT;bpy.context.scene.objects["Tabby | Velvet"].hide_viewport=True;FaceProfile.main()'
if [[ "$mode" == full ]]; then
    run "$scene" RhythmRender movie
    preview="$(mktemp -d "$build/output.XXXXXXXX")"
    uv run --no-project -p 3.12 --with pillow --with numpy python \
       "$root/Tools/RhythmPreview.py" "$preview"
    uv run --no-project -p 3.12 --with pillow python "$root/Tools/RhythmProof.py" "$preview"
fi
