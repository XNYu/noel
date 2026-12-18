// Radius, height, azimuth in Tools/sculpt.py ornaments() creation order.
constant float3 ornamentSites[8] = {
    float3(166,738,-.33), float3(166,738,3.61),
    float3(233,594,.555), float3(233,594,2.56),
    float3(288,434,-.48), float3(288,434,3.63),
    float3(220,610,-.56), float3(275,464,.58)
};

void poseOrnament(thread float3 &p, thread float3 &n, uint index, float radians) {
    if (index >= 8 || radians == 0) return;
    float3 site = ornamentSites[index];
    // In the site's frame +X is tangent to the tree, -Y points outward.
    // The hinge passes through the fixed thread's lower endpoint. For a
    // tilted bell this is Rx(-.39) * Ry(-.08) * (0,0,45) above the shell.
    float2 hinge = float2(-site.x, site.y);
    hinge += index < 6 ? float2(0,54) : spin(float2(0,45*cos(.08)), -.39);
    p.xy = spin(p.xy, -site.z);
    n.xy = spin(n.xy, -site.z);
    p.yz = hinge + spin(p.yz - hinge, radians);
    n.yz = spin(n.yz, radians);
    p.xy = spin(p.xy, site.z);
    n.xy = spin(n.xy, site.z);
}
