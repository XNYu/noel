#include <metal_stdlib>
using namespace metal;

// Material indices and five-stop sRGB palettes are exported by Tools/forms.py.
enum Paint { Pine, Spruce, Silk, Glass, Brass, Star, Walnut, Maple, Bulb, Ink,
             Cream, Tabby, Stripe, Ear, Nose, Ribbon, Key, Tail };
struct Vertex { float4 point; float4 normal; };
struct Surface {
    float4 clip [[position]];
    float3 world;
    float3 local;
    float3 normal;
    float detail;
    float2 uv;
    uint paint [[flat]];
    uint part [[flat]];
};
struct Pose {
    float4 turn;  // turntable, key, lights, coat
    float4 catA, catB;
    float4 balls, bells;
    float4 drag;
    float4 body, detail, gifts, stretch, groom, curl;
    float4 daily[8], swings[8], display, traveling;
    float4 follow, paws;
    float4 ears, tail[9];
    float4 playback; // current sample, outgoing sample, outgoing weight, reserved
    float4 ambience; // Effect kind, elapsed seconds, stable seed, reserved.
};
struct Pixel {
    float4 color [[color(0)]];
    uint part [[color(1)]];
};

constant float3 eye = float3(0, -.98953, .14433);
constant float3 sun = float3(-.516, -.562, .646);
// A low, camera-side softbox reaches the kitten under the last bough.
constant float3 kittenLight = float3(-.23, -.87, .436);

float2 spin(float2 v, float angle) {
    return v*cos(angle) + float2(-v.y,v.x)*sin(angle);
}

float4 project(float3 p, float3 axis, float2 halfSize) {
    float3 right = normalize(cross(float3(0,0,1), axis));
    float3 up = cross(axis, right);
    return float4(float2(dot(p,right),dot(p,up))/halfSize, .5-dot(p,axis)/1500, 1);
}

#include "PartIDs.metal"
#include "CatBind.metal"
#include "CatMotion.metal"
#include "OrnamentMotion.metal"
#include "DragMotion.metal"

#ifndef KEEPSAKE_SCALE
#define KEEPSAKE_SCALE 1.3f
#endif

void swayGift(thread float3 &point, thread float3 &normal, uint gift, constant Pose &pose) {
    float sway = pose.display.w + (gift == uint(pose.gifts.y) ? pose.detail.w : 0);
    if (sway == 0) return;
    float angle = sway * (gift < 3 ? .18 : -.18);
    float2 hinge = float2(packages[gift].x,62);
    point.xz = hinge + spin(point.xz-hinge,angle);
    normal.xz = spin(normal.xz,angle);
}

void hangDaily(thread Surface &s, constant Pose &pose, constant float4 *anchors) {
    bool threadPart = s.part >= dailyThreadsFirst;
    if (threadPart) s.part -= dailyThreadOffset;
    uint item = s.part - dailyItemsFirst;
    int slot = int(pose.daily[item / 4][item % 4]);
    float4 site = slot == -2 ? pose.traveling : (slot < 0 ? float4(0) : anchors[slot]);
    if (site.w <= 0) {
        s.world = float3(0,0,-2000);
        return;
    }
    float azimuth = atan2(site.x,-site.y);
    // Keepsakes hang larger than modelled so they read at desktop size. The
    // hook stays on the thread; keep in sync with BranchSites.keepsakeScale.
    float3 p = threadPart ? s.local : s.local * KEEPSAKE_SCALE;
    // Keep the twist continuous at the back seam, too.
    float twist = -.26 * azimuth * smoothstep(-.52f, .4f, cos(azimuth));
    p.xy = spin(p.xy,twist);
    s.normal.xy = spin(s.normal.xy,twist);
    p.z -= 20;
    p.y -= site.w * (threadPart ? saturate(-p.z/20) : 1);
    p.xz = spin(p.xz,pose.swings[item / 4][item % 4]);
    s.normal.xz = spin(s.normal.xz,pose.swings[item / 4][item % 4]);
    p.xy = spin(p.xy,azimuth);
    s.normal.xy = spin(s.normal.xy,azimuth);
    s.world = site.xyz + p;
}

Surface transform(Vertex v, constant Pose &pose, constant float4 *anchors) {
    float4 motion = pose.turn;
    Surface s;
    s.paint = uint(v.point.w) & 31;
    s.part = uint(v.point.w) >> 5;
    s.local = v.point.xyz;
    s.world = s.local;
    s.normal = v.normal.xyz;
    s.detail = v.normal.w;
    s.uv = 0;
    if ((s.part >= dailyItemsFirst && s.part <= dailyItemsLast && s.part != dailyFish) && s.paint == Ink) {
        // Unpack before interpolation to preserve both sides' original UVs.
        uint pair = uint(s.detail);
        s.uv = float2(pair & 4095u, pair >> 12) / 4095.f;
    }
    // A moving lid still belongs to the same depth-tested target as its box.
    bool lid = s.part >= giftLidsFirst && s.part <= giftLidsLast;
    if (lid) s.part -= giftLidOffset;
    if (pose.display.y > 0) {
        s.world = s.part == uint(pose.display.y) ? (s.local+float3(0,0,26))*7 + float3(0,0,510)
                                                 : float3(0,0,-2000);
    } else if (s.part >= dailyItemsFirst && s.part <= dailyThreadsLast) {
        hangDaily(s,pose,anchors);
    } else if (s.part == parcel) {
        if (pose.display.x == 0 || pose.gifts.x == 0) s.world = float3(0,0,-2000);
    } else if ((s.part >= catBodyFirst && s.part <= catBodyLast) ||
               (s.part >= catAppendagesFirst && s.part <= catAppendagesLast)) {
        poseCat(s.world,s.normal,s.part,s.detail,pose);
    } else if (s.part >= baseGiftsFirst && s.part <= baseGiftsLast) {
        uint gift = s.part - baseGiftsFirst;
        if (pose.gifts.x == 0) {
            s.world = float3(0,0,-2000);
        } else if (lid && s.part == uint(pose.gifts.z) && pose.gifts.w >= 0) {
            float t = saturate(pose.gifts.w/.39);
            float lift = sin(M_PI_F*t)*(1-t)*(1-t);
            float tilt = (gift < 3 ? -.16 : .16)*lift;
            float2 pivot = float2(packages[gift].x,62+packages[gift].w);
            s.world.xz = pivot + spin(s.world.xz-pivot,tilt) + float2(0,31*lift);
            s.normal.xz = spin(s.normal.xz,tilt);
        }
        if (pose.gifts.x > 0) swayGift(s.world,s.normal,gift,pose);
    } else if (s.part >= ornamentsFirst && s.part <= ornamentsLast) {
        uint i = s.part - ornamentsFirst;
        float angle = i < 4 ? pose.balls[i] : pose.bells[i-4];
        if (angle != 0) poseOrnament(s.world,s.normal,i,angle);
    }
    s.world.z -= 510;
    if (s.paint == Key) {
        s.world.yz = spin(s.world.yz + float2(0,360),motion.y) - float2(0,360);
        s.normal.yz = spin(s.normal.yz,motion.y);
    }
    s.world.xy = spin(s.world.xy,motion.x);
    s.normal.xy = spin(s.normal.xy,motion.x);
    if (any(pose.drag != 0)) poseDrag(s.world,s.normal,pose.drag);
    s.clip = project(s.world,eye,float2(341,512));
    return s;
}

vertex float4 shadowVertex(uint id [[vertex_id]], device const Vertex *v [[buffer(0)]],
                           constant Pose &motion [[buffer(1)]], constant float4 *anchors [[buffer(2)]]) {
    return project(transform(v[id],motion,anchors).world,sun,float2(365,595));
}

vertex Surface modelVertex(uint id [[vertex_id]], device const Vertex *v [[buffer(0)]],
                           constant Pose &motion [[buffer(1)]], constant float4 *anchors [[buffer(2)]]) {
    return transform(v[id],motion,anchors);
}

float occlusion(depth2d<float> shadow, float3 p) {
    constexpr sampler cmp(coord::normalized, address::clamp_to_edge, filter::linear,
                          compare_func::greater);
    float3 light = project(p,sun,float2(365,595)).xyz;
    float2 uv = light.xy*float2(.5,-.5)+.5;
    float amount = 0;
    for (int i=-1; i<=1; i++)
        for (int j=-1; j<=1; j++)
            amount += shadow.sample_compare(cmp,uv+float2(i,j)*.0008,light.z-.0011);
    return amount/9;
}

float hash21(float2 p) {
    float3 q = fract(p.xyx * float3(.1031,.103,.0973));
    q += dot(q,q.yzx+33.33);
    return fract((q.x+q.y)*q.z);
}

float noise(float2 p) {
    float2 f = fract(p), i = floor(p);
    f = f*f*(3-2*f);
    return mix(mix(hash21(i),hash21(i+float2(1,0)),f.x),
               mix(hash21(i+float2(0,1)),hash21(i+1),f.x),f.y);
}

uint fur(uint material, float3 p, float brush, float t) {
    if (material == Tail) {
        if (t > .944 + brush*.036) return Cream;
        return cos(t*24.5-2.35 + brush*.73) > .22 ? Stripe : Tabby;
    }
    if (material != Tabby) return material;
    if (t > 1.5 && t < 2.5) return Tabby;
    if (t > .5 && t < 1.5) {
        float3 q = p - float3(-52,-163,273);
        q.xz = spin(q.xz,-.218);
        q.xy = spin(q.xy,-.34);
        q.yz = spin(q.yz,.08);
        float x = abs(q.x), z = q.z;
        float blaze = 18*exp(-x*x/300.) + 4 - .005*x*x;
        if (q.y < -6 && z < blaze + 6*brush) return Cream;
        float lock = abs(x - (15+.04*z));
        if (z>14 && min(x,lock) < .18*(z-14) + brush*2) return Stripe;
        if (x>36 && abs(z+3+.135*(x-36)+brush*2) < (x-36)*.2) return Stripe;
        return Tabby;
    }
    float2 rump = float2(p.x-116,p.z-251);
    float arc = length(rump*float2(1.04,1.12)) + .06*(p.y+140);
    if (t > 2.5 && rump.x < 0 && rump.y < 35 + brush*4 + .21*rump.x) return Cream;
    if (arc < 34 + brush*6 || p.z < 267 + 20*exp(-pow(abs(p.x-58)/26.,2.)) + 6*brush) return Cream;
    if (cos((arc-43)*.154+brush*.66) > .12+.012*(37-rump.y)) return Stripe;
    return Tabby;
}

#include "Coat.metal"

float3 furStop(Surface s, uint coat, uint material, uint band, float brush,
               device const float4 *palette) {
    if (s.part >= catLegsFirst && s.part <= catLegsLast) {
        float t = s.detail + brush*.047;
        uint pattern = t > .51 ? Cream : cos(21*t) > .56 ? Stripe : Tabby;
        if (coat == Black || (coat == Tuxedo && t < .55)) return velvet[band]/255.;
        if (coat != Orange) return porcelain[band]/255.;
        return palette[5*pattern+band].rgb;
    }
    if (s.part >= catBackPawToesFirst && s.part <= catBackPawToesLast &&
        s.paint == Cream && coat == Black) return velvet[band]/255.;
    return coatColour(coat,s.paint,material,s.local,s.detail,band,brush,palette[5*material+band].rgb);
}

fragment Pixel modelFragment(Surface s [[stage_in]], depth2d<float> shadow [[texture(0)]],
                              texture2d<float> illustration [[texture(1)]],
                              device const float4 *palette [[buffer(0)]],
                              constant Pose &pose [[buffer(1)]]) {
    float4 motion = pose.turn;
    float3 n = normalize(s.normal);
    if (dot(n,eye)<0) n = -n;
    if ((s.part >= dailyItemsFirst && s.part <= dailyItemsLast && s.part != dailyFish) && s.paint == Ink) {
        constexpr sampler ink(filter::linear, mip_filter::linear, address::clamp_to_edge);
        float3 print = illustration.sample(ink, s.uv).rgb;
        return Pixel{float4(print * (.88 + .12 * saturate(dot(n,eye))), .5), s.part};
    }
    float3 p = s.local;
    float2 paper = float2(p.x+.47*p.y, p.z+.32*p.y);
    float tooth = noise(paper*.84)-.5;
    float brush = noise(paper*float2(.32,.096)) + .6*noise(paper*.092) - .8;
    bool hair = s.part < parcel && (s.paint == Tabby || s.paint == Tail || s.paint == Cream);
    if (hair) {
        float2 stroke = spin(paper, s.paint == Tail ? -.47 : .59);
        brush = noise(stroke*float2(.64,.12)) + .48*noise(stroke*float2(1.1,.27)) - .74;
    }
    uint m = fur(s.paint,p,brush,s.detail);
    float shade = occlusion(shadow,s.world+n*1.45);
    float diffuse = dot(n,sun);
    float edge = 1-saturate(dot(n,eye));
    float light = .48 + diffuse*.47 - .25*shade;
    float texture = .032*brush + .012*tooth;
    bool wrapping = (s.part >= baseGiftsFirst && s.part <= baseGiftsLast) || s.part == parcel;
    if (wrapping) {
        light = .49+.44*diffuse-.16*shade+.044*brush;
        texture += .06*brush;
    } else if (m == Pine || m == Spruce) {
        float a = atan2(p.x,-p.y);
        float2 woodcut = float2(a*46,p.z*.074);
        float needles = noise(woodcut)+.5*noise(woodcut*2.7)-.75;
        light = .07+.21*diffuse+.61*smoothstep(.42,1.,s.detail)-.21*shade;
        light += .1*needles + .06*brush;
        texture += .16*needles + .06*tooth;
        if (needles < -.47) texture -= .25;
    } else if (m == Walnut || m == Maple) {
        float grain = noise(float2(atan2(p.x,-p.y)*350.,p.z*.095));
        if (m == Maple) grain = noise(float2(p.x*.06,p.y*.4));
        texture += .085*(grain-.5);
        light += .085*(grain-.5) - .08;
    } else if (m == Tabby || m == Cream || m == Stripe || m == Ear || m == Nose) {
        float fill = dot(n, kittenLight);
        // Keep the sun's modelling on the underside without projecting the
        // needles across the face or pushing lit fur into a darker cel band.
        shade *= .18 * (1 - smoothstep(-.2, .55, fill));
        light = .556 + .237*fill + .083*diffuse - .08*shade + .035*brush;
        if (hair) texture += .082*brush + .043*tooth;
    } else if (m == Silk) {
        light += .04*brush+.06*sin(.22*p.z);
    }
    uint band = uint(light>.21) + uint(light>.4) + uint(light>.595) + uint(light>.815);
    float soft = clamp(fwidth(light)*.75,.006,.028);
    float3 colour = palette[5*m+band].rgb;
    if (wrapping && m == Ribbon) {
        colour = mix(float3(.68,.30,.07),float3(1,.89,.48),saturate(.33+.62*light));
    } else if (wrapping && m == Pine) {
        colour = mix(float3(.04,.16,.11),float3(.27,.56,.32),float(band)*.25);
    } else if (wrapping && m == Silk) {
        colour *= float3(.82,.81,.89);
    } else if (s.part >= parcel) {
        if (s.part == dailySnowflake && m == Cream)
            colour = mix(float3(.32,.53,.72),float3(1,1,1),saturate(light+.07));
    } else if (hair && ((s.part >= catFurFirst && s.part <= catFurLast) ||
                        (s.part >= catAppendagesFirst && s.part <= catAppendagesLast))) {
        // Keep the five flat tones, filtering only the moving edge of a cel.
        float threshold = light < .305 ? .21 : light < .4975 ? .4 : light < .705 ? .595 : .815;
        colour = furStop(s,uint(motion.w),m,band,brush,palette);
        if (abs(light-threshold) < soft) {
            uint next = light > threshold ? band-1 : band+1;
            float blend = smoothstep(-soft,soft,-abs(light-threshold));
            colour = mix(colour,furStop(s,uint(motion.w),m,next,brush,palette),blend);
        }
    } else if (s.part == catMouth) {
        colour = float3(.28,.045,.060);
    } else if (s.part == catTongue || (s.part >= catBackPawsFirst && m == Ear)) {
        colour = float3(1,.41,.44)*(.66+.1*band);
    } else if (s.part == catTeeth) {
        colour = float3(1,.95,.80);
    } else if ((s.part >= catFurFirst && s.part <= catFurLast) || s.part >= catBackPawsFirst) {
        colour = coatColour(uint(motion.w),s.paint,m,p,s.detail,band,brush,colour);
    }
    colour *= 1. + texture + .065*(light-.55);
    colour *= mix(float3(1),float3(.88,.83,.86),shade);
    if (s.part == catLeftEyelid || s.part == catRightEyelid) {
        float opening = s.part == catLeftEyelid ? pose.catB.z : pose.catB.w;
        if (opening > .1) {
            // Use the undeformed eyelid so the catchlight follows the head.
            float3 q = catLocal(p - float3(-52,-163,273));
            float t = saturate((abs(q.x)-14)/26);
            float2 uv = float2(q.x-sign(q.x)*27, (q.z+1-3.7*sin(M_PI_F*t)+t)*3);
            float3 iris = mix(float3(.24,.12,.06),float3(.96,.67,.23),smoothstep(-2.,4.,-uv.y));
            iris = mix(float3(.11,.07,.08),iris,smoothstep(4.,5.,length(uv*float2(.9,.48))));
            iris = mix(iris,float3(1,.97,.85),1-smoothstep(1.45,2.,length(uv-float2(-2.5,1.3))));
            colour = mix(colour,iris,smoothstep(.1,.55,opening));
        }
    }
    float spec = dot(n, normalize(sun+eye));
    if (m == Glass || m == Brass || m == Key || m == Star || (m == Nose && s.part != catTongue)) {
        float shine = smoothstep(.95,.96,spec)*.25+smoothstep(.979,.982,spec)*.65;
        if (m==Brass || m==Key) shine += .46*smoothstep(.986,.993,dot(normalize(n.xy),float2(-.54,-.842)));
        colour = mix(colour,float3(1,.978,.78),saturate(shine)*(1-.8*shade));
        if (edge>.68) colour += float3(.14,.073,.015);
    }
    if (m == Bulb) {
        float pulse = motion.z < 0 ? 0 : .5+.5*sin(motion.z-atan2(p.x,-p.y)*4+p.z*.012);
        pulse = mix(pulse,1.f,pose.display.z);
        return Pixel{float4(mix(float3(1,.59,.05),float3(1,1,.84),saturate(1-edge+pulse*.42)), .82+.18*pulse), 0};
    }
    if (s.part == catLeftPaw || s.part == catRightPaw) {
        // Soft occlusion in the three toe clefts follows the undeformed palm.
        float3 local = p - catFeet[s.part == catLeftPaw ? 0 : 1].xyz;
        float cleft = min(abs(local.x),abs(abs(local.x)-9));
        float groove = (1-smoothstep(.1,1.6,cleft))*smoothstep(17.,28.,-local.y);
        colour *= 1-.38*groove;
    }
    if (hair) colour *= 1-.65*smoothstep(.54,.86,edge);
    else if (m != Ink && edge>.80) colour *= .69;
    if (wrapping && pose.gifts.w < 0 && s.part == uint(pose.gifts.z)) {
        colour = mix(colour,float3(1,.86,.42),.48);
    }
    // The sliding arm rings also use detail=1 at the wrist; they aren't a fur fold.
    bool fold = (s.part == catFace || s.part == catThigh) &&
                s.paint == Tabby && (abs(s.detail-1)<.1 || s.detail>2.5);
    if ((m == Pine || m == Spruce) && pose.ambience.w > 0) {
        float up = saturate((normalize(s.normal).z-.05)/.65);
        float cover = smoothstep(.25f,.65f,up+noise(s.local.xy*.09)*.25)*pose.ambience.w;
        float3 snow = mix(float3(.72,.82,.91),float3(1,.99,.95),.35+.65*saturate(dot(n,sun)));
        colour = mix(colour,snow,.96*cover);
    }
    float starGlow = 0;
    if (m == Star && pose.ambience.x == 2 && pose.ambience.y > 0 && pose.ambience.y < 12) {
        float t = pose.ambience.y;
        float pulse = pow(.5-.5*cos(2*M_PI_F*t/2.4),2.f);
        starGlow = smoothstep(0.f,.6f,t)*(1-smoothstep(10.5f,12.f,t))*(.25+.75*pulse);
        colour = mix(colour,float3(1,1,.88),starGlow*.9);
    }
    if (m == Key) colour = mix(colour,float3(1,.91,.48),.65*pose.display.z);
    float alpha = fold ? .25 : (hair ? .35 : .5);
    if (m == Key) alpha += .4*pose.display.z;
    if (m == Star) alpha += .45*starGlow;
    return Pixel{float4(saturate(colour),alpha), s.part};
}

#include "Paws.metal"

kernel void glowX(texture2d<float,access::read> paint [[texture(0)]],
                  texture2d<float,access::write> blur [[texture(1)]],
                  constant float &clockworkGlow [[buffer(0)]],
                  uint2 xy [[thread_position_in_grid]]) {
    float sum = 0;
    for (int i=-12;i<=12;i++) {
        int x = clamp(int(xy.x)+2*i,0,int(blur.get_width())-1);
        float a = paint.read(uint2(x,xy.y)*2).a;
        sum += max(0.f,a-.505)*exp(-.022*float(i*i));
    }
    blur.write(float4(sum/6*(1+3*clockworkGlow)),xy);
}

#include "Snow.metal"
#include "Magic.metal"

// Depth discontinuities give the moving silhouettes ink, including overlap
// between boughs. Alpha in the G-buffer distinguishes bulbs from opaque paint.
kernel void finish(texture2d<float,access::read> paint [[texture(0)]],
                   depth2d<float,access::read> z [[texture(1)]],
                  texture2d<float,access::write> output [[texture(2)]],
                  texture2d<float,access::read> blur [[texture(3)]],
                  texture2d<uint,access::read> parts [[texture(4)]],
                  device uchar *hitMap [[buffer(0)]],
                  constant float4 &floorPose [[buffer(1)]],
                  constant float4 &centerGift [[buffer(2)]],
                  constant float4 &ambience [[buffer(3)]],
                  constant float &treeAngle [[buffer(4)]],
                  constant SnowParticle *snow [[buffer(5)]],
                  constant uint &snowCount [[buffer(6)]],
                   uint2 xy [[thread_position_in_grid]]) {
    if (xy.x>=output.get_width() || xy.y>=output.get_height()) return;
    int2 size = int2(paint.get_width(),paint.get_height());
    int scale = size.y/int(output.get_height());
    int2 pos = int2(xy)*scale;
    // A half-size ID map preserves depth-tested visibility, without CPU image reads.
    if (((xy.x | xy.y) & 1u) == 0) {
        hitMap[(xy.y/2)*(output.get_width()/2)+xy.x/2] = uchar(parts.read(uint2(pos)+uint2(scale)).r);
    }
    float4 result = 0;
    float2 st = (float2(xy)+.5)*float2(682,1024)/float2(output.get_width(),output.get_height());
    float2 foot = (st-float2(341,963))/float2(247,26);
    float wash = .38*pow(saturate(1-dot(foot,foot)),1.5);
    if (floorPose.y > 0 && st.y > 900) {
        for (uint i=0;i<(floorPose.y > 1 ? 6u : 5u);i++) {
            float3 footprint = i == 5 ? float3(0,-298,51) : i == 2 ? centerGift.xyz : packages[i].xyz;
            float2 site = spin(footprint.xy,floorPose.x);
            float radius = min(footprint.z+14,339-abs(site.x));
            float2 uv = (st-float2(341+site.x,958-site.y*.14433))/float2(radius,14);
            wash = max(wash,.44*pow(saturate(1-dot(uv,uv)),1.5));
        }
    }
    for (int j=0;j<scale;j++) for (int i=0;i<scale;i++) {
        int2 q = pos+int2(i,j);
        float4 pixel = paint.read(uint2(q));
        float depth = z.read(uint2(q));
        float delta = 0;
        bool furFold = false;
        for (int d=0;d<4;d++) {
            int2 offset = int2(d==0?1:d==1?-1:0,d==2?1:d==3?-1:0)*scale;
            delta = max(delta,depth-z.read(uint2(clamp(q+offset*2,0,size-1))));
            if (pixel.a < .30 && pixel.a > .2) {
                float neighbour = paint.read(uint2(clamp(q+offset,0,size-1))).a;
                furFold = furFold || (neighbour > .30 && neighbour < .4);
            }
        }
        float line = pixel.a > .2 && pixel.a < .4 ? smoothstep(.006,.024,delta)
                                                 : smoothstep(.013,.047,delta);
        if (furFold) line = max(line,.72);
        float alpha = pixel.a > 0 ? 1 : wash;
        float3 rgb = pixel.a>0 ? pixel.rgb : float3(.24,.106,.102);
        if (line>0) {
            rgb = mix(rgb,float3(.155,.072,.052),line*.87);
            alpha = max(alpha,line*.96);
        }
        result += float4(rgb*alpha,alpha);
    }
    result /= float(scale*scale);
    float glow = 0;
    for (int i=-12;i<=12;i++) {
        int y = clamp(int(xy.y)+2*i,0,int(blur.get_height())-1);
        glow += blur.read(uint2(xy.x,y)).r*exp(-.022*float(i*i));
    }
    glow = saturate(glow*.2);
    result.rgb += (1-result.rgb)*glow*float3(1,.61,.04);
    result.a = max(result.a,glow);
    // Light only: never write the three sparks into the hit map. Compare
    // against scene depth so turning the box behind the base hides them.
    if (floorPose.z > 0 && floorPose.w >= 0 && floorPose.w < .46 && st.y > 712) {
        float4 box = floorPose.z == baseGiftsFirst+2 ? centerGift : packages[uint(floorPose.z)-24];
        float2 site = spin(box.xy,floorPose.x);
        float u = floorPose.w/.46;
        float travel = u*(2-u);
        float light = 0;
        for (int i=-1; i<=1; ++i) {
            float3 p = float3(site,box.w-448);
            p.x += i*(12+28*travel);
            p.z += 21+(i == 0 ? 70 : i < 0 ? 57 : 40)*travel;
            float4 clip = project(p,eye,float2(341,512));
            float2 d = st-(1+clip.xy*float2(1,-1))*float2(341,512);
            if (dot(d,d) < 256 && clip.z <= z.read(uint2(pos))+.004) {
                float r = length(d);
                light = max(light, .48*exp(-.016*r*r)+1-smoothstep(1.5,5.8,r));
            }
        }
        light = saturate(light)*(1-smoothstep(.32,1.,u));
        result = mix(result,float4(1,.83,.36,1),light);
        result.rgb += float3(0,.15,.44)*smoothstep(.75,1.,light);
    }
    if (ambience.x == 1) result = snowEffect(result,st,z.read(uint2(pos)),snow,snowCount);
    else if (ambience.x > 1) result = magicEffect(result,st,z.read(uint2(pos)),treeAngle,ambience);
    output.write(result,xy);
}
