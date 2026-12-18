"""Check delivered geometry, measurements, decoded frames and board provenance."""
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image

from RefinedBoard import PREVIEW, ROOT, VIDEO, composite
from RefinedProof import digest


BUILD = ROOT/"build/flow"


def load(name):
    return json.loads((BUILD/f"{name}.json").read_text())


def movie():
    path = PREVIEW/"Flow.mp4"
    assert sorted(p.name for p in (BUILD/"movie").glob("*.png"))==[f"{n:04d}.png" for n in range(1,181)]
    stream, = json.loads(subprocess.check_output([
        "ffprobe","-v","error","-select_streams","v:0","-show_entries",
        "stream=codec_name,width,height,duration,avg_frame_rate","-of","json",str(path)]))["streams"]
    assert stream["codec_name"]=="h264" and stream["avg_frame_rate"]=="30/1"
    assert (stream["width"],stream["height"])==VIDEO and float(stream["duration"])==6
    pixels = subprocess.check_output(["ffmpeg","-v","error","-xerror","-i",str(path),
                                      "-vf","scale=480:270","-pix_fmt","rgb24","-f","rawvideo","-"])
    decoded = np.frombuffer(pixels,dtype=np.uint8).reshape(-1,270,480,3)
    assert len(decoded)==180
    board = Image.new("RGB",(1440,1080))
    errors = {}
    for i,f in enumerate((1,30,49,64,75,101,127,135,137,146,165,180)):
        source = composite(BUILD/"movie"/f"{f:04d}.png",VIDEO).resize((480,270))
        errors[f] = float(np.abs(np.asarray(source,dtype=np.float32)-decoded[f-1]).mean())
        board.paste(Image.fromarray(decoded[f-1]),(480*(i%3),270*(i//3)))
    assert max(errors.values())<5,errors
    board.save(BUILD/"decoded.png")
    return dict(stream,sha256=digest(path),decodedFrames=len(decoded),rgbMAE255=errors,
                wrapMAE255=float(np.abs(decoded[-1].astype(float)-decoded[0]).mean()))


def main():
    checks,skin,inside = [load("audit-full/"+name) for name in ("checks","audit","inside")]
    coat,face = load("fiber"),load("profile")
    old,new = [load(n+"-measure") for n in ("old","new")]
    before,after = [load(n+"-motion") for n in ("old","new")]
    sha = digest(BUILD/"Flow.blend")
    source = digest(ROOT/"Art/Noel-Refined.blend")
    assert old["sha256"]==before["sha256"]==checks["incumbent"]["sha256"]==source
    assert new["sha256"]==sha
    assert all(d["ok"] and d["sha256"]==sha for d in (checks,skin,inside,face,coat["metrics"],after))
    assert not checks["quick"] and checks["incumbent"]["bones"]==37
    assert before["samples"]==after["samples"]==inside["samples"]==len(skin["samples"])==721
    assert before["charts"]==after["charts"] and before["worst"]["stretch"]>after["worst"]["stretch"]
    assert all(after["seams"][n]["p95BendDegrees"][0]<row["p95BendDegrees"][0]
               for n,row in before["seams"].items())
    assert [r["frame"] for r in coat["rows"]]==list(range(1,182)) and face["samples"]==181
    assert not load("build")["study"] and coat["metrics"]["inFrame"]
    report = dict(checks,build=load("build"),body=skin["body"],weights=skin["weights"],
                  skinLoopErrorBU=skin["loopErrorBU"],containment=inside,profile=face,
                  coat=coat["metrics"],measures=dict(before=old,after=new),
                  motion=dict(before=before,after=after),movie=movie(),boards={},scope=[
                      "Body: quarter frames, non-neighbour triangles and original environment. "
                      "Shared-vertex pairs and deliberate facial contact excluded.",
                      "Stretch: largest singular value relative to fixed bind triangles. "
                      "Seam bend: maximum over time of per-pose edge p95, not all edges.",
                      "Fiber: edge roots, length, triangle vs stage, loop and camera at integers. "
                      "No strand/strand, strand/body, or continuous-time intersection guarantee.",
                      "Desktop: Blender downsample at application canvas aspect, not runtime output."
                  ])
    for name,size in (("Flow",(8156,4700)),("FlowGray",(8156,4700)),("FlowDesktop",(1610,608))):
        path = PREVIEW/(name+".png")
        with Image.open(path) as img:
            assert img.size==size
            img.verify()
        report["boards"][name] = dict(size=size,sha256=digest(path))
    path = PREVIEW/"FlowChecks.json"
    path.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(path,sha,report["movie"])


if __name__=="__main__":
    main()
