"""Bind-space topology for Noel. Coordinates are in Feline armature space."""
import numpy as np


def smooth(a, b, x):
    t = np.clip((x-a)/(b-a), 0, 1)
    return t*t*(3-2*t)


def join(a, b, width):
    return np.minimum(a,b)-np.maximum(width-np.abs(a-b),0)**2/(4*width)


FACE = np.array([-.976,0,.747])
TURN = .43


def face_space(p):
    x,y,z = (p-FACE).T
    return np.sin(TURN)*x-np.cos(TURN)*y, np.cos(TURN)*x+np.sin(TURN)*y, z


def field(x, y, z, tail):
    def oval(cx,cy,cz,a,b,c):
        return (np.sqrt(((x-cx)/a)**2+((y-cy)/b)**2+((z-cz)/c)**2)-1)*min(a,b,c)

    # Leave a vault under the sternum for the returning carpus.
    core = oval(.64,0,.88,.94,.691,.583)
    core = np.maximum(core,.596-.56*smooth(.28,.92,x)-z)
    core = join(core,oval(.095,0,.963,.63,.57,.402),.17)
    core = join(core,oval(-.385,0,.876,.49,.442,.307),.12)
    core = join(core,oval(*FACE,.56,.69,.49),.085)
    u = np.sin(TURN)*(x-FACE[0])-np.cos(TURN)*y
    v = np.cos(TURN)*(x-FACE[0])+np.sin(TURN)*y
    t = np.clip((z-FACE[2]-.215)/.51,0,1)
    ear = np.sqrt(((abs(u)-.436-.133*t)/.235)**2+((v-.065+.059*t)/.145)**2)
    ear = np.maximum((ear-(1-t)**.65)*.155,abs(z-FACE[2]-.47)-.255)
    core = join(core,ear,.043)
    # Hindquarters: the thigh, folded hock and little white sock meet
    # through the same surface, with a crease above the metatarsals.
    for side in (-1,1):
        thigh = oval(.981,.413*side,.653,.55,.382,.55)
        calf = oval(1.061,.425*side,.322,.315,.236,.251)
        foot = oval(.88,.39*side,.15,.244,.168,.155)
        core = join(core,join(join(thigh,calf,.094),foot,.047),.103)
        axilla = np.hypot(x-.04,y-side*.337)-.18
        core = join(core,np.maximum(axilla,abs(z-.623)-.235),.118)
    curl = 10.
    for i,(a,b) in enumerate(zip(tail,tail[1:])):
        d = b-a
        t = np.clip(((x-a[0])*d[0]+(y-a[1])*d[1]+(z-a[2])*d[2])/np.dot(d,d),0,1)
        distance = np.sqrt((x-a[0]-t*d[0])**2+(y-a[1]-t*d[1])**2+(z-a[2]-t*d[2])**2)
        curl = np.minimum(curl,distance-.218-.048*(i+t)/8)
    return join(core,curl,.058)


def nets(tail):
    """Dual quads: one vertex per crossed cell; one face per sign-changing edge."""
    step = 1/32
    origin = np.array([-54,-46,-3])*step
    grid = np.ogrid[-54:61,-46:30,-3:52]
    values = field(*(a*step for a in grid),tail)
    # Band-limit the sharp pinna roots before selecting dual cells.
    raw = values.copy()
    for i in range(3):
        for axis in range(3):
            values = .5*values+.25*(np.roll(values,1,axis)+np.roll(values,-1,axis))
    values = raw+(values-raw)*smooth(.87,.94,grid[2]*step)
    offsets = np.eye(3,dtype=int)
    acc = np.zeros(values.shape+(3,))
    count = np.zeros(values.shape,dtype=int)
    faces = []
    for i,d in enumerate(offsets):
        other = np.roll(values,-1,axis=i)
        q = np.argwhere((values<0) != (other<0))
        a,b = values[tuple(q.T)],other[tuple(q.T)]
        pos = q+(a/(a-b))[:,None]*d
        j,k = offsets[(i+1)%3],offsets[(i+2)%3]
        cells = np.stack([q,q-j,q-j-k,q-k],axis=1)
        for cell in cells.transpose(1,0,2):
            acc[tuple(cell.T)] += pos
            count[tuple(cell.T)] += 1
        cells[a>0] = cells[a>0,::-1]
        faces.append(np.ravel_multi_index(cells.transpose(2,0,1),values.shape))
    alive = count>0
    ids = np.cumsum(alive)-1
    p = origin+step*acc[alive]/count[alive,None]
    f = ids[np.concatenate(faces)]
    # Open two clean tube ends. Keep the shoulder edge order for the sleeve.
    x,y,z = p[f].mean(axis=1).T
    cut = (np.hypot(x-.04,abs(y)-.337)<.219)&(z<.511)
    boundary = np.intersect1d(f[cut],f[~cut])
    used,f = np.unique(f[~cut],return_inverse=True)
    boundary = np.searchsorted(used,boundary)
    p,f = p[used],f.reshape(-1,4)
    edges = np.stack([f.ravel(),np.roll(f,1,axis=1).ravel()])
    a,b = np.concatenate([edges,edges[::-1]],axis=1)
    for _ in range(5):
        avg = np.column_stack([np.bincount(a,c)/np.bincount(a) for c in p[b].T])
        p += .57*(avg-p)
    p[:,2] = np.maximum(0,p[:,2])
    return p,f,boundary


def body_weights(p,tail):
    x,y,z = p.T
    h = smooth(.025,-.79,x)
    neck = .24*(1-h)*smooth(.17,-.438,x)
    center = 1-h-neck
    back = center*smooth(.09,.91,x)
    lumbar = smooth(.55,1.15,x)
    w = {"Head":h, "Neck":neck, "Chest":center-back,
         "Spine_02":back*(1-lumbar),"Spine_01":back*lumbar*(1-lumbar),"Pelvis":back*lumbar**2}
    region = (h>.52).astype(int)

    def overlay(amount, parts):
        for name in w:
            w[name] *= 1-amount
        for name,value in parts.items():
            w[name] = amount*value

    for side,s in [(-1,".L"),(1,".R")]:
        shoulder = smooth(.02,.31,side*y)*smooth(-.395,-.12,x)*smooth(.53,.21,x)*smooth(1.25,.54,z)
        overlay(.54*shoulder,{"Scapula"+s:np.ones(len(p))})
        leg = smooth(.41,.74,x)*smooth(1.28,.58,z)*smooth(.0,.295,side*y)
        heel = smooth(.225,.425,z)
        t = smooth(.796,1.04,x)
        ankle = smooth(1.0,1.18,x)
        upper = smooth(.27,.68,z)*heel
        overlay(leg,{"Hip"+s:upper,"Knee"+s:heel-upper,
                     "Hock"+s:(1-heel)*ankle,"Foot"+s:(1-heel)*(1-ankle)*t,
                     "HindToe"+s:(1-heel)*(1-ankle)*(1-t)})
        region[leg>.43] = 4 if side<0 else 5
    dist = np.linalg.norm(p[:,None]-(tail[1:]+tail[:-1])/2,axis=2)
    band = np.exp(-.5*(dist/.148)**2)
    band /= band.sum(axis=1,keepdims=True)
    tip = smooth(.48,.29,dist.min(axis=1))*smooth(.04,.55,-y+.7*(x-1.18))
    tip = np.maximum(tip,smooth(-.79,-.984,y))
    overlay(tip,{f"Tail_{i+1:02d}":v for i,v in enumerate(band.T)})
    region[tip>.43] = 6
    return w,region


def unit(v):
    return v/np.maximum(1e-8,np.linalg.norm(v,axis=-1,keepdims=True))


def sleeve(root, elbow, wrist, palm, digit, tip, theta):
    """Loft the exposed limb. Spread bend across both sides of the inner elbow."""
    t = np.linspace(0,1,18)[1:,None]
    along = unit(tip-digit)
    end = unit(.68*unit(wrist-elbow)+.32*unit(palm-wrist))
    # Loft separate anterior and posterior profiles. A circular sweep around
    # the 48-degree flexion would invert the inside edge of the elbow.
    normal = unit(np.cross(end,[0,1,0]))
    outer = []
    for sign in [1,-1]:
        a = root+np.array([.18*sign,0,0])
        e = wrist+.129*sign*normal
        b = elbow+np.array([.249 if sign>0 else -.205,0,.022 if sign>0 else .183])
        b[2] = min(b[2],root[2]-.087)
        c = elbow+np.array([.01 if sign>0 else -.25,0,-.24 if sign>0 else .136])
        q = e-.22*end
        outer.append((1-t)**4*a+4*t*(1-t)**3*b+6*t*t*(1-t)**2*c+4*t**3*(1-t)*q+t**4*e)
    centers = (outer[0]+outer[1])/2
    depth = (outer[0]-outer[1])/2
    width = .18-.052*smooth(0,.94,t)
    u = np.linspace(0,1,10)[1:,None]
    palm_end = digit-.048*along
    mid = (1-u)**2*wrist+2*(1-u)*u*palm+u*u*palm_end
    centers = np.vstack([centers,mid])
    normals = unit((1-u)*end+u*along)
    width = np.vstack([width,.128+.088*smooth(.01,1,u)])
    height = .129+.038*smooth(.01,1,u)
    phi = np.linspace(0,np.pi/2,14)[:-1,None]
    centers = np.vstack([centers,digit+.211*np.sin(phi)*along])
    normals = np.vstack([normals,np.tile(along,(len(phi),1))])
    width = np.vstack([width,.222*np.cos(phi)])
    height = np.vstack([height,.17*np.cos(phi)])
    # The medial/lateral tangent turns with the digits, including on descent.
    lateral = unit(np.array([along[1],-along[0],0]))
    mix = smooth(0,9,np.arange(len(normals)))[:,None]
    v = unit((1-mix)*np.array([0,1,0])+mix*lateral)
    h = unit(np.cross(normals,v))
    v = np.cross(h,normals)
    depth = np.vstack([depth,height*h])
    v = np.vstack([np.tile([0.,1.,0.],(len(t),1)),v])
    loops = (centers[:,None,:]+depth[:,None,:]*np.cos(theta)[None,:,None]
             +(width*v)[:,None,:]*np.sin(theta)[None,:,None])
    return loops,digit+.211*along


def build(bones):
    tail = np.array([bones[f"Tail_{i:02d}"][0] for i in range(1,9)]+[bones["Tail_08"][1]])
    p,quads,boundary = nets(tail)
    w,region = body_weights(p,tail)
    faces = quads.tolist()
    arms = {}
    for side,s in [(-1,".L"),(1,".R")]:
        rim = boundary[side*p[boundary,1]>0]
        center = np.array([.04,side*.337,.512])
        angle = np.arctan2(p[rim,1]-center[1],p[rim,0]-center[0])
        rim = rim[angle.argsort()]
        n = len(rim)
        theta = np.arange(n)*2*np.pi/n+np.mean(np.sort(angle)-np.arange(n)*2*np.pi/n)
        assert np.max(abs(np.sort(angle)-theta)) < .19
        p[rim] = center+.18*np.stack([np.cos(theta),np.sin(theta),np.zeros(n)],axis=1)
        ids = ["Forearm"+s,"Wrist"+s,"Metacarpus"+s,"Toe"+s]
        loops,cap = sleeve(center,*(bones[k][0] for k in ids),bones[ids[-1]][1],theta)
        rings = np.arange(loops.size//3).reshape(-1,n)+len(p)
        for row,prev in zip(rings,[rim,*rings[:-1]]):
            faces.extend(np.stack([prev,row,np.roll(row,-1),np.roll(prev,-1)],axis=1).tolist())
        end = rings.max()+1
        faces.extend([[int(a),int(end),int(b)] for a,b in zip(row,np.roll(row,-1))])
        arms[s] = (rim,rings,end,theta)
        # Weight in longitudinal coordinates, never by Euclidean proximity.
        k = np.arange(len(rings))[:,None]
        fore = smooth(1,11,k)
        wrist = smooth(12,20,k)
        palm = smooth(16,24,k)
        digit = smooth(21,31,k)
        parts = {"UpperArm"+s:1-fore, ids[0]:fore-wrist,ids[1]:wrist-palm,
                 ids[2]:palm-digit,ids[3]:digit}
        for key in parts:
            w[key] = np.zeros(len(p))
        blend = smooth(-2,6,k)
        for name in w:
            base = w[name][rim]
            sleeve_w = base*(1-blend)+blend*parts.get(name,0.)
            w[name] = np.r_[w[name],sleeve_w.ravel(),float(name==ids[-1])]
        p = np.vstack([p,loops.reshape(-1,3),cap])
        region = np.r_[region,np.full(loops.size//3+1,2 if side<0 else 3)]
    return p,faces,w,region,arms,tail
