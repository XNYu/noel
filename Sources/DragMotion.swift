import Foundation

struct DragMotion {
    // Exact response to a constant target over one mouse interval. Display
    // ticks only sample the free response, never advance the input state.
    private struct Spring {
        let decay: Double
        let frequency: Double
        var position = SIMD2<Double>.zero
        var velocity = SIMD2<Double>.zero

        func after(_ dt: Double, toward target: SIMD2<Double> = .zero) -> Spring {
            let offset = position - target
            let envelope = exp(-decay * dt)
            let c = envelope * cos(frequency * dt)
            let s = envelope * sin(frequency * dt) / frequency
            let stiffness = decay * decay + frequency * frequency
            var next = self
            next.position = target + offset * c + (velocity + offset * decay) * s
            next.velocity = velocity * c - (velocity * decay + offset * stiffness) * s
            return next
        }
    }

    private var crown = Spring(decay: 15, frequency: 22)
    private var boughs = Spring(decay: 11, frequency: 15)
    private var lastInput: Double?
    private var lastEvent: Double?
    private var filtered = SIMD2<Double>.zero
    private var startled = false

    mutating func begin(at now: Double) {
        // Regrabbing a settling tree shouldn't snap it upright.
        lastEvent = now
        filtered = .zero
        startled = false
    }

    mutating func move(by delta: CGPoint, at now: Double) -> Bool {
        guard let previous = lastEvent else { return false }
        let elapsed = max(now - previous, 0.001)
        lastEvent = now
        let speed = SIMD2(Double(delta.x), Double(delta.y)) / elapsed
        // Short velocity average rejects a few pixels of very fast jitter.
        filtered += (speed - filtered) * (1 - exp(-elapsed / 0.022))
        guard speed != .zero else { return false }

        // After a pause the pointer only drove the last part of the gap.
        let dt = min(elapsed, 0.05)
        let gap = max(0, now - dt - (lastInput ?? now))
        let drive = -speed / hypot(950, hypot(speed.x, speed.y))
        crown = crown.after(gap).after(dt, toward: drive)
        boughs = boughs.after(gap).after(dt, toward: drive)
        lastInput = now

        guard !startled, hypot(filtered.x, filtered.y) > 1400 else { return false }
        startled = true
        return true
    }

    mutating func end(at now: Double) {
        // No release impulse: a pause before mouse-up already counts as rest.
        lastEvent = nil
    }

    func sample(at now: Double) -> SIMD4<Float> {
        guard let lastInput, active(at: now) else { return .zero }
        let dt = max(0, now - lastInput)
        let a = crown.after(dt).position
        let b = boughs.after(dt).position
        // Model-space X/Z displacements. Bound even an abrupt reversal to
        // leave room for the star and the widest pair of glass ornaments.
        func bounded(_ x: Double) -> Float { Float(max(-1, min(1, x))) }
        return SIMD4(bounded(a.x) * 34, bounded(a.y) * 8,
                     bounded(b.x) * 7, bounded(b.y) * 6)
    }

    func active(at now: Double) -> Bool {
        guard let lastInput else { return false }
        return now - lastInput < 0.72
    }
}
