import Foundation

@main
struct AmbientCheck {
    static func main() {
        var clock = AmbientEffects(seed: 72)
        precondition(clock.sample(at: 0) == .zero)
        precondition(clock.sample(at: 119) == .zero)
        var began: (Double, SIMD4<Float>)?
        for t in 120...240 {
            let frame = clock.sample(at: Double(t))
            if frame.x > 0 { began = (Double(t), frame); break }
        }
        let (start, frame) = began!
        let effect = AmbientEffect(rawValue: Int(frame.x))!
        precondition(clock.sample(at: start + effect.duration) == .zero)
        precondition(clock.sample(at: start + effect.duration + 119) == .zero)

        for effect in AmbientEffect.allCases {
            clock.setAutomatic(false)
            clock.play(effect)
            precondition(clock.sample(at: 500).y == 0)
            precondition(clock.sample(at: 501, idle: false).x == Float(effect.rawValue))
            precondition(clock.sample(at: 500 + effect.duration) == .zero)
            precondition(clock.sample(at: 1000) == .zero)
            clock.play(effect)
            precondition(clock.sample(at: 1101, allowed: false) == .zero)
            precondition(clock.sample(at: 1102) == .zero)
        }

        clock.setAutomatic(true)
        clock.play(.starlight)
        clock.interact(at: 1501)
        precondition(clock.sample(at: 1501) == .zero)
        precondition(clock.sample(at: 1530) == .zero)
        clock.reset()
        precondition(clock.sample(at: 9000) == .zero, "Resume must not replay a missed effect")
        clock.play(.starlight)
        let delayed = clock.sample(at: 10000)
        precondition(delayed.x == 2 && delayed.y == 0,
                     "Delayed first frame must not consume the preview")
        precondition(clock.sample(at: 10012) == .zero)
        clock.play(.snow)
        _ = clock.sample(at: 10500)
        clock.interact(at: 10501)
        precondition(clock.sample(at: 10560).x == 1, "Interacting must not wipe the accumulated snow")
        for time in 11000...11400 {
            precondition(clock.sample(at: Double(time), idle: false) == .zero,
                         "A held gesture must not become idle just because the pointer stopped")
        }

        var a = AmbientEffects(seed: 42), b = AmbientEffects(seed: 42)
        for time in stride(from: 0.0, through: 2000.0, by: 0.5) {
            precondition(a.sample(at: time) == b.sample(at: time))
        }
        print("Ambient scheduling passed: idle delay, all durations, manual preview, cancellation, resume and deterministic seed")
    }
}
