// Inject after spin() in Model.metal. These are POSE^-1 and POSE from
// Tools/kitten.py; ear hinges and eyelid arcs are in the head's own axes.
float3 catLocal(float3 v) {
    v.xz = spin(v.xz, -.218);
    v.xy = spin(v.xy, -.34);
    v.yz = spin(v.yz, .08);
    return v;
}

float3 catModel(float3 v) {
    v.yz = spin(v.yz, -.08);
    v.xy = spin(v.xy, .34);
    v.xz = spin(v.xz, .218);
    return v;
}

// Floor positions, footprint radii and lid heights match Tools/presents.py.
constant float4 packages[5] = {
    float4(-236,-146,49,88), float4(-179,-205,46,68), float4(-114,-248,37,48),
    float4(149,-224,60,38), float4(229,-169,38,40)
};

// The face and the washing paw use the same moving reference frame.
struct CatHead {
    float3 center;
    float pitch, yaw, tilt;
};

float3 headDirection(float3 q, CatHead h) {
    q.yz = spin(q.yz,h.pitch);
    q.xy = spin(q.xy,h.yaw);
    q = catModel(q);
    q.xz = spin(q.xz,h.tilt);
    return q;
}

CatHead headPose(constant Pose &pose) {
    float yawn = pose.body.x, wash = pose.body.z, reach = pose.follow.x;
    float stretch = pose.stretch.z, nuzzle = pose.groom.z, cheek = pose.curl.z;
    float lick = wash*pose.detail.x;
    bool right = pose.gifts.y >= 3;
    CatHead h;
    h.center = float3(-52,-163,273) - float3(15*pose.catB.y,0,24*pose.catB.x);
    h.center += float3(-3,-3,30)*yawn + float3(right ? 22 : -24,-23,12)*reach;
    if (!right) {
        float lean = smoothstep(0.,.42,pose.detail.z);
        float dip = smoothstep(.64,1.,pose.detail.z);
        h.center.z += (25-19*dip)*lean;
        h.center += float3(18,8,4)*lean*float(pose.gifts.y == 1);
    }
    float roll = pose.body.w;
    h.center += float3(-16,29,4)*stretch + float3(-13,5,-2)*roll + float3(-3,7,3)*cheek;
    h.center += float3(-5,-4,5)*sin(M_PI_F*roll);
    h.center += float3(2,-3,28)*wash + float3(2,-3,-5)*lick + float3(5,-2,-4)*nuzzle;
    // The chin rests on two padded paws. Let it sink as the paws slide out.
    h.center.z += 16*(1-.75*cheek-.62*wash-.72*yawn-.28*stretch);
    h.center += float3(-2,1,3)*pose.follow.z + float3(0,0,1.3)*pose.catA.x;
    h.pitch = pose.catB.x-.42*yawn+.09*reach+.16*stretch+.11*lick-.22*cheek;
    h.yaw = -.27*yawn+reach*(right ? .49 : -.68)-.63*stretch-.19*wash+.09*nuzzle;
    h.tilt = pose.catB.y-.20*yawn-.17*stretch-.11*wash-.22*nuzzle+.42*roll+.17*cheek-.046*pose.follow.z;
    return h;
}

// Shoulder sockets follow the chest, not the paw targets. The thigh folds
// against the belly rather than rotating rigidly on top of the ribcage.
float3 trunk(float3 p, thread float3 &n, bool thigh, constant Pose &pose) {
    float stretch = pose.body.y, wash = pose.body.z, roll = pose.body.w;
    // The chest starts the turn. Twist progressively towards the pelvis
    // rather than hinging both ends about one fixed axis.
    float hip = pose.curl.y;
    float twist = smoothstep(-17.,95.,p.x);
    float angle = thigh ? -.69*hip : mix(-1.35*roll,-1.02*hip,twist);
    angle -= .13*pose.groom.w;
    float2 spine = float2(-108,273);
    p.yz = spine + spin(p.yz-spine,angle);
    n.yz = spin(n.yz,angle);
    p += thigh ? float3(3,-11,5)*hip : float3(-7,-16,7)*roll;
    p.y -= 10*sin(M_PI_F*roll);
    p.z += 3*sin(M_PI_F*hip);
    float arc = thigh ? .05*stretch : .25*stretch-.14*wash;
    float2 pivot = float2(14,268);
    p.xz = pivot + spin(p.xz-pivot,arc);
    n.xz = spin(n.xz,arc);
    p.z += (thigh ? 2 : 5)*stretch + (1-smoothstep(-45.,10.,p.x))*(24*pose.body.x+8*wash);
    float load = pose.follow.z*(thigh ? .32 : 1.);
    p.xy += float2(-5,3)*load;
    p.z += (p.z-216)*.031*load;
    n.z /= 1+.031*load;
    return p;
}

// Soft one-sided projection. Round the onset of contact rather than snapping
// the trajectory to the constraint normal on the first touching frame.
float contactPush(float depth, float width) {
    float u = saturate(.5+.5*depth/width);
    return max(depth,width*u*u);
}

float3 inHeadFrame(float3 point, CatHead h) {
    float3 q = point-h.center;
    q.xz = spin(q.xz,-h.tilt);
    q = catLocal(q);
    q.xy = spin(q.xy,-h.yaw);
    q.yz = spin(q.yz,-h.pitch);
    return q;
}

float3 cheekContact(float3 paw, CatHead h, float weight) {
    // Inflate the sculpted ellipsoid by a paw, allowing a little fur compression.
    float d = max(.01,length(inHeadFrame(paw,h)/float3(90,77,66)));
    return paw + (paw-h.center)*(weight*contactPush(1-d,.045)/d);
}

// Shortest rotation between unit tangents.
float3 alignRing(float3 v, float3 from, float3 to) {
    float3 k = cross(from,to);
    return v + cross(k,v) + cross(k,cross(k,v))/max(.0001,1+dot(from,to));
}

struct Leg {
    float3 root, elbow, paw;
    float3 collar;
    float wrist, turn, gather;
    bool front;
};

// Intersection of the two bone spheres. A small bend at full extension
// keeps the elbow plane defined. Never lengthen a bone to hit a target.
float3 solveElbow(float3 root, thread float3 &paw, float3 pole, float upper, float lower) {
    float3 span = paw-root;
    float distance = length(span);
    float3 axis = distance > .001 ? span/distance : float3(0,-1,0);
    float d = clamp(distance,abs(upper-lower)+1,upper+lower-1);
    paw = root + axis*d;
    float along = .5*(d+(upper*upper-lower*lower)/d);
    float3 bend = pole-axis*dot(axis,pole);
    if (dot(bend,bend)<.0001)
        bend = cross(axis,abs(axis.z)<.9 ? float3(0,0,1) : float3(1,0,0));
    return root+axis*along+normalize(bend)*sqrt(max(0.,upper*upper-along*along));
}

// The folded arm rests almost parallel to the wood. Measure the pole in
// the paw's horizontal frame so reaching across the face cannot flip it.
float3 armPole(float3 shoulder, float3 paw, bool left, float slide, float curl,
               float reach, float groom, float wipe, uint gift) {
    float3 span = normalize(paw-shoulder);
    float3 side = length(span.xy) < .001 ? float3(1,0,0) : normalize(float3(-span.y,span.x,0));
    float3 up = cross(span,side);
    float angle;
    if (left) {
        angle = -.15-.16*slide+.48*curl;
        // Slide beneath the chin first. Only roll over the elbow once the
        // wrist has cleared the lid and starts descending towards the bow.
        angle += .30*smoothstep(.34,.67,reach)-.062*sin(M_PI_F*reach);
        float roll = gift == 0 ? 1.06 : (gift == 1 ? 1.18 : 1.27);
        angle = mix(angle,roll,smoothstep(.58,1.,reach));
    } else {
        angle = -.21-.11*slide;
        angle = mix(angle,-.30-.54*wipe,groom);
        angle = mix(angle,-.4,curl);
    }
    return cos(angle)*side+sin(angle)*up;
}

Leg legPose(uint i, constant Pose &pose, CatHead h) {
    bool left = i == 0, rear = i >= 2;
    float hip = pose.body.y;
    float slide = left ? pose.stretch.x : pose.stretch.y;
    float groom = pose.groom.x;
    float curl = rear ? pose.curl.y : (left ? pose.curl.x : pose.paws.w);
    float wiggle = pose.groom.w;
    uint gift = uint(pose.gifts.y);
    float reach = left && gift < 3 ? pose.detail.z : 0;
    float3 paw = catFeet[i].xyz;
    float3 normal = float3(0,0,1);
    float3 shoulder = trunk(catRoots[i].xyz,normal,i == 3,pose);
    float3 collar = shoulder;
    float3 pole;
    float wrist, turn;
    float gather = 0;
    if (rear) {
        // The folded hocks stay nested in the haunch until the pelvis rolls.
        bool far = i == 2;
        float tuck = far ? curl : curl*curl;
        paw += (far ? float3(7,-92,69-16*wiggle) : float3(19,-86,13+22*wiggle))*tuck;
        paw.x += (far ? -19 : 9)*sin(M_PI_F*tuck);
        pole = float3(.45,1,.4);
        wrist = (far ? -1.28 : -.96)*tuck;
        turn = (far ? -.39 : -.53)*curl;
    } else {
        if (left) shoulder += float3(13,36,0)*(1-curl)*(1-.47*slide);
        else shoulder += float3(15,11,-2)*hip;
        // Slide along the lid (z=216), not down its vertical wall.
        paw += (left ? float3(-86,67,0) : float3(-107,20,0))*slide;
        paw += float3(0,-5,0)*pose.body.x;
        // Sweep under the chin before lifting, not through the muzzle.
        float3 folded = left ? float3(19,-220,326+12*wiggle) : float3(44,-226,267-9*wiggle);
        float3 via = left ? float3(-25,-248,245) : float3(47,-210,245);
        paw = mix(mix(paw,via,curl),mix(via,folded,curl),curl);
        wrist = (left ? .5*curl+.24*wiggle : -.83-.32*wiggle)*curl;
        turn = mix(left ? -1.02 : -1.16,left ? -1.46 : -1.27,slide) + .56*curl;
        gather = curl;
        if (left) {
            float4 box = packages[min(gift,2u)];
            float lift = pose.paws.x, bat = pose.paws.y, back = pose.paws.z;
            float2 goal = box.xy + float2(gift == 0 ? 29 : 20,gift == 1 ? 17 : 14);
            float2 rim = box.xy - float2(0,30);
            paw.xy = mix(mix(paw.xy,rim,reach),mix(rim,goal,reach),reach);
            paw.xy += float2(-17,-3)*bat + float2(gift == 1 ? -6 : 9,-11)*back;
            float depth = smoothstep(.42,1.,reach);
            float height = 62+box.w+(gift == 0 ? 30 : (gift == 1 ? 24 : 22))+29;
            paw.z = mix(paw.z,height,depth) + 10*lift + 19*back;
            // The carpus clears the rim before the toes flex down. The
            // supporting shoulder stays braced as the wrist sweeps across.
            wrist += .89*depth + .17*lift - .2*back;
            turn += .62*reach - .34*bat + .18*back;
            gather += .75*depth + .6*lift + .35*back;
            float3 brace = gift == 0 ? float3(-94,-152,271) :
                           gift == 1 ? float3(-82,-166,264) : float3(-53,-169,270);
            shoulder = mix(shoulder,brace,smoothstep(0.,.87,reach));
            paw = cheekContact(paw,h,smoothstep(0.,.32,curl));
            if (curl > 0) paw.z += contactPush(233-paw.z,1.)*smoothstep(0.,.08,curl);
        } else {
            // The clip blend already attenuated these channels. Recover the
            // local stroke before blending the entire arm back to the chest.
            float wipe = saturate(pose.detail.y/max(.001,groom));
            float sweep = saturate(pose.groom.y/max(.001,groom));
            // Travel up outside the cheek, skim inward from the ear on the
            // downstroke. The paw rolls over as the head presses into it.
            float arc = sin(M_PI_F*wipe);
            float3 contact = float3(15+21*wipe+14*arc-12*sweep,-66,-48+68*wipe+5*sweep);
            contact.y += 12*wipe+10*sweep - 5*arc;
            paw = mix(paw,h.center+headDirection(contact,h),groom);
            paw.y -= 17*sin(M_PI_F*groom);
            paw = cheekContact(paw,h,smoothstep(0.,.38,groom));
            wrist -= (.37+.36*arc-.20*sweep)*groom;
            turn += (.81+.35*wipe-.22*sweep)*groom;
            gather += groom;
        }
        pole = armPole(shoulder,paw,left,slide,curl,reach,groom,pose.detail.y,gift);
    }
    float3 elbow = solveElbow(shoulder,paw,pole,catRoots[i].w,catFeet[i].w);
    collar = mix(shoulder,collar,smoothstep(0.,.82,reach));
    return Leg{shoulder,elbow,paw,collar,wrist,turn,saturate(gather),!rear};
}

float3 pawDirection(float3 p, Leg leg) {
    p.yz = spin(p.yz,leg.wrist);
    p.xy = spin(p.xy,leg.turn);
    return p;
}

// A leg is one continuous sleeve. Interpolate the local frame as a unit
// quaternion, not the two deformed vertex positions (which pinch at the fold).
void skinLeg(thread float3 &p, thread float3 &n, Leg leg, float t) {
    float3 upper = leg.elbow-leg.root, lower = leg.paw-leg.elbow;
    float3 a = normalize(upper), b = normalize(lower);
    float3 side = normalize(cross(a,b));
    float weight = catElbowWeights[min(uint(round(t*20)),20u)];
    float4 turn = normalize(float4(cross(a,b),1+dot(a,b)));
    float4 q = normalize(mix(float4(0,0,0,1),turn,weight));
    float3 axis = a + 2*cross(q.xyz,cross(q.xyz,a)+q.w*a);
    float2 radial = (p.xy-float2(40,-100))*.1;
    n = radial.x*side+radial.y*cross(axis,side);
    // Round the elbow over the same rings as the painted weight transition.
    float s = 2*t-1;
    float u = saturate((s+.32)/.64);
    float3 center = leg.elbow + upper*s + (lower-upper)*(.32*u*u+max(0.,s-.32));
    float radius = mix(26.,16.,smoothstep(.07,.91,t))*sqrt(saturate(t*10));
    radius += 2.2*weight*(1-weight) - 3*smoothstep(.78,1.,t);
    if (leg.front) {
        // Carry the palm frame back up the arm. The last four rings
        // round the carpus and end on the exact palm boundary.
        float3 forward = pawDirection(float3(0,-1,0),leg);
        float3 across = pawDirection(float3(1,0,0),leg);
        side = alignRing(alignRing(across,forward,b),b,axis);
        if (t > .8) {
            float f = saturate((t-.8)*5);
            float3 start = -.4*lower, control = -16*forward;
            center = leg.paw + start*(1-f)*(1-f) + 2*control*f*(1-f);
            axis = normalize(mix(b,forward,f*f*(2-f)));
            side = alignRing(across,forward,axis);
        }
        // Span the sliding shoulder back to the rib cage, even at full reach.
        float cuff = 1-smoothstep(0.,.25,t);
        center += (leg.collar-leg.root)*cuff;
        radius += sqrt(saturate(t*10))*cuff*min(7.,.11*length(leg.collar-leg.root));
        radius += 1.6*sin(M_PI_F*saturate((t-.5)/.34)) - 2*sin(M_PI_F*saturate((t-.71)/.29));
        n = radial.x*side+radial.y*cross(axis,side);
    }
    p = center+radius*n;
}

void limbs(thread float3 &p, thread float3 &n, uint part, float t, constant Pose &pose, CatHead h) {
    uint i = part == 8 ? 0 : part == 11 ? 1 : (part-30)%4;
    Leg leg = legPose(i,pose,h);
    // The pads and skin share a single flexion field from wrist to toes.
    if (part == 8 || part == 11) {
        p -= catFeet[i].xyz;
    } else if (part >= 34) {
        p -= float3(40,-100,270);
        if (i < 2) p.y += 1.5;
        p.yz = float2(-p.z,p.y);
        n.yz = float2(-n.z,n.y);
    } else {
        skinLeg(p,n,leg,t);
        return;
    }
    if (leg.front) {
        float knuckle = smoothstep(0.,22.,-p.y);
        float flex = .31*leg.gather*smoothstep(11.,31.,-p.y);
        float width = 1-.13*leg.gather*knuckle;
        p.x *= width;
        n.x /= width;
        p.yz = spin(p.yz+float2(11,5),flex)-float2(11,5);
        n.yz = spin(n.yz,flex);
    }
    p = leg.paw+pawDirection(p,leg);
    n = pawDirection(n,leg);
}

// A shared joint pivot keeps the throat round as the head turns. Undo the
// weighted chest rotation before applying the head rotation in its own axes.
float3 neckDirection(float3 v, float w, CatHead head, constant Pose &pose) {
    v.xz = spin(v.xz,(-.25*pose.body.y+.14*pose.body.z)*w);
    v.yz = spin(v.yz,(1.35*pose.body.w+.13*pose.groom.w)*w);
    head.pitch *= w;
    head.yaw *= w;
    head.tilt *= w;
    return headDirection(catLocal(v),head);
}

void skinNeck(thread float3 &p, thread float3 &n, float w, CatHead head, constant Pose &pose) {
    float3 joint = float3(-17,-129,270), normal = float3(0,0,1);
    float3 chest = trunk(joint,normal,false,pose);
    float3 throat = head.center + headDirection(catLocal(joint-float3(-52,-163,273)),head);
    p = mix(chest,throat,w)+neckDirection(p-chest,w,head,pose);
    n = neckDirection(n,w,head,pose);
}

// Interpolate the simulated spine with shared tangents at every joint.
// The cream cap and final ring always use the same tangent and center.
void tailPose(thread float3 &p, thread float3 &n, float t, constant Pose &pose) {
    float3 root = float3(126,-100,261), tip = float3(53,-243,169);
    float3 b = float3(172,-192,228), c = float3(48,-190,251);
    float u = 1-t;
    float3 rest = u*u*u*root+3*u*u*t*b+3*u*t*t*c+t*t*t*tip;
    float3 before = normalize(u*u*(b-root)+2*u*t*(c-b)+t*t*(tip-c));
    int i = min(int(t*8),7);
    float f = t*8-i;
    float3 a = pose.tail[i].xyz, d = pose.tail[i+1].xyz;
    float3 m0 = i == 0 ? d-a : .5*(d-pose.tail[i-1].xyz);
    float3 m1 = i == 7 ? d-a : .5*(pose.tail[i+2].xyz-a);
    float3 quadratic = 3*(d-a)-2*m0-m1, cubic = 2*(a-d)+m0+m1;
    float3 center = a+f*(m0+f*(quadratic+f*cubic));
    float3 after = normalize(m0+f*(2*quadratic+3*f*cubic));
    p = center+alignRing(p-rest,before,after);
    n = alignRing(n,before,after);
}

void poseCat(thread float3 &p, thread float3 &n, uint part, float detail, constant Pose &pose) {
    float4 a = pose.catA, b = pose.catB;
    float yawn = pose.body.x, wash = pose.body.z;
    float lick = pose.detail.x, reach = pose.detail.z;
    CatHead head = headPose(pose);
    if (part == 8 || part == 11 || part >= 30) {
        limbs(p,n,part,detail,pose,head);
        return;
    }
    if (part <= 2) {
        // Scale up from the lid, shearing the shoulders into the roll. Use
        // the inverse transpose on the normal so the contact stays put.
        float neck = part == 1 ? .48*(1-smoothstep(catNeckRange.x,catNeckRange.y,p.x))
                                        *smoothstep(218.,270.,p.z) : 0;
        float weight = part == 1 ? 1.0 : 0.45;
        float lift = .02 * a.x * weight;
        float lean = -.24 * b.y * weight;
        p.xz += (p.z - 216) * float2(lean, lift);
        n.z = (n.z - lean * n.x) / (1 + lift);
        p = trunk(p,n,part == 2,pose);
        if (neck > 0) skinNeck(p,n,neck,head,pose);
        return;
    }
    if (part == 6 || part == 7) {
        tailPose(p,n,part == 7 ? 1.0 : detail,pose);
        return;
    }

    float ear = part == 4 ? a.y+pose.ears.x : (part == 5 ? a.z+pose.ears.y : 0);
    float open = part == 9 ? b.z : (part == 10 ? b.w : 0);

    float3 q = catLocal(p - float3(-52, -163, 273));
    float3 normal = catLocal(n);
    if (part == 13 || part == 15) {
        float gape = lick*yawn;
        q = (q-float3(0,-30,-24))*float3(1.07*gape,gape,1.34*gape)
            + float3(0,-53,-19-15*gape);
        if (part == 15) q += float3(0,-5,10)*gape;
    } else if (part == 14) {
        q = (q-float3(0,-31,-24))*lick*float3(.77+.37*yawn,1,1+.15*wash)
            + float3(4*wash,-59-4*wash,-26-19*yawn-4*wash);
    }
    if (ear != 0) {
        float2 root = float2(part == 4 ? -44 : 44, 20);
        float angle = -ear * smoothstep(20., 49., q.z);
        q.xz = root + spin(q.xz - root, angle);
        normal.xz = spin(normal.xz, angle);
    }
    if (open != 0) {
        // Turn the closed ink tube into a sleepy almond. Widen its section
        // about the sculpted arc while drawing the middle down, not the ends.
        float t = saturate((abs(q.x) - 14) / 26);
        float arch = sin(M_PI_F * t);
        float lid = -1 + 3.7 * arch - t;
        float wide = 2.7 * open + 3.2*reach;
        q.z += wide * (q.z - lid) - 4.4 * open * arch;
        q.y -= reach*arch*1.7;
        float slope = wide - (3.7 * wide + 4.4 * open) * M_PI_F * cos(M_PI_F * t);
        normal.z /= 1 + wide;
        normal.x -= sign(q.x) * slope * normal.z / 26;
        normal = normalize(normal);
    }
    // Head, markings, whiskers, eyelids and both ear groups move as one.
    p = head.center + headDirection(q,head);
    n = headDirection(normal,head);
}
