#!/bin/bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
blender="${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}"
build="$root/build/cozy"
run() {
    local scene="$1" script="$2"
    shift 2
    "$blender" -b --factory-startup --disable-autoexec "$scene" --python-exit-code 1 \
        -P "$root/Tools/Cozy$script.py" -- "$@"
}
case "${1:-full}" in
    build) run "$root/Art/Noel-Rhythm.blend" Build ;;
    body|coat) run "$build/Cozy.blend" Audit "$@" ;;
    movie) run "$build/Cozy.blend" Render "$@" ;;
    study*)
        run "$build/Cozy.blend" Render "$@"
        ffmpeg -v error -pattern_type glob -i "$build/$1/*.png" -vf 'scale=365:-2,tile=4x7' -frames:v 1 -y "$build/$1.png"
        ;;
    full)
        bash "$0" build
        bash "$0" body
        bash "$0" coat
        bash "$0" movie
        bash "$0" pack
        ;;
    pack) uv run --no-project -p 3.12 --with pillow --with numpy python "$root/Tools/CozyPack.py" ;;
    *) exit 2 ;;
esac
