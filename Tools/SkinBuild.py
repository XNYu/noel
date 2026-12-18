"""Append the accepted armature, then bind the kitten in a new scene copy."""
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from SkinGeometry import build, sleeve, smooth, unit
from SkinCoat import expression, paint


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/"build/skin"
scene = bpy.context.scene


def bind(rig, collection, mesh, name, weights):
    obj = bpy.data.objects.new(name,mesh)
    collection.objects.link(obj)
    obj.parent = rig
    mesh.polygons.foreach_set("use_smooth",np.ones(len(mesh.polygons),dtype=bool))
    for bone,column in weights.items():
        group = obj.vertex_groups.new(name=bone)
        full = np.where(column==1)[0].tolist()
        if full:
            group.add(full,1,"REPLACE")
        for i in np.where((column>0)&(column<1))[0]:
            group.add([int(i)],float(column[i]),"REPLACE")
    mod = obj.modifiers.new("Feline | preserve volume","ARMATURE")
    mod.object = rig
    mod.use_vertex_groups = mod.use_deform_preserve_volume = True
    mod.use_bone_envelopes = False
    return obj


def fairing(p,mesh,arms):
    edges = np.empty((len(mesh.edges),2),dtype=np.int32)
    mesh.edges.foreach_get("vertices",edges.ravel())
    i,j = np.vstack([edges,edges[:,::-1]]).T
    x,y,z = p.T
    mask = (smooth(-.85,-.52,x)*smooth(.875,.29,x)*smooth(1.25,.7,z)*smooth(.16,.41,z))
    for rim,rings,cap,theta in arms.values():
        mask[rings] = smooth(21,13,np.arange(len(rings)))[:,None]
        mask[cap] = 0
    ids = np.flatnonzero(mask>0)
    keep = mask[i]>0
    i,j = i[keep],j[keep]
    index = np.searchsorted(ids,i)
    degree = np.bincount(index)
    near = np.tile(ids[:,None],(1,degree.max()))
    order = index.argsort()
    slot = np.arange(len(i))-np.repeat(degree.cumsum()-degree,degree)
    near[index[order],slot] = j[order]
    lengths = np.linalg.norm(p[i]-p[j],axis=1)
    sternum = (x[i]<-.235)&(z[i]>.32)&(i<arms[".L"][1].min())
    along = unit(p[j]-p[i])

    def relax(q):
        for _ in range(11):
            q[ids] += .62*mask[ids,None]*(q[near].mean(axis=1)-q[ids])

    def limit_strain(q):
        # Project exceptional edges back toward a soft strain band, without
        # changing the sole or face landmarks. Both endpoints share the load.
        for _ in range(24):
            delta = q[j]-q[i]
            ratio = np.linalg.norm(delta,axis=1)/lengths
            bad = ((ratio<.46)&~sternum)|(ratio>1.59)
            a = ratio[bad]
            steps = delta[bad]*(1-np.clip(a,.46,1.59)/np.maximum(a,1e-6))[:,None]
            np.add.at(q,i[bad],.255*steps*mask[i[bad],None])
            # Near the chin a Euclidean lower bound buckles the compressed
            # fold. Keep material ordering along the original tangent instead.
            gap = (delta*along).sum(axis=1)-.36*lengths
            short = sternum&(gap<0)
            np.add.at(q,i[short],.31*gap[short,None]*along[short]*mask[i[short],None])

    return relax,limit_strain


def shoulders(p, posed, bones, arms):
    """Distribute the travel of the axillary loops over the ventral chest."""
    x,y,z = p.T
    target = posed.copy()
    for s,(rim,rings,cap,theta) in arms.items():
        sign = -1 if s==".L" else 1
        elbow,wrist,palm,digit = [np.array(bones[n+s].head) for n in ("Forearm","Wrist","Metacarpus","Toe")]
        shoulder = np.array(bones["UpperArm"+s].head)
        tip = np.array(bones["Toe"+s].tail)
        root = np.array([.49*elbow[0]+.51*shoulder[0]-.014+.123*smooth(.01,-.23,shoulder[0]),
                         .53*elbow[1]+.47*shoulder[1]-.009*sign,
                         .51+.38*(elbow[2]-.199)])
        # The two shoulders share the sternum; interpolate both motions
        # across the midline instead of leaving a stationary strip there.
        mask = (smooth(.80,.22,x)*smooth(-.874,-.084,x)*smooth(1.22,.54,z)*
                smooth(-.26,.26,y*sign)*smooth(.885,.518,y*sign)*smooth(.201,.47,z))
        collar = np.array([.04,sign*.337,.512])
        spread = smooth(.49,.72,z)*smooth(1.21,.85,z)*smooth(.08,.38,sign*y)
        target += mask[:,None]*(p-posed+root-collar)
        # Distribute head-to-axilla shortening over the length of the neck.
        slide = np.clip((x+.88)/.74,0,1)
        lifted = smooth(.0,-.19,shoulder[0])*smooth(.01,-.22,y)
        throat = smooth(-.91,-.723,x)*smooth(.09,-.14,x)*smooth(.94,.63,z)
        throat[arms[".L"][1].min():] = 0
        dx = (1-slide)*.135+slide*(root[0]-collar[0])
        target[:,0] += lifted*throat*(x+dx-target[:,0])
        target[:,1] += sign*.117*spread*smooth(-.56,-.16,x)*smooth(.77,.16,x)
        target[:,2] -= .045*mask*smooth(.53,.68,z)
        target[rim] = root+p[rim]-collar
        loops,target[cap] = sleeve(root,elbow,wrist,palm,digit,tip,theta)
        target[rings] = loops
    return target


def settle(q, bones):
    # Lower the bib into the gap while preserving the order of neighbouring
    # layers. The compression is released before the carpus passes the chin.
    x,y,z = q.T
    tuck = smooth(-.38,-.13,bones["Wrist.L"].head.x)
    width = smooth(-.748,-.367,x)*smooth(.151,-.125,x)*smooth(.595,.137,abs(y))
    fall = np.minimum(.20,np.maximum(0,z-.338)*.845)*smooth(.99,.615,z)
    q[:,2] -= width*fall*tuck
    # Let the ribcage settle between the planted forearms; preserve the
    # original hock and paw support patches.
    bib = smooth(-.29,.092,x)*smooth(.85,.39,x)*np.exp(-((y-.06)/.235)**2)
    q[:,2] -= bib*np.minimum(.27,np.maximum(0,z-.131)*.692)*smooth(.97,.61,z)


def correct(obj,rig,p,w,arms):
    # Invert the rotational part of Blender's dual quaternion at each vertex.
    # Only the *difference* from the weighted pose goes into corrective keys.
    mesh = obj.data
    graph = bpy.context.evaluated_depsgraph_get()
    frames = sorted(set(range(1,182,3))|{31,49,75,101,127,146,165})
    relax,limit_strain = fairing(p,mesh,arms)
    samples = []
    active = np.where((p[:,0]<.91)&(p[:,2]<1.26)&(p[:,0]>-.92))[0]
    active = np.union1d(active,np.concatenate([a[1].ravel() for a in arms.values()]))
    weights = np.array(list(w.values())).T[active]
    for f in frames:
        scene.frame_set(f)
        bones = rig.evaluated_get(graph).pose.bones
        rotation = np.array([(bones[n].matrix @ bones[n].bone.matrix_local.inverted()).to_quaternion()
                             for n in w])
        quat = unit(weights @ rotation)
        posed = np.empty_like(p,dtype='f')
        obj.evaluated_get(graph).data.vertices.foreach_get("co",posed.ravel())
        target = shoulders(p,posed,bones,arms)
        relax(target)
        settle(target,bones)
        limit_strain(target)
        diff = (target-posed)[active]
        axis = -quat[:,1:]
        spin = 2*np.cross(axis,diff)
        samples.append((diff+quat[:,:1]*spin+np.cross(axis,spin)).ravel())

    # Low-rank corrective basis. A single native Armature still supplies
    # all rigid motion and all deformation away from the two armpits.
    a = np.array(samples)
    eigen, vectors = np.linalg.eigh(a@a.T)
    vectors = vectors[:,eigen>1e-5][:,::-1]
    weights = vectors/np.max(abs(vectors),axis=0)
    deltas = weights.T@a/(weights*weights).sum(axis=0)[:,None]
    print("Corrective modes",len(deltas),"residual",abs(a-weights@deltas).max())
    obj.shape_key_add(name="Basis")
    for j,delta in enumerate(deltas):
        shape = obj.shape_key_add(name="Sternum and fold | %02d"%(j+1),from_mix=False)
        q = p.copy()
        q[active] += delta.reshape(-1,3)
        shape.data.foreach_set("co",q.astype('f').ravel())
        shape.slider_min = -1.1
        shape.slider_max = 1.1
        for i,f in enumerate(frames):
            shape.value = float(weights[i,j])
            shape.keyframe_insert("value",frame=f)
    action = mesh.shape_keys.animation_data.action
    action.name = "Feline | fold compensation"
    for curve in action.layers[0].strips[0].channelbags[0].fcurves:
        for key in curve.keyframe_points:
            key.handle_left_type = key.handle_right_type = "AUTO_CLAMPED"
    scene.frame_set(1)


def contact(mat, distance, strength):
    """Shade the original surface using actual posed geometry, not shadow cards."""
    tree = mat.node_tree
    emit = next(n for n in tree.nodes if n.type=="EMISSION")
    source = emit.inputs["Color"].links[0].from_socket
    ao = tree.nodes.new("ShaderNodeAmbientOcclusion")
    ao.inputs["Distance"].default_value = distance
    ao.samples = 8
    ao.location = (emit.location.x-80,-330)
    mix = tree.nodes.new("ShaderNodeMixRGB")
    mix.blend_type = "MULTIPLY"
    mix.inputs[0].default_value = strength
    mix.location = emit.location.copy()
    emit.location.x += 235
    next(n for n in tree.nodes if n.type=="OUTPUT_MATERIAL").location.x += 235
    tree.links.new(source,mix.inputs[1])
    tree.links.new(ao.outputs["Color"],mix.inputs[2])
    tree.links.new(mix.outputs[0],emit.inputs["Color"])


def main():
    assert Path(bpy.data.filepath).resolve()==ROOT/"Art/Noel.blend"
    OUT.mkdir(exist_ok=True,parents=True)
    original = [obj for obj in scene.objects if obj.name.startswith("Kitten / ")]
    detail = expression(original)
    # Only unlink from the unsaved copy, never write back the production file.
    for obj in original+[scene.objects["Kitten Rig"]]:
        for owner in list(obj.users_collection):
            owner.objects.unlink(obj)
    with bpy.data.libraries.load(str(ROOT/"Art/Noel-Skeleton.blend"),link=False) as (_,dst):
        dst.objects = ["Feline"]
    rig, = dst.objects
    collection = bpy.data.collections.new("Noel | marmalade")
    scene.collection.children.link(collection)
    collection.objects.link(rig)
    rig.show_in_front = False
    rig.hide_render = True
    scene.frame_start,scene.frame_end,scene.render.fps = 1,181,30
    scene.frame_set(1)
    for bone in rig.data.bones:
        bone.use_deform = bone.name!="Root"
    bones = {b.name:np.array([b.head_local,b.tail_local]) for b in rig.data.bones}
    p,faces,w,region,arms,tail = build(bones)
    values = np.stack(list(w.values()))
    values[values<.002] = 0
    values /= values.sum(axis=0)
    w = dict(zip(w,values))
    mesh = bpy.data.meshes.new("Tabby | continuous coat")
    mesh.from_pydata(p.tolist(),[],faces)
    mesh.update()
    assert not mesh.validate()
    mesh.attributes.new("region","INT","POINT").data.foreach_set("value",region.astype(np.int32))
    paint(mesh,p,region,arms,tail)
    contact(mesh.materials[0],.217,.42)
    lid = scene.objects["Music box / lid"].data
    lid.materials[0] = lid.materials[0].copy()
    contact(lid.materials[0],.415,.88)
    body = bind(rig,collection,mesh,"Tabby | Skin",w)
    for s,(rim,rings,cap,theta) in arms.items():
        body["ring"+s] = [int(rings.min()),*rings.shape]
    bind(rig,collection,detail,"Tabby | smile",{"Head":np.ones(len(detail.vertices))})
    correct(body,rig,p,w,arms)
    scale, yaw, x, y = .78,.073,.52,1.65
    turn = Matrix.Rotation(yaw,4,"Z")
    rig.matrix_world = turn @ Matrix.Translation((-x,-y,2.16)) @ Matrix.Scale(scale,4)
    for f,label in [(1,"Rest"),(30,"Load"),(49,"Lift"),(75,"Clear"),(101,"Dip"),
                    (127,"Recover"),(146,"Fold"),(165,"Land"),(181,"Rest")]:
        scene.timeline_markers.new(label,frame=f)
    bpy.context.view_layer.objects.active = body
    body.select_set(True)
    scene.frame_set(1)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"Skin.blend"),compress=True)


if __name__=="__main__":
    main()
