import Foundation

struct OrnamentMotion {
    private struct Swing {
        var start = -Double.infinity
        var phase = SIMD2<Double>.zero

        func active(at now: Double) -> Bool {
            (0..<2).contains(now - start)
        }

        // The angle and its quadrature rotate together under an exponential
        // envelope. Sampling never advances the clock or accumulates frame error.
        func state(at now: Double, bell: Bool) -> SIMD2<Double> {
            guard active(at: now) else { return .zero }
            let t = now - start
            let a = t * (bell ? 18 : 13)
            let c = cos(a), s = sin(a)
            return SIMD2(phase.x * c + phase.y * s, phase.y * c - phase.x * s) * exp(-3.4 * t)
        }
    }

    private var swings = Array(repeating: Swing(), count: 8)
    private var daily = Array(repeating: Swing(), count: PartIDs.dailyItemCount)

    mutating func tapDaily(_ item: Int, at now: Double) {
        guard daily.indices.contains(item), !daily[item].active(at: now) else { return }
        daily[item] = Swing(start: now, phase: SIMD2(0, -0.16))
    }

    func dailyAngles(at now: Double) -> SIMD32<Float> {
        var result = SIMD32<Float>.zero
        for i in daily.indices where daily[i].active(at: now) {
            result[i] = Float(daily[i].state(at: now, bell: false).x)
        }
        return result
    }

    mutating func tap(_ index: Int, at now: Double) {
        guard swings.indices.contains(index) else { return }
        var phase = swings[index].state(at: now, bell: index >= 6)
        // Kick outward from rest. On a retap, reinforce the current swing
        // without changing its position or letting the amplitude exceed 24°.
        let limit = 24 * Double.pi / 180
        let room = sqrt(max(0, limit * limit - phase.x * phase.x))
        phase.y = (phase.y > 0 ? 1 : -1) * min(room, abs(phase.y) + 0.36)
        swings[index] = Swing(start: now, phase: phase)
    }

    func sample(at now: Double) -> SIMD8<Float> {
        var angles = SIMD8<Float>.zero
        for i in swings.indices {
            angles[i] = Float(swings[i].state(at: now, bell: i >= 6).x)
        }
        return angles
    }

    func active(at now: Double) -> Bool {
        swings.contains { $0.active(at: now) } || daily.contains { $0.active(at: now) }
    }
}
