"""Curled tabby. Face markings use the same local axes as the expression."""

from math import cos, exp, pi, sin, sqrt, tau

import numpy as np
from mathutils import Matrix, Vector

from forms import ball, bezier, grid, joint, tube


HEAD = Vector((-52, -163, 273))
POSE = Matrix.Rotation(-.218, 3, "Y") @ Matrix.Rotation(.34, 3, "Z") @ Matrix.Rotation(-.08, 3, "X")


def local(x, y, z):
    return HEAD + POSE @ Vector((x, y, z))


def skin(x, z, offset=1.15):
    return local(x, -56*sqrt(max(0, 1-(x/69)**2-(z/49)**2))-offset, z)


def ear(s):
    def surface(t, u):
        r = (1-t)**.64
        x = s*(44 + 14*t) + 25*r*cos(tau*u)
        y = 7 - 6*t + 14*r*sin(tau*u)
        return local(x, y, 20 + 53*t)
    grid("Kitten / ear", "tabby", 16, 32, surface)

    def inner(t, u):
        a = (u-.5)*1.67 + 1.5*pi - .25*s
        p = surface(.09+.84*t, a/tau)
        return p + POSE @ Vector((0, -1.25, 0))
    grid("Kitten / inner ear", "ear", 15, 16, inner, wrap=False)
    for j in range(4):
        strand = bezier([local(s*39,-19,32), local(s*42,-15,34),
                         local(s*44,-12,38+j*3), local(s*(55-j*3),-11,36+j*4)])
        tube("Kitten / ear fluff", "cream", strand, lambda t: 2.35*(1-t), 6)


def expression():
    for s in [-1, 1]:
        arc = [skin(s*(14+26*t), -1+3.7*sin(t*pi)-t) for t in np.linspace(0,1,22)]
        with joint(9 if s < 0 else 10):
            tube("Kitten / closed eyelid", "ink", arc, lambda t: .22+1.5*sin(pi*t)**.6, 9)
        brow = [skin(s*(14+5*t), 8+10*t) for t in np.linspace(0,1,10)]
        tube("Kitten / brow", "ink", brow, lambda t: .75*sin(pi*t), 6)
        lip = [skin(s*16*t, -19 - 4*sin(t*pi) - 2*t) for t in np.linspace(0,1,18)]
        tube("Kitten / smile", "ink", lip, lambda t: .82-.45*t**4, 8)
        for k in [-1,0,1]:
            path = bezier([skin(s*31, -18+k*5, 2), skin(s*46,-14+k*6,15),
                           local(s*60,-57,-14+k*8), local(s*(78+k*3),-44,-23+k*11)])
            tube("Kitten / whiskers", "ink", path, lambda t: .64-.54*t, 7)
    tube("Kitten / philtrum", "ink", [skin(0,-12), skin(0,-16), skin(0,-19)], .79)
    tube("Kitten / nose outline", "ink",
         [skin(x,z,2.1) for x,z in [(-6,-9),(-4,-7),(4,-7),(7,-9),(0,-14),(-6,-9)]],.68)
    grid("Kitten / nose", "nose", 12, 20, lambda t,u: skin(
        7.1*sin(pi*t)**.56*(.42+.83*t)*sin(tau*u), -14+7*t, 1.6+2*cos(tau*u)*sin(t*pi)))
    # Tuck the mouth inside the muzzle in the rest mesh.
    with joint(13):
        ball("Kitten / mouth", "ink", local(0,-30,-24), (17,5,15), 32, POSE)
    with joint(14):
        ball("Kitten / tongue", "nose", local(0,-31,-24), (9,3,9), 24, POSE)
    with joint(15):
        for s in [-1, 1]:
            grid("Kitten / tooth", "cream", 5, 12, lambda t,u:
                 local(s*10+3*t*cos(tau*u), -31+2*t*sin(tau*u), -26+7*t))


def paws():
    for side in [-1,1]:
        with joint(8 if side < 0 else 11):
            front_paw(side)
    # The ring coordinate and longitudinal weight are skinned in CatMotion.metal.
    for index in range(4):
        with joint(30+index):
            grid("Kitten / leg", "tabby", 20, 48 if index < 2 else 24, lambda t,u:
                 (40+10*cos(tau*u), -100+10*sin(tau*u), 260+20*t), field=lambda t:t)
        with joint(34+index):
            if index >= 2:
                ball("Kitten / back paw", "cream", (40,-100,270), (19,15,21))
                ball("Kitten / pad", "ear", (40,-115,267), (8,2.7,6), 16)
                for j in [-1,0,1]:
                    ball("Kitten / toe bean", "ear", (40+9*j,-113,278-abs(j)*2), (3.6,2.8,4.2), 12)
            else:
                # These coordinates rotate a quarter turn with the palm.
                ball("Kitten / pad", "ear", (40,-116.6,279), (8.4,1.45,5.7), 24)
                for j in [-1.5,-.5,.5,1.5]:
                    outer = abs(j) > 1
                    ball("Kitten / toe bean", "ear", (40+8*j,-115.2 if outer else -116.6,
                         287 if outer else 291), (3.4,1.6,4.2), 16)


def front_paw(side):
    wrist = Vector((-82,-177,233) if side < 0 else (-11,-181,233))
    # Cross sections from the carpus to the toe knuckles. The first ring
    # matches the terminal forearm ring, including its angular sampling.
    profile = [
        (0,13,13,0), (3,13.5,13.2,-.3), (7,15.1,13.6,-1.2),
        (11,17.1,13.5,-2.4), (15,19.3,13,-3.4), (19,20.3,12.3,-4),
        (23,20.2,11.5,-4.7), (26,19.5,10.5,-5.1), (28,18,9,-5.4),
        (30,15.3,6.6,-5.7), (31.3,12.8,4.2,-6), (32,8,2,-6), (32.3,0,0,-6)
    ]

    def section(t, u):
        depth, width, height, offset = profile[round(t*(len(profile)-1))]
        angle = tau*u
        x = width*cos(angle)
        z = sin(angle)
        sole = min(1,depth/11)
        if z < 0:
            z += .62*sole*z*(1+z)
        # The middle pair projects past the outer toes. Indent the actual
        # surface along the three clefts, fading out over the knuckles.
        cleft = sum(exp(-((x-j)/1.65)**2) for j in (-9,0,9))
        tip = max(0,(depth-15)/17.3)
        advance = depth - tip*(.023*x*x + 2.65*cleft + .06*x*side)
        return wrist + Vector((x,-advance,offset+height*z-1.55*max(z,0)*tip*cleft))

    grid("Kitten / forepaw", "cream", len(profile)-1, 48, section)


def kitten():
    with joint(1):
        ball("Kitten / haunch", "tabby", (49,-95,273), (104,80,71), 56, Matrix.Rotation(.26,3,"Y"))
    with joint(2):
        ball("Kitten / tucked thigh", "tabby", (94,-145,268), (57,51,47), 40)
    with joint(3):
        ball("Kitten / face", "tabby", HEAD, (69,56,49), 64, POSE)
        with joint(4):
            ear(-1)
        with joint(5):
            ear(1)
        expression()
    paws()
    path = bezier([(126,-100,261),(172,-192,228),(48,-190,251),(53,-243,169)],48)
    with joint(6):
        tube("Kitten / curled tail", "tail", path, lambda t: 24 + 5*sin(pi*t) + 5*t, 36, True)
    with joint(7):
        ball("Kitten / tail tip", "cream", path[-1], (29,29,32), 32)
