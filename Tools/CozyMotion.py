"""Six closed gestures. Seconds within a clip, angles in degrees.

Sleep, PetLie, Groom and Yawn adapt Desktop Cat timing (RhythmLicense.txt).
Stretch and roll follow the overlapping beats of CatMotion.swift.
"""
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT/"build/cozy"
SOURCE = ROOT/"Art/Noel-Rhythm.blend"
SCENE = BUILD/"Cozy.blend"
FPS = 30
DURATIONS = dict(sleep=6,rub=3,wash=5,yawn=3,stretch=4,belly=5)
START = {}
END = 1
for name,length in DURATIONS.items():
    START[name] = END
    END += length*FPS
SAMPLES = dict(sleep=[0,1.5,2.2,4.4],rub=[.55,1.04,1.95,2.45],
               wash=[.85,1.5,2.55,2.82,3.6],yawn=[.7,1.47,2.25],
               stretch=[.6,1.3,2.1,3.18],belly=[.7,1.15,1.85,2.66,3.72,4.4])


def at(frame):
    name = next(n for n in reversed(START) if START[n]<=frame)
    return name,(frame-START[name])/FPS


def pose(name,t):
    def ramp(a,b):
        u = min(1,max(0,(t-a)/(b-a)))
        return u*u*(3-2*u)

    def win(a,b,c,d):
        return ramp(a,b)*(1-ramp(c,d))

    def bump(center,width):
        return max(0,1-((t-center)/width)**2)**2

    def wave(freq,phase=0):
        return np.sin(2*np.pi*freq*(t-phase))

    p = dict(clock=1,breath=0,ear=0,far=0,tip=0,jaw=0,tongue=0,roll=0,
             neck=0,pitch=0,turn=0,tilt=0,arms={},stretch=(0,0))
    if name=="sleep":
        breath = wave(1/6)**2
        p.update(breath=breath,neck=2.6*breath,pitch=-1.55*breath,
                 ear=bump(2.2,.14)-.35*bump(2.4,.13),far=.46*bump(3.84,.15),
                 tip=bump(4.4,.43)+.36*bump(4.96,.28))
    elif name=="rub":
        lean = win(.03,.8,2.26,2.99)
        rub = win(.5,.91,2.12,2.46)
        r = wave(.55,.6)*rub
        p.update(neck=22*lean+4*r,pitch=10*win(.15,.98,2.2,2.92)+2*r,
                 turn=9*r+2*lean,tilt=-9*r,ear=.57*lean,far=.34*lean,
                 tip=.53*bump(1.86,.66),breath=.36*lean)
    elif name=="wash":
        up = win(.28,1.28,3.67,4.87)
        wipe = win(2.16,2.81,2.87,3.48)
        lick = win(1.21,1.35,2.04,2.23)+win(3.41,3.54,3.73,3.93)
        stroke = wave(2.65,1.29)*lick
        p.update(clock=1+49*win(.01,1.27,3.73,4.99),neck=-2*up-2*stroke+3*wipe,
                 pitch=-6*up-2*stroke+5*wipe,turn=4.1*up-4*wipe,tilt=-6*up+11*wipe,
                 tongue=lick*(.68+.32*wave(2.65,1.24)),ear=.6*wipe,tip=.46*bump(3.75,.41))
        p["whiskers"] = win(.65,1.14,3.92,4.43)
        p["arms"]={"Forearm.L":(0,0,3*up+5*wipe),
                   "UpperArm.L":(-5*up,0,0),
                   "Wrist.L":(up-12.8*wipe,4*up,9*up+25*wipe-stroke*2),
                   "Metacarpus.L":(0,0,4*up+6*wipe),"Toe.L":(0,0,-7*wipe)}
    elif name=="yawn":
        lift = win(0,.92,1.63,2.58)
        gape = win(.35,1.12,1.62,2.03)
        p.update(neck=19*lift,pitch=13*lift-4*bump(2.24,.38)+1.1*wave(2.2)*gape,
                 tilt=3.6*lift,turn=1.8*lift,ear=.9*lift,far=.92*lift,
                 jaw=gape,tongue=.61*gape+.67*bump(2.19,.18),
                 breath=.89*win(.08,1.06,1.55,2.34),tip=.61*bump(1.42,.61))
    elif name=="stretch":
        a,b = win(.05,1.52,2.52,3.92),win(.35,1.76,2.25,3.5)
        sink = win(.58,1.85,2.27,3.74)
        p.update(stretch=(a,b),neck=7*bump(.54,.47)+2.2*sink,
                 pitch=-.6*sink+1.9*bump(3.22,.48),tilt=2.1*(a-b),
                 breath=.8*a-.44*sink,tip=.95*win(.72,1.96,2.6,3.96),ear=.49*sink)
    elif name=="belly":
        roll = win(.24,1.84,3.08,4.85)
        wiggle = wave(.76,1.74)*win(1.36,1.97,2.88,3.62)
        tuck = win(.08,1.32,3.21,4.61)
        p.update(roll=-108*roll+5*wiggle,neck=5*tuck,pitch=1.5*tuck+3*wiggle,
                 tilt=4*tuck,turn=-7.5*tuck,ear=.83*roll,far=.85*roll,
                 tip=.87*win(.49,1.96,3.34,4.96),breath=.33*tuck)
        for side,sign in ((".L",-1),(".R",1)):
            fold = win(.37+.14*sign,1.44+.14*sign,3.21,4.39+.13*sign)
            p["arms"]["Wrist"+side] = (0,0,-18*fold+4*sign*wiggle)
            p["arms"]["Toe"+side] = (0,0,-15*fold)
            p["arms"]["Knee"+side] = (0,0,4*fold+sign*2*wiggle)
    return p
