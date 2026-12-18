// Smoothstep and its height derivative, for transforming normals as well.
float2 dragRamp(float z, float low, float high) {
    float t = saturate((z-low)/(high-low));
    return float2(t*t*(3-2*t), 6*t*(1-t)/(high-low));
}

void poseDrag(thread float3 &p, thread float3 &n, float4 d) {
    float z = p.z + 510;
    if (z <= 250 || all(d == float4(0))) return;

    // Bend in screen axes *after* the turn. Share a continuous field across
    // the tree and its decorations so even the threads follow their anchors.
    float2 crown = dragRamp(z, 250, 925);
    float2 boughs = dragRamp(z, 300, 450) - dragRamp(z, 450, 875);
    p.xz += crown.x*d.xy + boughs.x*d.zw;
    float2 slope = crown.y*d.xy + boughs.y*d.zw;
    n.z = (n.z - slope.x*n.x)/(1 + slope.y); // inverse transpose
}
