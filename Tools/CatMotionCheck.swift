// swiftc -swift-version 6 Sources/{CatMotion,CatRig}.swift Tools/CatMotionCheck.swift -o build/CatMotionCheck
import Foundation
import simd

@main
struct CatMotionCheck {
    static func checkRest(_ p: CatPerformance) {
        precondition(p.playback == .zero && p.body == .zero && p.detail == .zero)
        precondition(p.stretch == .zero && p.groom == .zero && p.curl == .zero)
        precondition(p.follow == .zero && p.paws == .zero && p.secondary == CatSecondary())
    }

    static func checkSecondary(_ action: CatAction) {
        let rest = CatSecondary()
        precondition(MemoryLayout<CatSecondary>.stride == 160 && rest.ears == .zero)
        precondition(rest[0] == SIMD4(126,-100,261,0))
        precondition(distance(rest[8], SIMD4(53.764,-246.198,169,0)) < 0.01)

        var start = CatMotion(seed: 7)
        checkRest(start.performance)
        start.perform(action, at: 0)
        var fast = start, slow = start
        var maxLag: Float = 0, maxEar: Float = 0
        for tick in 0...840 {
            let t = Double(tick)/120
            let raw = fast.sample(at: t)
            let q = fast.performance.secondary
            precondition(fast.active(at: t) == (t < action.duration))
            if tick % 4 == 0 {
                precondition(slow.sample(at: t) == raw)
                precondition(slow.performance.playback == fast.performance.playback)
                let other = slow.performance.secondary
                precondition(distance(q.ears,other.ears) < 0.002)
                for i in 0...8 { precondition(distance(q[i],other[i]) < 0.5) }
                _ = slow.sample(at: t)
                precondition(slow.performance.secondary == other, "Repeated sample advanced the rig")
            }

            // A cold preview gives the guide without inertia. The live tail
            // should trail that guide, but preserve each articulated length.
            var preview = start
            _ = preview.sample(at: t)
            let guide = preview.performance.secondary
            precondition(guide.ears == .zero && q[0] == guide[0])
            maxLag = max(maxLag,distance(q[8],guide[8]))
            maxEar = max(maxEar,length(q.ears))
            for i in 1...8 {
                let error = distance(q[i-1],q[i]) - distance(guide[i-1],guide[i])
                precondition(abs(error) < 0.5 && q[i].w == 0)
            }
        }
        checkRest(fast.performance)
        checkRest(slow.performance)
        if action == .swish {
            // The baked brush moves independently of the procedural rig.
            precondition(maxLag == 0 && maxEar == 0)
            return
        }
        precondition(maxLag > 0.1 && maxLag < 30 && maxEar > 0.001 && maxEar < 0.1)
        print("Cat rig:", action, "30/120 Hz, peak tip lag:", maxLag, "ear response:", maxEar)
    }

    static func checkClip(_ action: CatAction, duration: Double, first: Float, last: Float) {
        precondition(action.duration == duration)
        for phase in [-0.1, 0, 0.125, 0.5, 0.999, 1, 1.2] {
            let clock = CatPerformance(action, elapsed: phase*duration).playback
            let expected = first + (last-first)*Float(min(1, max(0, phase)))
            precondition(abs(clock.x-expected) < 0.0001 && clock.y == 0 && clock.highHalf == .zero)
        }
        var previous = CatPerformance()
        for tick in 0...Int(duration * 120) + 1 {
            let p = CatPerformance(action, elapsed: Double(tick)/120)
            precondition(p.curl == .zero && p.paws == .zero && p.detail.highHalf == .zero)
            precondition(p.body.y == 0 && p.body.w == 0 && p.stretch == .zero)
            for delta in [p.body-previous.body, p.stretch-previous.stretch, p.detail-previous.detail,
                          p.groom-previous.groom, p.follow-previous.follow] {
                precondition(delta.min() > -0.07 && delta.max() < 0.07)
            }
            previous = p
        }
        precondition(previous.body == .zero && previous.stretch == .zero && previous.detail == .zero)
        precondition(previous.groom == .zero && previous.follow == .zero)
        checkSecondary(action)
    }

    static func checkBreathing(_ pose: SIMD8<Float>, at t: Double) {
        var expected = SIMD8<Float>.zero
        expected[0] = Float(0.5 - 0.5*cos(t * .pi / 2))
        precondition(pose == expected, "Unexpected sleeping pose at \(t): \(pose)")
    }

    static func checkIdle() {
        for t in [-1.0, 0, 1, 4, 300] { checkRest(CatPerformance(.sleep, elapsed: t)) }
        var idle = CatMotion(seed: 23)
        var delayed = idle
        var firstSwish: Double?
        var completed = false
        for tick in 0...306*30 {
            let t = Double(tick)/30
            let pose = idle.sample(at: t)
            let p = idle.performance
            if idle.active(at: t) {
                if firstSwish == nil { firstSwish = t }
                precondition((300...450).contains(p.playback.x))
                precondition(p.body == .zero && p.groom == .zero && p.detail == .zero)
                checkBreathing(pose, at: t)
            } else {
                if let first = firstSwish, !completed {
                    precondition(abs(t-first-CatAction.swish.duration) < 0.04)
                    completed = true
                }
                checkBreathing(pose, at: t)
                precondition(p.playback == .zero && p.body == .zero && p.detail == .zero)
            }
            if tick % 30 == 0 { delayed.interacted(at: t) }
            checkBreathing(delayed.sample(at: t), at: t)
            checkRest(delayed.performance)
            precondition(!delayed.active(at: t))
        }
        precondition(completed && (120...240).contains(firstSwish ?? -1))
        // Interaction postpones tail movement without cancelling it.
        for tick in 1...241*30 {
            let t = 306 + Double(tick)/30
            _ = delayed.sample(at: t)
            if (300..<450).contains(delayed.performance.playback.x) { return }
        }
        preconditionFailure("Tail movement did not resume after interaction")
    }

    static func checkTransitions() {
        // Interrupt between refreshes and use the outgoing sample at event time.
        var cat = CatMotion(seed: 9)
        cat.perform(.swish, at: 0)
        _ = cat.sample(at: 1.52)
        let t = 1.65
        let outgoing = CatPerformance(.swish, elapsed: t).playback.x
        cat.perform(.yawn, at: t)
        _ = cat.sample(at: t)
        precondition(cat.performance.playback == SIMD4(450,outgoing,1,0))

        // Sleep during an unfinished crossfade must preserve both samples.
        var nested = cat
        let again = t + 0.17
        _ = nested.sample(at: again)
        var mix = nested.performance.playback
        precondition(mix.x > 450 && mix.y == outgoing && mix.z > 0 && mix.z < 1)
        nested.perform(.sleep, at: again)
        _ = nested.sample(at: again)
        precondition(nested.performance.playback == mix)
        for tick in 1...36 {
            _ = nested.sample(at: again + Double(tick)/120)
            let next = nested.performance.playback
            precondition((450...mix.x).contains(next.x) && next.y == outgoing)
            precondition((0...mix.z).contains(next.z) && next.w == 0)
            mix = next
        }
        checkBreathing(nested.sample(at: again+1), at: again+1)
        checkRest(nested.performance)
        precondition(!nested.active(at: again+1))
        _ = cat.sample(at: t+1.6)
        precondition(cat.performance.body.x == 1 && cat.performance.detail.x == 1)
        precondition(cat.performance.playback == CatPerformance(.yawn, elapsed: 1.6).playback)

        // Settle from a raised tail directly into sleep.
        var swish = CatMotion(seed: 9)
        swish.perform(.swish, at: 0)
        let pose = swish.sample(at: 2.24)
        let before = swish.performance
        swish.perform(.sleep, at: 2.24)
        precondition(swish.sample(at: 2.24) == pose)
        precondition(swish.performance.body == before.body && swish.performance.groom == before.groom)
        precondition(swish.performance.detail == before.detail)
        _ = swish.sample(at: 2.4)
        precondition(swish.active(at: 2.4) && swish.performance.playback == SIMD4(0,before.playback.x,0.5,0))
        precondition(swish.performance.body == .zero && swish.performance.groom == .zero)
        checkBreathing(swish.sample(at: 3), at: 3)
        checkRest(swish.performance)
        precondition(!swish.active(at: 3))
    }

    static func main() {
        precondition(CatAction.allCases == [.sleep, .yawn, .swish])
        checkClip(.yawn, duration: 3.4, first: 450, last: 540)
        checkClip(.swish, duration: 5, first: 300, last: 450)
        checkTransitions()
        checkIdle()
        print("Cat: breathing, yawn, swish, crossfades and idle scheduling passed")
    }
}
