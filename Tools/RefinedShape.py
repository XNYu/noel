"""Sculpt a second, independently mutable layer on the accepted skinned action."""
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from SkinAudit import BODY, ROOT, coords
from SkinGeometry import smooth, unit


OUT = ROOT/"build/refined"
KEYS = (1, 49, 75, 101, 146)


def bell(x, center, radius):
    return np.exp(-((x-center)/radius)**2)


def limb(loops, side, bones):
    arm, fore, toe = (bones[n+side] for n in ("UpperArm", "Forearm", "Toe"))
    lateral = -1 if side==".L" else 1
    flex = smooth(.8, -.67, np.dot(unit(np.array(arm.vector)),unit(np.array(fore.vector))))
    load = smooth(.246,.171,toe.head.z)
    if side==".L":
        load *= smooth(.4,.04,abs(toe.vector.z/toe.length))
    center = loops.mean(axis=1,keepdims=True)
    offset = loops-center
    axis = unit(np.array(toe.vector))
    k = np.arange(len(loops))[:,None]
    # Local transverse axes from the actual moving loops, not the camera.
    u = unit(loops[:,36]-loops[:,12])[:,None]
    v = unit(loops[:,24]-loops[:,0])[:,None]
    u[26:] = unit(np.array([axis[1],-axis[0],0]))
    v[26:] = np.cross(axis,u[26:])
    outer = lateral*(offset*u).sum(axis=2)
    back = (offset*v).sum(axis=2)
    belly = bell(k,8.3-1.4*flex,4.6-.6*flex)
    triceps = bell(k,1.1,4.4)
    olecranon = bell(k,4.6,2.9)*smooth(.02,.172,back)
    tendon = bell(k,16.3,3.45)
    spread = smooth(18,25,k)
    # Full extensor side, quieter inner fold. Don't expand towards the throat.
    out = (.071+.021*flex)*belly+.054*triceps+.026*olecranon
    inside = .024*belly+.014*triceps
    widening = np.where(outer>0,out,inside)*outer/.16
    dap = (back/.155)*(.049*belly+.022*triceps)*smooth(-.155,.11,back)
    dap += .046*olecranon
    delta = lateral*widening[:,:,None]*u+dap[:,:,None]*v
    delta -= offset*(.157*tendon)[:,:,None]
    # Three lobes share a broad metacarpal pad. Carve interdigital clefts
    # on the dome and leading edge, keeping the undersurface watertight.
    across = abs(outer)
    cleft = bell(across,.068,.029)*smooth(26,33,k)
    toe_ridge = bell(across,.128,.057)+.75*bell(across,0,.047)
    advance = smooth(26,34,k)*(.020*toe_ridge-.031*cleft)
    delta += advance[:,:,None]*axis
    delta += ((.136+.051*load)*spread*outer*lateral)[:,:,None]*u
    delta -= (spread*back*(.066+.095*load)+.013*cleft*np.tanh(back/.065))[:,:,None]*v
    # Compress the loaded paw toward the plane, not toward its own centroid.
    delta[:,:,2] -= (.018*load*spread+.008*cleft*load)*smooth(.002,.125,loops[:,:,2])
    delta[:,:,2] *= 1-load* smooth(.093,.012,loops[:,:,2])
    sole = loops[:,:,2]
    delta[:,:,2] -= load*spread*.49*sole*smooth(.068,.018,sole)
    return delta, .015*axis - np.array([0,0,.018*load])


def sculpt(p, bind, bones, rings):
    x,y,z = p.T
    bx,by,bz = bind.T
    d = np.zeros_like(p)
    for side, ids in rings.items():
        s = -1 if side==".L" else 1
        blade = bones["Scapula"+side]
        top = np.array(blade.head)
        socket = np.array(blade.tail)
        elbow = np.array(bones["Forearm"+side].head)
        flank = smooth(.08,.48,s*by)*smooth(-.58,-.18,bx)*smooth(.87,.40,bx)
        ridge = socket[0]+(top[0]-socket[0])*np.clip((z-socket[2])/(top[2]-socket[2]),0,1)
        shoulder = bell(x,ridge,.30)*bell(z,top[2]-.05,.39)*flank
        # The deltoid follows the sliding scapula; the triceps sweeps back
        # to the elbow instead of forming a second spherical joint.
        curve = socket[0]+(elbow[0]-socket[0])*smooth(socket[2]+.15,elbow[2],z)
        arm = bell(x,curve+.025,.258)*bell(z,socket[2],.337)*flank
        d[:,1] += s*(.11*shoulder+.091*arm)
        d[:,2] += .102*shoulder*smooth(.90,1.32,z)-.044*arm
        d[:,0] -= .055*arm*bell(x,socket[0]-.17,.19)
        thigh = bell(bx,.866,.35)*bell(bz,.773,.332)*smooth(.17,.615,by*s)
        d[:,1] += .118*s*thigh
        d[:,0] -= .094*thigh*bell(bx,.63,.30)
        d[:,2] += .061*thigh
    # Sculpt a soft furrow between the curled tail and the folded haunch.
    seam = .643+.095*(bx-.75)
    groove = bell(bz,seam,.082)*smooth(-.49,-.73,by)*smooth(.37,.77,bx)*smooth(1.69,1.29,bx)
    d[:,1] += .092*groove
    curl = smooth(-.60,-1.04,by)*smooth(.73,.47,bz)
    d[:,1] -= .057*curl
    d[:,2] -= .053*curl*smooth(.065,.265,bz)
    d[:,0] -= .061*curl*bell(bx,.45,.34)
    # The far shoulder grazes the lowest bough. Roll volume dorsally there
    # and protect the original hind sole from the haunch displacement.
    d *= smooth(.105,.32,bz)[:,None]
    d[:,1] *= 1-.94*smooth(.29,.73,y)
    d[:,2] *= 1-.65*smooth(.32,.72,y)
    for side,ids in rings.items():
        d[ids],d[ids.max()+1] = limb(p[ids],side,bones)
    return d


def relaxation(mesh, rings):
    # Smooth only the new displacement across the sleeve seams.
    edges = np.empty((len(mesh.edges),2),dtype=np.int32)
    mesh.edges.foreach_get("vertices",edges.ravel())
    i,j = np.vstack([edges,edges[:,::-1]]).T
    mask = np.ones(len(mesh.vertices))
    for ids in rings.values():
        mask[ids] = smooth(9,1,np.arange(len(ids)))[:,None]
        mask[ids.max()+1] = 0
    n = np.bincount(i)

    def apply(d):
        for _ in range(9):
            mean = np.column_stack([np.bincount(i,c)/n for c in d[j].T])
            d += .59*mask[:,None]*(mean-d)
        return d
    return apply


def rings_for(body):
    rings = {}
    for side in (".L",".R"):
        a,h,n = body["ring"+side]
        rings[side] = a+np.arange(h*n).reshape(h,n)
    return rings


def dimensions(p,rings):
    data = {}
    for side,ids in rings.items():
        l = p[ids]
        across = np.linalg.norm(l[:,36]-l[:,12],axis=1)
        depth = np.linalg.norm(l[:,24]-l[:,0],axis=1)
        data[side] = dict(belly=across[7],wrist=across[16],pad=across[26],
                          padDepth=depth[26],bellyToWrist=across[7]/across[16])
    return data


def main():
    assert Path(bpy.data.filepath).resolve()==ROOT/"Art/Noel-Skin.blend"
    scene = bpy.context.scene
    rig,body = scene.objects["Feline"],scene.objects[BODY]
    mesh = body.data
    rings = rings_for(body)
    relax = relaxation(mesh,rings)
    bind = coords(mesh)
    names = [g.name for g in body.vertex_groups]
    weights = np.zeros((len(bind),len(names)))
    for vertex in mesh.vertices:
        for g in vertex.groups:
            weights[vertex.index,g.group] = g.weight
    graph = bpy.context.evaluated_depsgraph_get()
    frames = sorted(set(range(1,182,3))|set(KEYS)|{30,127,165})
    samples, metrics = [], {}
    for f in frames:
        scene.frame_set(f)
        bones = rig.evaluated_get(graph).pose.bones
        p = coords(body.evaluated_get(graph).data)
        if f in KEYS:
            metrics[f] = {"old":dimensions(p,rings)}
        d = relax(sculpt(p,bind,bones,rings))
        rot = np.array([(bones[n].matrix@bones[n].bone.matrix_local.inverted()).to_quaternion()
                        for n in names])
        q = unit(weights@rot)
        axis = -q[:,1:]
        spin = 2*np.cross(axis,d)
        samples.append((d+q[:,:1]*spin+np.cross(axis,spin)).ravel())
    # Additive layer in bind space. Keep the original 49 keys and action intact.
    a = np.array(samples)
    values,vec = np.linalg.eigh(a@a.T)
    basis = vec[:,values>2e-5][:,::-1]
    gain = abs(basis).max(axis=0)
    keys = basis/gain
    offsets = (basis.T@a)*gain[:,None]
    for j,delta in enumerate(offsets):
        name = "Mochi | mantle and paws %02d"%(j+1)
        key = body.shape_key_add(name=name,from_mix=False)
        key.slider_min = -1.1
        key.slider_max = 1.1
        key.data.foreach_set("co",(bind.ravel()+delta).astype('f'))
        for f,value in zip(frames,keys[:,j]):
            key.value = float(value)
            key.keyframe_insert("value",frame=f)
    for f in KEYS:
        scene.frame_set(f)
        metrics[f]["new"] = dimensions(coords(body.evaluated_get(graph).data),rings)
    scene.frame_set(1)
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/"sections.json").write_text(json.dumps(metrics,indent=2)+"\n")
    print("New keys",len(offsets), "peak error",abs(keys@offsets-a).max(),metrics[101])
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"Shape.blend"),compress=True)


if __name__=="__main__":
    main()
