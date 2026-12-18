"""Head-local, curved toon mouth and tongue plus soft tissue keys."""
import bpy
import numpy as np

from FaceBuild import AXES
from SkinAudit import coords, read
from SkinGeometry import FACE, face_space, smooth


def key(obj,name,points):
    if not obj.data.shape_keys:
        obj.shape_key_add(name="Basis")
    block = obj.shape_key_add(name="Cozy | "+name,from_mix=False)
    block.data.foreach_set("co",points.astype("f").ravel())
    block.slider_min = -1
    return block


def soft(body,smile):
    p = coords(body.data)
    x,y,z = p.T
    u,v,h = face_space(p)
    labels = read(body.data.attributes["region"].data,"value",1).ravel()
    mask = smooth(-.41,.18,x)*smooth(1.56,.79,x)*smooth(.47,1.2,z)*(labels<=1)
    keys = {"breath":key(body,"flank breath",p+mask[:,None]*np.c_[.009*x,.044*y,.041+0*y])}
    for sign,name in ((1,"ear"),(-1,"far")):
        ear = smooth(.23,.58,h)*smooth(.12,.37,sign*u)*smooth(-.2,.12,v)*smooth(-.25,-.72,x)
        keys[name] = key(body,name,p+ear[:,None]*np.array([.082,-sign*.066,-.067]))
    chin = smooth(-.19,-.4,h)*smooth(-.15,-.46,v)*smooth(.35,.13,abs(u))*(labels==1)
    keys["jaw"] = key(body,"jaw drop",p+chin[:,None]*[.017,0,-.085])
    detail = coords(smile.data)
    for i in [258,1164]:
        detail[i:i+144] -= .079*AXES[0]*np.sign((detail[i:i+144]-FACE)@AXES[0])[:,None]
        detail[i:i+144] += .12*AXES[1]
    keys["lip"] = key(smile,"relax smile",detail)
    sweep = coords(smile.data)
    for j in range(3):
        i = 1308+168*j
        w = np.repeat(np.linspace(0,1,24),7)
        sweep[i:i+168] += w[:,None]*[-.17,.04,.29]
    keys["whiskers"] = key(smile,"brush whiskers",sweep)
    return keys


def mouth(rig,body):
    # A curved ink aperture and tongue are part of the facial strokes,
    # not a hole cut through the closed containment surface.
    vertices,faces,colors = [],[],[]
    for part in range(3):
        base = len(vertices)
        for i in range(13):
            r = max(.001,i/12)
            for j in range(40):
                theta = 2*np.pi*j/40
                x,z = r*np.cos(theta),r*np.sin(theta)
                if part==0:
                    v = [.148*x*(1+.13*z),-.69-.031*z+.022*r*r,-.324+.112*z]
                elif part==1:
                    v = [.092*x,-.7+.009*r*r,-.381+.044*z]
                else:
                    v = [.074*x*(1+.14*z),-.71+.067*z+.014*r*r,-.332+.102*z]
                vertices.append(v)
                if i:
                    a = base+(i-1)*40
                    b,c = a+j,a+(j+1)%40
                    faces.append((b,b+40,c+40,c))
                    colors.append(part)
    mesh = bpy.data.meshes.new("Cozy | painted mouth")
    full = np.array(vertices)
    closed = full*.001+[0,-.51,-.24]
    mesh.from_pydata(closed@AXES+FACE,[],faces)
    obj = bpy.data.objects.new(mesh.name,mesh)
    body.users_collection[0].objects.link(obj)
    obj.parent = rig
    g = obj.vertex_groups.new(name="Head")
    g.add(list(range(len(full))),1,"REPLACE")
    obj.modifiers.new("Follow muzzle","ARMATURE").object = rig
    for name,color in [("Mulberry",(.104,.018,.029)),("Rose",(.72,.115,.151)),("Petal",(.96,.257,.296))]:
        mat = bpy.data.materials.new("Cozy | "+name)
        mat.diffuse_color = (*color,1)
        mat.use_nodes = True
        tree = mat.node_tree
        node = tree.nodes.new("ShaderNodeEmission")
        node.inputs[0].default_value = (*color,1)
        tree.links.new(node.outputs[0],tree.nodes.get("Material Output").inputs[0])
        mesh.materials.append(mat)
    mesh.polygons.foreach_set("material_index",np.array(colors,dtype=np.int32))
    keys = {}
    for name,sel in (("open",slice(None,1040)),("tongue",slice(1040,None))):
        pts = closed.copy()
        pts[sel] = full[sel]
        keys[name] = key(obj,name,pts@AXES+FACE)
    lick = closed.copy()
    lick[1040:] += (.5-(full[1040:,2]+.332)/.204)[:,None]*[.187,-.045,.079]
    keys["lick"] = key(obj,"tongue to near paw",lick@AXES+FACE)
    return keys
