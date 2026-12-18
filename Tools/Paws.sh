#!/bin/bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
out="$root/build/paws"
export PYTHONDONTWRITEBYTECODE=1
run() {
    local file="$1" tool="$2"
    shift 2
    "${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}" -b --factory-startup \
        --disable-autoexec "$file" --python-exit-code 1 -P "$root/Tools/Paws$tool.py" -- "$@"
}
case "${1:-full}" in
    build) run "$root/Art/Noel-Cozy.blend" Build ;;
    check|coat) run "$out/Paws.blend" Audit "$@" ;;
    look|draft|movie|gray) run "$out/Paws.blend" Render "$@" ;;
    pack) uv run --no-project -p 3.12 --with pillow --with numpy python "$root/Tools/PawsPack.py" ;;
    full) for mode in build look check coat gray movie pack; do bash "$0" "$mode"; done ;;
    *) exit 2 ;;
esac
