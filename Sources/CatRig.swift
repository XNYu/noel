import simd

// Uploaded verbatim as float4 ears; float4 tail[9]. No array headers or
// simulation state in the uniform, including in a motion-reduced scene.
struct CatSecondary: Equatable {
    var ears: SIMD4<Float>
    private var p0, p1, p2, p3, p4, p5, p6, p7, p8: SIMD4<Float>

    init() { self = Self.rest }
    private static let rest = CatSecondary(nodes: CatRig.rest)

    fileprivate init(ears: SIMD2<Float> = .zero, nodes: [SIMD4<Float>]) {
        self.ears = SIMD4(ears.x, ears.y, 0, 0)
        (p0, p1, p2) = (nodes[0], nodes[1], nodes[2])
        (p3, p4, p5) = (nodes[3], nodes[4], nodes[5])
        (p6, p7, p8) = (nodes[6], nodes[7], nodes[8])
    }

    subscript(i: Int) -> SIMD4<Float> {
        switch i {
        case 0: p0
        case 1: p1
        case 2: p2
        case 3: p3
        case 4: p4
        case 5: p5
        case 6: p6
        case 7: p7
        case 8: p8
        default: preconditionFailure("Tail node out of range")
        }
    }
}

struct CatRig {
    fileprivate typealias Point = SIMD4<Float>
    fileprivate static let rest = curve(lift: 0, sweep: 0, flick: 0, follow: 0, reach: 0, gift: 0)
    private var nodes = rest
    private var velocity = Array(repeating: Point.zero, count: 9)
    private var angles = SIMD2<Float>.zero
    private var angularVelocity = SIMD2<Float>.zero
    private var lastAngles = SIMD2<Float>.zero
    private var lastCurve = rest
    private var lastTime: Double?

    // The authored *posed* cubic, not the bind curve of the mesh. The two
    // right-hand packages use the tail in place of a paw (lid + bow + cap).
    private static func curve(lift: Float, sweep: Float, flick: Float, follow: Float,
                              reach: Float, gift: Int) -> [Point] {
        let bow = gift == 3 ? Point(149,-224,150,0) : Point(229,-169,152,0)
        var angle = 0.215 + 0.46*sweep + 0.33*flick + 0.13*follow
        angle += (atan2(bow.x,-bow.y) - angle) * reach
        let bend = angle - 0.08 + 0.12*flick - 0.09*follow
        let radius = 252 + (length(bow.lowHalf)-252)*reach
        let height = 169 + 13*sweep + 33*flick + 7*follow
        let root = Point(126,-100,261+lift,0)
        let b = Point(168,-207,252+14*sweep,0)
        let c = Point(309*sin(bend),-309*cos(bend),278+15*sweep,0)
        let tip = reach == 1 ? bow : Point(radius*sin(angle),-radius*cos(angle),height+(bow.z-height)*reach,0)
        return (0...8).map { i in
            let t = Float(i)/8, u = 1-t
            return root*(u*u*u) + b*(3*u*u*t) + c*(3*u*t*t) + tip*(t*t*t)
        }
    }

    mutating func sample(at now: Double, pose: SIMD8<Float>, performance p: CatPerformance) -> CatSecondary {
        let lift = 12*p.body.y + 9*p.body.w
        let sweep = 0.32*p.stretch.w + 0.58*p.curl.w + 0.05*p.body.z
        let reach = p.gift >= 3 ? p.detail.z : 0
        let goal = lift == 0 && sweep == 0 && pose[3] == 0 && p.follow.w == 0 && reach == 0
            ? Self.rest : Self.curve(lift: lift, sweep: sweep, flick: pose[3],
                                     follow: p.follow.w, reach: reach, gift: p.gift)
        let ears = SIMD2(pose[1], pose[2])
        let dt = now - (lastTime ?? -.infinity)
        defer {
            lastTime = now
            lastCurve = goal
            lastAngles = ears
        }

        // Start a still preview in its authored pose. Don't replay a missed
        // action after sleep or retain momentum across a seek.
        if dt < 0 || dt > 0.25 {
            nodes = goal
            velocity = Array(repeating: .zero, count: 9)
            angles = ears
            angularVelocity = .zero
        } else if dt >= 0.00001 {
            // Interpolate the drive, not just the output, across slow refreshes.
            let moving = nodes != goal || lastCurve != goal || velocity.contains { $0 != .zero }
            if !moving && angles == ears && angularVelocity == .zero && lastAngles == ears {
                return CatSecondary(nodes: goal)
            }
            let steps = max(1, Int(ceil(dt*240 - 0.000001)))
            let h = Float(dt)/Float(steps)
            for step in 1...steps {
                let t = Float(step)/Float(steps)
                let aim = lastAngles + (ears-lastAngles)*t
                angularVelocity += ((aim-angles)*1764 - angularVelocity*50)*h
                angles += angularVelocity*h
                if moving { advanceTail(goal, t, h) }
            }
            if length(angles-ears) < 0.00001 && length(angularVelocity) < 0.0001 {
                angles = ears
                angularVelocity = .zero
            }
        }

        // Leave some direct muscle control in the ears. Blend out tail lag
        // only as a reach lands so the cap hits both taps on the bow.
        let offset = (angles-ears)*0.55
        if reach == 0 { return CatSecondary(ears: offset, nodes: nodes) }
        let contact = reach*reach
        let pinned = (0...8).map { goal[$0] + (nodes[$0]-goal[$0])*(1-contact) }
        return CatSecondary(ears: offset, nodes: pinned)
    }

    private mutating func advanceTail(_ goal: [Point], _ t: Float, _ h: Float) {
        let old = nodes
        var target = lastCurve[0] + (goal[0]-lastCurve[0])*t
        nodes[0] = target
        var lengths = SIMD8<Float>.zero
        for i in 1...8 {
            let next = lastCurve[i] + (goal[i]-lastCurve[i])*t
            lengths[i-1] = distance(target,next)
            target = next
            // Softer toward the tip: the base leads and the tip coasts
            // through a reversal before the spring pulls it back.
            let omega = 40 - 3*Float(i)
            let acceleration = (target-nodes[i])*(omega*omega) - velocity[i]*(1.35*omega)
            nodes[i] += (velocity[i] + acceleration*h)*h
        }

        // The guide curls and extends, so constrain against its current
        // link lengths. Distribute error between neighbors, pinning the root.
        for _ in 0..<4 {
            for i in 1...8 {
                let link = nodes[i] - nodes[i-1]
                let error = link * (1 - lengths[i-1]/max(0.001,length(link)))
                if i > 1 { nodes[i-1] += error*0.5 }
                nodes[i] -= i == 1 ? error : error*0.5
            }
        }
        for i in 1...8 {
            // The first half lies on the lid, the second hangs outside
            // its rim. Allow for fur and interpolation between rings.
            if i <= 4 {
                nodes[i].z = max(nodes[i].z, 249)
            } else {
                let r = length(nodes[i].lowHalf)
                if r < 0.001 { nodes[i].lowHalf = SIMD2(0,-250) }
                else if r < 250 { nodes[i].lowHalf *= 250/r }
            }
            velocity[i] = (nodes[i]-old[i])/h
            // Below this scale a spring step can round away in model-space
            // Float coordinates. Sleep exactly on the guide, not near it.
            if distance(nodes[i],goal[i]) < 0.01 && length(velocity[i]) < 0.04 {
                nodes[i] = goal[i]
                velocity[i] = .zero
            }
        }
    }
}
