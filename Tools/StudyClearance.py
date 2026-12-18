"""Motion and stage regressions on evaluated Blender samples, in study BU."""
import json
from pathlib import Path

import numpy as np
from scipy.spatial import ConvexHull


OUT = Path(__file__).resolve().parents[1] / "build/skeleton"
data = json.loads((OUT / "evaluated.json").read_text())
poses = data["frames"]
names = {b["name"]: i for i, b in enumerate(data["bones"])}
points = np.asarray([f["points"] for f in poses])
stage = data["stage"]
volumes = [{v["name"]: v for v in f["volumes"]} for f in poses]
time = 1+np.arange(len(poses))/4
norm = np.linalg.norm


def joint(name, tip=0):
    return points[:, names[name], tip]


def pitch(name):
    d = joint(name, 1)-joint(name)
    return np.rad2deg(np.arctan2(d[:, 2], np.linalg.norm(d[:, :2], axis=1)))


carpus, digit = joint("Wrist.L"), joint("Toe.L", 1)
wa, ma, ta = [pitch(n+".L") for n in ("Wrist", "Metacarpus", "Toe")]
chest = joint("Chest")
assert carpus[:, 2].min() < -.04 and digit[:, 2].min() < -.36, "no dip"
assert np.ptp(chest[:, 1]) > .045, "no transfer"
assert np.ptp(ta-2.5*wa) > 20, "wrist/toe lock"


def centers(name):
    return np.asarray([v[name]["center"] for v in volumes])


def radial(p):
    return norm(p[..., :2]-stage["center"], axis=-1)


def stage_gap(p, scale=1):
    """Distance to the solid of revolution in the meridian plane, including piping."""
    r, z = radial(p), p[..., 2]*scale
    profile = np.array(stage["profile"])
    profile[:, 1] *= scale
    inside = ((z <= 0) & (z >= profile[0, 1])
              & (r <= np.interp(z, profile[:, 1], profile[:, 0])))
    gap = np.hypot(np.maximum(0, r-profile[-1, 0]),z)
    for (x,y), (dx,dy) in zip(profile, np.diff(profile, axis=0)):
        t = np.clip(((r-x)*dx+(z-y)*dy)/(dx*dx+dy*dy), 0, 1)
        gap = np.minimum(gap,np.hypot(r-x-t*dx,z-y-t*dy))
    for x,y,tube in stage["rings"]:
        # Enclose a vertically stretched ring by its larger circular radius.
        gap = np.minimum(gap,np.hypot(r-x,z-y*scale)-tube*scale)
    return np.where(inside, -np.abs(gap), gap)/scale


def box_gap(p, box):
    c,s = np.cos(box["angle"]), np.sin(box["angle"])
    local = (p-box["center"]) @ [[c,-s,0],[s,c,0],[0,0,1]]
    excess = np.abs(local)-np.array(box["size"])/2
    return norm(np.maximum(0,excess),axis=-1)


def crossings(p):
    outside = radial(p) > stage["profile"][-1][0]
    edges = np.flatnonzero(np.diff(outside))
    assert len(edges) == 2 and not outside[0] and np.all(p[edges,2] > .1)
    return time[edges+1].tolist()


def head_gap(name):
    # Separating plane lower bound for the skull and horizontal paw pad.
    delta = centers(name)-centers("Head")
    a,b = (np.asarray(volumes[0][key]["radii"]) for key in (name,"Head"))
    axis = delta/(a+b)**2
    axis /= norm(axis,axis=1)[:,None]
    return np.min((delta*axis).sum(axis=1)-norm(a*axis,axis=1)-norm(b*axis,axis=1))


world = json.loads((OUT/"world.json").read_text())
assert len(world["boxes"]) == len(stage["boxes"]) == 12
c,s = np.cos(stage["yaw"]),np.sin(stage["yaw"])
for original, proxy in zip(world["boxes"],stage["boxes"]):
    assert (original["id"],original["part"]) == (proxy["id"],proxy["part"])
    mapped = np.array(original["center"]) @ [[c,s,0],[-s,c,0],[0,0,1]]
    mapped += [*stage["center"],-stage["top"]]
    assert norm(mapped-proxy["center"]) < 1e-5
    assert abs(original["angle"]+stage["yaw"]-proxy["angle"]) < 1e-5
    assert norm(np.subtract(original["size"],proxy["size"])) < 1e-5

gift_gap = {box["id"]: np.inf for box in stage["boxes"]}
rigid_gap = {}
for name in ("UpperArm.L", "Forearm.L", "Wrist.L", "Metacarpus.L", "Toe.L", "Paw.L"):
    if name == "Paw.L":
        p = centers(name)
        rx,ry,rz = volumes[0][name]["radii"]
        gap = stage_gap(p,rx/rz)-rz
        bound = max(rx,ry,rz)
    else:
        bone = data["bones"][names[name]]
        n = 96
        p = (joint(name)[:,None,:]+np.linspace(0,1,n+1)[None,:,None]
             *(joint(name,1)-joint(name))[:,None,:])
        bound = bone["radius"]+bone["length"]/(2*n)
        gap = (stage_gap(p)-bound).min(axis=1)
    assert gap.min() >= -1e-5, (name,"lip",gap.min(),time[gap.argmin()])
    rigid_gap[name] = gap[(time>=41)&(time<=154)].min() if name == "Paw.L" else gap.min()
    for box in stage["boxes"]:
        gift_gap[box["id"]] = min(gift_gap[box["id"]],box_gap(p,box).min()-bound)
assert min(gift_gap.values()) > 0 and min(rigid_gap.values()) > 0
target = next(b for b in stage["boxes"] if b["id"]==26 and b["part"]=="bow")
low = time == 101
assert box_gap(digit[low],target)[0] < .4 and box_gap(digit[low],target)[0] < box_gap(digit[0],target)
assert radial(carpus[carpus[:,2]<0]).min() > max(r+t for r,_,t in stage["rings"])
cross = {k: crossings(p) for k,p in (("wrist",carpus),("pad",centers("Paw.L")),("tip",digit))}
assert cross["tip"][0] < cross["wrist"][0] < time[carpus[:,2]<0][0]
assert time[carpus[:,2]<0][-1] < cross["wrist"][1] < cross["tip"][1]

# Explicit quasi-static load proxy, not a force simulation. The supporting
# triangle excludes the lifted paw and the additional belly contact.
weight = sum(centers(name)*w for name,w in
             (("Head",.2),("Chest",.2),("Belly",.35),("Rump",.25)))
support = np.array([centers(key)[0,:2] for key in ("Paw.R","Foot.L","Foot.R")])
hull = ConvexHull(support).equations
margin = -(weight[:,:2] @ hull[:,:2].T+hull[:,2]).max()
assert margin > 0 and abs(centers("Belly")[:,2]-volumes[0]["Belly"]["radii"][2]).max()<1e-5
loaded = 4*29
height = joint("UpperArm.L")[loaded,2]-joint("UpperArm.R")[loaded,2]
assert height > .05 and chest[loaded,1] > .05 and weight[loaded,1]-weight[0,1] > .02
assert np.max(norm(carpus[:loaded+1]-carpus[0],axis=1)) < 1e-5
assert np.max(norm(np.diff(points,n=2,axis=0),axis=-1)) < .003
assert norm(centers("Paw.L")[656]-centers("Paw.L")[655])*data["fps"] < .005
distal = np.stack([wa,ma,ta])
recovery = (time>=131)&(time<=158)
# Use the middle of each flat peak, not an arbitrary float32 minimum.
fold = np.array([np.median(time[recovery][a <= a.min()+.001]) for a in distal[:,recovery]])
assert np.all(np.diff(fold) >= 1.5), fold
assert np.max(abs(np.diff(distal,n=2,axis=1))) < .12
assert np.linalg.matrix_rank(distal-distal.mean(axis=1,keepdims=True),tol=1) == 3
head = {name: head_gap(name) for name in ("Paw.L","Paw.R")}
assert min(head.values()) > 0

report = json.loads((OUT/"rig-checks.json").read_text())
report.update(
    originalMusicBox=json.loads((OUT/"mesh-checks.json").read_text()),
    mapping=dict(yawRadians=stage["yaw"], center=stage["center"], topWorld=stage["top"]),
    proxyRimLowerBoundBU=rigid_gap, giftLowerBoundBU=gift_gap, headPadLowerBoundBU=head,
    rimCrossingFrames=cross, minWristZ=carpus[:,2].min(), minTipZ=digit[:,2].min(),
    minPadCenterZ=centers("Paw.L")[:,2].min(), frame30ChestShift=chest[loaded,1]-chest[0,1],
    frame30ShoulderDifference=height, frame30RollDegrees=poses[loaded]["planes"][names["Chest"]][0],
    frame30MassProxyShift=weight[loaded,1]-weight[0,1], supportTriangleProxyMargin=margin,
    wristBelowPlaneFrames=time[carpus[:,2]<0][[0,-1]].tolist(),
    wristPalmToeReturnFoldFrames=fold.tolist(), maxDistalSecondDiffDegrees=np.max(abs(np.diff(distal,n=2,axis=1))),
    landingSpeedBUPerSecond=norm(centers("Paw.L")[656]-centers("Paw.L")[655])*data["fps"],
    limits="Skeleton proxies only. Excludes tree, branches, skin and dynamic forces.")
summary = json.dumps(report,indent=2,allow_nan=False)+"\n"
(OUT/"checks.json").write_text(summary)
(OUT.parents[1]/"Preview/SkeletonChecks.json").write_text(summary)
print(summary)
