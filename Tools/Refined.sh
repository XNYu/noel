#!/bin/bash
# The editable Art delivery is never overwritten by a rebuild.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
build="$root/build/refined"
blender="${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}"
mode="${1:-full}"
case "$mode" in
    full|check|look) ;;
    *) printf 'Usage: bash Tools/Refined.sh [look|check|full]\n' >&2; exit 2 ;;
esac
if [[ ! -r "$root/build/skeleton/evaluated.json" ]]; then
    printf 'Run make skeleton-check to regenerate the 181-frame reference samples.\n' >&2
    exit 1
fi
run() {
    local scene="$1" tool="$2"
    shift 2
    "$blender" -b --factory-startup --disable-autoexec "$scene" \
        --python-exit-code 1 -P "$root/Tools/$tool.py" -- "$@"
}
compose() {
    uv run --no-project -p 3.12 --with pillow python "$root/Tools/RefinedBoard.py" "$1"
}
old="$root/Art/Noel-Skin.blend"
shape="$build/Shape.blend"
coat="$build/Velvet.blend"
run "$old" RefinedShape
run "$shape" RefinedGroom
if [[ "$mode" == look ]]; then
    run "$coat" RefinedAudit quick
    run "$coat" RefinedFiber quick
    run "$old" RefinedRender oldgray quick
    run "$shape" RefinedRender newgray quick
    run "$old" RefinedRender old quick
    run "$coat" RefinedRender new quick
    compose test
    exit 0
fi
run "$coat" RefinedAudit full
run "$coat" RefinedFiber
if [[ "$mode" == full ]]; then
    run "$old" RefinedRender oldgray
    run "$shape" RefinedRender newgray
    run "$old" RefinedRender old
    run "$coat" RefinedRender new
    compose boards
    run "$coat" RefinedRender movie
    compose movie
    uv run --no-project -p 3.12 --with pillow python "$root/Tools/RefinedProof.py"
fi
