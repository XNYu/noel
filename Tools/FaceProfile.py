"""Head-local silhouette slices and expression attachment on the delivered clip."""
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from FaceBuild import AXES, FACE, BODY, OUT
from SkinAudit import bvh, coords, read, triangles, world


def section(p,edges):
    a,b = p[edges].transpose(1,0,2)
    widths = []
    for h in np.arange(-.38,.201,.01):
        crosses = (a[:,2]<=h)!=(b[:,2]<=h)
        s,t = a[crosses],b[crosses]
        x = s[:,0]+(t[:,0]-s[:,0])*(h-s[:,2])/(t[:,2]-s[:,2])
        widths.append([round(float(h),3),float(np.ptp(x))])
    return dict(peakHeightAndWidth=max(widths,key=lambda r:r[1]),slices=widths)


def main():
    scene = bpy.context.scene
    body,detail,rig = [scene.objects[n] for n in (BODY,"Tabby | smile","Feline")]
    labels = read(body.data.attributes["region"].data,"value",1).ravel()
    edges = read(body.data.edges,"vertices",2)
    edges = edges[(labels[edges]==1).all(axis=1)]
    key = body.data.shape_keys.key_blocks["Kitten | facial planes"]
    assert key.value==1
    assert np.allclose(read(key.data,"co",3,np.float32)[labels!=1],coords(body.data)[labels!=1],
                       rtol=0,atol=0)
    dg = bpy.context.evaluated_depsgraph_get()
    result = dict(sha256=hashlib.sha256(Path(bpy.data.filepath).read_bytes()).hexdigest(),
                  samples=181,maxDeviation={},landmarks={})
    for f in range(1,182):
        scene.frame_set(f)
        arm = rig.evaluated_get(dg)
        bone = arm.pose.bones["Head"]
        inverse = (arm.matrix_world@bone.matrix@bone.bone.matrix_local.inverted()).inverted()
        def local(obj):
            return (world(coords(obj.data),inverse@obj.matrix_world)-FACE)@AXES.T
        skin = body.evaluated_get(dg)
        p = local(skin)
        q = local(detail.evaluated_get(dg))
        t = triangles(skin.data)
        tree = bvh(p,t[(labels[t]==1).all(axis=1)])
        if f==1:
            result["after"] = section(p,edges)
            key.value = 0
            bpy.context.view_layer.update()
            result["before"] = section(local(body.evaluated_get(dg)),edges)
            key.value = 1
            bpy.context.view_layer.update()
        if f in (1,49,75,101,146,181):
            def depth(u,h):
                return -tree.ray_cast((u,-2,h),(0,1,0))[0][1]
            result["landmarks"][f] = {k:depth(*point) for k,point in {
                "brow":(.26,.145),"orbit":(.26,.034),"bridge":(0,0),"nose":(0,-.132),
                "padLeft":(-.12,-.203),"padRight":(.12,-.203),"underNose":(0,-.203),
                "chin":(0,-.335)}.items()}
        def record(name,value):
            if value>result["maxDeviation"].get(name,[-1])[0]:
                result["maxDeviation"][name] = [float(value),f]
        def rings(start,count,n):
            return q[start:start+count*n].reshape(count,n,3).mean(axis=1)
        for start in (0,906):
            lip = rings(start+258,18,8)
            roots = np.array([rings(start+402+i*168,24,7)[0] for i in range(3)])
            separation = np.linalg.norm(roots[:,None]-lip,axis=2).min()
            result["minWhiskerLipBU"] = min(result.get("minWhiskerLipBU",1.),float(separation))
            record("smileJunction",np.linalg.norm(lip[0]-rings(1812,3,10)[-1]))
            for name,points in (("lid",rings(start,22,9)),("lip",lip),("whiskerRoot",roots)):
                record(name,max(tree.find_nearest(v)[3] for v in points))
        # Positive depth means the obsolete black outline is behind the skin.
        depth = min(v-tree.ray_cast((u,-2,h),(0,1,0))[0][1] for u,v,h in q[1842:1902])
        result["minInkRecessBU"] = min(result.get("minInkRecessBU",1.),float(depth))
    result["ok"] = (result["minInkRecessBU"]>0 and result["minWhiskerLipBU"]>.05
                    and result["after"]["peakHeightAndWidth"][1]<result["before"]["peakHeightAndWidth"][1]
                    and max(pair[0] for pair in result["maxDeviation"].values())<.02)
    (OUT/"profile.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print({k:v for k,v in result.items() if k not in ("before","after","landmarks")})
    print(result["before"]["peakHeightAndWidth"],result["after"]["peakHeightAndWidth"],
          result["landmarks"][1])
    assert result["ok"]


if __name__=="__main__":
    main()
