"""Resection the existing connected sleeves in pose space, including the soles."""
import numpy as np

from CozyBuild import animate
from CozyFace import key
from PawsMotion import FRAMES, ROLL, window
from RefinedShape import bell, rings_for
from SkinAudit import coords, read
from SkinGeometry import smooth, unit


def chart(load):
    # k 16: carpus, 19: metacarpus, 26: toe joint, 39: terminal fan.
    k = np.arange(16,40)[:,None]
    theta = np.arange(48)*np.pi/24
    side,up = -np.sin(theta),np.cos(theta)
    cap = (k-26).clip(0)/13*np.pi/2
    def profile(values):
        return np.interp(k,[16,18,20,23,26],values)
    spread = 1+.085*load*smooth(19,29,k)
    across = profile([.13,.135,.145,.176,.202])*np.cos(cap)**.77*side*spread
    y = across/spread
    x = profile([0,.052,.094,.173,.234])+.267*np.sin(cap)
    seam = sum(bell(y,u,.02) for u in (-.091,0,.091))
    seam *= smooth(24,33,k)
    knuckles = sum(bell(y,u,.043) for u in (-.147,-.049,.049,.147))
    advance = .013*knuckles-.019*seam-.011*smooth(.08,.185,abs(y))
    progress = x+advance*smooth(26,34,k)
    z = profile([0,-.012,-.028,-.047,-.058])-.006*np.sin(cap)
    dome = profile([.112,.115,.112,.105,.11])+.008*(1-load)
    sole = profile([.106,.129,.156,.165,.154])
    z = z+np.where(up>0,dome,sole)*np.cos(cap)**.80*up
    z += (.012*knuckles*smooth(23,30,k)-.021*seam)*up*np.cos(cap)**.76
    z += .016*bell(k,17.1,1.35)*bell(side,-.58,.32)*smooth(.1,.68,up)
    # A broad, lobed metacarpal pad and four smaller digital cushions.
    center = ((x-.199-.018*np.cos(y*54))/.072)**2+(y/.107)**2
    pads = [((x-.385+.054*(abs(u)>.1))/.048)**2+((y-u)/.035)**2
            for u in (-.133,-.047,.047,.133)]
    dist = np.minimum.reduce([center,*pads])
    pink = smooth(1.32,.47,dist)*smooth(-.14,-.47,up)
    z -= .023*pink
    z -= load*.009*smooth(19,27,k)*smooth(-.8,.78,up)*np.cos(cap)**.8
    return np.broadcast_arrays(progress,across,z,pink)


def foot(q,r,side,bones,load,ground):
    old = q[r]
    center = old.mean(axis=1,keepdims=True)
    k = np.arange(len(r))[:,None]
    # Preserve the axillary fold; broaden the proximal outside, then taper
    # without the narrow collar in front of the wrist.
    outer = -1 if side==".L" else 1
    normal = unit(old[:,0]-old[:,24])[:,None]
    lateral = unit(old[:,36]-old[:,12])[:,None]
    dy = ((old-center)*lateral).sum(2)
    dz = ((old-center)*normal).sum(2)
    shoulder = bell(k,9,3.4)*smooth(4,9,k)
    wrist = bell(k,15.6,3.9)
    shaped = old.copy()
    shaped += (dy*(.11*shoulder*smooth(-.03,.13,dy*outer)+.17*wrist))[:,:,None]*lateral
    shaped += (dz*(.10*shoulder+.09*wrist)*smooth(-.12,.15,dz))[:,:,None]*normal
    origin = np.array(bones["Wrist"+side].head)
    p,a,z,pink = chart(load)
    # Parallel sections turn progressively from wrist to toe. Tilted paws
    # retain an oblique back instead of an ellipsoid around the toe joint.
    wrist,toe = [np.array(bones[n+side].matrix.to_3x3()) for n in ("Wrist","Toe")]
    ang = smooth(.18,.4,p)[:,:,None]
    along = unit((1-ang)*wrist[:,1]+ang*toe[:,1])
    across = unit(np.cross(along,-wrist[:,0]))
    top = unit(np.cross(across,along))
    tendon = smooth(.18,.37,p)*np.maximum(p-.28,0)
    centerline = origin+p[:,:,None]*wrist[:,1]+tendon[:,:,None]*(toe[:,1]-wrist[:,1])
    new = centerline+a[:,:,None]*across+z[:,:,None]*top
    floor = new[:,:,2]
    # Preserve a broad weight-bearing patch with a soft roll off the sides.
    floor += ground*np.maximum(-floor,0)
    blend = smooth(12,18,k)[:,:,None]
    flat = np.concatenate([shaped[:16],new[:-1]])
    for j in range(12,16):
        flat[j] = new[0]+center[j]-center[16]
    q[r] = (1-blend)*shaped+blend*flat
    q[r.max()+1] = new[-1].mean(0)


def color(body,coat,rings):
    paint = body.data.color_attributes["Marmalade"].data
    rgb = read(paint,"color",4,np.float32)
    mask = np.zeros(len(rgb))
    pads = mask.copy()
    for r in rings.values():
        mask[r] = smooth(12,23,np.arange(39))[:,None]
        mask[r.max()+1] = 1
        pads[r[16:]] = chart(1)[3][:-1]
    cream = [1,.836,.611]
    rgb[:,:3] += mask[:,None]*(cream-rgb[:,:3])
    rgb[:,:3] += pads[:,None]*([1,.266,.244]-rgb[:,:3])
    paint.foreach_set("color",rgb.ravel())
    mesh = coat.data
    def field(name,dtype=np.float32):
        return read(mesh.attributes[name].data,"value",1,dtype).ravel()
    anchor = field("Anchor",np.int32)
    edge = field("Edge",np.int32)
    f = field("Along")
    def sample(v):
        return v[anchor]+(v[edge]-v[anchor])*f
    strength = sample(mask)
    hair = mesh.color_attributes["Pigment"].data
    rgba = read(hair,"color",4,np.float32)
    pigment = np.column_stack([sample(v) for v in rgb[:,:3].T])
    pigment *= np.tile([.89,.97,.97,1.08],len(anchor)//4)[:,None]
    rgba[:,:3] += strength[:,None]*(pigment-rgba[:,:3])
    hair.foreach_set("color",rgba.ravel())
    for name in ("Sweep","Loft","Breadth"):
        scale = (1-.28*strength)*(1-.90*sample(pads))
        mesh.attributes[name].data.foreach_set("value",(field(name)*scale).astype("f"))


def sculpt(scene,rig,body,coat,graph):
    rings = rings_for(body)
    bind = coords(body.data)
    # The original curled tail and thigh are one continuous surface. Take
    # their shared crease along with the pelvis rather than the twisting ribs.
    x,y,z = bind.T
    mask = smooth(.24,.45,x)*smooth(1.18,.87,x)*smooth(-.38,-.59,y)*smooth(1.23,.74,z)
    mask = np.maximum(mask,smooth(-.59,-.78,y)*smooth(.92,.62,x)*smooth(.99,.62,z))
    # Fade under the shoulder rather than cutting diagonally across its folds.
    mask *= smooth(.91,.57,z-.9*(x-.26))
    edges = read(body.data.edges,"vertices",2)
    i,j = np.vstack([edges,edges[:,::-1]]).T
    degree = np.bincount(i)
    for _ in range(8):
        mask += .68*(np.bincount(i,mask[j])/degree-mask)
    mask[rings[".L"].min():] = 0
    # Relax in evaluated space: the legacy corrective keys still carry the
    # white tip's old silhouette even after the bind weights are detached.
    blend = smooth(-.40,-.76,y)*smooth(.04,.33,x)*smooth(1.26,.81,z)
    blend *= np.arange(len(x))<rings[".L"].min()
    for _ in range(14):
        blend += .72*(np.bincount(i,blend[j])/degree-blend)
    blend[rings[".L"].min():] = 0
    twist = smooth(.02,.35,x)*smooth(1.14,.8,x)*smooth(-.21,-.55,y)*smooth(1.49,1.08,z)
    twist[rings[".L"].min():] = 0
    hind = np.flatnonzero((mask>.0001)|(blend>.0001)|(twist>.0001))
    chosen = np.isin(i,hind)
    src,dst = i[chosen],j[chosen]
    src = np.searchsorted(hind,src)
    delay = window(128,145,252,273)
    hollow = bell(x,.305,.16)*bell(y,-.54,.185)*bell(z,.643,.16)
    hollow = hollow[hind,None]
    ids = np.concatenate([hind,*[np.r_[r[4:].ravel(),r.max()+1] for r in rings.values()]])
    groups = np.zeros((len(ids),len(body.vertex_groups)))
    for i,idx in enumerate(ids):
        for g in body.data.vertices[int(idx)].groups:
            groups[i,g.group] = g.weight
    lift = window(22,32,61,71)
    roll = window(125,145,256,280)
    samples = []
    for f in FRAMES:
        scene.frame_set(int(f))
        bones = rig.evaluated_get(graph).pose.bones
        base = coords(body.evaluated_get(graph).data)
        q = base.copy()
        for side,r in rings.items():
            load = 1-roll[f-1]-(lift[f-1] if side==".L" else 0)
            foot(q,r,side,bones,load,1-roll[f-1])
        # Remove the armature rotation before compressing pose-corrective
        # displacements. No duplicate skin, shell or unattached toes.
        rot = np.array([(bones[g.name].matrix@bones[g.name].bone.matrix_local.inverted()).to_quaternion()
                        for g in body.vertex_groups])
        # Quaternion hemispheres must agree at the armature's +/-180 seam.
        rot[rot[:,0]<0] *= -1
        quat = unit(groups@rot)
        if f>=ROLL:
            if f==ROLL:
                rest = base.copy()
            delta = rest[hind]-base[hind]
            q[hind] += delta*mask[hind,None]*.86
        if f==1:
            # Fair only the folded-over patch, preserving the pad perimeter.
            flank = q.copy()
            for _ in range(1120):
                avg = np.column_stack([np.bincount(src,x[dst],minlength=len(hind)) for x in flank.T])
                flank[hind] += .7*blend[hind,None]*(avg/degree[hind,None]-flank[hind])
            rest_flank = (flank[hind]-q[hind])*smooth(.01,.8,blend[hind])[:,None]
        q[hind] += rest_flank
        if delay[f-1]:
            # Fair the displacement field across the former curl, leaving
            # the moving folds of the shoulder attached to their own rim.
            d = q-rest
            d[hind] = q[hind]-rest[hind]-rest_flank
            for _ in range(55):
                avg = np.column_stack([np.bincount(src,x[dst],minlength=len(hind)) for x in d.T])
                d[hind] += .74*twist[hind,None]*(avg/degree[hind,None]-d[hind])
            q[hind] += delay[f-1]*(rest[hind]+rest_flank+d[hind]-q[hind])
            for _ in range(32):
                avg = np.column_stack([np.bincount(src,x[dst],minlength=len(hind)) for x in q.T])
                q[hind] += .72*delay[f-1]*hollow*(avg/degree[hind,None]-q[hind])
        # Roll the residual tip into the outer thigh. The monotone profile
        # keeps the old tip samples ordered instead of folding them inward.
        hx,hy,hz = q[hind].T
        outer = np.maximum(0,-hy-.72)
        q[hind,1] += .63*outer*smooth(.39,.57,hx)*smooth(.92,.58,hz)
        diff = (q-base)[ids]
        axis = -quat[:,1:]
        spin = 2*np.cross(axis,diff)
        samples.append((diff+quat[:,:1]*spin+np.cross(axis,spin)).ravel())
    samples = np.array(samples)
    vals,vectors = np.linalg.eigh(samples@samples.T)
    modes = vectors[:,vals>1e-8][:,::-1]
    modes /= np.max(abs(modes),axis=0)
    delta = (modes.T@samples)/(modes*modes).sum(0)[:,None]
    print("Paw modes",len(delta),"peak residual",np.max(abs(samples-modes@delta)),flush=True)
    for i,d in enumerate(delta):
        q = bind.copy()
        q[ids] += d.reshape(-1,3)
        block = key(body,f"paw envelope {i+1:02d}",q)
        block.name = f"Paws | envelope {i+1:02d}"
        animate(block.id_data,block.path_from_id("value"),-1,FRAMES,modes[:,i])
    color(body,coat,rings)
