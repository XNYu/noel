"""Short feline muzzle, orbital planes and refitted strokes for the velvet kitten."""
from pathlib import Path
import sys

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from FaceRender import BODY, FRONT, OUT, ROOT, SIDE, VELVET
from RefinedShape import bell
from SkinAudit import bvh, coords, read, triangles
from SkinGeometry import FACE, face_space, smooth, unit


AXES = np.array([SIDE,-FRONT,[0.,0.,1.]])


def planes(p,head):
    u,v,h = face_space(p)
    x = abs(u)
    # Remove yaw-dependent skew of the old world-space ellipsoid before
    # modelling a paired muzzle in the anatomical head frame.
    front = smooth(-.115,-.416,v)
    dome = smooth(.31,.474,h)*smooth(.605,.276,x)
    socket = bell(x,.26,.166)*bell(h,.019,.102)
    brow = bell(x,.256,.199)*bell(h,.145,.095)
    arch = bell(x,.428,.212)*bell(h,.012,.182)
    stop = bell(h,.062,.097)*bell(x,0,.17)
    bridge = bell(u,0,.102)*bell(h,-.044,.145)
    leather = bell(u,0,.08)*bell(h,-.123,.052)
    pads = bell(u,.125,.107)*bell(h,-.204,.097)+bell(u,-.125,.107)*bell(h,-.204,.097)
    chin = bell(u,0,.242)*bell(h,-.355,.112)
    lower = smooth(.138,-.445,h)
    mask = head*smooth(.47,.038,v)
    # The widest section sits just below the orbit. Use a broad taper from
    # the temples to the jaw rather than a displacement band at cheek height.
    width = -u*(.054+.143*lower+.021*bell(h,.245,.24))*smooth(.557,.248,h)
    width += np.sign(u)*.015*bell(x,.459,.151)*bell(h,.316,.146)
    height = -.052*dome+.054*lower*smooth(-.45,-.084,v)-.011*bell(h,-.208,.10)*front
    height += .021*bell(x,.39,.151)*bell(h,.333,.107)
    depth = .137*u*front+.015*front*bell(h,.23,.22)
    depth += front*(.042*socket-.036*brow-.029*arch+.028*stop)
    depth -= front*(.065*bridge+.082*leather+.127*pads+.065*bell(h,-.208,.124)*bell(u,0,.227))
    depth -= .156*chin*smooth(-.105,-.36,v)
    depth += .011*front*bell(h,-.286,.042)*bell(u,0,.206)
    depth -= .032*bell(x,.465,.138)*bell(h,.383,.16)*smooth(.12,-.09,v)
    return (np.column_stack([width,depth,height])*mask[:,None])@AXES


def strokes(detail,tree):
    # Re-use the original tube topology and ink slots. Place every ring on
    # the new skin instead of offsetting a drawing on the old ellipsoid.
    q = np.empty((len(detail.vertices),3))
    def land(x,z):
        hit = tree.ray_cast((float(x),-1.8,float(z)),(0,1,0))[0]
        assert hit is not None,(x,z)
        return np.array(hit)

    def tube(start,steps,sides,centers,radius):
        tangent = unit(np.gradient(centers,axis=0))
        n = unit(np.cross(tangent,[0,-1.,0]))
        b = np.cross(tangent,n)
        phi = np.arange(sides)*2*np.pi/sides
        off = n[:,None]*np.cos(phi)[None,:,None]+b[:,None]*np.sin(phi)[None,:,None]
        rings = centers[:,None]+np.broadcast_to(radius,(steps,))[:,None,None]*off
        q[start:start+sides*steps] = rings.reshape(-1,3)

    def draw(start,steps,sides,x,z,radius,lift):
        line = np.array([land(a,h) for a,h in zip(x,z)])
        line[:,1] -= lift
        tube(start,steps,sides,line,radius)

    for sign,start in ((-1,0),(1,906)):
        t = np.linspace(0,1,22)
        arc = np.sin(np.pi*t)
        draw(start,22,9,sign*(.132+.258*t),.012+.043*arc+.014*t,
             .0023+.0143*arc**.61,.006)
        t = np.linspace(0,1,10)
        draw(start+198,10,6,sign*(.153+.043*t),.115+.061*t,
             .0053*np.sin(t*np.pi)+.0003,.007)
        t = np.linspace(0,1,18)
        draw(start+258,18,8,sign*.158*t,-.224-.038*np.sin(t*np.pi)+.010*t,
             .0086-.0041*t**5,.009)
        for i in range(3):
            t = np.linspace(0,1,24)
            a = land(sign*(.251+.012*i),-.187+.041*i)
            a[1] -= .004
            tip = [sign*(.779+.023*i),-.438,-.281+.101*i]
            w = t[:,None]
            line = ((1-w)**3*a+3*w*(1-w)**2*(a+[sign*.203,-.012,.097])
                    +3*w*w*(1-w)*[sign*.611,-.526,-.139+.086*i]+w**3*tip)
            tube(start+402+168*i,24,7,line,.0051-.0046*t)
    draw(1812,3,10,[0]*3,[-.166,-.195,-.225],.0068,.010)
    rim = np.array([[-.075,-.129],[-.048,-.104],[.048,-.104],
                    [.075,-.129],[0,-.181],[-.075,-.129]])
    boundary = np.array([land(a,h) for a,h in rim])
    # Recess the old six-point ink loop under the skin. It cannot follow
    # the curved bridge without cutting through the top of the nose.
    boundary[:,1] += .037
    tube(1842,6,10,boundary,.004)
    t = np.repeat(np.linspace(0,1,13),20)
    theta = np.tile(np.arange(20)*np.pi/10,13)
    x = .077*np.sin(t*np.pi)**.55*(.46+.79*t)*np.sin(theta)
    z = -.181+.077*t
    q[1902:] = np.array([land(a,h) for a,h in zip(x,z)])
    q[1902:,1] -= .005+.023*np.cos(theta)*np.sin(t*np.pi)
    detail.vertices.foreach_set("co",(q@AXES+FACE).astype('f').ravel())
    detail.update()


def comb(coat,body):
    # Recomb in material coordinates, then let the existing edge transport
    # carry these directions over the newly sculpted facial planes.
    p = coords(body)
    def field(name,dtype=np.float32):
        return read(coat.attributes[name].data,"value",1,dtype).reshape(-1,4)
    a,b,c = (field(n,np.int32)[:,0] for n in ("Anchor","Edge","Wing"))
    tags = read(body.attributes["region"].data,"value",1).ravel()
    f = field("Along")[:,:1]
    u,v,h = face_space(p[a]+f*(p[b]-p[a]))
    face = (tags[a]==1)&(v<-.16)&(h<.36)
    x = abs(u)
    pads = bell(x,.132,.135)*bell(h,-.186,.104)
    eye = bell(x,.259,.151)*bell(h,.035,.056)
    mask = np.maximum.reduce((eye,bell(u,0,.107)*bell(h,-.134,.074),
                              bell(x,.104,.127)*bell(h,-.249,.044)))
    scale = 1-.91*smooth(.06,.48,mask)*face
    scale *= 1-.63*smooth(.42,.13,x)*smooth(-.172,-.36,h)*face
    for name in ("Sweep","Loft","Breadth"):
        data = field(name)*scale[:,None]
        coat.attributes[name].data.foreach_set("value",data.astype('f').ravel())
    e,g = p[b]-p[a],p[c]-p[a]
    n = unit(np.cross(e,g))
    guide = np.column_stack([np.tanh(10*u)*(.88+.28*pads),.23+0*u,
                             -.41+.76*smooth(.044,.225,h)+.27*pads])@AXES
    area = np.linalg.norm(np.cross(e,g),axis=1)
    weight = .79*face*smooth(-.17,-.42,v)
    for name,project in (("Comb U",np.cross(guide,g)),("Comb V",np.cross(e,guide))):
        delta = (project*n).sum(axis=1)/area
        data = field(name)
        data += (delta[:,None]-data)*weight[:,None]
        coat.attributes[name].data.foreach_set("value",data.astype('f').ravel())
    coat.update()


def main():
    assert Path(bpy.data.filepath).resolve()==ROOT/"build/refined/Velvet.blend"
    scene = bpy.context.scene
    scene.frame_set(1)
    body = scene.objects[BODY]
    p = coords(body.data)
    labels = read(body.data.attributes["region"].data,"value",1).ravel()
    shift = planes(p,labels==1)
    # Round the cheek-to-neck transition without erasing the paired pads.
    edges = read(body.data.edges,"vertices",2)
    i,j = np.vstack((edges,edges[:,::-1])).T
    u,v,h = face_space(p)
    factor = (.17+.48*smooth(.234,.472,abs(u)))*(labels==1)*smooth(.52,.24,v)
    for _ in range(5):
        mean = np.column_stack([np.bincount(i,x)/np.bincount(i) for x in shift[j].T])
        shift += factor[:,None]*(mean-shift)
    key = body.shape_key_add(name="Kitten | facial planes",from_mix=False)
    key.data.foreach_set("co",(p+shift).astype('f').ravel())
    key.value = 1
    bpy.context.view_layer.update()
    mesh = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    t = triangles(mesh)
    head = bvh(np.array(face_space(coords(mesh))).T,t[(labels[t]==1).all(axis=1)])
    strokes(scene.objects["Tabby | smile"].data,head)
    comb(scene.objects[VELVET].data,body.data)
    body.active_shape_key_index = 0
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"Face.blend"),compress=True)


if __name__=="__main__":
    main()
