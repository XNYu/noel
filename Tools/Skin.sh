#!/bin/bash
# Usage: bash Tools/Skin.sh [check|full]
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
blender="${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}"
mode="${1:-full}"
case "$mode" in
    full|check) ;;
    *) printf 'Usage: bash Tools/Skin.sh [check|full]\n' >&2; exit 2 ;;
esac
if [[ ! -r "$root/build/skeleton/evaluated.json" ]]; then
    printf 'Missing reference samples. Run make skeleton-check first.\n' >&2
    exit 1
fi
run() {
    "$blender" -b --factory-startup --disable-autoexec "$1" \
        --python-exit-code 1 -P "$root/Tools/$2.py"
}
study="$root/build/skin/Skin.blend"
run "$root/Art/Noel.blend" SkinBuild
run "$study" SkinAudit
run "$study" SkinInside
run "$study" SkinProof
python3 "$root/Tools/SkinReport.py"
if [[ "$mode" == full ]]; then
    run "$study" SkinRender
    uv run --no-project -p 3.12 --with pillow python "$root/Tools/SkinBoard.py"
fi
