"""Consolidate matching body, groom and decoded-video results, never a quick run."""
import hashlib
import json
from pathlib import Path
import subprocess

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT/"build/refined"
PREVIEW = ROOT/"Preview"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def movie_info():
    path = PREVIEW/"Refined.mp4"
    raw = subprocess.check_output([
        "ffprobe","-v","error","-count_frames","-select_streams","v:0",
        "-show_entries","stream=codec_name,width,height,nb_read_frames,duration,avg_frame_rate",
        "-of","json",str(path)])
    stream, = json.loads(raw)["streams"]
    assert stream["codec_name"]=="h264" and stream["avg_frame_rate"]=="30/1"
    assert (stream["width"],stream["height"])==(1920,1080)
    assert int(stream["nb_read_frames"])==180 and float(stream["duration"])==6
    stream["sha256"] = digest(path)
    return stream


def main():
    folder = BUILD/"audit-full"
    checks,audit,inside = [json.loads((folder/f"{name}.json").read_text())
                           for name in ("checks","audit","inside")]
    fiber = json.loads((BUILD/"fiber.json").read_text())
    groom = fiber["metrics"]
    assert checks["excluded"]==["Tabby | Velvet"] and not checks["quick"]
    assert all(r["ok"] and r["sha256"]==checks["sha256"] for r in (checks,audit,inside,groom))
    assert checks["sha256"]==digest(BUILD/"Velvet.blend")
    assert checks["incumbent"]["sha256"]==digest(ROOT/"Art/Noel-Skin.blend")
    assert checks["proof"]["samples"]==inside["samples"]==len(audit["samples"])==721
    assert [r["frame"] for r in fiber["rows"]]==list(range(1,182))
    assert groom["inFrame"] and not groom["environmentPairs"]
    report = dict(checks,sectionsLocalBU=json.loads((BUILD/"sections.json").read_text()),
                  weights=audit["weights"],skinLoopErrorBU=audit["loopErrorBU"],
                  environment=audit["environment"],boneCover=inside,velvet=groom,
                  movie=movie_info(),boards={},scope=[
                      "Skin: body and original expression, 721 quarter frames; containment uses "
                      "body alone. Shared-vertex pairs and intentional facial contacts excluded.",
                      "Velvet: actual evaluated brush triangles vs original environment and "
                      "all fixed edge roots, integer frames 1 to 181. No strand/strand or "
                      "strand/body rejection. Hair movement is transported, not dynamic.",
                      "Not continuous collision detection. Band volumes and areas are diagnostics "
                      "relative to the old bind surface, not physical tissue measurements.",
                      "Five posed sections use opposite vertices on rings 7, 16 and 26. "
                      "Gift distances use paw vertices to triangles at listed poses.",
                  ])
    for name in ("Refined","RefinedGray"):
        path = PREVIEW/f"{name}.png"
        with Image.open(path) as sheet:
            sheet.verify()
            assert sheet.size==(5408,4612)
            report["boards"][name] = dict(size=sheet.size,sha256=digest(path))
    path = PREVIEW/"RefinedChecks.json"
    path.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(path,report["sha256"],report["movie"])


if __name__=="__main__":
    main()
