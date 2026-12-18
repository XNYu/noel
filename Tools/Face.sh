#!/bin/bash
# Final pipeline. Build output and V3 study stay separate from the Art delivery.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
blender="${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}"
mode="${1:-full}"
case "$mode" in
    full|look|check) ;;
    *) printf 'Usage: bash Tools/Face.sh [look|check|full]\n' >&2; exit 2 ;;
esac
run() {
    local scene="$1" tool="$2"
    shift 2
    "$blender" -b --factory-startup --disable-autoexec "$scene" \
        --python-exit-code 1 -P "$root/Tools/$tool.py" -- "$@"
}
board() {
    uv run --no-project -p 3.12 --with pillow python "$root/Tools/FaceBoard.py" "$1"
}
skin="$root/Art/Noel-Skin.blend"
shape="$root/build/refined/Shape.blend"
velvet="$root/build/refined/Velvet.blend"
final="$root/build/face/Face.blend"
mkdir -p "$root/build/face"
if [[ ! -r "$root/build/skeleton/evaluated.json" ]]; then
    printf 'Run make skeleton-check first for 120 Hz reference poses.\n' >&2
    exit 1
fi
if [[ ! -r "$velvet" || ! -r "$root/build/refined/sections.json" || "${REBUILD_V3:-0}" == 1 ]]; then
    run "$skin" RefinedShape
    run "$shape" RefinedGroom
fi
run "$velvet" FaceBuild
if [[ "$mode" == look ]]; then
    run "$final" FaceAudit body quick
    run "$final" FaceAudit fiber quick
    for suffix in gray ""; do
        run "$velvet" FaceRender "old$suffix" quick
        run "$final" FaceRender "new$suffix" quick
    done
    board sample
    exit 0
fi
run "$final" FaceAudit body full
run "$final" FaceAudit fiber full
run "$final" FaceProfile
run "$final" FaceReference noel
if [[ -n "${VINISH_GLB:-}" ]]; then
    "$blender" -b --factory-startup --disable-autoexec --python-exit-code 1 \
        -P "$root/Tools/FaceReference.py" -- vinish "$VINISH_GLB"
fi
if [[ "$mode" == full ]]; then
    for suffix in gray ""; do
        run "$velvet" FaceRender "old$suffix"
        run "$final" FaceRender "new$suffix"
        run "$skin" FaceRender "body-old$suffix"
        run "$final" FaceRender "body-new$suffix"
    done
    board boards
    board body
    run "$final" FaceRender movie
    board movie
    uv run --no-project -p 3.12 --with pillow python "$root/Tools/FaceProof.py"
fi
