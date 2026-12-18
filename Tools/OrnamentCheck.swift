// swiftc Sources/OrnamentMotion.swift Tools/OrnamentCheck.swift -o build/OrnamentCheck
@main
struct OrnamentCheck {
    static func main() {
        for i in 0..<8 {
            var motion = OrnamentMotion()
            precondition(!motion.active(at: 0) && motion.sample(at: 0) == .zero)
            motion.tap(i, at: 1)
            precondition(motion.active(at: 1) && motion.sample(at: 1) == .zero)
            var first = motion.sample(at: 1.1)
            precondition(abs(first[i]) > 0.2 && first[i] * motion.sample(at: 1.3)[i] < 0)
            first[i] = 0
            precondition(first == .zero)
            precondition(abs(motion.sample(at: 2)[i]) < 0.02)
            precondition(!motion.active(at: 3) && motion.sample(at: 3) == .zero)

            for tick in 0..<600 {
                let now = 4 + Double(tick) / 120
                let before = motion.sample(at: now)
                if tick % 7 == 0 {
                    motion.tap(i, at: now)
                    precondition(motion.sample(at: now) == before)
                }
                precondition(abs(before[i]) <= 0.42)
            }
            precondition(!motion.active(at: 11) && motion.sample(at: 11) == .zero)
        }
        print("Eight ornament swings: isolation, rebound, retap continuity, bounds and rest passed.")
    }
}
