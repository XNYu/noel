"""Verify the evaluated scene, composite the render, and stage offline previews."""
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from CozyMotion import BUILD, DURATIONS, END, FPS, ROOT, SCENE, SOURCE, START
from RefinedBoard import composite


SIZE = (1280,720)
FRAMES = BUILD/"movie"
PREVIEW = ROOT/"Preview"
LABELS = ("睡觉","蹭脸","舔爪洗脸","打哈欠","伸懒腰","翻肚皮")
KEYS = (67,212,379,465,574,687)
FF = ["ffmpeg","-nostdin","-v","error"]
COUNT = END-1


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition,reason):
    if not condition:
        raise ValueError(reason)


def source(f):
    return FRAMES/f"{f:04d}.png"


def check_inputs():
    digest = sha(SCENE)
    manifest_path = FRAMES/f"frames-1-{COUNT}.json"
    require(manifest_path.is_file(),"Finish the full movie render before packing")
    manifest = json.loads(manifest_path.read_text())
    require(manifest["scene"]==digest,"Stale render")
    require(manifest["frames"]=={str(f):sha(source(f)) for f in range(1,END)},"Stale frame sequence")
    body,coat = [json.loads((BUILD/file).read_text()) for file in ("body.json","coat.json")]
    for audit in (body,coat):
        require(audit["ok"] and not audit["errors"] and audit["sha256"]==digest,"Stale or failed audit")
        require([r["frame"] for r in audit["rows"]]==list(range(1,END+1)),"Incomplete audit")
        require([r["frame"] for r in audit["rows"] if r.get("seam",1)<1e-5]==[*START.values(),END],
                "Open seam")
    b,c = body["rows"],coat["rows"]
    return dict(scene=digest,rhythm=sha(SOURCE),fps=FPS,starts=START,seconds=DURATIONS,
                samples=len(b),bones=37,brushes=coat["brushes"],
                minSampledCover=min(r["cover"] for r in b),
                maxSupportGap=max(abs(r["ground"]) for r in b),
                maxSeam=max(r.get("seam",0) for r in b+c),
                collisions={k:sum(r[k] for r in b) for k in ("selfPairs","headPawPairs","environmentPairs")},
                furHits=sum(r["hits"] for r in c),maxRootError=max(r["root"] for r in c),
                maxCompression=max(r["maxCompression"] for r in c),maxFill=max(r["fill"] for r in c),
                minTongueGap=min(r["tongueGap"] for r in b if "tongueGap" in r),
                reports={p:sha(BUILD/p) for p in ("coat.json","body.json",f"movie/frames-1-{COUNT}.json")})


def encode(path):
    boundaries = ",".join(str((v-1)//FPS) for v in list(START.values())[1:])
    with subprocess.Popen([*FF,"-f","rawvideo","-pix_fmt","rgb24","-s","1280x720","-r",str(FPS),
                           "-i","pipe:0","-c:v","libx264","-crf","15","-pix_fmt","yuv420p",
                           "-force_key_frames",boundaries,"-flags","+cgop","-bf","0",
                           "-movflags","+faststart",str(path)],stdin=subprocess.PIPE) as proc:
        for f in range(1,END):
            proc.stdin.write(composite(source(f),SIZE).tobytes())
        proc.stdin.close()
        require(proc.wait()==0,"Encode failed")


def decode(path,start,length):
    info = json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0",
        "-show_streams","-of","json",str(path)]))["streams"][0]
    require((info["width"],info["height"])==SIZE and info["codec_name"]=="h264" and
            info["avg_frame_rate"]==f"{FPS}/1" and int(info["nb_frames"])==length and
            abs(float(info["duration"])-length/FPS)<.001,f"Bad video metadata: {path}")
    errors = []
    with subprocess.Popen([*FF,"-i",str(path),"-f","rawvideo","-pix_fmt","rgb24","pipe:1"],
                          stdout=subprocess.PIPE) as proc:
        try:
            for f in range(start,start+length):
                actual = np.frombuffer(proc.stdout.read(3*SIZE[0]*SIZE[1]),dtype=np.uint8)
                require(actual.size==3*SIZE[0]*SIZE[1],f"Short decoded frame {f}: {path}")
                ref = np.asarray(composite(source(f),SIZE),dtype=np.int16).ravel()
                errors.append(float(np.abs(actual-ref).mean()))
            require(not proc.stdout.read(1),"Extra frame")
        finally:
            proc.stdout.close()
        require(proc.wait()==0 and max(errors)<5,f"Decode failed: {path}")
    return dict(frames=length,seconds=length/FPS,maxMAE=max(errors),sha256=sha(path))


def sheet(path):
    canvas = Image.new("RGB",(1460,1430),"#fff5e1")
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.truetype("/System/Library/Fonts/Hiragino Sans GB.ttc",30)
    for i,(name,f) in enumerate(zip(START,KEYS)):
        x,y = 28+(i%2)*712,24+(i//2)*468
        draw.text((x,y),f"0{i+1}   {LABELS[i]}    /    {DURATIONS[name]} s",fill="#5d3420",font=font)
        canvas.paste(composite(source(f),SIZE).resize((692,389),Image.Resampling.LANCZOS),(x,y+52))
    canvas.save(path)


def main():
    PREVIEW.mkdir(exist_ok=True)
    targets = [ROOT/"Art/Noel-Cozy.blend",*[PREVIEW/n for n in
               ("Cozy.mp4","Cozy.png","Cozy.html","CozyChecks.json")]]
    for path in targets:
        if path.exists():
            raise FileExistsError(f"Keep the existing delivery: {path}")
    report = check_inputs()
    with tempfile.TemporaryDirectory(dir=BUILD) as work:
        staged = [Path(work)/p.name for p in targets]
        blend,movie,board,player,proof = staged
        shutil.copyfile(SCENE,blend)
        encode(movie)
        report["movie"] = decode(movie,1,COUNT)
        sheet(board)
        clips = []
        report["clips"] = {}
        for name,label in zip(START,LABELS):
            start,duration = START[name],DURATIONS[name]
            video = Path(work)/f"{name}.mp4"
            subprocess.run([*FF,"-ss",str((start-1)/FPS),"-i",str(movie),"-t",str(duration),
                            "-c","copy","-movflags","+faststart",str(video)],check=True)
            report["clips"][name] = decode(video,start,duration*FPS)
            clips.append(dict(label=label,duration=duration,video=base64.b64encode(video.read_bytes()).decode()))
        template = Path(__file__).with_name("Cozy.html").read_text()
        require(template.count("/*CLIPS*/[]")==1,"Bad player template")
        player.write_text(template.replace("/*CLIPS*/[]",json.dumps(clips,ensure_ascii=False)))
        report["artifacts"] = {p.name:sha(p) for p in staged[:-1]}
        require(sha(blend)==report["scene"]==sha(SCENE),"Scene changed while packing")
        proof.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
        for src,dst in zip(staged,targets):
            os.link(src,dst)
            print(dst)


if __name__=="__main__":
    main()
