import Foundation

enum AmbientEffect: Int, CaseIterable {
    case snow = 1, starlight, fireflies

    var title: String {
        switch self {
        case .snow: "Snowfall"
        case .starlight: "Starlight"
        case .fireflies: "Fireflies"
        }
    }

    var duration: Double {
        switch self {
        case .snow: 110
        case .starlight: 12
        case .fireflies: 15
        }
    }
}

/// One short effect at a time, driven by the renderer's monotonic clock.
struct AmbientEffects {
    private(set) var automatic = true
    private var random: UInt64
    private var next: Double?
    private var current: (effect: AmbientEffect, start: Double?, seed: Float)?

    init(seed: UInt64 = .random(in: .min ... .max)) { random = seed }

    private mutating func draw() -> Double {
        random = random &* 6364136223846793005 &+ 1442695040888963407
        return Double(random >> 32) / Double(UInt32.max)
    }

    mutating func setAutomatic(_ enabled: Bool) {
        automatic = enabled
        reset()
    }

    mutating func reset() {
        current = nil
        next = nil
    }

    mutating func interact(at now: Double) {
        if current?.effect == .snow { return }
        current = nil
        next = max(next ?? now + 120 + 120 * draw(), now + 30)
    }

    mutating func play(_ effect: AmbientEffect) {
        current = (effect, nil, Float(draw()))
        next = nil
    }

    mutating func sample(at now: Double, allowed: Bool = true, idle: Bool = true) -> SIMD4<Float> {
        guard allowed else {
            reset()
            return .zero
        }
        if let playing = current {
            let start = playing.start ?? now
            current?.start = start
            let elapsed = max(0, now - start)
            if elapsed < playing.effect.duration {
                return SIMD4(Float(playing.effect.rawValue), Float(elapsed), playing.seed, 0)
            }
            current = nil
        }
        guard automatic, idle else {
            next = nil
            return .zero
        }
        if next == nil { next = now + 120 + 120 * draw() }
        if now >= next! {
            let choices = AmbientEffect.allCases
            let choice = min(choices.count - 1, Int(draw() * Double(choices.count)))
            play(choices[choice])
            return sample(at: now)
        }
        return .zero
    }
}
