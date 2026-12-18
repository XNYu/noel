"""Free the old fused curl; keep the eight segments and a soft buried root."""
import bpy
from mathutils import Matrix, Vector
import numpy as np

from CozyBuild import animate
from CozyFace import key
from PawsMotion import FRAMES, bump, window
from SkinAudit import TOP, coords, read
from SkinGeometry import smooth, unit


NAMES = [f"Tail_{i:02d}" for i in range(1,9)]
TAIL = "Paws | brush"
PILE = "Paws | tail velvet"
SIDES = 32


def release(body,coat):
    # Remove the old tip's influence from the thigh before freeing its chain.
    tail = {body.vertex_groups[n].index for n in NAMES}
    pelvis = body.vertex_groups["Pelvis"]
    for v in body.data.vertices:
        share = sum(g.weight for g in v.groups if g.group in tail)
        if share:
            pelvis.add([v.index],share,"ADD")
    for name in NAMES:
        body.vertex_groups[name].remove(range(len(body.data.vertices)))
    mesh = body.data
    regions = read(mesh.attributes["region"].data,"value",1).ravel()
    p = coords(mesh)
    x,y,z = p.T
    blend = smooth(-.49,-.81,y)*smooth(-.04,.32,x)*smooth(1.28,.72,z)
    blend = np.maximum(blend,(regions==6).astype(float))
    blend[regions==2] = 0
    a,b = read(mesh.edges,"vertices",2).T
    i,j = np.r_[a,b],np.r_[b,a]
    deg = np.bincount(i)
    for _ in range(12):
        blend += .65*(np.bincount(i,blend[j])/deg-blend)
    blend[blend<.002] = 0
    # Recontour the now empty coat around the haunch with a monotone taper.
    q = p.copy()
    q[:,1] += np.maximum(-.69-y,0)*.40
    q[:,2] += .06*smooth(-.74,-1.19,y)*smooth(.9,.38,z)
    q[:,0] -= .11*smooth(1.23,1.70,x)
    q = p+(q-p)*blend[:,None]
    for _ in range(48):
        avg = np.stack([np.bincount(i,v[j])/deg for v in q.T],1)
        q += .62*blend[:,None]*(avg-q)
    block = key(body,"release",q)
    block.name,block.value = "Paws | rounded haunch",1
    regions[regions==6] = 4
    mesh.attributes["region"].data.foreach_set("value",regions)

    paint = mesh.color_attributes["Marmalade"].data
    rgb = read(paint,"color",4,np.float32)
    tint = smooth(.015,.76,blend)
    hue = np.tile([1.,.41,.083],(len(p),1))
    hue += (smooth(.34,.15,z)*smooth(-.9,-.43,y))[:,None]*([1,.81,.54]-hue)
    hue += (.64*smooth(.72,1.05,z)*smooth(.105,.046,abs(x-1.21+.16*y)))[:,None]*([.62,.16,.041]-hue)
    rgb[:,:3] += tint[:,None]*(hue-rgb[:,:3])
    paint.foreach_set("color",rgb.ravel())
    hair = coat.data.color_attributes["Pigment"].data
    colors = read(hair,"color",4,np.float32)
    root = read(coat.data.attributes["Anchor"].data,"value",1).ravel()
    target = hue[root]*np.tile([.8,.95,.95,1.12],len(root)//4)[:,None]
    colors[:,:3] += tint[root,None]*(target-colors[:,:3])
    hair.foreach_set("color",colors.ravel())
    # The same root density occupies a smaller area after relaxing the curl.
    trim = 1-.74*smooth(-.81,-1.1,y[root])
    for name in ("Sweep","Loft","Breadth"):
        data = coat.data.attributes[name].data
        data.foreach_set("value",(read(data,"value",1,np.float32).ravel()*trim).astype("f"))


def tracks(scene,rig):
    # Solve elevation from base height for a loose hook lying on the lid.
    bones = [rig.pose.bones[n] for n in NAMES]
    sizes = np.array([b.length for b in bones])*.625
    for b in bones:
        b.lock_rotation = (False,False,False)
        b.constraints[0].mute = True
    curves = [[] for _ in bones]
    release = window(142,183,231,276)
    late = window(154,196,246,291)
    wave = .88*bump(56,18)-.43*bump(77,17)+bump(203,17)-.44*bump(223,19)
    yaw = np.radians([5,20,40,59,56,22,-19,-64])
    fall = np.array([.25,.39,.61,.78,.8,.59,.32,.048])
    for k,f in enumerate(FRAMES):
        scene.frame_set(int(f))
        inv = rig.matrix_world.to_3x3().normalized().inverted()
        pivot = rig.matrix_world@bones[0].head
        az = yaw+np.radians((release[k]-late[k])*np.linspace(0,19,8)+wave[k]*np.array([0,0,0,0,0,1,4,9]))
        falloff = fall+np.array([0,0,0,0,0,.05,.12,.21])*(late[k]-release[k])
        height = pivot.z-TOP-.137-.025*max(0,release[k]-late[k])-.005*wave[k]
        slope = falloff*height/(sizes@falloff)
        if max(abs(slope))>.97:
            slope = np.clip(slope,-.97,.97)
        radii = np.sqrt(1-slope*slope)
        directions = np.c_[np.cos(az)*radii,np.sin(az)*radii,-slope]
        prior = Matrix.Identity(3)
        for i,(bone,vec) in enumerate(zip(bones,directions)):
            # Use a stable world horizon rather than accumulating pelvic spin.
            desired = inv@Vector(vec).to_track_quat("Y","Z").to_matrix()
            rest = bone.bone.matrix_local.to_3x3()
            rotation = rest.transposed()@prior.transposed()@desired
            values = curves[i]
            values.append(rotation.to_euler("XYZ",values[-1]) if values else rotation.to_euler())
            prior = desired@rest.transposed()
    for bone,track in zip(bones,curves):
        for axis,values in enumerate(np.array(track).T):
            animate(rig,bone.path_from_id("rotation_euler"),axis,FRAMES,values)
    scene.frame_set(1)


def sweep(scene,rig,body):
    bones = [rig.pose.bones[n] for n in NAMES]
    points = np.array([bones[0].head,*[b.tail for b in bones]])
    arc = np.r_[0,np.cumsum(np.linalg.norm(np.diff(points,axis=0),axis=1))]
    u = np.linspace(-.055,arc[-1]+.194,78)
    spans = (arc[1:]+arc[:-1])*.5
    weights = np.exp(-((u[:,None]-spans)/.188)**2)
    weights /= weights.sum(1,keepdims=True)
    centers = np.stack([np.interp(u,arc,x) for x in points.T],1)
    centers += np.maximum(0,u-arc[-1])[:,None]*unit(points[-1]-points[-2])
    centers += np.minimum(0,u)[:,None]*unit(points[1]-points[0])
    for _ in range(46):
        centers[1:-1] = .25*(centers[:-2]+centers[2:])+.5*centers[1:-1]
    tangent = unit(np.gradient(centers,axis=0))
    a = unit(np.cross(tangent,[0,0,1]))
    b = np.cross(tangent,a)
    theta = np.arange(SIDES)*2*np.pi/SIDES
    radius = .168+.04*smooth(.22,1.42,u)
    radius *= np.sqrt(1-(np.maximum(0,u-arc[-1])/.196)**2)
    section = np.cos(theta)[None,:,None]*a[:,None]+np.sin(theta)[None,:,None]*b[:,None]
    p = centers[:,None]+radius[:,None,None]*section
    # Invert the blended dual-quaternion skin transform once for each ring.
    for i in range(len(p)):
        quat = np.zeros(4)
        dual = np.zeros(4)
        for w,bone in zip(weights[i],bones):
            mat = bone.matrix@bone.bone.matrix_local.inverted()
            q = mat.to_quaternion()
            if np.dot(quat,q)<0:
                q.negate()
            quat += w*np.array(q)
            dual += .5*w*np.array(type(q)((0,*mat.translation))@q)
        mag = np.linalg.norm(quat)
        inverse = type(q)(quat/mag).conjugated()
        shift = np.array(type(q)(dual/mag)@inverse)[1:]*2
        p[i] = (p[i]-shift)@np.array(inverse.to_matrix()).T
    r = np.arange(p.size//3).reshape(len(p),SIDES)
    nxt = np.roll(r,-1,axis=1)
    faces = np.stack([r[:-1],nxt[:-1],nxt[1:],r[1:]],axis=2).reshape(-1,4).tolist()
    faces += [r[0,::-1].tolist(),r[-1].tolist()]
    mesh = bpy.data.meshes.new(TAIL)
    mesh.from_pydata(p.reshape(-1,3).tolist(),[],faces)
    mesh.update()
    mesh.polygons.foreach_set("use_smooth",np.ones(len(faces),bool))
    mesh.materials.append(body.data.materials[0])
    obj = bpy.data.objects.new(TAIL,mesh)
    body.users_collection[0].objects.link(obj)
    obj.parent = rig
    for i,name in enumerate(NAMES):
        group = obj.vertex_groups.new(name=name)
        for row,w in zip(r,weights[:,i]):
            if w>1e-7:
                group.add(row.tolist(),float(w),"REPLACE")
    skin = obj.modifiers.new("Caudal chain","ARMATURE")
    skin.object,skin.use_deform_preserve_volume = rig,True
    stripe = smooth(.42,.83,np.cos(u*14-1))
    tint = np.tile([1.,.408,.084],(len(p),1))
    tint += stripe[:,None]*([.596,.132,.027]-tint)
    tint += smooth(1.36,1.46,u)[:,None]*([1,.842,.61]-tint)
    rgba = np.repeat(np.c_[tint,np.ones(len(p))],SIDES,axis=0)
    mesh.color_attributes.new("Marmalade","FLOAT_COLOR","POINT").data.foreach_set("color",rgba.astype("f").ravel())
    return obj,rgba


def velvet(tail,coat,rgba):
    rng = np.random.default_rng(9843)
    count = 11400
    a = rng.integers(0,len(rgba)-SIDES,count)
    c = a+SIDES
    b = a//SIDES*SIDES+(a+1)%SIDES
    f = rng.random(count)
    mesh = bpy.data.meshes.new(PILE)
    mesh.from_pydata(np.zeros((4*count,3)).tolist(),[],(4*np.arange(count)[:,None]+[0,1,3,2]).tolist())
    mesh.update()
    for name,data in (("Anchor",a),("Edge",b),("Wing",c)):
        mesh.attributes.new(name,"INT","POINT").data.foreach_set("value",np.repeat(data,4).astype("i"))
    span = rng.uniform(.025,.066,count)[:,None]
    for name,data in (("Along",f),("Comb U",rng.normal(0,.19,count)),("Comb V",np.ones(count))):
        mesh.attributes.new(name,"FLOAT","POINT").data.foreach_set("value",np.repeat(data,4).astype("f"))
    for name,data in (("Sweep",span*[0,.31,.31,1]),("Breadth",span*[0,-.114,.114,0]),
                      ("Loft",span*[0,.25,.25,.42])):
        mesh.attributes.new(name,"FLOAT","POINT").data.foreach_set("value",data.astype("f").ravel())
    colors = np.repeat(rgba[a],4,axis=0)
    colors[:,:3] *= np.tile([.77,.96,.96,1.12],count)[:,None]
    mesh.color_attributes.new("Pigment","FLOAT_COLOR","POINT").data.foreach_set("color",colors.astype("f").ravel())
    mesh.materials.append(coat.data.materials[0])
    pile = bpy.data.objects.new(PILE,mesh)
    coat.users_collection[0].objects.link(pile)
    pile.parent = tail.parent
    group = coat.modifiers[0].node_group.copy()
    for node in group.nodes:
        if node.type=="OBJECT_INFO" and node.inputs[0].default_value:
            node.inputs[0].default_value = tail
    pile.modifiers.new("Tail grooming","NODES").node_group = group
