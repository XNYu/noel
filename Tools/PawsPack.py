"""Package only matching, decoded two-shot renders; never replace a delivery."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from RefinedBoard import composite


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/"build/paws"
SIZE = (1920,1080)
FF = ["ffmpeg","-nostdin","-v","error"]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(ok,message):
    if not ok:
        raise ValueError(message)


def frame(i):
    return composite(OUT/"movie"/f"{i:04d}.png",SIZE)


def movie(path,start,count):
    with subprocess.Popen([*FF,"-f","rawvideo","-s","1920x1080","-pix_fmt","rgb24","-r","30",
                           "-i","pipe:0","-c:v","libx264","-crf","15","-movflags","+faststart",
                           "-pix_fmt","yuv420p",str(path)],stdin=subprocess.PIPE) as process:
        for i in range(start,start+count):
            process.stdin.write(frame(i).tobytes())
        process.stdin.close()
        check(process.wait()==0,"Encode failed")
    info = json.loads(subprocess.check_output(["ffprobe","-v","error","-of","json",
                     "-show_streams",str(path)]))["streams"][0]
    check((info["width"],info["height"])==SIZE and info["codec_name"]=="h264" and
          info["avg_frame_rate"]=="30/1" and int(info["nb_frames"])==count and
          abs(float(info["duration"])-count/30)<.001,"Incorrect video metadata")
    errors = []
    with subprocess.Popen([*FF,"-i",str(path),"-f","rawvideo","-pix_fmt","rgb24","pipe:1"],
                          stdout=subprocess.PIPE) as process:
        try:
            for i in range(start,start+count):
                data = process.stdout.read(SIZE[0]*SIZE[1]*3)
                check(len(data)==SIZE[0]*SIZE[1]*3,f"Incomplete frame {i}")
                reference = np.asarray(frame(i),dtype=np.int16).ravel()
                errors.append(float(np.abs(reference-np.frombuffer(data,np.uint8)).mean()))
            check(not process.stdout.read(1),"Extra frames")
        finally:
            process.stdout.close()
        check(process.wait()==0 and max(errors)<5,"Decode mismatch")
    return dict(first=start,frames=count,seconds=count/30,maxMAE=max(errors))


VIEWS = [("load","承重 · 斜前",1),("profile","腕掌 · 侧面",1),
         ("dorsal","横扫 · 掌背",42),("sole","离地 · 掌垫",38),
         ("curl","回收 · 屈腕",53),("tuck","侧卧 · 收爪",195)]


def gray(path):
    board = Image.new("RGB",(2472,2658),"#f4f1eb")
    draw = ImageDraw.Draw(board)
    font = ImageFont.truetype("/System/Library/Fonts/Hiragino Sans GB.ttc",32)
    for i,(name,label,f) in enumerate(VIEWS):
        x,y = 24+1224*(i%2),16+880*(i//2)
        draw.text((x,y),f"{label}    /    F{f:03d}",fill="#48382c",font=font)
        board.paste(composite(OUT/"gray"/f"{name}.png",(1200,800),True),(x,y+53))
    board.save(path)


def main():
    source = OUT/"Paws.blend"
    sha = digest(source)
    targets = [ROOT/"Art/Noel-Paws.blend",*[ROOT/"Preview"/name for name in
               ("PawsGift.mp4","PawsBelly.mp4","PawsGray.png","PawsChecks.json")]]
    for path in targets:
        check(not path.exists(),f"Refusing to overwrite {path}")
    for folder,names in (("movie",{str(i) for i in range(1,301)}),
                         ("gray",{name+".png" for name,_,_ in VIEWS})):
        manifest = json.loads((OUT/folder/"frames.json").read_text())
        check(manifest["scene"]==sha and set(manifest["frames"])==names,"Stale render")
        for name,value in manifest["frames"].items():
            path = OUT/folder/(f"{int(name):04d}.png" if folder=="movie" else name)
            check(digest(path)==value,f"Unmatched frame: {path}")
    body,coat = [json.loads((OUT/name).read_text()) for name in ("check.json","coat.json")]
    for audit in (body,coat):
        check(audit["scene"]==sha and audit["ok"] and not audit["errors"],"Failed or stale audit")
        check([r["f"] for r in audit["rows"]]==list(range(1,302)),"Incomplete audit")
    b,c = body["rows"],coat["rows"]
    hold = b[179:227]
    gaps = {k:max(abs(r["gaps"][k]) for r in hold) for k in ("Head","torso","tail")}
    tip_step = float(np.linalg.norm(np.diff([r["tailTip"] for r in b],axis=0),axis=1).max())
    check(gaps["Head"]<.003 and gaps["torso"]<.003 and gaps["tail"]<.02,
          "Check cheek, flank and tail height during the hold")
    check(tip_step<.05 and max(r["tailTip"][2] for r in hold)<2.34,"Tail lifted or jumped")
    check(b[155]["Chest"]-b[155]["Pelvis"]>15 and b[252]["Pelvis"]-b[252]["Chest"]>15,
          "Chest and pelvis no longer turn in stages")
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        staged = [Path(tmp)/p.name for p in targets]
        blend,gift,belly,sheet,checks = staged
        shutil.copyfile(source,blend)
        gray(sheet)
        report = dict(source=digest(ROOT/"Art/Noel-Cozy.blend"),fps=30,resolution=SIZE,
                      gift=movie(gift,1,120),belly=movie(belly,121,180),
                      samples=len(b),bodyErrors=body["errors"],coatErrors=coat["errors"],
                      contact=body["touch"],bowGap=min(r.get("bowGap",1) for r in b),
                      firstResponse=next(r["f"] for r in b if r["boxMotion"]>1e-5),
                      hold196=b[195],maxAbsGap180to227=gaps,maxTailTipStep=tip_step,
                      maxSeam=max(r.get("seam",0) for r in b+c),
                      maxStep=max(r.get("step",0) for r in b),
                      minCover=min(r["cover"] for r in b),
                      reachEdgeRange=[min(r["edge"][0] for r in b),max(r["edge"][1] for r in b)],
                      maxRootError=max(r["root"] for r in c),maxFill=max(r["fill"] for r in c),
                      sha256={p.name:digest(p) for p in staged[:-1]})
        check(digest(blend)==sha==digest(source),"Scene changed")
        checks.write_text(json.dumps(report,allow_nan=False,indent=2)+"\n")
        for src,dst in zip(staged,targets):
            os.link(src,dst)
            print(dst)


if __name__=="__main__":
    main()
