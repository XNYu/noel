"""Read the motion from evaluated joints; never infer it from keyframe labels."""
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from SkinAudit import BODY, ROOT
from RhythmSource import resolve


OUT = ROOT/"build/rhythm"
SOURCE = resolve("Art/Noel-Flow.blend")
TARGET = OUT/"Rhythm.blend"


def trace(scene):
    rig = scene.objects["Feline"]
    dg = bpy.context.evaluated_depsgraph_get()
    rows = []
    for f in range(1,182):
        scene.frame_set(f)
        bones = rig.evaluated_get(dg).pose.bones
        rows.append([list(bones[n].tail) for n in ("Head","Scapula.L","Forearm.L","Toe.L")])
    return np.array(rows)


def metrics(rows):
    head,shoulder,wrist,toe = rows.transpose(1,0,2)
    speed = np.linalg.norm(np.diff(rows,axis=0),axis=2)
    moving = speed>speed.max(0)*.12
    onset = np.flatnonzero(np.linalg.norm(toe-toe[0],axis=1)>.01)[0]
    peak = np.argmax(head[:61,2])
    overlap = moving[:peak,0]&moving[:peak,3]
    low = int(np.argmin(toe[:,2]))
    return dict(firstToeTravelFrame=int(onset+1),firstHeadPeakFrame=int(peak+1),
                headRiseAtToeTravel=float((head[onset,2]-head[0,2])/(head[peak,2]-head[0,2])),
                risingOverlapFrames=int(overlap.sum()),lowFrame=low+1,
                headTravelAroundLow=float(speed[low-15:low+15,0].sum()),
                peakStepByJoint=speed.max(0).tolist(),loop=float(np.max(abs(rows[-1]-rows[0]))))


if __name__=="__main__":
    scene = bpy.context.scene
    scene.objects["Tabby | Velvet"].hide_viewport = True
    path = Path(bpy.data.filepath).resolve()
    rows = trace(scene)
    info = metrics(rows)
    print(info)
    assert len(scene.objects["Feline"].pose.bones)==37
    label = "flow" if path==SOURCE else "rhythm"
    result = dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),timing=info,
                  jointOrder=["head","shoulder","wrist","toe"],positionsLocal=rows.tolist())
    (OUT/f"{label}-timing.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    if label=="rhythm" or "require-overlap" in sys.argv:
        assert info["headRiseAtToeTravel"]<.75 and info["risingOverlapFrames"]>=6, "serial lift"
        assert info["headTravelAroundLow"]>.035 and info["loop"]<1e-5, "frozen look or broken loop"
