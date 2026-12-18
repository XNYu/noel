"""Choreograph a lazy reach on the Flow rig; retain the authored corrective basis."""
from pathlib import Path
import sys

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from RhythmTiming import BODY, OUT, SOURCE, TARGET
from SkinGeometry import smooth


TIME = np.arange(721)/4+1
RAD = np.pi/180


def curve(*points):
    """Monotone cubic interpolation so passing a timing landmark isn't a stop."""
    x,y = np.array(points,dtype=float).T
    slope = np.diff(y)/np.diff(x)
    m = np.zeros(len(x))
    for i,(a,b) in enumerate(zip(slope,slope[1:]),1):
        if a*b>0:
            m[i] = 2*a*b/(a+b)
    j = np.clip(x.searchsorted(TIME)-1,0,len(x)-2)
    span = x[j+1]-x[j]
    t = (TIME-x[j])/span
    return y[j]+t*t*(3-2*t)*(y[j+1]-y[j])+span*t*(1-t)*((1-t)*m[j]-t*m[j+1])


def pulse(t,center,width):
    return np.maximum(0,1-((t-center)/width)**2)**2


def play(t):
    # Adapted from Desktop Cat's MIT Play gesture (see RhythmLicense.txt).
    # One soft attempt with the hanging paw, not the alternating yarn swats.
    phase = (t-90)/60
    lift = pulse(phase,0,.20)
    strike = pulse(phase,.10,.09)
    return .050*lift-.010*strike, .040*lift+.020*strike, -.8*lift+.5*strike, .06*strike


def channels(owner):
    return owner.animation_data.action.layers[0].strips[0].channelbags[0].fcurves


def write(c,values):
    keys = c.keyframe_points
    keys.clear()
    keys.add(len(TIME))
    keys.foreach_set("co",np.column_stack((TIME,values)).astype("f").ravel())
    for k in keys:
        k.interpolation = "LINEAR"
    c.update()


def main():
    assert Path(bpy.data.filepath).resolve()==SOURCE
    scene = bpy.context.scene
    rig = scene.objects["Feline"]
    keys = scene.objects[BODY].data.shape_keys
    scene.frame_set(1)
    # The supporting chain and all 131 corrective curves use a single clock.
    # The departure gathers speed; the way home skips through the hover.
    phase = curve((1,1),(10,10),(22,31),(32,45),(37,55),(51,71),
                  (56,79),(72,95),(82,100),(97,105),(103,110),
                  (116,124),(120,131),(130,142),(135,151),(149,165),
                  (165,175),(181,181))
    for c in channels(keys):
        write(c,np.array([c.evaluate(t) for t in phase]))
    keys.animation_data.action.name = "Rhythm | skin follow"
    action = rig.animation_data.action
    action.name = "Rhythm | idle curiosity"
    lift,reaching,curl,nod = play(TIME)
    look = curve((1,0),(9,.016),(16,.10),(24,.397),(33,.772),(43,.946),
                 (57,.948),(77,.872),(86,.905),(99,.818),(112,.918),
                 (122,.86),(135,.66),(150,.305),(161,.04),(168,.009),(181,0))
    roll = curve((1,0),(15,-1),(36,2.5),(56,1),(78,-2.4),(97,-3.6),
                 (126,1.5),(151,-1),(168,.42),(181,0))
    for c in channels(rig):
        axis = c.array_index
        value = np.array([c.evaluate(t) for t in phase])
        if c.data_path.startswith("pose.bones"):
            bone = c.data_path.split('"')[1]
            if bone=="Neck":
                if axis==2:
                    value = 47*RAD*look
                elif axis==0:
                    value += RAD*curve((1,0),(19,-1.6),(41,-3),(82,-5.3),(102,-4.6),
                                       (132,-.5),(158,1.3),(181,0))
                else:
                    value += RAD*roll
            elif bone=="Head":
                # Delayed chin: rise through takeoff, follow the descending paw,
                # then settle after the pads have taken weight again.
                pitch = curve((1,0),(14,-2.4),(28,-6.8),(45,-13),(64,-19),
                              (81,-22),(94,-19),(104,-21),(123,-13.6),
                              (136,-10),(150,-5.7),(162,-1.2),(172,.6),(181,0))
                value = RAD*(pitch-47*look)-.67*nod
            elif bone in ("UpperArm.L","Forearm.L","Wrist.L","Metacarpus.L","Toe.L"):
                # Round the lift-to-reach and rim turns in joint space. Never
                # filter a planted foot or the contralateral support chain.
                radius = 3.1 if bone in ("UpperArm.L","Forearm.L") else 2.6
                kernel = np.exp(-.5*(np.arange(-40,41)/(4*radius))**2)
                rounded = np.convolve(np.pad(value,40,mode="edge"),kernel/kernel.sum(),"valid")
                air = smooth(23,33,TIME)*smooth(148,137,TIME)
                value += air*(rounded-value)
                if bone=="UpperArm.L" and axis==0:
                    value += -.85*reaching+RAD*4.0*pulse(TIME,124,15)
                if bone=="Forearm.L":
                    value += 3.75*lift+RAD*3.1*pulse(TIME,119,14)
                if bone=="Wrist.L" and axis==2:
                    value += .24*curl+RAD*(5.4*pulse(TIME,36,12)-6*pulse(TIME,122,14))
                if bone=="Toe.L":
                    value += .31*curl+RAD*7*pulse(TIME,107,12)
        write(c,value)
    scene.timeline_markers.clear()
    for f,name in [(1,"Doze"),(22,"Unweight"),(35,"Sweep"),(55,"Rim"),
                   (80,"Hang"),(96,"Try again"),(119,"Clear"),(149,"Settle"),(181,"Loop")]:
        scene.timeline_markers.new(name,frame=f)
    scene.frame_set(1)
    OUT.mkdir(exist_ok=True,parents=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(TARGET),compress=True)


if __name__=="__main__":
    main()
