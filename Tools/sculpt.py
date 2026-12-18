"""Build an independent, complete turntable model, without front-view imagery."""

import sys
from math import cos, pi, sin, sqrt, tau
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from forms import ROOT, ball, export, grid, joint, lathe, mesh, ring, tube
from cat_rig import bind_kitten
from daily import daily
from foliage import fir
from kitten import kitten
from presents import presents


def rot(axis, angle):
    return Matrix.Rotation(angle, 3, axis)


FRONT = rot("X", pi / 2)


def crown():
    rim = []
    for i in range(10):
        a = i * pi / 5
        r = 68 if i % 2 == 0 else 34
        rim.append((r * sin(a), 0, 946 + r * cos(a)))
    verts = rim + [(0, -34, 946), (0, 34, 946)]
    mesh("Crown / folded star", "star", verts, [(i, (i+1)%10, 10) for i in range(10)]
         + [((i+1)%10, i, 11) for i in range(10)], smooth=False)
    lathe("Crown / socket", "brass", (0, 0, 883), [(10, 0), (10, 30)])
    for sign in [-1, 1]:
        def loop(t, u):
            a = u * tau
            width = 10 + 31 * sin(t*pi*.59)
            x = 9 + 103*t - 15*t**3*sin(a)**2 + 5*t*sin(a)
            y = -62 - 27*cos(a) - 7*sin(2*a) + 8*t*t
            z = 889 + width * sin(a) + 3*t + 8*(1-t)*cos(a*2) + 13*t*cos(a)
            return (sign*x, y, z)
        grid("Crown / bow", "silk", 18, 40, loop)

        def ribbon(t, u):
            w = 2*u-1
            x = 6 + t*145 + 14*sin(t*pi*2) + w*(10+24*t)
            y = -59 - 69*t + 8*sin(w*3+t*7) - 13*sin(t*pi)
            z = 894 - 119*t + 11*w - 15*abs(w)*t**5
            return (sign*x, y, z)
        grid("Crown / swallowtail", "silk", 30, 18, ribbon, wrap=False)
    ball("Crown / knot", "silk", (0, -82, 894), (22, 17, 20))
    ball("Crown / fold", "silk", (0, -94, 894), (12, 8, 19))


def ornaments():
    for tier, (r, z, phase) in enumerate([(116, 767, 1.7), (183, 582, -1.28), (215, 448, 1.47)]):
        def cord(a):
            h = z + 35*cos(2*a+phase)
            length = r - .46*(h-z) + 12 + 25*max(0,cos(a))
            if tier == 0:
                h = 779 - 42*sin(2*a+.06)
                length = 128 - .51*(h-775) + 48*max(0,cos(a))**2
            if tier == 1:
                length += 15*max(0,cos(a))
            if tier == 2:
                length += 44 * max(0,cos(a))**2 - 24*abs(sin(a))**5
            return Vector((length*sin(a), -length*cos(a), h))
        tube("Lights / gilt cable", "brass", [cord(a) for a in np.linspace(0,tau,181)], 2.1, 7)
        count = (22, 26, 30)[tier]
        for i in range(count):
            p = cord((i+(-.33 if tier == 0 else .24))*tau/count)
            ball("Lights / cup", "brass", p - Vector((0,0,3)), (5,5,6), 10)
            ball("Lights / honey", "bulb", p - Vector((0,0,13)), 9.3, 16)
    part = 16
    for r, z, angles in [(166, 738, [-.33, 3.61]),
                         (233, 594, [.555, 2.56]), (288, 434, [-.48, 3.63])]:
        for a in angles:
            p = Vector((r*sin(a), -r*cos(a), z))
            with joint(part):
                ball("Glass / bauble", "glass", p, 35.5, 40)
                lathe("Glass / crown", "brass", p, [(10,33),(10,41),(8,44),(0,44)], n=16)
                ring("Glass / loop", "brass", p + Vector((0,0,49)), 6, 1.7, FRONT, 16)
            part += 1
            tube("Glass / thread", "brass", [p+Vector((0,0,54)), (.36*p.x,.36*p.y,z+73)], 1.6)
    for r, z, a in [(220, 610, -.56), (275, 464, .58)]:
        tilt = rot("Z", a) @ rot("X", -.39) @ rot("Y", -.08)
        p = Vector((r*sin(a), -r*cos(a), z))
        with joint(part):
            lathe("Bells / fluted shell", "brass", p,
                  [(0,-15),(32,-19),(37,-21),(38,-18),(36,-14),(31,-11),
                   (27,-2),(24,18),(21,25),(15,30),(7,32),(0,32)], tilt)
            ball("Bells / clapper", "brass", p + tilt @ Vector((0,0,-24)), 8.5)
            ring("Bells / lip", "star", p + tilt @ Vector((0,0,-15)), 35, 2, tilt)
            ring("Bells / loop", "brass", p + tilt @ Vector((0,0,38)), 7, 2.4, tilt @ FRONT, 16)
        part += 1
        tube("Bells / thread", "brass", [p + tilt @ Vector((0,0,45)), (.48*p.x,.48*p.y,z+114)], 1.6)


def box():
    lathe("Music box / walnut", "walnut", (0,0,0),
          [(0,87),(195,87),(208,90),(216,97),(217,104),(217,200),(216,206),
           (212,211),(207,213),(0,213)], n=112)
    lathe("Music box / lid", "maple", (0,0,0), [(205,213),(202,216),(0,216)], n=112)
    for z, r in [(104,217),(201,217),(212,209)]:
        ring("Music box / piping", "brass", (0,0,z), r, 1.9, n=112)
    for i in [-1, 1]:
        for j in [-1, 1]:
            ball("Music box / feet", "walnut", (i*147,j*109,81), (26,24,17))
        for k in range(4):
            for d in [-1,1]:
                x = i * (41 + k * 20)
                z = 146 + k*4 + 11*d
                ball("Music box / marquetry", "brass", (x,-sqrt(217**2-x*x),z),
                     (15,3.5,5.8), 14, rot("Z", x/215) @ rot("Y", -i*(d*.52+.2)))
        tube("Music box / sprig", "brass", [(x, -sqrt(218**2-x*x), 146 + .0018*x*x)
                                          for x in np.linspace(0,i*116,20)], 1.5)
    for x,z in [(0,163),(0,137),(-14,150),(14,150)]:
        ball("Music box / holly", "glass", (x,-221,z), 11)
    lathe("Music box / winding pin", "brass", (210,0,150),
          [(16,0),(18,10),(16,16),(9,17),(9,46),(0,46)], rot("Y",pi/2))
    for z in [132,168]:
        ring("Music box / key", "key", (267,0,z), 18.5, 7.4, FRONT)


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.render.film_transparent = True
    scene.render.resolution_x, scene.render.resolution_y = 682, 1024
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "Standard"
    scene.cycles.samples = 8
    scene.cycles.use_denoising = False
    camera = bpy.data.cameras.new("Turntable")
    scene.camera = bpy.data.objects.new("Portrait", camera)
    scene.collection.objects.link(scene.camera)
    scene.camera.location = (0,-19.79,7.99)
    scene.camera.rotation_euler.x = pi/2 - .145
    camera.type, camera.ortho_scale = "ORTHO", 10.24
    for fn in [box, fir, crown, ornaments, presents, kitten, daily]:
        fn()
    for i in range(3):
        with joint(47+i):
            tube("Advent / thread", "ribbon", [(0,0,-1), (0,0,20)], 1.6, 8)
    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            space = area.spaces.active
            space.overlay.show_overlays = False
            space.region_3d.view_perspective = "CAMERA"
            space.shading.color_type = "MATERIAL"
    export()
    bind_kitten()
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "Art/Noel.blend"), compress=True)


if __name__ == "__main__":
    build()
