"""Two actions in the same Cozy bind space; all timing is in frames."""
from pathlib import Path

import numpy as np
from mathutils import Matrix

from CozyBuild import animate, curves, write
from SkinGeometry import smooth


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/"build/paws"
SOURCE = ROOT/"Art/Noel-Cozy.blend"
FILE = OUT/"Paws.blend"
ROLL,END = 121,301
FRAMES = np.arange(1,END+1)
MARKS = {1:"Listen",19:"Shift",32:"Reach",43:"Brush",53:"Fold",87:"Settle",
         ROLL:"Lean",147:"Shoulder",159:"Flank",178:"Belly",214:"Breathe",
         245:"Plant",268:"Push",END:"Seam"}
LOOK = [1,28,37,44,51,64,147,159,183,196,245,267]


def window(a,b,c,d):
    return smooth(a,b,FRAMES)*smooth(d,c,FRAMES)


def bump(frame,radius):
    return np.maximum(0,1-((FRAMES-frame)/radius)**2)**2


def rolls():
    pelvis = 103*window(139,189,225,278)
    back = 104*window(136,186,225,274)
    ribs = 106*window(133,183,225,270)
    chest = 105*window(129,180,225,266)
    # Settle on the flank before the pelvis follows the second, smaller turn.
    pelvis += 10*bump(160,16)
    back += 8*bump(159,16)
    ribs += 5*bump(158,16)
    chest += 3*bump(157,16)
    breathe = window(169,185,219,241)*np.sin((FRAMES-182)*np.pi/29)
    return pelvis,back,ribs,chest+2.4*breathe


def sculpt_time(rig,objects):
    # Reuse the proximal wash lift, not the tongue or the old paw-to-cheek path.
    lift = window(7,46,47,85)
    clock = 271+38*lift
    for obj in objects:
        owner = obj.data.shape_keys
        for c in curves(owner):
            if "Cozy |" in c.data_path:
                write(c,FRAMES,np.zeros(END))
            else:
                write(c,FRAMES,[c.evaluate(t) for t in clock])
        owner.animation_data.action.name = "Paws | "+obj.name
    pelvis,back,ribs,chest = rolls()
    focus = window(1,23,61,99)
    load = window(9,26,60,80)
    swipe = window(32,44,45,53)
    fold = window(45,55,57,71)
    lean = window(122,159,226,268)
    curl = window(141,176,225,262)
    rock = np.sin((FRAMES-179)*np.pi/29)*window(166,185,220,242)
    brace = window(230,246,251,270)
    low = window(149,181,224,256)
    axes = {}
    def offset(n,i,value):
        axes[n,i] = np.radians(value)

    offset("Neck",0,-4*focus+7.5*lean)
    offset("Neck",1,-4*focus+6*bump(139,17)-5*lean-.14*chest)
    offset("Neck",2,8*focus-5*swipe+4*lean+3*brace)
    offset("Head",1,-.32*chest)
    offset("Head",2,-10*focus+3*fold-3*lean+1.5*rock)
    offset("UpperArm.L",0,-5*swipe+6*fold)
    offset("Forearm.L",2,-4*swipe+5*fold+4.5*curl)
    offset("Wrist.L",0,-15*swipe+7*fold)
    offset("Wrist.L",2,-21*swipe-13*fold-23*curl+5*rock)
    offset("Toe.L",2,-9*swipe-12*fold-16*curl)
    offset("Wrist.R",2,-10*low-3*rock+5*brace)
    offset("Toe.R",2,-8*low+3*brace)
    offset("Hip.L",2,-7*low+1.8*rock)
    offset("Hip.R",2,4*curl)
    offset("Knee.L",2,14*low+2*rock)
    offset("Knee.R",2,-3*curl)
    offset("Hock.L",2,-9*window(161,191,224,258))
    offset("HindToe.R",2,-7*window(174,204,226,259))
    # Express differential longitudinal twist in each bone's own axes.
    # The root supplies only pelvic roll; a planted forepaw can unwind first.
    for n,delta in zip(("Spine_01","Spine_02","Chest"),(back-pelvis,ribs-back,chest-ribs)):
        basis = rig.data.bones[n].matrix_local.to_3x3()
        e = np.array([(basis.transposed()@Matrix.Rotation(float(-t),3,"X")@basis).to_euler()
                      for t in np.radians(delta)])
        for i in range(3):
            axes[n,i] = e[:,i]
    for c in list(curves(rig)):
        path,i = c.data_path,c.array_index
        if path=="location":
            continue
        if path=="rotation_euler":
            write(c,FRAMES,-np.radians(pelvis) if i==0 else np.full(END,c.evaluate(1)))
            continue
        values = np.array([c.evaluate(t) for t in clock])
        if path.endswith(".rotation_euler"):
            name = path.split('"')[1]
            values += axes.pop((name,i),0)
        write(c,FRAMES,values)
    for (name,i),values in axes.items():
        animate(rig,rig.pose.bones[name].path_from_id("rotation_euler"),i,FRAMES,values)
    rig.animation_data.action.name = "Paws | bow tap and side roll"
    breath = window(126,159,245,290)*(.46+.34*np.cos((FRAMES-177)*np.pi/31))
    for c in curves(objects[0].data.shape_keys):
        for field,values in (("flank breath",breath+.26*focus),("ear",.67*bump(10,6)+.63*lean),
                             ("far",.41*bump(16,7)+.73*lean)):
            if f"Cozy | {field}" in c.data_path:
                write(c,FRAMES,values)
