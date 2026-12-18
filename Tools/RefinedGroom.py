"""A stable, combed ribbon coat. Geometry Nodes rebuild each brush from skin edges."""
from pathlib import Path
import sys

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from RefinedShape import BODY, OUT, bell, rings_for
from SkinAudit import coords, read, triangles
from SkinGeometry import face_space, smooth, unit


VELVET = "Tabby | Velvet"


def flow(body, rig):
    """Comb once in material space. No random fields are sampled during playback."""
    mesh = body.data
    p = coords(mesh)
    x,y,z = p.T
    u,v,h = face_space(p)
    tags = read(mesh.attributes["region"].data,"value",1).ravel()
    colors = read(mesh.color_attributes["Marmalade"].data,"color",4,np.float32)[:,:3].copy()
    face = tags==1
    curl = tags==6
    ear = face & (h>.36) & (abs(u)>.32)
    cheek = face & (h<.055) & ((abs(u)>.34)|(h<-.24))
    bib = (x<.25)&(x>-.64)&(z<.91)&(tags==0)
    tangent = np.column_stack((1.+0*x,.43*y,-.31-.58*abs(y)))
    tangent[bib] = np.column_stack((.5+x*0,.47*y,-1+x*0))[bib]
    tangent[face] = np.column_stack((.29+.7*abs(y),1.6*y-.31,-.29-.57*(h<.025)))[face]
    tangent[ear] = np.column_stack((.2+0*x,.52*y,1+0*x))[ear]
    tangent[(tags==4)|(tags==5)] = [-.6,0,-.86]
    length = .046+.017*bell(z,.88,.34)
    length[face] = .036
    length[bib] = .083
    length[cheek] = .081
    length[ear] = .055
    # Reserve the original expression, pink ear, pads and sole contact patches.
    # Feather the transition around individual strokes, not a bald face mask.
    eyes = bell(abs(u),.268,.206)*bell(h,.022,.095)
    muzzle = bell(u,0,.193)*bell(h,-.159,.117)
    brow = bell(abs(u),.166,.065)*bell(h,.124,.106)
    ink = np.maximum.reduce((eyes,muzzle,brow))*smooth(-.18,-.36,v)*face
    length *= 1-.968*smooth(.08,.58,ink)
    blend = smooth(-.18,-.36,v)*face
    length *= 1-.39*blend
    blaze = .187-.76*abs(u)+.034*np.cos(13*u)
    white = smooth(blaze+.031,blaze-.057,h)*blend*smooth(.59,.35,abs(u))
    colors += white[:,None]*([1.,.804,.531]-colors)
    colors += (face*smooth(-.125,-.22,h)*smooth(.012,-.21,v))[:,None]*([1.,.821,.565]-colors)
    # Taper the old cheek spot into two brush marks running back to the ears.
    temple = face*smooth(.414,.486,abs(u))*smooth(.18,.02,v)*smooth(.213,.132,h)*smooth(-.10,-.026,h)
    colors += temple[:,None]*([1.,.421,.091]-colors)
    for height,start in ((.013,.408),(.102,.492)):
        width = smooth(start,.62,abs(u))
        stroke = bell(h,height+.25*(abs(u)-.45),.013+.039*width)
        colors += (stroke*temple*width)[:,None]*([.59,.158,.028]-colors)
    rouge = bell(abs(u),.373,.09)*bell(h,-.078,.044)*blend
    colors += .45*rouge[:,None]*([1.,.29,.17]-colors)
    length[ear & (v<-.01)] *= .46
    tail = np.array([rig.data.bones[f"Tail_{j:02d}"].head_local for j in range(1,9)]
                    +[rig.data.bones["Tail_08"].tail_local])
    distance = np.linalg.norm(p[curl,None]-(tail[1:]+tail[:-1])*.5,axis=2)
    tangent[curl] = np.exp(-(distance/.223)**2)@np.diff(tail,axis=0)
    length[curl] = .079
    for ids in rings_for(body).values():
        outline = p[ids]
        tangent[ids] = np.gradient(outline,axis=0)
        length[ids] = (.047-.029*smooth(11,27,np.arange(len(ids))))[:,None]
        length[ids.max()+1] = 0
    length *= smooth(.06,.166,z)
    length *= 1-.87*smooth(.35,.705,y)*smooth(.39,.72,z)
    length *= 1-.71*smooth(.9,1.31,z)*smooth(-.28,.36,y)
    # The original region mask cut off the flank stripes at the thigh.
    # Replace that hard boundary with a curved stripe and cream haunch.
    haunch = smooth(.41,.78,x)*smooth(.34,.59,z)*smooth(1.28,1.04,z)*(~curl)
    sweep = x+.24*(.96-z)+.096*np.sin(5*z)+.04*np.cos(y*8)
    band = smooth(.34,.74,np.cos(15.6*sweep+.32))*smooth(.57,.83,z)
    ginger = np.array([1.,.405,.076])+band[:,None]*[-.47,-.28,-.058]
    colors += haunch[:,None]*(ginger-colors)
    colors += (haunch*smooth(.79,.45,z))[:,None]*([1.,.786,.48]-colors)
    tabby = smooth(.38,.14,colors[:,1])*smooth(.20,.065,colors[:,2])
    colors *= (1-tabby[:,None]*[.245,.23,.16])*[1.,.943,.86]
    return unit(tangent),length,colors


def brushes(body,rig):
    rng = np.random.default_rng(241225)
    p = coords(body.data)
    normals = read(body.data.vertices,"normal",3,np.float32)
    t = triangles(body.data)
    edges = read(body.data.edges,"vertices",2)
    comb,length,colors = flow(body,rig)
    body.data.color_attributes["Marmalade"].data.foreach_set("color",
        np.column_stack((colors,np.ones(len(p)))).astype('f').ravel())
    # Roots interpolate true mesh edges, never the mutable diagonal of a quad.
    a,b,c = np.vstack((t,np.roll(t,1,axis=1),np.roll(t,2,axis=1))).T
    code = np.sort(edges,axis=1)@[len(p),1]
    real = np.isin(np.minimum(a,b)*len(p)+np.maximum(a,b),code)
    basis = np.column_stack((a,b,c))[real]
    a,b,c = basis.T
    cross = np.cross(p[b]-p[a],p[c]-p[a])
    mass = np.linalg.norm(cross,axis=1)*smooth(.003,.019,(length[a]+length[b])/2)
    count = 106000
    ids = basis[rng.choice(len(basis),count,p=mass/mass.sum())]
    a,b,c = ids.T
    fraction = rng.uniform(.02,.98,(count,1))
    def blend(v):
        return v[a]*(1-fraction)+v[b]*fraction
    root = blend(p)
    normal = unit(blend(normals))
    guide = unit(blend(comb))
    fine = rng.random(count)<.29
    wave = np.sin(root@[51.,34.,-12.])*np.cos(root@[16.,-27.,46.])
    scatter = rng.normal(0,.155,(count,1))
    guide = unit(guide+scatter*rng.normal(size=guide.shape)+.22*wave[:,None]*np.cross(normal,guide))
    e,f = p[b]-p[a],p[c]-p[a]
    n = unit(np.cross(e,f))
    guide = unit(guide-(guide*n).sum(axis=1,keepdims=True)*n)
    area = np.linalg.norm(np.cross(e,f),axis=1)
    s = (np.cross(guide,f)*n).sum(axis=1)/area
    t = (np.cross(e,guide)*n).sum(axis=1)/area
    span = blend(length[:,None]).ravel()*rng.uniform(.63,1.21,count)*(1+.14*wave)
    span[fine] *= 1.29
    loft = span*rng.uniform(.26,.55,count)
    width = rng.uniform(.0031,.0086,count)*np.minimum(1,span/.032)
    width[fine] *= .37
    base = blend(colors)
    contrast = .38+.62*smooth(.038,.074,span)
    base *= 1+contrast[:,None]*np.clip(rng.normal(0,.105,count)+wave*.055,-.32,.31)[:,None]
    # A pointed four-vertex brush, dark at the root and light at the tip.
    offsets = np.stack((span[:,None]*[0,.31,.31,1],width[:,None]*[0,-1,1,0],
                        loft[:,None]*[0,.61,.61,1]),axis=2)
    pigment = base[:,None,:]*(1+contrast[:,None,None]*np.array([-.22,-.054,-.035,.14])[None,:,None])
    pigment[:,3] += contrast[:,None]*[.031,.024,.014]
    q = root[:,None]+offsets[:,:,0:1]*guide[:,None]+offsets[:,:,1:2]*np.cross(normal,guide)[:,None]
    q += offsets[:,:,2:3]*normal[:,None]
    mesh = bpy.data.meshes.new("Velvet | tapered locks")
    quads = np.arange(count)[:,None]*4+[0,1,3,2]
    mesh.from_pydata(q.reshape(-1,3).tolist(),[],quads.tolist())
    mesh.update()
    for col,name in zip(ids.T,("Anchor","Edge","Wing")):
        mesh.attributes.new(name,"INT","POINT").data.foreach_set("value",np.repeat(col,4).astype('i'))
    for col,name in ((fraction.ravel(),"Along"),(s,"Comb U"),(t,"Comb V")):
        mesh.attributes.new(name,"FLOAT","POINT").data.foreach_set("value",np.repeat(col,4).astype('f'))
    for col,name in zip(offsets.transpose(2,0,1),("Sweep","Breadth","Loft")):
        mesh.attributes.new(name,"FLOAT","POINT").data.foreach_set("value",col.astype('f').ravel())
    rgba = np.column_stack((pigment.reshape(-1,3),np.ones(count*4)))
    mesh.color_attributes.new("Pigment","FLOAT_COLOR","POINT").data.foreach_set("color",rgba.astype('f').ravel())
    return mesh


def graph(tree):
    def make(kind,x,y,**params):
        n = tree.nodes.new(kind)
        n.location = (x*205,y*185)
        for name,value in params.items():
            setattr(n,name,value)
        return n

    def feed(node,slot,value):
        if isinstance(value,bpy.types.NodeSocket):
            tree.links.new(value,node.inputs[slot])
        else:
            node.inputs[slot].default_value = value
        return node

    def vec(op,x,y,a,b=None):
        node = make("ShaderNodeVectorMath",x,y,operation=op)
        feed(node,0,a)
        if b is not None:
            feed(node,3 if op=="SCALE" else 1,b)
        return node.outputs[1 if op=="DOT_PRODUCT" else 0]
    return make,feed,vec


def attach(lock,body):
    tree = bpy.data.node_groups.new("Velvet | edge transport","GeometryNodeTree")
    for direction in ("INPUT","OUTPUT"):
        tree.interface.new_socket(name="Geometry",in_out=direction,socket_type="NodeSocketGeometry")
    make,feed,vec = graph(tree)
    source = make("NodeGroupInput",6,5)
    end = make("NodeGroupOutput",12,5)
    obj = make("GeometryNodeObjectInfo",-4,5,transform_space="RELATIVE")
    feed(obj,"Object",body)
    def attr(name,x,y,kind="FLOAT"):
        node = make("GeometryNodeInputNamedAttribute",x,y,data_type=kind)
        return feed(node,0,name).outputs[0]
    indices = [attr(name,-4,-2*j,"INT") for j,name in enumerate(("Anchor","Edge","Wing"))]
    position = make("GeometryNodeInputPosition",-3,3).outputs[0]
    normal = make("GeometryNodeInputNormal",-3,-6).outputs[0]
    def sample(socket,idx,y):
        node = make("GeometryNodeSampleIndex",-2,y,data_type="FLOAT_VECTOR",domain="POINT")
        feed(node,0,obj.outputs["Geometry"])
        feed(node,1,socket)
        return feed(node,2,indices[idx]).outputs[0]
    a,b,c = [sample(position,i,5-2*i) for i in range(3)]
    n,m = [sample(normal,i,-2-2*i) for i in range(2)]
    alpha = attr("Along",0,4)
    e = vec("SUBTRACT",0,2,b,a)
    f = vec("SUBTRACT",0,0,c,a)
    root = vec("ADD",3,5,a,vec("SCALE",2,5,e,alpha))
    diff = vec("SUBTRACT",0,-3,m,n)
    up = vec("NORMALIZE",3,-3,vec("ADD",2,-3,n,vec("SCALE",1,-3,diff,alpha)))
    u = vec("SCALE",2,2,e,attr("Comb U",1,2))
    v = vec("SCALE",2,0,f,attr("Comb V",1,0))
    guide = vec("ADD",3,1,u,v)
    side = vec("NORMALIZE",5,1,vec("CROSS_PRODUCT",4,1,up,guide))
    along = vec("CROSS_PRODUCT",6,2,side,up)
    pos = root
    for i,(axis,name) in enumerate(((along,"Sweep"),(side,"Breadth"),(up,"Loft"))):
        disp = vec("SCALE",8,2-2*i,axis,attr(name,7,2-2*i))
        pos = vec("ADD",9,2-2*i,pos,disp)
    store = make("GeometryNodeStoreNamedAttribute",8,5,data_type="FLOAT_VECTOR",domain="POINT")
    feed(store,"Geometry",source.outputs[0])
    feed(store,"Name","Pelt Normal")
    feed(store,"Value",up)
    move = make("GeometryNodeSetPosition",10,5)
    feed(move,0,store.outputs[0])
    feed(move,"Position",pos)
    feed(end,0,move.outputs[0])
    lock.modifiers.new("Comb | follows Tabby","NODES").node_group = tree


def shade(mat,fiber):
    tree = mat.node_tree
    tree.nodes.clear()
    make,feed,vec = graph(tree)
    geo = make("ShaderNodeNewGeometry",-6,-2)
    if fiber:
        normal = make("ShaderNodeAttribute",-6,2,attribute_name="Pelt Normal")
        rot = make("ShaderNodeVectorTransform",-5,2,vector_type="NORMAL",
                   convert_from="OBJECT",convert_to="WORLD")
        up = vec("NORMALIZE",-4,2,feed(rot,0,normal.outputs["Vector"]).outputs[0])
    else:
        up = geo.outputs["Normal"]
    light = vec("DOT_PRODUCT",-3,2,up,(-.48,-.53,.697))
    ramp = make("ShaderNodeValToRGB",-2,3)
    feed(ramp,0,light)
    r = ramp.color_ramp
    r.elements[0].color = (.426,.306,.249,1)
    r.elements[1].color = (1.047,1.008,.96,1)
    r.elements.new(.50).color = (.865,.757,.669,1)
    r.interpolation = "EASE"
    paint = make("ShaderNodeVertexColor",-2,0,layer_name="Pigment" if fiber else "Marmalade")
    base = vec("MULTIPLY",0,2,ramp.outputs[0],paint.outputs[0])
    facing = vec("DOT_PRODUCT",-3,-2,up,geo.outputs["Incoming"])
    rim = make("ShaderNodeMath",-2,-2,operation="SUBTRACT",use_clamp=True)
    feed(rim,0,1.)
    feed(rim,1,facing)
    power = make("ShaderNodeMath",-1,-2,operation="POWER")
    feed(power,0,rim.outputs[0])
    feed(power,1,3.)
    sun = vec("DOT_PRODUCT",-2,-4,up,(.41,.42,.81))
    glow = make("ShaderNodeMath",0,-2,operation="MULTIPLY",use_clamp=True)
    feed(glow,0,power.outputs[0])
    feed(glow,1,sun)
    edge = vec("SCALE",1,-2,(.71,.442,.181),glow.outputs[0])
    final = vec("ADD",2,2,base,edge)
    if not fiber:
        ao = make("ShaderNodeAmbientOcclusion",2,0,samples=4)
        feed(ao,"Distance",.158)
        mix = make("ShaderNodeMixRGB",3,2,blend_type="MULTIPLY")
        feed(mix,0,.38)
        feed(mix,1,final)
        feed(mix,2,ao.outputs[0])
        final = mix.outputs[0]
    emission = make("ShaderNodeEmission",4,2)
    feed(emission,0,final)
    feed(make("ShaderNodeOutputMaterial",5,2),0,emission.outputs[0])


def main():
    assert Path(bpy.data.filepath).resolve()==OUT/"Shape.blend"
    scene = bpy.context.scene
    scene.frame_set(1)
    body,rig = scene.objects[BODY],scene.objects["Feline"]
    mesh = brushes(body,rig)
    coat = bpy.data.objects.new(VELVET,mesh)
    body.users_collection[0].objects.link(coat)
    coat.parent = rig
    coat.visible_shadow = False
    attach(coat,body)
    mat = body.data.materials[0]
    fiber = mat.copy()
    fiber.name = "Velvet | warm guard hairs"
    mesh.materials.append(fiber)
    shade(mat,False)
    shade(fiber,True)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    q = coords(coat.evaluated_get(dg).data)
    print("Brushes", len(q)//4, q.min(axis=0),q.max(axis=0))
    assert np.isfinite(q).all() and np.ptp(q[:,0])>3
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"Velvet.blend"),compress=True)


if __name__=="__main__":
    main()
