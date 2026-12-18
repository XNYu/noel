"""Five small wrapped boxes on the floor. IDs 24...28 run left to right."""

from math import cos, pi, sin, tau

from mathutils import Matrix, Vector

from forms import ball, grid, joint, mesh


def present(index, x, y, w, d, h, angle, wrapping, ribbon):
    rotation = Matrix.Rotation(angle, 3, "Z")
    base = Vector((x, y, 62))

    def place(a, b, z):
        return base + rotation @ Vector((a, b, z))

    def block(name, colour, width, depth, bottom, top):
        a, b = width / 2, depth / 2
        bevel = min(1.9, width*.09, depth*.09)
        points = []
        for z, inset in [(bottom, bevel*.6), (bottom+bevel, 0),
                         (top-bevel, 0), (top, bevel*.6)]:
            for sx, sy in [(1,-1),(1,1),(-1,1),(-1,-1)]:
                pair = [(a-bevel-inset,b-inset),(a-inset,b-bevel-inset)]
                for u, v in pair[::1 if sx*sy < 0 else -1]:
                    points.append(place(sx*u,sy*v,z))
        faces = [(i, i//8*8+(i+1)%8, i//8*8+(i+1)%8+8, i+8) for i in range(24)]
        mesh("Presents / "+name, colour, points, faces+[tuple(reversed(range(8))),tuple(range(24,32))], False)

    band = min(w, d)*.25
    block("paper", wrapping, w-4, d-4, 0, h*.8)
    block("sash", ribbon, band, d-3, 0, h*.8+.25)
    block("sash", ribbon, w-3, band, 0, h*.8)

    if wrapping == "cream":
        for sx in [-1,1]:
            for z in (h*.23,h*.58):
                pts = [place(sx*w*.304 + r*sin(i*pi/5), -d/2+1.6, z+r*cos(i*pi/5))
                       for i in range(10) for r in [6 if i%2 == 0 else 2.9]]
                mesh("Presents / foil star", "star", pts, [tuple(range(10))], False)

    # The box keeps its hit ID. Its lid, bow and short sash move together.
    with joint(38+index):
        block("lid", wrapping, w, d, h*.78, h)
        block("sash", ribbon, band, d+1, h*.78, h+1.25)
        block("sash", ribbon, w+1, band, h*.78, h+1)
        bow(place, rotation, ribbon, band, min(w, 86), h)


def bow(place, rotation, ribbon, band, size, h):
    for side in [-1, 1]:
        def loop(t, u):
            a = tau*t
            return place(side*size*(.04+.32*sin(pi*t)), (u-.5)*band+3*sin(a),
                         h+5+size*(.21*sin(pi*t)+.082*sin(a))+(u-.5)*band*.72)
        grid("Presents / bow", ribbon, 24, 5, loop, wrap=False)
    ball("Presents / knot", ribbon, place(0,0,h+5), (band*.5,band*.54,band*.46), 16, rotation)


def presents():
    for i, spec in enumerate([
        (-236,-146,72,56,88,-.24,"pine","ribbon"),
        (-179,-205,72,52,68,.15,"silk","ribbon"),
        (-114,-248,55,45,48,-.18,"cream","silk"),
        (149,-224,97,51,38,-.12,"silk","ribbon"),
        (229,-169,56,49,40,.26,"pine","ribbon"),
    ]):
        with joint(24+i):
            present(i, *spec)
