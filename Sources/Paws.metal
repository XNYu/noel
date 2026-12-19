// PawsRuntime.py stores one topology, bind-space pigment and sparse poses.
// Both passes sample exactly the same surface, including the moving bow.
struct PawsTag {
    uchar4 pigmentPart;
    uchar4 weights; // neck, ear, breath, distance along tail
    uchar4 flags;   // surface, side/material/eye u, wrist/eye v/strand (or the far
                    // ear's back-edge row, above 127), band
    uchar4 coat;    // Front.jpg fur weight, white of the other coats, then on skin
                    // neck rings (on the tail its rings seen turned) and quiet
                    // (low 7 bits) with steady (top bit), on decals the line's
                    // fade and the most the yawn moves it
};

struct PawsPoint {
    float3 position, normal;
};

// quiet greys no rim on the chin as it faces the desktop. dither is tested
// against the 2x2 dither: on skin how much it asks finish() for the coarser
// steps of painted surfaces, on decals how much of the line shows. tuck is
// how far pawsTuck() slid the skin from its rest place, and posed where the
// clip alone puts it, before breathing, the ears, the tuck and a drag.
// turned is how far the tail takes its rings (plain) for Front.jpg's paint.
struct PawsSurface {
    float4 clip [[position]];
    float3 world, normal, rest, tuck, posed, pigment;
    float band, fur, milk, plain, quiet, dither, turned;
    uint part [[flat]];
    uint kind [[flat]];
    uint material [[flat]];
};

PawsPoint unpackPaws(short4 value) {
    ushort packed = as_type<ushort>(value.w);
    float2 uv = float2(packed & 255, packed >> 8) / 127.5 - 1;
    float3 n = float3(uv, 1-abs(uv.x)-abs(uv.y));
    if (n.z < 0) n.xy = (1-abs(uv.yx))*select(float2(-1),float2(1),uv >= 0);
    return {float3(value.xyz)/128 + float3(0,-160,216), normalize(n)};
}

PawsPoint blendPoints(PawsPoint a, PawsPoint b, float t) {
    return {mix(a.position,b.position,t), mix(a.normal,b.normal,t)};
}

PawsPoint samplePaws(device const short4 *data, uint count, float frame) {
    uint offset = uint(frame)*count;
    PawsPoint a = unpackPaws(data[offset]);
    float t = fract(frame);
    if (t == 0) return a; // Includes the last closure sample.
    return blendPoints(a,unpackPaws(data[offset+count]),t);
}

float restWeight(float sample) {
    float nearest = min(min(sample,abs(sample-300)),min(abs(sample-450),abs(sample-540)));
    return 1-smoothstep(0.,8.,nearest);
}

// How squarely the cat faces the desktop camera, as Front.jpg sees it: 1 up
// to about 8.5 degrees of turn, 0 from about 20.
float facingFront(constant Pose &pose) {
    return smoothstep(.94,.989,cos(pose.turn.x));
}

// How much of a decal line shows. Front.jpg draws some lines for its own
// view alone (byte 14: 64), and they fade as the cat turns away from it. Of
// these the far mitten's top under the yawning chin shows only as the yawn
// moves it (255), each vertex by how far the yawn has moved it against the
// most it does (byte 15, tenths of a pixel). The far ear's back edge (strand
// byte above 127, its row from foot to tip) shortens from its tip as the cat
// turns, its end feathered over a few rows.
float lineShown(PawsTag tag, uint part, float front, float moved) {
    if (part == catRightEar && tag.flags.z > 127)
        return saturate(.5+8*(front-.0625-.875*float(tag.flags.z-128)/126));
    if (tag.coat.z == 0) return 1;
    float yawn = smoothstep(.25,.75,moved/max(float(tag.coat.w)/10,.1));
    return front*(tag.coat.z == 255 ? yawn : 1.);
}

// Turned near a quarter turn, the shoulder's front, which lies about as far
// forward as the brow, shows past the face's front edge in a sliver from
// brow to nose, and finish() inks both its edges: a doubled profile line.
// Front.jpg's side view draws the face's edge alone, so there pawsTuck()
// slides that skin, and the whiskers lying on it, across the screen behind
// the face, depth kept.

// How far past the face's front edge a rest point lies across the screen at
// the current turn: the edge as it lies at 85 degrees, by screen height v
// (from row 720), seen from about where it lies across the face.
float pawsPast(float3 r, constant Pose &pose, thread float &v) {
    float c = cos(pose.turn.x), s = sin(pose.turn.x);
    v = 796.6-.14433*(r.x*s+r.y*c)-.98953*(r.z-216)-720;
    float edge = 193.96+v*(.5257-v*(.001471+.0000446*v));
    return (r.x+30)*c-r.y*s-s*(edge+2.6)/.9962;
}

// How much of the tuck works at screen height v: none below about 69 degrees
// or from about 110, all from 79 to 100. In between it rises from the nose
// to the brow, so the shoulder slides behind the face from below, its edge
// meeting the face's in a V rather than running beside it.
float pawsProfile(float v, constant Pose &pose) {
    float c = cos(pose.turn.x);
    if (sin(pose.turn.x) <= 0 || c > .36 || c < -.34) return 0;
    float rise = 2.2*(1-smoothstep(.19,.36,c))*smoothstep(-.34,-.17,c);
    return smoothstep(0.,1.,(rise-saturate((35-v)/55))/1.2);
}

// The slide: how far the skin lies past a line 6 pixels inside the face's
// edge, eased in over 6 pixels, and only above height low. Up the neck the
// line lies 7 outside it: sliding the hood there would fold the head's seam
// into a thick line.
float3 pawsTuck(float3 r, constant Pose &pose, float low) {
    float v, past = pawsPast(r,pose,v)+mix(6.,-7.,smoothstep(300.,324.,r.z));
    float soft = past > 6 ? past : past > -6 ? (past+6)*(past+6)/24 : 0.;
    float d = pawsProfile(v,pose)*soft*smoothstep(low,low+14,r.z);
    return float3(-d*cos(pose.turn.x),d*sin(pose.turn.x),0);
}

void reactPaws(thread float3 &p, PawsTag tag, constant Pose &pose) {
    float4 w = float4(tag.weights)/255;
    float4 idle = pose.catA;
    float still = mix(restWeight(pose.playback.x),restWeight(pose.playback.y),pose.playback.z);
    p.z += 3.4*idle.x*w.z*still;
    p.y += 2.8*idle.x*w.z*still*clamp((p.y+160)/30.,-1.,1.);
    if (w.y > 0) {
        float ear = tag.flags.y == 0 ? idle.y+pose.ears.x : idle.z+pose.ears.y;
        p.x += 26*w.y*ear;
        p.z -= 13*w.y*abs(ear);
    }
}

PawsSurface pawsSurface(uint id, device const PawsTag *tags, constant Pose &pose,
                        device const short4 *samples, float4 keys) {
    PawsTag tag = tags[id];
    uint count = uint(keys.w);
    PawsPoint rest = unpackPaws(samples[id]);
    bool parcelPart = tag.flags.x == 2;
    PawsPoint pt = rest;
    if (!parcelPart) {
        if (keys.x > 0) pt = samplePaws(samples+id,count,keys.x);
        if (keys.z > 0) pt = blendPoints(pt,samplePaws(samples+id,count,keys.y),keys.z);
    }
    float3 p = pt.position, n = pt.normal;
    uint part = tag.pigmentPart.w;
    if (parcelPart) {
        if (pose.gifts.x == 0) p = float3(0,0,-2000);
        else if (part == giftLidsFirst+2 && pose.gifts.z == baseGiftsFirst+2 && pose.gifts.w >= 0) {
            float t = saturate(pose.gifts.w/.39);
            float lift = sin(M_PI_F*t)*(1-t)*(1-t);
            float2 pivot = float2(-108,211);
            p.xz = pivot+spin(p.xz-pivot,-.16*lift)+float2(0,31*lift);
            n.xz = spin(n.xz,-.16*lift);
        }
        part = baseGiftsFirst+2;
        if (pose.gifts.x > 0) swayGift(p,n,2,pose);
    } else {
        reactPaws(p,tag,pose);
    }
    // The body's skin and lines, and the right whiskers (strands 4 to 6).
    float3 tuck = 0;
    if (part == catHaunch || (part >= catBackPawToesFirst && part <= catBackPawToesLast)
        || (part == catFace && tag.flags.x == 1 && tag.flags.z >= 4 && tag.flags.z <= 6))
        tuck = pawsTuck(rest.position,pose,226);
    else if (part == catRightPaw)
        tuck = pawsTuck(rest.position,pose,242);
    float front = facingFront(pose), quiet = 0, dither = 1, turned = 0;
    if (tag.flags.x == 0) {
        // The chin's quiet fades as the cat turns; the skin beside the head
        // line asks for the coarser steps at every angle (Plush.py).
        quiet = float(tag.coat.w & 127)/127*front;
        dither = max(quiet,float(tag.coat.w >> 7));
        // Front.jpg sees the tail's sides edge-on, its bands there squeezed
        // into the silhouette: turned away from it, that paint stands
        // foreshortened out of shape, and the tail takes the rings that
        // carry its bands round it instead, short of the cream tip.
        if (part == catTail) {
            float edge = abs(dot(rest.normal,float3(0,-.98953,.14433)));
            turned = (1-front)*(1-smoothstep(.3,.6,edge))*(1-smoothstep(.74,.8,float(tag.weights.w)/255));
        }
    } else if (tag.flags.x == 1) {
        float moved = distance(p,rest.position);
        dither = lineShown(tag,part,front,moved);
        // Seen from the side, the toe creases the yawn moves and the far
        // mitten's lines it carries up from under the lifting chin run across
        // the toes in a jagged crack down the mittens: turned well away, they
        // fade as the paw moves out of its rest place. The near forearm's far
        // edge, right of x 14 at rest, outlines the paw there and stays.
        if (part == catLeftPaw || (part == catRightPaw && rest.position.x < 14))
            dither *= 1-smoothstep(.5,2.5,moved)*(1-smoothstep(.2,.45,cos(pose.turn.x)));
        // Where the head line runs along the profile, the silhouette's own
        // ink draws it: the ribbon would lie past the edge, a dark band. The
        // nose's edges share its ink and lie left of x -14; they stay.
        if (part == catFace && tag.flags.y == 1 && rest.position.x > -14) {
            float v, past = pawsPast(rest.position,pose,v);
            dither *= 1-pawsProfile(v,pose)*smoothstep(-16.,-10.,past)*smoothstep(258.,266.,rest.position.z);
        }
    }
    p += tuck;
    if (!parcelPart && uint(pose.turn.w) == BrownTabby) {
        // Lengthen between the shoulders and hips. Carry the face and its
        // ink together, and keep the paws and tail seated on the lid.
        float trunk = smoothstep(22.,125.,rest.position.x);
        p.x += 9*trunk-4;
        float slim = smoothstep(22.,60.,rest.position.x)*smoothstep(243.,275.,rest.position.z);
        float2 scale = 1-slim*float2(.045,.04);
        float2 pivot = float2(-160,243);
        p.yz = pivot+(p.yz-pivot)*scale;
        n.yz /= scale;
    }
    p.z -= 510;
    p.xy = spin(p.xy,pose.turn.x);
    n.xy = spin(n.xy,pose.turn.x);
    if (any(pose.drag != 0)) poseDrag(p,n,pose.drag);
    return {project(p,eye,float2(341,512)),p,n,rest.position,tuck,pt.position,float3(tag.pigmentPart.xyz)/255,
            float(tag.flags.w)/255,float(tag.coat.x)/255,float(tag.coat.y)/255,float(tag.coat.z)/255,
            quiet,dither,turned,part,tag.flags.x,tag.flags.y};
}

vertex float4 pawsShadow(uint id [[vertex_id]], device const PawsTag *tags [[buffer(0)]],
                         constant Pose &pose [[buffer(1)]], device const short4 *samples [[buffer(2)]],
                         constant float4 &keys [[buffer(3)]]) {
    return project(pawsSurface(id,tags,pose,samples,keys).world,sun,float2(365,595));
}

vertex PawsSurface pawsVertex(uint id [[vertex_id]], device const PawsTag *tags [[buffer(0)]],
                              constant Pose &pose [[buffer(1)]], device const short4 *samples [[buffer(2)]],
                              constant float4 &keys [[buffer(3)]]) {
    return pawsSurface(id,tags,pose,samples,keys);
}

// The least ratio of rest to posed length across a pixel, from the screen
// derivatives of both positions: 1 wherever a pose only moves or turns skin.
float leastStretch(float3 rx, float3 ry, float3 wx, float3 wy) {
    float a = dot(rx,rx), b = dot(rx,ry), c = dot(ry,ry);
    float d = dot(wx,wx), e = dot(wx,wy), f = dot(wy,wy);
    float area = max(d*f-e*e,1e-12);
    float mean = .5*(a*f-2*b*e+c*d)/area, det = (a*c-b*b)/area;
    return sqrt(max(mean-sqrt(max(mean*mean-det,0.)),0.));
}

// How directly a rest-space direction, carried by the posed skin, points at
// the camera: its part along the surface follows the screen derivatives of
// the rest and posed positions, its part along the normal the normal.
float facingEye(float3 dir, float3 rx, float3 ry, float3 wx, float3 wy, float3 normal) {
    float3 nr = normalize(cross(rx,ry))*sign(dot(cross(wx,wy),normal));
    float3 t = dir-dot(dir,nr)*nr;
    float a = dot(rx,rx), b = dot(rx,ry), c = dot(ry,ry);
    float2 w = float2(c*dot(t,rx)-b*dot(t,ry),a*dot(t,ry)-b*dot(t,rx))/max(a*c-b*b,1e-12);
    float3 posed = w.x*wx+w.y*wy+dot(dir,nr)*normal;
    return dot(posed,eye)/max(length(posed),1e-6);
}

// A 2x2 ordered dither: finish() reads each supersample alone, so a weight
// switched against it fades in over the samples of each output pixel.
float pawsDither(float4 clip) {
    uint2 at = uint2(clip.xy) & 1u;
    return at.y == 0 ? (at.x == 0 ? .125 : .625) : (at.x == 0 ? .875 : .375);
}

// The brush on the paper of a point: soft strokes leaning across the coat.
float pawsBrush(float3 p, uint part) {
    float2 paper = float2(p.x+.47*p.y,p.z+.32*p.y);
    float2 flow = spin(paper,part == catTail ? -.47 : .59);
    return noise(flow*float2(.64,.12))+.48*noise(flow*float2(1.1,.27))-.74;
}

// Work in the sleeping mesh's coordinates so the markings follow the
// skin through a yawn, a tail swish and a turn of the tree.
float3 brownTabby(PawsSurface s, float brush) {
    float3 p = s.rest;
    float3 white = float3(1,.971,.91);
    float3 brown = float3(.48,.36,.27);
    float3 espresso = float3(.207,.166,.158);
    float fleck = 5*brush + 3*(noise(p.xz*.15)-.5);
    float stripe = smoothstep(.22,.78,s.band+.25*brush);
    float bib = 0;
    if (s.part == catTail || s.part == catTailTip) {
        float rings = smoothstep(.2,.8,s.plain+.25*brush);
        float tip = 1-smoothstep(163.,213.,p.z);
        return mix(mix(float3(.315,.243,.22),espresso,rings),float3(.15,.126,.136),tip);
    }
    if (s.part == catFace) {
        // Same eye midpoint and roll as FrontFit.py. The blaze narrows
        // off centre and the tabby extends farther down the left cheek.
        float2 q = spin(p.xz-float2(-37.7,274.2),-.29);
        float blaze = 39 - 1.56*abs(q.x+3-.12*q.y);
        float cheek = mix(-10.,4.,smoothstep(-30.,20.,q.x))-.18*max(abs(q.x)-35,0.);
        bib = 1-smoothstep(-2.,2.,q.y-max(blaze,cheek)-fleck);
        bib *= 1-smoothstep(-178.,-152.,p.y);
        bib = max(bib,1-smoothstep(-22.,-17.,q.y-fleck));
    } else if (s.part == catLeftEar || s.part == catRightEar) {
        float inner = 1-smoothstep(.105,.23,s.pigment.g-s.pigment.b);
        float3 ear = mix(brown,espresso,smoothstep(288.,318.,p.z));
        return mix(ear,float3(1,.675,.59),inner);
    } else if (s.part == catLeftPaw || s.part == catRightPaw) {
        bib = 1;
    } else {
        float chest = 1-smoothstep(29.,36.,p.x+.71*(p.z-270)+fleck);
        bib = max(chest,smoothstep(.25,.65,s.milk+.18*brush));
        stripe = max(stripe,s.plain*smoothstep(.1,.55,cos((p.x+.35*(p.z-216)+80)*.185)+.3*brush));
    }
    float mantle = smoothstep(265.,332.,p.z+fleck);
    float3 fur = mix(brown,espresso,.52*mantle+.48*stripe);
    return mix(fur,white,bib);
}

// The decal lines at the end of the mesh draw with their own pipeline, the
// only one that discards, so the skin keeps the GPU's hidden-surface removal.
constant bool pawsLines [[function_constant(0)]];

fragment Pixel pawsFragment(PawsSurface s [[stage_in]], depth2d<float> shadow [[texture(0)]],
                            texture2d<float> drawing [[texture(2)]],
                            device const float4 *palette [[buffer(0)]], constant Pose &pose [[buffer(1)]]) {
    uint coat = uint(pose.turn.w);
    float3 colour = s.pigment;
    // Screen derivatives, taken before any sample discards its line below,
    // for the stretch, the gifts' facets and facingEye. The stretch measures
    // the skin from where pawsTuck() put it.
    float3 tucked = s.rest+s.tuck;
    float3 wx = dfdx(s.world), wy = dfdy(s.world), rx = dfdx(tucked), ry = dfdy(tucked);
    float order = pawsDither(s.clip);
    if (s.kind == 1) {
        // A line that fades (lineShown) drops its samples against the dither,
        // so it fades in over the samples of each output pixel, not pops.
        if (pawsLines && s.dither <= order) discard_fragment();
        // On the black coat the face lines turn cream, and on the tuxedo where
        // they leave its white mask. The head line and the lines in the ears
        // and nose are contours: on the dark coats they take the silhouettes'
        // ink rather than standing out rust brown.
        bool contour = all(abs(colour-float3(88,42,10)/255) < .002);
        bool face = s.part == catFace || s.part == catLeftEyelid || s.part == catRightEyelid;
        bool dark = coat == Black || (coat == Tuxedo && face && s.milk < .5);
        if (coat == BrownTabby && s.part != catMouth) {
            if (colour.r > .8) colour = float3(.97,.57,.54);
            else colour = float3(.15,.087,.068);
        } else if (contour && (coat == Black || coat == Tuxedo)) colour = float3(.155,.072,.052);
        else if (dark && colour.r < .32 && s.part != catMouth) colour = float3(1,.85,.64);
        return {float4(colour,.5),s.part};
    }
    float3 n = normalize(s.normal);
    if (dot(n,eye)<0) n = -n;
    float shade = occlusion(shadow,s.world+n*1.45);
    if (s.kind == 2) {
        float3 plane = normalize(cross(wx,wy));
        if (dot(plane,eye)<0) plane = -plane;
        float light = .48+.47*dot(plane,sun)-.25*shade;
        uint band = uint(light>.21)+uint(light>.4)+uint(light>.595)+uint(light>.815);
        colour = palette[5*min(s.material,17u)+band].rgb;
        if (s.material == Pine) colour = mix(float3(.04,.16,.11),float3(.27,.56,.32),float(band)*.25);
        if (pose.gifts.w < 0 && s.part == uint(pose.gifts.z)) colour = mix(colour,float3(1,.86,.42),.48);
        return {float4(colour,.5),s.part};
    }
    // The tail's rings in its ginger and rust, where it turns to them.
    bool tail = s.part == catTail || s.part == catTailTip;
    colour = mix(colour,mix(float3(.965,.651,.275),float3(.808,.392,.086),s.plain),s.turned);
    float3 p = s.rest;
    float2 paper = float2(p.x+.47*p.y,p.z+.32*p.y);
    // Where the clip, the yawn or on the tail the swish, has moved this skin
    // from its rest place, in pixels.
    float swung = distance(s.posed,p);
    // Skin a pose stretches well past its rest size, as the yawn does under
    // the chin, would draw the rest-space brush and drawing out into
    // streaks: there the drawing and the cast shadow, whose hard edge would
    // draw a seam across it, fade to its plain coat. Off the tail the brush
    // is laid on where the skin now lies, so that coat keeps its texture.
    float keep = smoothstep(.42,.62,leastStretch(rx,ry,wx,wy));
    float brush = keep*pawsBrush(p,s.part);
    if (keep < 1 && s.part != catTail)
        brush += (1-keep)*pawsBrush(float3(spin(s.world.xy,-pose.turn.x),s.world.z+510),s.part);
    // White patches end in fur, frayed by the same brush as the bands.
    float white = smoothstep(.3,.7,s.milk+.8*brush*s.milk*(1-s.milk));
    float pad = smoothstep(.28,.43,colour.b)*(1-smoothstep(.02,.14,colour.g-colour.b));
    float drawn = 0;
    // The few long triangles where the head meets the shoulders take their
    // bands per pixel instead, ringing the neck as the turnaround draws them.
    if (s.plain > 0 && !tail) {
        float ring = cos(2*M_PI_F*(p.x+.35*(p.z-216)+80)/34)+.3*brush;
        colour = mix(colour,float3(.81,.39,.09),smoothstep(.05,.3,ring-1.2*(1-s.plain)));
    }
    if (coat == BrownTabby) {
        colour = brownTabby(s,brush);
    } else if (coat != Orange) {
        float3 dark = float3(.23,.205,.262)*(.86+.20*colour.g);
        float3 ivory = float3(1,.923,.805);
        // The calico's head patch runs on into the near ear's base: left to
        // the noise, its edge there runs along the ear's outline and leaves
        // a straight-edged chip of orange between the two.
        float patch = noise(paper*.029)+.12*brush
                    + .3*(1-smoothstep(10.,18.,distance(p,float3(-86,-165,313.5))))
                       *float(s.part == catFace || s.part == catLeftEar);
        float3 base = coat == Black ? dark : coat == Tuxedo ? mix(dark,ivory,white)
                    : mix(colour,dark,smoothstep(.53,.58,patch)*(1-white));
        colour = mix(base,colour,pad);
    } else {
        // Front.jpg's rust bands end in a frayed fur edge, finer than the
        // vertices: cut the blended band halfway, frayed by the brush.
        float band = mix(s.band,s.plain,s.turned);
        if (band > 0) {
            float fray = band+.8*brush*band*(1-band);
            colour += (smoothstep(.25,.75,fray)-band)*float3(-.15,-.24,-.18);
        }
        // Where Front.jpg saw this skin at rest, take its hair strokes per
        // pixel: project the rest position through the same camera as the
        // vertex paint, so the drawing stays on the skin as it moves. Alpha
        // marks the coat as drawn.
        constexpr sampler painted(filter::linear, mip_filter::linear, address::clamp_to_edge, max_anisotropy(4));
        float2 front = float2(341+p.x, 796.6-.14433*p.y-.98953*(p.z-216));
        float4 hair = drawing.sample(painted,front/float2(drawing.get_width(),drawing.get_height()));
        drawn = s.fur*hair.a*keep*(1-s.turned);
        colour = mix(colour,hair.rgb,drawn);
    }
    // The swish turns skin at the ginger tail's tip to the camera that the
    // drawing never saw. As the tip swings out of its rest place, the brush
    // there runs along the tail and gathers at the tip, as Front.jpg's fur
    // does, instead of ringing it across the paper.
    if (s.part == catTail && coat == Orange && swung > 4) {
        float3 d = p-float3(57,-238,137), axis = float3(0,.159,-.987);
        float back = max(-dot(d,axis),0.);
        float3 q = d-dot(d,axis)*axis;
        float r = length(q);
        float2 plane = float2(q.x,dot(q,float3(0,-.987,-.159))), around = plane/max(r,1e-3);
        // Thin lines, finer away from the tip; nearer it fewer and coarser,
        // so they stay wider than a pixel where they gather.
        float k = 7+.07*back;
        float line = 1-abs(2*mix(noise(around*k),noise(around*2*k+1.3),smoothstep(8.,16.,r))-1);
        float fur = 1.4*smoothstep(3.,12.,r)*(smoothstep(.55,.95,line)-.3)+.5*(noise(around*.6*k+float2(.13*back,7))-.5);
        float tip = (1-smoothstep(50.,70.,back))*smoothstep(1.,4.,r)*(1-drawn)*smoothstep(4.,16.,swung);
        // Seen down the tail, as the swish at -42 degrees shows it, those
        // lines would meet in a star, a pom-pom: there the end takes short
        // hair laid one way across it instead, and a little shade toward
        // its rim and away from the sun rounds it.
        float end = smoothstep(.8,.95,facingEye(axis,rx,ry,wx,wy,n));
        float2 laid = spin(plane,.6);
        fur = mix(fur,.6*(noise(laid*float2(.75,.16))+.5*noise(laid*float2(1.3,.3)+3.1)-.75),end);
        brush = mix(brush,1.8*fur*keep,tip);
        end *= tip;
        colour *= (1-.06*end*smoothstep(4.,20.,r))*(1+.12*end*(dot(n,sun)-.65));
    }
    float fill = dot(n,kittenLight);
    float light = .60+.24*fill+.09*dot(n,sun)-.055*shade*keep+.045*brush;
    // The ginger and calico coats already carry Front.jpg's painted light:
    // add two soft cels and let the silhouette turn a little darker as it
    // grazes away. The black and tuxedo coats are flat paint and keep the
    // full ladder of cels and the deeper rim.
    bool flat = coat == Black || coat == Tuxedo;
    float cel = flat ? .65+.13*smoothstep(.33,.36,light)+.13*smoothstep(.51,.54,light)
                         +.11*smoothstep(.69,.72,light)+.06*smoothstep(.84,.87,light)
                     : .84+.1*smoothstep(.40,.46,light)+.07*smoothstep(.66,.72,light);
    // The tuxedo's ivory dims a little, so most of it keeps its tint rather
    // than clipping to white at the top cel.
    if (coat == Tuxedo) cel *= 1-.07*white;
    // The yawn lifts the head off the mitts and bares the underside of its
    // jaw, which Front.jpg never saw: the skin it stretches, and the skin
    // that lay hidden below the chin behind the paws. On the soft coats that
    // is the drawing's chin cream, not the palette's, under a smooth shade
    // that only deepens as it turns under, and it greys no rim: the chin
    // reads as the face's own soft fur rather than a flat slab a cel darker
    // hung below it. Facing the desktop, the skin that lay hidden takes that
    // cream whatever its coat: past the muzzle the jaw keeps the cheek's
    // ginger, so the rest shows no cream edge below the cheek, but lifted
    // into view under the chin it would hang there as a ginger strip. Turned
    // away, that skin is the side of the jaw below the cheek and keeps it.
    float hidden = s.part == catFace ? (1-s.fur)*smoothstep(3.,8.,swung)*smoothstep(784.,792.,796.6-.14433*p.y-.98953*(p.z-216)) : 0.;
    float bare = flat || tail ? 0. : max(1-keep,hidden);
    if (bare > 0) {
        float cream = max(smoothstep(.42,.56,colour.b),hidden*facingFront(pose))*(1-pad);
        if (coat != BrownTabby) colour = mix(colour,float3(1,.875,.65),bare*cream);
        cel = mix(cel,.90+.09*smoothstep(.34,.70,light),bare);
    }
    // The brush stands in for hair strokes wherever the drawing has none,
    // a little stronger where a pose stretches the drawing away.
    colour *= cel+(flat || coat == BrownTabby ? .09 : .035+.045*(1-keep))*brush*(1-drawn);
    colour *= 1-(flat ? .39*smoothstep(.46,.88,1-dot(n,eye)) : .16*(1-max(s.quiet,bare))*smoothstep(.6,.92,1-dot(n,eye)));
    // Off the tail, skin the pose carries round to face the desktop without
    // stretching it is the fold under the yawning cheeks.
    float fold = tail ? 0. : keep*smoothstep(3.,8.,swung)*smoothstep(.1,.45,-n.z);
    // Under the chin the mitten decals draw Front.jpg's lines. Facing the
    // desktop, that skin greys no rim on the soft coats, and it and the skin
    // beside the head line ask finish() for the deeper steps of painted
    // surfaces, so their small steps ink no second line beside the drawn
    // ones; so does the fold under the yawning cheeks, which would otherwise
    // ink a long crease across the turned face. finish() switches per
    // sample, so the weight dithers over the 2x2 samples of each output
    // pixel: as the cat turns, or across the region's edge, the lines fade
    // in rather than pop.
    return {float4(saturate(colour),max(s.dither,fold) > order ? .5 : .35),s.part};
}
