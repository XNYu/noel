"""Paint in rest space. No shell for the markings or toe pads."""
import numpy as np
import bpy

from SkinGeometry import FACE, TURN, face_space, smooth
from kitten import HEAD, POSE


def paint(mesh, p, region, arms, tail):
    x,y,z = p.T
    u,v,h = face_space(p)
    face = region==1
    base = np.ones_like(p)*[1.,.409,.084]

    def dye(mask, color):
        base[:] += np.asarray(mask)[:,None]*(color-base)

    cream = [1.,.851,.598]
    stripe = [.645,.158,.031]
    rose = [1.,.338,.279]
    dye(smooth(.57,.36,z+.085*np.cos(x*5))*(region==0),cream)
    for i in range(4):
        along = x-.045-i*.395+.26*(1.23-z)+.04*np.sin(6*y)
        dye(smooth(.115,.071,abs(along)+.125*(1.26-z)**2)*
            smooth(.676,.78,z)*(region==0),stripe)
    # White bib, tapered blaze, arc of three tabby marks and cheek blush.
    muzzle = -.077+.23*np.exp(-(u/.154)**2)+.039*np.sin(7*abs(u))
    dye(smooth(muzzle+.019,muzzle-.019,h)*face,cream)
    for i in (-1,0,1):
        s = h-.109-.051*abs(i)
        taper = abs(u-i*(.139+.212*s)+.1*s)-.058*smooth(0,.215,s)
        dye(smooth(.015,-.011,taper)*smooth(0,.03,s)*face,stripe)
    dye(.62*np.exp(-((abs(u)-.358)/.081)**2-((h+.085)/.04)**2)*face*(v<-.26),rose)
    for dz in (.03,.104):
        dye(smooth(.60,.493,abs(u)) * smooth(.407,.55,abs(u))
            *smooth(.052,.018,abs(h-dz+.18*(abs(u)-.52)))*face,stripe)
    t = np.clip((h-.215)/.51,0,1)
    delta = abs(abs(u)-.436-.133*t)
    ear = smooth(.354,.421,h)*smooth(.177,.124,delta+.118*t)*smooth(.045,-.032,v)*face
    dye(ear,rose)
    tufts = .47-.8*delta+.046*np.cos(83*u)
    dye(smooth(.357,.392,h)*smooth(tufts+.012,tufts-.012,h)
        *smooth(.026,-.039,v)*face,cream)
    # Arc distance avoids a seam at each tail bone.
    a,d = tail[:-1],np.diff(tail,axis=0)
    q = p[:,None]-a
    alpha = np.clip((q*d).sum(axis=2)/(d*d).sum(axis=1),0,1)
    j = np.linalg.norm(q-alpha[:,:,None]*d,axis=2).argmin(axis=1)
    length = np.linalg.norm(d,axis=1)
    arc = np.r_[0,length.cumsum()][j]+alpha[np.arange(len(p)),j]*length[j]
    dye(smooth(.09,.44,np.cos(16*arc-1))*(region==6),stripe)
    dye(smooth(1.356,1.402,arc)*(region==6),cream)
    dye(((region==4)|(region==5))*smooth(.284,.21,z),cream)
    for side in [-1,1]:
        foot = (region==(4 if side<0 else 5)) & (z<.06)
        dye(foot*smooth(1.1,.75,((x-.905)/.076)**2+((y-.39*side)/.09)**2),rose)
        for toe in (-1,0,1):
            dye(foot*smooth(1.3,.69,((x-.779)/.047)**2+((y-.39*side-.068*toe)/.03)**2),rose)
    for rim,rings,cap,angles in arms.values():
        k = np.arange(len(rings))[:,None]
        base[rings] += smooth(13,21,k)[:,:,None]*(cream-base[rings])
        base[cap] = cream
        xx = -p[rings,0]-.73684
        yy = p[rings,1]-p[rings,1].mean(axis=1,keepdims=True)
        pad = smooth(1.16,.78,((xx+.038)/.082)**2+(yy/.103)**2)
        for toe in (-1,0,1):
            pad += smooth(1.12,.68,((xx-.103+.02*abs(toe))/.046)**2+((yy-.093*toe)/.038)**2)
        base[rings] += (pad*(p[rings,2]<.091))[:,:,None]*(rose-base[rings])
        grooves = smooth(.023,.005,abs(abs(yy)-.063))*smooth(.151,.192,xx)
        base[rings] += .72*grooves[:,:,None]*([.397,.135,.05]-base[rings])

    colors = mesh.color_attributes.new(name="Marmalade",type="FLOAT_COLOR",domain="POINT")
    colors.data.foreach_set("color",np.column_stack([base,np.ones(len(p))]).astype('f').ravel())
    mat = bpy.data.materials["Tabby"].copy()
    mat.name = "Noel | tabby and milk"
    tree = mat.node_tree
    ramp = next(n for n in tree.nodes if n.type=="VALTORGB")
    ramp.color_ramp.interpolation = "EASE"
    for stop,tone in zip(ramp.color_ramp.elements,[.54,.67,.84,.96,1.07]):
        stop.color = (tone,tone,tone,1)
    color = tree.nodes.new("ShaderNodeVertexColor")
    color.layer_name = colors.name
    mix = tree.nodes.new("ShaderNodeMixRGB")
    mix.blend_type = "MULTIPLY"
    mix.inputs[0].default_value = 1
    emission = next(n for n in tree.nodes if n.type=="EMISSION")
    mix.location = (170,0)
    color.location = (-125,-340)
    emission.location.x = 417
    next(n for n in tree.nodes if n.type=="OUTPUT_MATERIAL").location.x = 661
    tree.links.new(color.outputs[0],mix.inputs[1])
    tree.links.new(ramp.outputs[0],mix.inputs[2])
    tree.links.new(mix.outputs[0],emission.inputs[0])
    mesh.materials.append(mat)


def expression(original):
    """Reproject the original eyelids, brows, mouth, whiskers and pink nose."""
    verts,faces,materials = [],[],[]
    for o in original:
        part = o.name.split(" / ")[-1].split(".")[0]
        if part not in ("closed eyelid","brow","smile","philtrum","whiskers","nose","nose outline"):
            continue
        start = len(verts)
        p = np.array([o.matrix_world @ q.co for q in o.data.vertices])
        u,v,z = ((p-np.array(HEAD)/100) @ np.array(POSE)).T
        # Map the yawed face back onto the actual ellipsoid, preserving
        # the relief of the nose and free ends of the whiskers.
        a = np.cos(TURN)*v+np.sin(TURN)*u*.56/.69
        b = np.sin(TURN)*v*.69/.56-np.cos(TURN)*u
        mapped = np.stack([a,b,z],axis=1)
        mapped *= .982 if part not in ("nose","nose outline") else .987
        verts.extend((mapped+FACE).tolist())
        for polygon in o.data.polygons:
            faces.append([start+i for i in polygon.vertices])
            materials.append(int(part=="nose"))
    mesh = bpy.data.meshes.new("Expression | original strokes")
    mesh.from_pydata(verts,[],faces)
    for name in ("Ink","Nose"):
        mesh.materials.append(bpy.data.materials[name])
    mesh.polygons.foreach_set("material_index",np.array(materials,dtype=np.int32))
    mesh.polygons.foreach_set("use_smooth",np.ones(len(faces),dtype=bool))
    return mesh
