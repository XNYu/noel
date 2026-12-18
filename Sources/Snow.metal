struct SnowParticle {
    float4 position; // canvas x, y, scene depth, radius
    float4 style;    // alpha, settled, seed, reserved
};

float4 snowEffect(float4 result, float2 st, float sceneDepth, constant SnowParticle *particles, uint count) {
    for (uint i=0; i<count; ++i) {
        SnowParticle flake = particles[i];
        if (flake.style.x <= 0 || flake.position.z > sceneDepth+.0008) continue;
        if (flake.style.y > 0 && sceneDepth >= .999) continue;
        float2 delta = st-flake.position.xy;
        float radius = flake.position.w;
        if (abs(delta.x) > radius || abs(delta.y) > radius) continue;
        // A resting flake settles into a small cap on its supporting branch.
        delta.y /= mix(1.f,.58f,flake.style.y);
        float coverage = 1-smoothstep(radius*.52,radius,length(delta));
        float alpha = coverage*flake.style.x;
        float3 white = mix(float3(.91,.95,.94),float3(1,.985,.94),flake.style.z*.35);
        result = float4(white*alpha+result.rgb*(1-alpha),alpha+result.a*(1-alpha));
    }
    return result;
}
