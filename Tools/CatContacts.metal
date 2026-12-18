// Test-only probe for Tools/CatContactCheck.swift. It exposes the internal
// skinning helpers from Model.metal without adding test code to the shipped
// metallib. Built by `make turn-proof` into build/CatContacts.metallib.
#include "Model.metal"

kernel void contacts(constant Pose *poses [[buffer(0)]], device float4 *out [[buffer(1)]],
                     uint id [[thread_position_in_grid]]) {
    constant Pose &pose = poses[id];
    CatHead h = headPose(pose);
    float3 l = float3(-82,-177,233), r = float3(-11,-181,233), n = float3(0,0,1);
    poseCat(l,n,8,0,pose);
    poseCat(r,n,11,0,pose);
    float cheek = length(inHeadFrame(r,h)/float3(90,77,66));
    float gap = length((l-r)/float3(46,46,34));
    float arm = 999, tail = 999, boneError = 0, radiusError = 0;
    for (uint j=0; j<4; ++j) {
        Leg leg = legPose(j,pose,h);
        boneError = max(boneError,abs(length(leg.root-leg.elbow)-catRoots[j].w));
        boneError = max(boneError,abs(length(leg.paw-leg.elbow)-catFeet[j].w));
        // The opposing carpal rings must meet even in a blended pose.
        if (j < 2) {
            for (int k=0; k<8; ++k) {
                float a = k*M_PI_F/4;
                float3 radial = float3(cos(a),sin(a),0);
                float3 end = float3(40,-100,270)+10*radial;
                float3 start = catFeet[j].xyz+13*radial.xzy;
                skinLeg(end,n,leg,1);
                poseCat(start,n,j == 0 ? catLeftPaw : catRightPaw,0,pose);
                radiusError = max(radiusError,distance(start,end));
            }
        }
        float clearance = 999;
        float chin = 999;
        for (int i=0; i<=20; ++i) {
            float t = i*.05;
            float3 center = float3(40,-100,270), edge = center+float3(10,0,0);
            skinLeg(center,n,leg,t);
            skinLeg(edge,n,leg,t);
            float radius = length(edge-center);
            radiusError = max(radiusError,abs(length(n)-1));
            if (i == 10) radiusError = max(radiusError,abs(radius-21.37144));
            clearance = min(clearance,max(length(center.xy)-217,center.z-216)-radius);
            if (j == 0 && i >= 10) {
                float3 v = inHeadFrame(center,h);
                chin = min(chin,length(v/(float3(69,56,49)+radius)));
            }
        }
        out[7*id+3+j] = float4(leg.elbow,j == 0 ? chin : 0);
        arm = min(arm,clearance);
    }
    for (int i=0; i<=20; ++i) {
        float t = i*.05, u = 1-t;
        float3 p = u*u*u*float3(126,-100,261)+3*u*u*t*float3(172,-192,228)
          + 3*u*t*t*float3(48,-190,251)+t*t*t*float3(53,-243,169);
        poseCat(p,n,6,t,pose);
        tail = min(tail,max(length(p.xy)-217,p.z-216)-(24+5*sin(M_PI_F*t)+5*t));
    }
    out[7*id] = float4(l,max(length(l.xy)-240,l.z-233));
    out[7*id+1] = float4(r,cheek);
    out[7*id+2] = float4(gap,arm,tail,max(boneError,radiusError));
}
