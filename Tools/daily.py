"""The day's sealed parcel (model space) and keepsakes (local to their eyelets)."""

from math import cos, pi, sin, tau

from mathutils import Matrix, Vector

from forms import ball, grid, joint, mesh, tube


def eyelet(group, style="brass"):
    def loop(t, u):
        r = 2 + cos(tau*u)
        return (r*sin(tau*t), -sin(tau*u), r*cos(tau*t)-3)
    grid(group+" / eyelet", style, 12, 8, loop)


def fold(name, style, outline, peak, depth, y=0):
    """Two-sided cut ornament, counterclockwise rim in XZ, raised on both faces."""
    n = len(outline)
    points = [(x,y,z) for x,z in outline]
    points += [(peak[0], y+d, peak[1]) for d in (-depth,depth)]
    faces = [(i,(i+1)%n,n) for i in range(n)] + [((i+1)%n,i,n+1) for i in range(n)]
    mesh(name, style, points, faces, False)


def parcel():
    # Rounded paper folds, no separate lid. Leave room at the edges for the cord.
    # Reserve a little more depth in front for the relief on the seal.
    center_y = -298
    face = center_y - 19.25
    points = []
    for z, w, d in [(62,45,17.25), (64,47,19.25), (112,47,19.25), (114,45,17.25)]:
        for x,y in [(w-2,-d),(w,2-d),(w,d-2),(w-2,d),
                    (2-w,d),(-w,d-2),(-w,2-d),(2-w,-d)]:
            points.append((x,y+center_y,z))
    faces = [(i, j, j+8, i+8) for i in range(24) for j in [i+1 if i%8 != 7 else i-7]]
    mesh("Parcel / kraft", "cream", points,
         faces+[tuple(reversed(range(8))),tuple(range(24,32))], False)

    # Off-centre tie. Round the cord over the creases rather than through the paper.
    for vertical in (False,True):
        path = []
        w = 23 if vertical else 45
        for sx,sy,start in [(1,-1,-pi/2),(1,1,0),(-1,1,pi/2),(-1,-1,pi)]:
            for k in range(4):
                a = start + k*pi/6
                u = sx*w + 2*cos(a)
                y = center_y + sy*17.25 + 2*sin(a)
                path.append((-14,y,89+u) if vertical else (u,y,88))
        tube("Parcel / twine", "silk", path+[path[0]], 2, 8)

    # A spray of folded holly tucked beneath a star-stamped wax seal.
    for angle,length in [(.51,46),(-.37,41),(2.49,33)]:
        def leaf(t, width):
            return (-14 + length*t*cos(angle) - width*sin(angle),
                    88 + length*t*sin(angle) + width*cos(angle))
        edge = [(0,0),(.37,-7),(.48,-5),(.67,-8),(.75,-5),(1,0),
                (.75,5),(.67,8),(.48,5),(.37,7)]
        fold("Parcel / holly", "pine", [leaf(*p) for p in edge], leaf(.53,0), 2, face-.6)
    ball("Parcel / sealing wax", "glass", (-14,face-2,88), (11,2.1,11), 16)
    stamp = [(-14-r*sin(i*pi/5), 88+r*cos(i*pi/5))
             for i in range(10) for r in [7.8 if i%2 == 0 else 3.8]]
    fold("Parcel / seal", "star", stamp, (-14,88), .45, face-4)

    for side in (-1,1):
        loop = []
        for i in range(17):
            a = tau*i/16
            loop.append((-14 + side*(12-12*cos(a)), center_y+5*sin(a),
                         118 + (3.5+.5*side)*(1-cos(a)) + 4*sin(a)))
        tube("Parcel / tied loops", "silk", loop, 1.9, 8)
    ball("Parcel / knot", "silk", (-14,center_y,118), (5,5,4), 10)


def stocking():
    eyelet("Stocking")
    # Cross sections sweep around the bend, from turned-up toe to cuff.
    # Each row gives the outer seam, inner seam and half thickness.
    seams = [(-25,-37,-25,-37,0), (-24,-42,-23,-32,6), (-21,-46,-19,-30,8),
             (-15,-49,-13,-31,9), (-7,-52,-7,-33,9), (3,-53,-4,-33,9),
             (13,-51,-3,-31,9), (20,-45,-3,-28,9), (20,-34,-4,-25,8.5),
             (16,-21,-7,-20,8.5), (13,-10,-10,-10,9)]

    def knit(name, style, rows):
        def stitch(t, u):
            x,z,a,b,r = rows[round(t*(len(rows)-1))]
            s = .5-.5*cos(tau*u)
            return (x+(a-x)*s, r*sin(tau*u), z+(b-z)*s)
        grid("Stocking / "+name, style, len(rows)-1, 14, stitch)
    knit("toe", "cream", seams[:4])
    knit("wool", "silk", seams[3:])
    ball("Stocking / heel", "cream", (13,0,-44), (9,9.2,8.3), 14)
    for x in (-10,-3,4,11):
        ball("Stocking / fleece", "cream", (x,0,-11), (6.8,10.8,6.5), 12)


def fish():
    eyelet("Goldfish")
    # A high dorsal fin carries the eyelet; the forked tail trails below the belly.
    fold("Goldfish / dorsal", "brass", [(-13,-16),(8,-21),(13,-7),(6,-9),
         (1,-4.5),(-3,-5.5)], (2,-12), 3)
    fold("Goldfish / tail", "brass", [(7,-31),(15,-46),(25,-53),(25,-46),
         (21,-35),(28,-23),(28,-16),(17,-20)], (15,-32), 4)
    fold("Goldfish / ventral", "brass", [(-13,-34),(2,-49),(4,-36)], (-2,-39), 2)
    tilt = Matrix.Rotation(.38, 3, "Y")

    def body(t, u):
        x = -cos(pi*t)
        r = sin(pi*t)*(1-.25*x)
        return Vector((-6,0,-25)) + tilt @ Vector((21*x,9*r*cos(tau*u),15*r*sin(tau*u)))
    grid("Goldfish / scales", "star", 14, 16, body)
    for side in (-1,1):
        ball("Goldfish / fin", "brass", (-1,side*8,-31), (9,2.8,4.5), 12,
             Matrix.Rotation(.52, 3, "Y"))
        ball("Goldfish / eye", "cream", (-17,side*8,-20), (4.8,2,4.8), 12)
        ball("Goldfish / pupil", "ink", (-17.7,side*9.5,-20), (3.4,1.3,3.4), 10)
        ball("Goldfish / gleam", "cream", (-18.6,side*10,-18.6), .95, 8)


def snowflake():
    eyelet("Snowflake", "cream")
    # The cream ramp is replaced with silver for this joint in the renderer.
    for i in range(6):
        a = i*pi/3

        def spoke(x, r):
            return (x*cos(a)+r*sin(a), -29+r*cos(a)-x*sin(a))
        arm = [(0,0),(2.7,6),(2.7,20),(0,24.5),(-2.7,20),(-2.7,6)]
        fold("Snowflake / prism", "cream", [spoke(*p) for p in arm], spoke(0,13), 2.7)
        for side in (-1,1):
            branch = [(0,10),(3,12),(8,17.5),(8.5,21),(5,19.5),(0,14)]
            rim = [spoke(side*x,r) for x,r in branch[::side]]
            fold("Snowflake / tine", "cream", rim, spoke(side*4.5,16.5), 2.2)
    core = [(8*cos(i*pi/3),-29+8*sin(i*pi/3)) for i in range(6)]
    fold("Snowflake / jewel", "cream", core, (0,-29), 5)


def daily():
    with joint(43):
        parcel()
    with joint(44):
        stocking()
    with joint(45):
        fish()
    with joint(46):
        snowflake()
