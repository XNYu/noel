#ifndef NOEL_MAGIC_METAL
#define NOEL_MAGIC_METAL

// Finite, independently fading particles, as in the tsParticles firefly preset:
// https://github.com/tsparticles/presets/tree/main/presets/firefly
// Positions are sampled from elapsed time; rendering never advances their state.
float magicSequence(float index, float seed) {
    return fract((index + 1) * .61803398875f + seed * .754877666f);
}

float3 magicProject(float3 point, float angle) {
    point.z -= 510;
    point.xy = spin(point.xy,angle);
    float4 clip = project(point,eye,float2(341,512));
    return float3((1+clip.xy*float2(1,-1))*float2(341,512),clip.z);
}

float4 magicOver(float4 behind, float3 colour, float opacity) {
    float a = saturate(opacity);
    return float4(colour*a + behind.rgb*(1-a),a + behind.a*(1-a));
}

float magicHash(float x, float seed) {
    float3 p = fract(float3(x,seed,x+seed)*float3(.1031,.103,.0973));
    p += dot(p,p.yzx+33.33);
    return fract((p.x+p.y)*p.z);
}

// Smooth value noise changes direction without periodic resets or frame jitter.
// https://thebookofshaders.com/11/
float magicDrift(float time, float seed) {
    float t = fract(time);
    return 2*mix(magicHash(floor(time),seed),magicHash(floor(time)+1,seed),t*t*(3-2*t))-1;
}

float3 magicFireflyPosition(float index, float time, float seed) {
    float h = magicSequence(index,seed);
    float j = magicHash(index+17,seed), k = magicHash(index+43,seed);
    float height = 580+240*magicDrift(time*(.10+.07*j)+index*1.731,seed+.11)
                      +35*magicDrift(time*.47+index*3.12,seed+.73);
    float direction = magicHash(index+71,seed) > .3 ? 1.f : -1.f;
    float theta = 2*M_PI_F*h+direction*(.36+.32*k)*time
        +.55*magicDrift(time*(.27+.09*j)+index*4.17,seed+.3)
        +.15*magicDrift(time*.8+index*7.3,seed+.6);
    float radius = clamp(335-.31*(height-280)
        +18*magicDrift(time*.21+index*2.71,seed+.4),115.f,306.f);
    return float3(radius*sin(theta),-radius*cos(theta),height);
}

float4 magicEffect(float4 result, float2 st, float sceneDepth, float angle, float4 ambience) {
    float time = ambience.y;
    if (ambience.x == 2) {
        if (time <= 0 || time >= 12) return result;
        // The folded star's two centres are at (0, +/-34, 946) in sculpt.py.
        float facing = cos(angle);
        float3 centre = magicProject(float3(0,facing >= 0 ? -35.f : 35.f,946),angle);
        float2 d = st-centre.xy;
        if (any(abs(d)>150) || centre.z > sceneDepth+.0025) return result;
        float envelope = smoothstep(0.f,.45f,time)*(1-smoothstep(10.5f,12.f,time));
        envelope *= smoothstep(.08f,.35f,abs(facing));
        float beat = .5-.5*cos(time*(2*M_PI_F/2.4f));
        float pulse = beat*beat;
        float shimmer = .2+.8*pulse;
        float2 a = abs(d);
        float span = 116+22*pulse;
        float rays = max((1-smoothstep(1.4f,5.5f,a.x))*(1-smoothstep(9.f,span*.72,a.y)),
                         (1-smoothstep(1.4f,5.5f,a.y))*(1-smoothstep(9.f,span,a.x)));
        float2 diagonal = abs(float2(d.x+d.y,d.y-d.x)*.70710678);
        float smallRays = max((1-smoothstep(1.f,3.5f,diagonal.x))*(1-smoothstep(6.f,76.f,diagonal.y)),
                              (1-smoothstep(1.f,3.5f,diagonal.y))*(1-smoothstep(6.f,76.f,diagonal.x)));
        float halo = exp(-dot(d,d)/2100);
        float core = 1-smoothstep(3.f,9.f,length(d));
        float brightness = envelope*shimmer*(.85*core+.78*rays+.36*smallRays+.24*halo);
        return magicOver(result,float3(1,.94,.65),brightness);
    }

    if (ambience.x != 3 || time <= 0 || time >= 15) return result;
    if (st.x < 4 || st.x > 678 || st.y < 95 || st.y > 930) return result;
    float envelope = smoothstep(0.f,.55f,time)*(1-smoothstep(13.5f,15.f,time));
    for (uint i=0; i<24; i++) {
        float j = magicHash(float(i)+17,ambience.z), k = magicHash(float(i)+43,ambience.z);
        float3 p = magicFireflyPosition(float(i),time,ambience.z);
        float3 centre = magicProject(p,angle);
        float2 d = st-centre.xy;
        float radius = 18+8*k;
        float rr = dot(d,d);
        if (rr >= radius*radius || centre.z > sceneDepth+.002) continue;
        float light = envelope*(.82+.18*magicDrift(time*(.65+.35*j)+float(i)*2.3,ambience.z+.9));
        float halo = saturate(1-rr/(radius*radius));
        float core = 1-smoothstep(3.f,6.5f,sqrt(rr));
        float brightness = light*(.83*core+.26*halo*halo*halo);
        result = magicOver(result,mix(float3(1,.78,.28),float3(1,.97,.73),j),brightness);
    }
    return result;
}

#endif
