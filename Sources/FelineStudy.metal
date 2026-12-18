#include <metal_stdlib>
using namespace metal;

float3 orient(float3 p, float degrees, float2 plane) {
    float t = degrees * (M_PI_F / 180.0f);
    float2 a = plane * (M_PI_F / 180.0f);
    float x = cos(t)*p.x + sin(t)*p.z, z = cos(t)*p.z - sin(t)*p.x;
    float y = cos(a.x)*p.y - sin(a.x)*z;
    return float3(cos(a.y)*x-sin(a.y)*y, sin(a.y)*x+cos(a.y)*y, sin(a.x)*p.y+cos(a.x)*z);
}

// One thread owns one complete sample. Parent indices precede their children.
kernel void catSkeleton(constant float4 *spec [[buffer(0)]], constant uint &count [[buffer(1)]],
                        device const float4 *local [[buffer(2)]], device float4 *out [[buffer(3)]],
                        uint frame [[thread_position_in_grid]]) {
    out += frame*count*2;
    local += frame*count*2;
    for (uint i = 0; i < count; ++i) {
        float4 axis = spec[2*i], limits = spec[2*i+1], key = local[2*i];
        int parent = int(axis.w);
        float4 base = parent < 0 ? float4(0) : out[2*parent];
        float2 mount = parent < 0 ? float2(0) : local[2*parent+1].xy;
        float3 head = base.xyz + orient(key.xyz,base.w,mount);
        float pitch = base.w + clamp(key.w,limits.x,limits.y);
        out[2*i] = float4(head,pitch);
        out[2*i+1] = float4(head+orient(axis.xyz,pitch,local[2*i+1].xy),pitch);
    }
}
