// Raw values follow Coat.swift. As in forms.py, the five cel stops are sRGB.
enum CoatStyle { Orange, Calico, Black, Tuxedo, BrownTabby };
constant float3 porcelain[] = {
    float3(157,103,89), float3(193,145,119), float3(226,190,157),
    float3(251,227,193), float3(255,244,220)
};
constant float3 velvet[] = {
    float3(20,15,26), float3(32,26,40), float3(47,41,57),
    float3(67,61,78), float3(94,83,99)
};

// Undo kitten.py's head pose, also for the separate ink and ear meshes.
float3 coatHead(float3 p) {
    float3 q = p - float3(-52,-163,273);
    q.xz = spin(q.xz,-.218);
    q.xy = spin(q.xy,-.34);
    q.yz = spin(q.yz,.08);
    return q;
}

float3 coatColour(uint coat, uint paint, uint material, float3 p, float detail,
                  uint band, float brush, float3 base) {
    if (coat == Orange || coat > Tuxedo) return base;

    float3 white = porcelain[band] / 255.;
    float3 dark = velvet[band] / 255.;
    bool midnight = coat == Black;
    bool calico = coat == Calico;

    if (paint == Ink) {
        if (!midnight) return base;
        float3 q = coatHead(p);
        // Keep the nose outline and smile in ink on the little cream chin.
        if (abs(q.x) < 20 && q.z > -28 && q.z < -5) return base;
        // Moonlit whiskers, brows and toes; warmer gold for the sleeping eyes.
        if (abs(q.x) < 42 && abs(q.z) < 5) return float3(1,.80,.46);
        return float3(.91,.77,.66);
    }
    if (paint == Ear || paint == Nose) return base * float3(1,.96,1.13);
    if (paint == Cream) {
        // Ear tufts, folded paws and the sphere closing the end of the tail.
        if (midnight && p.z < 260) return dark;
        return white;
    }
    if (paint != Tabby && paint != Tail) return base;

    float3 q = coatHead(p);
    if (midnight) {
        if (paint == Tabby && abs(detail-1) < .1 && q.y < -10) {
            float chin = length(float2(abs(q.x)-7,q.z+21));
            if (chin < 16 + 3*brush) return white;
        }
        // Faint, tone-on-tone markings in the velvet, not orange tabby bands.
        return material == Stripe ? dark * .84 : dark;
    }

    // Use arc position, not height, so patches follow the curl. End both
    // patterned coats in white before the separate tip mesh takes over.
    if (paint == Tail) {
        float t = detail + .045*brush;
        if (t > .89) return white;
        if (!calico || (t > .32 && t < .61)) return dark;
        return base;
    }

    // The same broken brush edge wraps each patch over the sides of the model.
    float fleck = 6*brush + 10*(noise(float2(p.x+.36*p.y,p.z-.42*p.y)*.046)-.5);
    float3 ginger = material == Stripe ? base : float3(.99,.63,.25) * white;
    if (detail > .5 && detail < 2.5) {
        // A sweeping two-tone cap. Leave both eyelids on the light ground,
        // including the short diagonal brows above them.
        float x = q.x, z = q.z;
        if (detail > 1.5) return calico && x < 0 ? ginger : dark;
        if (calico && x < -7 + .18*z + fleck && z > -9 + fleck) return ginger;
        float side = calico ? x : -x;
        float cheek = max(side-29.,0.);
        float cap = 33 - .47*side - .018*cheek*cheek;
        if (z > cap + fleck && side > 7 - .12*z) return dark;
        if (!calico && length((q.xz-float2(54,39))*float2(.92,.68)) < 21 + fleck)
            return dark;
        return white;
    }

    // One continuous pattern across the haunch and tucked thigh.
    float2 flank = float2(p.x,p.z+.12*(p.y+145));
    if (calico) {
        if (length((flank-float2(19,321))*float2(1.12,.85)) < 39 + fleck ||
            length(flank-float2(139,262)) < 21 + fleck) return dark;
        if (length((flank-float2(101,315))*float2(.80,1)) < 42 - fleck) return ginger;
    } else {
        // A little heart-shaped spot peeks out above the curl of the tail.
        float2 spot = spin(flank-float2(65,267),.24);
        spot.x = abs(spot.x);
        if (length(spot-float2(7,4)) < 7.5 + .27*fleck ||
            (spot.y < 4 && spot.x < .76*(spot.y+15) + .27*fleck)) return dark;
        if (length((flank-float2(60,341))*float2(.83,1)) < 39 + fleck ||
            length(flank-float2(92,320)) < 24 + fleck ||
            length((flank-float2(125,273))*float2(.83,1)) < 21 - fleck ||
            length(flank-float2(24,266)) < 15 - fleck) return dark;
    }
    return white;
}
