"""Bundle only matching Rhythm geometry, motion and verified video reports."""
import json
from pathlib import Path
import sys

from RefinedProof import digest
from RhythmSource import resolve


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT/"build/rhythm"


def load(name):
    return json.loads((BUILD/f"{name}.json").read_text())


def main(preview):
    body,surface,inside = [load("audit-full/"+name) for name in ("checks","audit","inside")]
    before,after = [load(name+"-timing") for name in ("flow","rhythm")]
    coat,face = load("fiber")["metrics"],load("profile")
    video = (load("video") if preview==ROOT/"Preview"
             else json.loads((preview/"video.json").read_text()))
    output = digest(BUILD/"Rhythm.blend")
    assert digest(resolve("Art/Noel-Flow.blend"))==body["incumbent"]["sha256"]==before["sha256"]
    assert all(r["ok"] and r["sha256"]==output for r in (body,surface,inside,face,coat))
    assert not body["quick"] and body["summary"]["samples"]==inside["samples"]==721
    assert inside["bones"]==37 and inside["pointsPerSegment"]==9
    assert face["samples"]==coat["frames"]==181
    assert after["sha256"]==output and len(after["positionsLocal"])==181
    a,b = before["timing"],after["timing"]
    assert b["risingOverlapFrames"]>a["risingOverlapFrames"]
    assert b["headRiseAtToeTravel"]<a["headRiseAtToeTravel"]
    assert video["ok"] and digest(resolve("Preview/Flow.mp4"))==video["flow"]["sha256"]
    for key,name in (("movie","Rhythm.mp4"),("compare","RhythmCompare.mp4"),("board","Rhythm.png")):
        assert digest(preview/name)==video[key]["sha256"]
    assert len(video["sourceSHA256"])==180
    assert all(digest(BUILD/"movie"/file)==sha for file,sha in video["sourceSHA256"].items())
    report = dict(body,skinLoopBU=surface["loopErrorBU"],containment=inside,
                  timing=dict(flow=a,rhythm=b),fiber=coat,face=face,video=video,
                  scope=["Pose differs intentionally; comparison to Flow covers rest, bind and stage.",
                         "Timing: local bone tails at 30 Hz, toe travel >0.01; overlap above 12% of each peak step.",
                         "Body: 120 Hz non-neighbour triangles; no continuous-time guarantee.",
                         "Coat: 30 Hz roots, length, environment and loop, not inter-hair collisions."])
    target = preview/"RhythmChecks.json"
    target.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(target,output,video["movie"]["decodedFrames"],video["compare"]["decodedFrames"])


if __name__=="__main__":
    main(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/"Preview")
