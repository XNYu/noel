"""Reopen the rig in a new Blender process. Export only evaluated, checked poses."""
import json
from math import atan2, cos, degrees, radians, sin
from pathlib import Path

import bpy
import numpy as np


OUT = Path(__file__).resolve().parents[1] / "build/skeleton"
data = json.loads((OUT / "runtime.json").read_text())
frames, bones = data["frames"], data["bones"]
scene = bpy.context.scene
rig = scene.objects["Feline"]
index = {b["name"]: i for i, b in enumerate(bones)}
EPS = 1e-5
norm = np.linalg.norm
assert scene.frame_end == 181 and len(frames) == 721 and scene.render.fps*4 == data["fps"] == 120
assert len(rig.data.bones) == len(index) == len(bones)
assert len(bones) == 37
assert not bpy.data.materials
assert all(not m.polygons and not m.shape_keys for m in bpy.data.meshes)
for box in data["stage"]["boxes"]:
    obj = scene.objects["Gift %d %s" % (box["id"],box["part"])]
    assert not obj.animation_data and not obj.parent and not obj.constraints
    assert norm(np.array(obj.location)-box["center"]) < EPS
    assert abs(obj.rotation_euler.z-box["angle"]) < EPS
    assert norm(np.ptp([v.co[:] for v in obj.data.vertices],axis=0)-box["size"]) < EPS
assert len(rig.animation_data.drivers) == 6
for i, b in enumerate(bones):
    pb = rig.pose.bones[b["name"]]
    rest = np.array([pb.bone.head_local,pb.bone.tail_local])
    assert norm(rest-data["rest"]["points"][i]) < EPS
    assert (index[pb.parent.name] if pb.parent else -1) == b["parent"]
    assert not pb.ik_stretch and all(pb.lock_scale) and pb.bone.inherit_scale == "NONE"
    c, = pb.constraints
    assert c.type == "LIMIT_ROTATION" and c.owner_space == "LOCAL" and not c.mute
    assert c.use_limit_x and c.use_limit_y and c.use_limit_z
    for limit, val in (("lower", c.min_z), ("upper", c.max_z)):
        assert abs(radians(b[limit]-data["rest"]["angles"][i])-val) < EPS


def capsule_gap(a, b, radius, head, axes):
    # In unit-skull space the minimum lies on the projected line segment.
    # Map back using the smallest semi-axis for a conservative lower bound.
    p, d = (a-head)/axes, (b-a)/axes
    t = np.clip(-np.dot(p, d)/np.dot(d, d), 0, 1)
    return (norm(p+t*d)-1)*min(axes)-radius


def separation(c, r, h, axes):
    # Positive separation along any one axis proves two ellipsoids disjoint.
    n = (c-h)/(r+axes)**2
    n /= norm(n)
    return np.dot(c-h, n) - norm(r*n) - norm(axes*n)


def plane_pitch(delta, plane):
    bank, yaw = map(radians,plane)
    x, y, z = delta
    forward = -cos(yaw)*x-sin(yaw)*y
    lateral = -sin(yaw)*x+cos(yaw)*y
    assert abs(lateral*cos(bank)+z*sin(bank)) < EPS
    return degrees(atan2(z*cos(bank)-lateral*sin(bank),forward))


lengths, parity, slide_error, gap, elbows, planted, shoulder = [], [], [], [], [], [], []
positions = []
angles = []
dg = bpy.context.evaluated_depsgraph_get()
for f, frame in enumerate(frames):
    scene.frame_set(1+f//4,subframe=f%4/4)
    obj = rig.evaluated_get(dg)
    pb = obj.pose.bones
    points = np.array([[obj.matrix_world @ p for p in (pb[name].head, pb[name].tail)] for name in index])
    delta = points[:, 1]-points[:, 0]
    positions.append(points)
    parity.append(np.max(norm(points-np.asarray(frame["points"]), axis=2)))
    frame["points"] = points.tolist()
    volumes = {}
    for v in frame["volumes"]:
        matrix = scene.objects[v["name"]].evaluated_get(dg).matrix_world
        center, radii = np.array(matrix.translation), np.array(matrix.to_scale())
        assert norm(center-v["center"]) < EPS and norm(radii-v["radii"]) < EPS, (f, v["name"])
        v["center"] = center.tolist()
        volumes[v["name"]] = center, radii
        if v["name"] != "Paw.L":
            assert center[2]-radii[2] >= -EPS, (f, v["name"], "below floor")
        if v["name"] == "Chest":
            body = np.asarray(matrix.to_3x3())/radii
            assert abs(degrees(atan2(body[2,1],body[1,1]))-frame["planes"][index["Chest"]][0]) < .001
    head, skull = volumes["Head"]
    chest, ribs = volumes["Chest"]
    rump, hips = volumes["Rump"]
    assert norm((head-chest)/(skull+ribs)) < 1
    actual, pitch = [], []
    for i, b in enumerate(bones):
        a, z = points[i]
        name, parent = b["name"], b["parent"]
        lengths.append(abs(norm(z-a)/b["length"]-1))
        assert norm(np.asarray(pb[name].matrix.to_scale())-1) < EPS, (f,name,"scale")
        if name not in ("Forearm.L","Wrist.L","Metacarpus.L","Toe.L"):
            assert min(a[2],z[2]) >= b["radius"]-EPS, (f, name, "ground")
        if parent >= 0 and not name.startswith(("Scapula.", "Hip.", "Tail_01")):
            assert pb[name].bone.use_connect and norm(a-points[parent, 1]) < EPS, (f, name, "gap")
        if name.startswith("Tail_"):
            continue
        pitch.append(plane_pitch(delta[i],frame["planes"][i]))
        angle = pitch[i]-pitch[parent] if parent >= 0 else 0
        assert b["lower"]-.001 <= angle <= b["upper"]+.001, (f, name, angle)
        assert abs(angle-frame["angles"][i]) < .001, (f, name, "local rotation mismatch")
        actual.append(angle)
        if name.endswith((".L",".R")):
            gap.append(capsule_gap(a,z,b["radius"],head,skull))
    angles.append(actual)
    for side in (".L",".R"):
        mount, socket = points[index["Scapula"+side]]
        local = body.T @ (mount-chest)
        x, y, _ = local
        lo, hi = data["slide"]
        assert lo-EPS <= x <= hi+EPS and abs(y-frames[0]["offsets"][index["Scapula"+side]][1]) < EPS
        slide_error.append(abs(norm(local/ribs)-1))
        shoulder.append(norm((body.T @ (socket-chest))/ribs))
        assert norm((points[index["Hip"+side],0]-rump)/hips) < 1
        arm, fore = delta[index["UpperArm"+side]], delta[index["Forearm"+side]]
        normal = np.cross(arm,fore)
        assert normal[1] > .60*norm(normal), (f,side,"elbow")
        elbows.append(180-degrees(atan2(norm(normal),np.dot(arm,fore))))
        assert np.cross(delta[index["Hip"+side]],delta[index["Knee"+side]])[1] < 0
        for part in ("Paw","Foot"):
            c,r = volumes[part+side]
            gap.append(separation(c,r,head,skull))
            if part == "Foot" or side == ".R":
                assert abs(c[2]-r[2]) < EPS
    planted.append(points[[index[n+".R"] for n in ("Wrist","Metacarpus","Toe")]])

positions = np.array(positions)
drift = np.max(norm(np.array(planted)-planted[0],axis=-1))
step = np.max(abs(np.diff(angles,axis=0)))
assert max(parity)<EPS and max(lengths)<.01 and drift<EPS and step<3, (max(parity),drift,step)
assert max(slide_error)<EPS and min(shoulder)>.85 and max(shoulder)<1.10
assert min(gap)>0 and np.allclose(positions[0],positions[-1],atol=EPS,rtol=0)
assert all(c.driver.is_valid and c.driver.is_simple_expression for c in rig.animation_data.drivers)
assert frames[400]["declined"] and positions[400,index["Chest"],0,0] < positions[0,index["Chest"],0,0]
left = elbows[::2]
assert left[192] < left[0] < left[400] and left[580] < left[400]
report = {
    "frames":scene.frame_end, "samples":len(frames), "sampleHz":data["fps"],
    "bones":len(bones), "maxEndpointDifferenceBU":max(parity),
    "maxBoneLengthErrorPercent":100*max(lengths), "maxRibSurfaceResidual":max(slide_error),
    "socketNormalizedRadius":[min(shoulder),max(shoulder)], "minHeadClearanceBoundBU":min(gap),
    "elbowIncludedDegrees":[min(elbows),max(elbows)], "maxLocalStepDegrees":step,
    "leftElbowRestLiftReachReturn":[left[i] for i in [0,192,400,580,720]],
    "supportDriftBU":drift, "returnErrorBU":np.max(norm(positions[0]-positions[-1],axis=-1)),
}
summary = json.dumps(report, indent=2, default=float, allow_nan=False)
print(summary)
(OUT/"rig-checks.json").write_text(summary+"\n")
(OUT/"evaluated.json").write_text(json.dumps(data))
