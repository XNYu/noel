"""Author Paws in a fresh copy of Cozy. Never save back to the source."""
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from CozyBuild import animate
from CozyFace import key
from PawsMotion import END, FILE, FRAMES, MARKS, OUT, ROLL, SOURCE, rolls, sculpt_time, window
from PawsRender import camera
from PawsShape import sculpt
import PawsTail
from RefinedShape import rings_for
from SkinAudit import BODY, TOP, bvh, coords, triangles, world
from SkinGeometry import smooth


def ground(scene,rig,body,graph):
    pelvis,_,_,chest = np.radians(rolls())
    rest = np.array([-.34,-1.60,TOP])
    xyz = np.tile(rest,(END,1))
    pitch = np.zeros(END)
    cache = {}
    for i in range(ROLL-1,END):
        scene.frame_set(i+1)
        p = coords(body.evaluated_get(graph).data)
        mat = np.array(rig.matrix_world.to_3x3())
        z = p@mat[2]
        x = p[:,0]*.625
        # Lower convex support line through front and rear contact points.
        # Shift its balance point toward the cheek when lying on the flank.
        lo,hi = -.18,.18
        balance = .19-.29*smooth(1.16,1.65,chest[i])
        for _ in range(18):
            slope = (lo+hi)/2
            if x[(z-slope*x).argmin()]<balance:
                lo = slope
            else:
                hi = slope
        pitch[i] = np.arctan(slope)
        cache[i] = (x,z,mat)
    for _ in range(3):
        pitch[1:-1] = .25*(pitch[:-2]+pitch[2:])+.5*pitch[1:-1]
    pitch *= window(122,133,276,292)
    for i,(x,z,mat) in cache.items():
        xyz[i,2] -= (z*np.cos(pitch[i])-x*np.sin(pitch[i])).min()
        xyz[i,:2] -= mat[:2,2]*.74
        xyz[i,0] -= .42*np.sin(pitch[i])
        t = .65*chest[i]+.35*pelvis[i]
        xyz[i,0] += .086*smooth(.34,1.18,t)*smooth(1.86,1.39,t)
        xyz[i,1] += .044*smooth(1,1.45,t)*smooth(1.86,1.55,t)
    animate(rig,"rotation_euler",1,FRAMES,pitch)
    for i in range(3):
        animate(rig,"location",i,FRAMES,xyz[:,i])


def whiskers(smile):
    # Three floor-side whiskers fan along the lid instead of piercing it when
    # the cheek settles. Retain the root and distribute flex along each shaft.
    q = coords(smile.data)
    for i in (402,570,738):
        w = np.repeat(np.linspace(0,1,24),7)
        q[i:i+168] += w[:,None]**1.45*[-.042,-.134,.205]
    bend = key(smile,"whisker contact",q)
    bend.name = "Paws | whisker contact"
    animate(bend.id_data,bend.path_from_id("value"),-1,FRAMES,window(148,163,235,249))


def gift(scene,rig,body,graph):
    # The original, complete #26 sits on a second wrapped parcel. Move the
    # pivot to its base, so only the top parcel can respond to the brush.
    scene.frame_set(1)
    items = [o for o in scene.objects if o.name.startswith("Presents / ") and o.get("joint") in (26,40)]
    assert len(items)==13
    center = np.array([-1.14,-2.48,.62])
    box = bpy.data.objects.new("Paws | Gift 26",None)
    scene.collection.objects.link(box)
    for obj in items:
        obj.parent = box
        obj.location -= Vector(center)
    bpy.context.view_layer.update()
    # Locate the real maximum of the swept surface against the bow, not
    # the centre of a proxy sphere. Leave a submillimetric contact band.
    r = rings_for(body)[".L"]
    faces = triangles(body.data)
    faces = faces[(faces>=r[19,0]).all(1)&(faces<=r.max()+1).all(1)]
    pts = []
    for f in range(35,54):
        scene.frame_set(f)
        p = world(coords(body.evaluated_get(graph).data),rig.matrix_world)
        pts.append((f,bvh(p,faces)))
    x = -1.08
    base = TOP+.178-.71
    def hit(y):
        pos = np.array([x,y,base])
        for obj in items:
            if "bow" not in obj.name:
                continue
            tree = bvh(world(coords(obj.data),obj.matrix_world)+pos,triangles(obj.data))
            for f,paw in pts:
                if tree.overlap(paw):
                    return f
        return None
    lo,hi = -2.82,-2.32
    assert not hit(lo) and hit(hi),"No bow within the sweep"
    for _ in range(16):
        mid = (lo+hi)/2
        if hit(mid):
            hi = mid
        else:
            lo = mid
    contact = hit(hi)
    pos = np.array([x,lo-.00016,base])
    box["touch"] = contact
    print("Brush",contact,pos,flush=True)
    for obj in items:
        if "bow" in obj.name or "knot" in obj.name or "foil" in obj.name:
            continue
        stand = obj.copy()
        stand.data = obj.data.copy()
        stand.parent = None
        stand.name = "Paws | lower "+obj.name
        stand["joint"] = -1
        scene.collection.objects.link(stand)
        stretch = (base-.62008)/.4925
        stand.matrix_world = (Matrix.Translation((x,pos[1],.62))@
                              Matrix.Diagonal((1.04,1.04,stretch,1))@obj.matrix_basis)
        if stand.data.materials[0].name=="Cream":
            stand.data.materials[0] = bpy.data.materials["Pine"]
    age = np.maximum(0,FRAMES-contact)/30
    bounce = np.sin(age*16)*np.exp(-age*5.2)*smooth(1.72,1.15,age)
    for i,value in enumerate((pos[0]-.014*bounce,pos[1]-.044*bounce,pos[2]+.010*abs(bounce))):
        animate(box,"location",i,FRAMES,value)
    animate(box,"rotation_euler",0,FRAMES,.038*bounce)
    animate(box,"rotation_euler",2,FRAMES,.115*bounce)
    return contact


def main():
    assert Path(bpy.data.filepath).resolve()==SOURCE
    scene = bpy.context.scene
    scene.frame_set(1)
    rig,body,smile,mouth,coat = [scene.objects[n] for n in
        ("Feline",BODY,"Tabby | smile","Cozy | painted mouth","Tabby | Velvet")]
    coat.hide_viewport = True
    graph = bpy.context.evaluated_depsgraph_get()
    sculpt_time(rig,(body,smile,mouth))
    PawsTail.release(body,coat)
    sculpt(scene,rig,body,coat,graph)
    ground(scene,rig,body,graph)
    whiskers(smile)
    contact = gift(scene,rig,body,graph)
    PawsTail.tracks(scene,rig)
    tail,rgba = PawsTail.sweep(scene,rig,body)
    PawsTail.velvet(tail,coat,rgba)
    scene.timeline_markers.clear()
    for f,name in MARKS.items():
        scene.timeline_markers.new(name,frame=contact if name=="Brush" else f)
    scene.frame_start,scene.frame_end = 1,END-1
    scene.frame_set(1)
    camera(scene,1)
    scene.render.resolution_x,scene.render.resolution_y = 1920,1080
    coat.hide_viewport = False
    bpy.context.preferences.filepaths.save_version = 0
    OUT.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(FILE),compress=True)


if __name__=="__main__":
    main()
