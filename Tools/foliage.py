"""Overlapping sprays with broad, rounded needle clusters and a lifted front skirt."""

from math import cos, pi, sin, sqrt, tau
from random import Random

from forms import grid, lathe


# Radius at the tips, altitude, root altitude, number of fans, stagger.
TIERS = [(95, 798, 933, 7, 0), (192, 681, 858, 10, .13),
         (225, 571, 754, 11, -.22), (270, 462, 650, 13, .21),
         (302, 323, 555, 15, -.19)]


def lift(level, angle):
    front = max(0, cos(angle + .09))
    if level == 4:
        return 92 * front**3 - 20*sin(angle)*front
    if level == 3:
        return 22 * front**4
    return -14 * front


def spray(level, index, shadow, rng):
    size, lip, root, count, offset = TIERS[level]
    angle = offset + tau*(index + .48*shadow)/count + rng.uniform(-.05, .05)
    length = size + rng.uniform(-6, 7) - 23*shadow
    lip += rng.uniform(-9, 9) - 34*shadow + 6*sin(3*angle) + 11
    half = pi/count * rng.uniform(.94, 1.08)
    sweep = rng.uniform(-.14, .14)
    twist = rng.uniform(-12, 12)
    fingers = rng.choice((5, 5, 6))
    tips = [rng.uniform(-5, 6) for _ in range(fingers)]
    start = max(7, size - 165)

    def surface(t, u):
        w = 2*u - 1
        digit = min(fingers - 1, int(fingers*u))
        v = 2*(fingers*u - digit) - 1
        # Elliptical ends, splayed at the tip rather than cut along a cone.
        lobe = sqrt(max(0, 1-v*v))
        scallop = (15 + tips[digit])*lobe - 19 - 32*w*w
        a = angle + half*w*(.53+.47*t) + sweep*(1-t)
        height = lip + lift(level, a)
        r = start + (length-start) * (.49*t + .51*t*t)
        r += 10*sin(pi*t) + (.79*scallop - 13*w*w)*t**3
        z = root + (height-root)*(1-(1-t)**1.79)
        z += twist*w*t - (.89*scallop + 7*w*w)*t**4
        z += sin(pi*t)*(12 - 13*w*w + 5*lobe)
        # Roll the very end down, so its side projection is round too.
        z -= 11*t**9
        r -= 5*t**18
        return (r*sin(a), -r*cos(a), z)

    name = f"Fir / tier {level+1} / {'under' if shadow else 'spray'} {index+1:02}"
    style = "spruce" if shadow else "pine"
    grid(name, style, 13, fingers*10, surface,
         wrap=False, field=lambda t: t*(.85 if shadow else 1))
    # Each terminal tuft has a rounded cross-section. The old sheet alone
    # projected to a sharp triangle when a spray was viewed edge-on.
    def tuft(t, u):
        w = 2*(digit+.5)/fingers-1
        a = angle + half*w*(.73+.27*t) + sweep*(1-t)*.51
        reach = 3 + 1.3*tips[digit] - 43*w*w
        radius = (.025 + .975*sin(pi*t**1.42)**.36) * min(15, length*half/fingers*1.1)
        lateral = radius*cos(tau*u)
        high = radius*sin(tau*u)
        r = length-91 + (90+reach)*t + high*.7 - 23*(1-t)**2
        z = lip + lift(level, a) + twist*w + 27*w*w - .6*reach
        z += (47 if level else 80)*(1-t)**1.76 - 14*t + high*.87
        if level == 4:
            z += 9*max(0,cos(a-.22))**6
        return (r*sin(a)+lateral*cos(a), -r*cos(a)+lateral*sin(a), z)

    for digit in range(fingers):
        grid(name+" / tip", style, 14, 12, tuft, field=lambda t: (.35+.65*t)*(.77 if shadow else 1))


def fir():
    rng = Random(1225)
    lathe("Fir / trunk", "walnut", (0, 0, 0), [(48, 211), (42, 255), (21, 879)])
    for k, (size, lip, root, count, _) in enumerate(TIERS):
        for under in [False, True]:
            for j in range(count):
                spray(k, j, under, rng)
        if k < 4:
            lathe("Fir / core", "spruce", (0, 0, 0),
                  [(0, lip-22), (size*.53, lip-20), (size*.69, lip+16), (2, root-1)])

    def skirt(t, u):
        a = tau*u
        fan = cos(13*a+.45)
        fringe = abs(cos(30*a))
        r = 62 + (128 + 6*fan)*t
        z = 451 - t*(176 + 18*fan + 13*fringe)
        return (1.24*r*sin(a), -r*cos(a)*(.53 if cos(a)>0 else 1), z)
    grid("Fir / fringe", "spruce", 11, 360, skirt, field=lambda t: t*.84)
