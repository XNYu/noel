"""Blend the chest, blade and proximal foreleg in each evaluated pose."""
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from FaceBuild import AXES
from FlowGroom import finish
from FlowMeasure import OUT, ROOT
from RefinedGroom import VELVET
from RefinedShape import KEYS, bell, rings_for
from SkinAudit import BODY, coords, read, triangles
from SkinGeometry import face_space, smooth, unit


class Mantle:
    def __init__(self,body):
        self.p = p = coords(body.data)
        x,y,z = p.T
        u,v,h = face_space(p)
        self.rings = rings_for(body)
        labels = read(body.data.attributes["region"].data,"value",1).ravel()
        edge = read(body.data.edges,"vertices",2)
        i,j = np.vstack((edge,edge[:,::-1])).T
        # Material masks span both sides of each interface. In particular
        # no head/torso switch inside the throat, or arm/torso switch at the rim.
        mask = (smooth(-1.04,-.59,x)*smooth(.84,.375,x)*smooth(.24,.485,z)
                *smooth(1.55,1.31,z)*smooth(-.26,.008,v)*(labels<=1))
        self.arm = np.zeros(len(p))
        self.abaxial = np.zeros(len(p))
        for side,r in self.rings.items():
            sign = -1 if side==".L" else 1
            k = np.arange(len(r))[:,None]
            self.arm[r] = smooth(11,2,k)
            self.abaxial[r] = smooth(-.025,.135,sign*(p[r,1]-p[r,1].mean(1,keepdims=True)))
            mask[r] = smooth(11,2,k)
        degree = np.bincount(i)
        for _ in range(9):
            mask += .61*(np.bincount(i,mask[j])/degree-mask)
        self.mask = mask*smooth(.004,.06,mask)*(
            1-smooth(.21,.384,h)*smooth(-.355,-.689,x))
        self.mask *= smooth(-.326,-.125,v)
        self.mask[labels>=4] = 0
        ids = self.ids = np.flatnonzero(self.mask)
        valid = self.mask[i]>0
        self.src,self.dst = i[valid],j[valid]
        self.idx = np.searchsorted(ids,self.src)
        self.degree = degree[ids,None]
        self.length = np.linalg.norm(p[self.dst]-p[self.src],axis=1)
        # A poor bind triangle can shear badly without stretching any one
        # of its edges. Track its shortest altitude as a material vector.
        t = triangles(body.data)
        t = t[(self.mask[t]>.45).all(1)]
        longest = np.linalg.norm(p[np.roll(t,-1,axis=1)]-p[t],axis=2).argmax(1)
        t = np.take_along_axis(t,(longest[:,None]+np.arange(3))%3,axis=1)
        a,b,c = p[t].transpose(1,0,2)
        axis = b-a
        along = ((c-a)*axis).sum(1)/(axis*axis).sum(1)
        basis = np.column_stack((along-1,-along,np.ones(len(t))))
        alt = np.linalg.norm((p[t]*basis[:,:,None]).sum(1),axis=1)
        thin = alt<.016
        self.sliver,self.basis,self.alt = t[thin],basis[thin],alt[thin]
        self.side = np.tanh(y/.18)
        self.neck = bell(x,-.52,.285)*bell(z,.878,.525)*smooth(-.16,.09,v)
        self.chest = bell(x,-.03,.394)*bell(z,.749,.271)*smooth(.13,.49,abs(y))
        self.neck[self.arm>0] = self.chest[self.arm>0] = 0

    def mean(self,data):
        return np.column_stack([np.bincount(self.idx,c) for c in data[self.dst].T])/self.degree

    def bind(self,body):
        groups = body.vertex_groups
        weights = np.zeros((len(self.p),len(groups)))
        for v in body.data.vertices:
            for g in v.groups:
                weights[v.index,g.group] = g.weight
        old = weights.copy()
        # Give the throat an actual neck influence instead of rotating
        # almost entirely with the head. Blend arm load into the scapular fan.
        n = self.neck*self.mask*.32
        weights *= (1-n[:,None])
        weights[:,groups["Neck"].index] += n
        for side in self.rings:
            load = self.mask*self.chest*smooth(.03,.26,self.side*(-1 if side==".L" else 1))
            weights *= 1-.18*load[:,None]
            weights[:,groups["Scapula"+side].index] += .11*load
            weights[:,groups["UpperArm"+side].index] += .07*load
        ids = self.ids
        for _ in range(13):
            weights[ids] += (.61*self.mask[ids,None])*(self.mean(weights)-weights[ids])
        weights[ids] *= weights[ids]>.0008
        weights[ids] /= weights[ids].sum(1,keepdims=True)
        for group in groups:
            k = group.index
            changed = np.flatnonzero(weights[:,k]!=old[:,k])
            remove = changed[weights[changed,k]==0]
            if len(remove):
                group.remove(remove.tolist())
            for a in changed[weights[changed,k]>0]:
                group.add([int(a)],float(weights[a,k]),"REPLACE")
        return weights[ids]

    def target(self,posed,bones):
        q = posed.copy()
        x,y,z = self.p.T
        # Continuous ruff behind the cheek, shallower on the side by the fir.
        reach = smooth(.055,-.205,bones["UpperArm.L"].head.x)
        lift = smooth(-.15,-.4,bones["Wrist.L"].head.x)
        ruff = self.neck*smooth(.05,.37,abs(y))*(.127-.039*self.side)
        q[:,1] += self.side*(ruff*(1+.21*reach)-.066*self.chest)*self.mask
        q[:,2] += self.mask*self.neck*(.064*smooth(.853,1.26,z)
                      -(.048+.052*lift)*smooth(.91,.487,z))
        for side,r in self.rings.items():
            sign = -1 if side==".L" else 1
            blade,shoulder,elbow = [np.array(bones[k+side].head)
                                   for k in ("Scapula","UpperArm","Forearm")]
            # Follow the oblique line of the blade and triceps, not a
            # horizontal ring. Preserve a shallow crease on the inner half.
            lateral = self.side*sign
            width = .107 if sign<0 else .061
            fan = smooth(-.04,.57,lateral)*self.mask
            path = shoulder+(blade-shoulder)*.27
            crest = bell(q[:,0],path[0]+.07,.31)*bell(q[:,2],path[2],.32)
            offset = bell(q[:,0],elbow[0],.34)*bell(q[:,2],elbow[2]+.125,.22)
            q[:,1] += sign*fan*(.036*crest+.061*offset+width*self.arm*self.abaxial)
            q[:,0] -= .044*fan*self.neck*reach
            q[:,2] += .042*fan*crest*smooth(.83,1.15,z)
            # Keep a caudal lip over the olecranon, especially on the
            # supporting side. A free Laplacian retracts it past the joint.
            rear = bell(q[:,1],elbow[1],.23)*bell(q[:,2],elbow[2],.194)
            rear *= bell(q[:,0],elbow[0]+.08,.185)*fan
            q[:,0] += rear*(.091 if sign>0 else .092*(1-reach))
        # Fair the posed material lattice across the actual interface, then
        # redistribute strain along long tissue edges, not across air gaps.
        ids = self.ids
        support = self.mask.copy()
        for side,r in self.rings.items():
            k = np.arange(len(r))[:,None]
            rear = .5+.5*np.cos(2*np.pi*(np.arange(r.shape[1])-24)/r.shape[1])
            support[r] *= 1-.78*smooth(-2,4,k)*rear**2
        blend = support[ids,None]
        for _ in range(58):
            q[ids] += .68*blend*(self.mean(q)-q[ids])
        for side in self.rings:
            sign = -1 if side==".L" else 1
            blade,shoulder,elbow = [np.array(bones[k+side].head)
                                   for k in ("Scapula","UpperArm","Forearm")]
            arm = smooth(.045,.42,sign*y)*self.mask
            # A broad curved band passes from the dorsal blade through
            # the shoulder cap to the caudal triceps, fading before the wrist.
            along = smooth(elbow[2],blade[2]+.08,q[:,2])
            s = along[:,None]
            line = (1-s)**2*elbow+2*(1-s)*s*shoulder+s**2*blade
            profile = bell(q[:,0],line[:,0]-.01,.217)*bell(q[:,2],shoulder[2]+.053,.392)
            q[:,1] += sign*arm*profile*(.062 if sign<0 else .014)
            q[:,2] += arm*profile*.024*smooth(.774,1.17,z)
        t,b,alt = self.sliver,self.basis,self.alt
        direction = unit(q[self.dst]-q[self.src])
        for iteration in range(100):
            edge = q[self.dst]-q[self.src]
            ratio = np.linalg.norm(edge,axis=1)/self.length
            # Prioritise the last few overstretched edges after diffusing
            # load over the whole fan; do not chase a rigid edge length.
            limit = 1.54 if iteration<72 else 1.77
            long = ratio>limit
            correction = edge[long]*(1-limit/ratio[long,None])
            np.add.at(q,self.src[long],.22*self.mask[self.src[long],None]*correction)
            short = ratio<.424
            gap = .424*self.length[short]-(direction[short]*edge[short]).sum(1)
            np.add.at(q,self.src[short],-.24*self.mask[self.src[short],None]*gap[:,None]*direction[short])
            shear = (q[t]*b[:,:,None]).sum(1)
            rel = np.linalg.norm(shear,axis=1)/alt
            high = rel>1.92
            step = shear[high]*(1-1.92/rel[high,None])
            np.add.at(q,t[high],-.22*b[high,:,None]*step[:,None])
        return q


def shell(body,bind):
    u,v,h = face_space(bind)
    t = np.clip((h-.215)/.51,0,1)
    width = .235*(1-t)**.65
    a = (abs(u)-.436-.133*t)/np.maximum(width,.043)
    front = smooth(.042,-.038,v)*smooth(.332,.444,h)*smooth(.661,.518,h)
    relief = (.051*bell(a,0,.56)-.015*bell(abs(a),.73,.22))*front
    shape = body.shape_key_add(name="Flow | ear concha and rim",from_mix=False)
    shape.data.foreach_set("co",(bind+relief[:,None]*AXES[1]).astype("f").ravel())
    shape.value = 1


def main(study):
    assert Path(bpy.data.filepath).resolve()==ROOT/"Art/Noel-Refined.blend"
    scene = bpy.context.scene
    rig,body,coat = (scene.objects[n] for n in ("Feline",BODY,VELVET))
    coat.hide_viewport = True
    graph = bpy.context.evaluated_depsgraph_get()
    mantle = Mantle(body)
    ids = mantle.ids
    frames = sorted(set(KEYS)|{181} if study else set(range(1,182,3))|set(KEYS)|{30,64,127,165})
    old = {}
    for f in frames:
        scene.frame_set(f)
        old[f] = coords(body.evaluated_get(graph).data)
    weights = mantle.bind(body)
    names = body.vertex_groups.keys()
    samples = []
    for f in frames:
        scene.frame_set(f)
        bones = rig.evaluated_get(graph).pose.bones
        pose = coords(body.evaluated_get(graph).data)
        delta = (mantle.target(old[f],bones)-pose)[ids]
        rot = np.array([(bones[n].matrix@bones[n].bone.matrix_local.inverted()).to_quaternion()
                        for n in names])
        quat = unit(weights@rot)
        axis = -quat[:,1:]
        spin = 2*np.cross(axis,delta)
        samples.append((delta+quat[:,:1]*spin+np.cross(axis,spin)).ravel())
    a = np.array(samples)
    eig,vec = np.linalg.eigh(a@a.T)
    vec = vec[:,eig>3e-6][:,::-1]
    gain = abs(vec).max(0)
    keys = vec/gain
    offsets = (vec.T@a)*gain[:,None]
    for j,delta in enumerate(offsets):
        shape = body.shape_key_add(name="Flow | collar %02d"%(j+1),from_mix=False)
        shape.slider_min,shape.slider_max = -1.1,1.1
        p = mantle.p.copy()
        p[ids] += delta.reshape(-1,3)
        shape.data.foreach_set("co",p.astype("f").ravel())
        for f,value in zip(frames,keys[:,j]):
            shape.value = float(value)
            shape.keyframe_insert("value",frame=f)
    scene.frame_set(1)
    shell(body,mantle.p)
    coat.hide_viewport = False
    body.active_shape_key_index = 0
    if not study:
        finish(scene)
    stats = dict(study=study,frames=frames,active=len(ids),modes=len(offsets),
                 maxLocalResidual=float(abs(keys@offsets-a).max()))
    print(stats)
    (OUT/"build.json").write_text(json.dumps(stats,indent=2)+"\n")
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"Flow.blend"),compress=True)


if __name__=="__main__":
    main("study" in sys.argv)
