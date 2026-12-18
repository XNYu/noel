#!/bin/bash
# Build from the approved groomed source. Never install over Art or the app.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
blender="${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}"
mode="${1:-full}"
case "$mode" in
    look|check|full) ;;
    *) printf 'Usage: bash Tools/Flow.sh [look|check|full]\n' >&2; exit 2 ;;
esac
build="$root/build/flow"
mkdir -p "$build"
source_scene="$root/Art/Noel-Refined.blend"
scene="$build/Flow.blend"
if [[ ! -r "$root/build/skeleton/evaluated.json" ]]; then
    printf 'Run make skeleton-check first to produce build/skeleton/evaluated.json.\n' >&2
    exit 1
fi
run() {
    local file="$1" script="$2"
    shift 2
    "$blender" -b --factory-startup --disable-autoexec "$file" \
        --python-exit-code 1 -P "$root/Tools/$script.py" -- "$@"
}
board() {
    uv run --no-project -p 3.12 --with pillow python "$root/Tools/FlowBoard.py" "$1"
}
run "$source_scene" FlowBuild
if [[ "$mode" == look ]]; then
    for pass in body fiber; do run "$scene" FlowAudit "$pass" quick; done
    for suffix in gray ""; do
        run "$source_scene" FlowRender "old$suffix"
        run "$scene" FlowRender "new$suffix"
    done
    board sample
    board gray
    exit 0
fi
for file in "$source_scene" "$scene"; do
    run "$file" FlowMeasure
    run "$file" FlowMotion
done
for pass in body fiber; do run "$scene" FlowAudit "$pass" full; done
if [[ "$mode" == full ]]; then
    for suffix in gray ""; do
        run "$source_scene" FlowRender "old$suffix"
        run "$scene" FlowRender "new$suffix"
    done
    board boards
    run "$scene" FlowRender desktop
    board desktop
    run "$scene" FlowRender movie
    board movie
    uv run --no-project -p 3.12 --with pillow --with numpy python "$root/Tools/FlowProof.py"
fi
