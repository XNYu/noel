import Foundation

@main
struct DragCheck {
    // Replay 200 ms of constant screen velocity independently of render ticks.
    static func replay(hz: Int, speed: Double, expectedFlings: Int) -> DragMotion {
        var motion = DragMotion()
        motion.begin(at: 0)
        precondition(!motion.active(at: 0) && motion.sample(at: 0) == .zero)
        var flings = 0
        let step = CGPoint(x: speed / Double(hz), y: speed / Double(2 * hz))
        for i in 1...hz/5 {
            if motion.move(by: step, at: Double(i) / Double(hz)) { flings += 1 }
        }
        let pose = motion.sample(at: 0.2)
        precondition(pose.x < pose.z && pose.z < 0 && pose.y < 0 && pose.w < 0)
        precondition(flings == expectedFlings)
        motion.end(at: 0.2)
        precondition(motion.sample(at: 0.2) == pose)
        return motion
    }

    static func main() {
        let reference = replay(hz: 60, speed: 600, expectedFlings: 0)
        for hz in [30, 60, 120, 240] {
            let slow = replay(hz: hz, speed: 600, expectedFlings: 0)
            _ = replay(hz: hz, speed: 2400, expectedFlings: 1)
            for time in [0.2, 0.24, 0.32, 0.5, 1.0] {
                let difference = slow.sample(at: time) - reference.sample(at: time)
                for i in 0..<4 { precondition(abs(difference[i]) < 0.0001) }
            }
        }

        var motion = DragMotion()
        motion.begin(at: 0)
        precondition(!motion.move(by: CGPoint(x: 3, y: 0), at: 0))
        precondition(motion.move(by: CGPoint(x: 80, y: 0), at: 0.016))
        // The crown springs back before the lower tier catches up.
        let rebound = motion.sample(at: 0.18)
        precondition(rebound.x > 0 && rebound.z < 0 && rebound.y == 0 && rebound.w == 0)
        motion.end(at: 0.18)
        motion.begin(at: 0.18)
        precondition(motion.sample(at: 0.18) == rebound)
        precondition(motion.move(by: CGPoint(x: 0, y: -100), at: 0.2))
        precondition(motion.sample(at: 0.24).y > 0)
        precondition(!motion.active(at: 1) && motion.sample(at: 1) == .zero)
        motion.end(at: 1)
        precondition(!motion.active(at: 1) && motion.sample(at: 1) == .zero)
        print("Drag response passed at 30, 60, 120 and 240 Hz")
    }
}
