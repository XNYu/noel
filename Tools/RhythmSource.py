"""Read Flow inputs without replacing a Git LFS pointer in the worktree."""
import hashlib
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]


def resolve(name):
    path = ROOT/name
    if path.stat().st_size > 1024:
        return path
    match = re.fullmatch(r"version https://git-lfs.github.com/spec/v1\noid sha256:([0-9a-f]{64})\nsize (\d+)\n?",
                         path.read_text())
    if not match:
        raise ValueError(f"Not a usable Flow asset: {path}")
    oid,size = match.groups()
    # Blender requires a .blend extension. The original Flow build is a
    # byte copy of the delivered scene; ffmpeg can read the local LFS object.
    candidate = (ROOT/"build/flow/Flow.blend" if path.suffix==".blend" else
                 ROOT/".git/lfs/objects"/oid[:2]/oid[2:4]/oid)
    if (candidate.is_file() and candidate.stat().st_size==int(size)
            and hashlib.sha256(candidate.read_bytes()).hexdigest()==oid):
        return candidate
    raise FileNotFoundError(f"Materialize {name} with Git LFS before running Rhythm.")


if __name__=="__main__":
    print(resolve("Art/Noel-Flow.blend"))
