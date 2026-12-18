import Foundation

enum CatAction: Int, CaseIterable {
    case sleep, yawn, swish

    var title: String {
        switch self {
        case .sleep: "Sleep"
        case .yawn: "Yawn"
        case .swish: "Tail Swish"
        }
    }

    var duration: Double {
        switch self {
        case .sleep: 4 // One breath; the resting state itself has no deadline.
        case .yawn: 3.4
        case .swish: 5
        }
    }

    // Adjacent clips share their closed, resting endpoint.
    fileprivate var samples: ClosedRange<Float> {
        switch self {
        case .sleep: 0...0
        case .swish: 300...450
        case .yawn: 450...540
        }
    }
}

// Both the Paws clock and the procedural rig follow elapsed time, not refreshes.
struct CatPerformance {
    var playback = SIMD4<Float>.zero // current sample, outgoing sample, outgoing weight, reserved
    var body = SIMD4<Float>.zero  // yawn, stretch, reserved rig channels
    var detail = SIMD4<Float>.zero // tongue, cheek stroke, reach, box wobble
    // Keep follow-through independent of the spine: paws lead, tails settle last.
    var stretch = SIMD4<Float>.zero
    var groom = SIMD4<Float>.zero // paw lift, return arc, nuzzle, signed paw flex
    var curl = SIMD4<Float>.zero
    var follow = SIMD4<Float>.zero // look ahead, ear fold, weight shift, tail tip
    var paws = SIMD4<Float>.zero // toe lift, lateral bat, return arc, supporting paw tuck
    var secondary = CatSecondary()
    var gift = 0

    init() {}

    init(_ action: CatAction, elapsed t: Double) {
        let samples = action.samples
        let phase = max(0, min(t/action.duration, 1))
        playback.x = samples.lowerBound + Float(phase * Double(samples.upperBound - samples.lowerBound))
        // Keep the original seconds-based channels for the procedural rig.
        guard (0..<action.duration).contains(t) else { return }
        func ease(_ a: Double, _ b: Double) -> Float {
            let u = Float(max(0, min(1, (t-a)/(b-a))))
            return u*u*(3-2*u)
        }
        func pulse(_ a: Double, _ b: Double, _ c: Double, _ d: Double) -> Float {
            ease(a,b) * (1-ease(c,d))
        }
        // Analytic damped response keeps follow-through identical at idle and 120 Hz.
        func settle(_ start: Double) -> Float {
            let age = max(0, t-start)
            return Float(sin(9*age)*exp(-5*age)) * ease(start,start+0.09) * (1-ease(start+0.7,start+1.1))
        }
        switch action {
        case .sleep: break
        case .yawn:
            body.x = pulse(0,1.35,1.94,3.4)
            detail.x = pulse(0.48,1.45,1.85,2.68)
            follow.y = pulse(0.53,1.28,1.86,2.69) - 0.19*settle(2.1)
            follow.z = pulse(0,0.88,1.28,2.37) - 0.24*pulse(2.08,2.56,2.61,3.37)
            follow.w = 0.28*pulse(0.8,1.6,1.75,3.08)
        case .swish:
            // The Paws mesh carries the whole tail motion.
            break
        }
    }
}

/// Sample the monotonic clock at the ambient frame rate even when asleep.
struct CatMotion {
    private var seed: UInt64
    private var idleDeadline: Double?
    private var playing: (action: CatAction, start: Double)?
    private var interrupted = CatPerformance()
    private var prior = CatPerformance()
    private static let velocityStep = 1.0/240
    private let transition = 0.32
    private var fadeStart = -Double.infinity
    private var rig = CatRig()
    private(set) var performance = CatPerformance()

    init() { self.init(seed: .random(in: .min ... .max)) }
    init(seed: UInt64) { self.seed = seed }

    mutating func interacted(at now: Double) {
        if let due = idleDeadline { idleDeadline = max(due, now + 30) }
    }

    mutating func perform(_ action: CatAction, at now: Double) {
        idleDeadline = nil
        captureTransition(at: now)
        // A second interruption needs both sample slots until recovery finishes.
        let delay = interrupted.playback.z > 0 ? transition : 0
        playing = action == .sleep ? nil : (action, now + delay)
    }

    private mutating func advance(at now: Double) {
        if let current = playing, now >= current.start + current.action.duration {
            playing = nil
        }
        if idleDeadline == nil {
            seed = seed &* 6364136223846793005 &+ 1442695040888963407
            idleDeadline = now + 120 + 120 * Double(seed >> 32) / Double(UInt32.max)
        } else if let due = idleDeadline, now >= due, !active(at: now) {
            perform(.swish, at: now)
        }
        updatePerformance(at: now)
    }

    private mutating func captureTransition(at now: Double) {
        // A clip starting from rest already has an eased takeoff. Applying a
        // second fade there creates a dead spot followed by a burst of speed.
        if playing == nil && now >= fadeStart + transition {
            interrupted = CatPerformance()
            prior = CatPerformance()
            fadeStart = -.infinity
            return
        }
        // Sample the outgoing clip at event time, not at the previous refresh.
        // Include any unfinished blend when gestures interrupt each other.
        updatePerformance(at: now-Self.velocityStep)
        let earlier = performance
        updatePerformance(at: now)
        prior = earlier
        interrupted = performance
        fadeStart = now
    }

    private mutating func updatePerformance(at now: Double) {
        performance = playing.map {
            CatPerformance($0.action, elapsed: now - $0.start)
        } ?? CatPerformance()
        let age = now - fadeStart
        guard age < transition else { return }
        let u = Float(max(0, age / transition))
        let fade = u*u*(3-2*u)
        // Blend poses, never absolute indices across unrelated clips. If an
        // unfinished blend was interrupted, ease its incoming clip back to
        // its own first sample while the original outgoing weight dies away.
        let from = interrupted.playback
        if from.z > 0 {
            let start = CatAction.allCases.first {
                $0.samples.lowerBound < from.x && from.x < $0.samples.upperBound
            }?.samples.lowerBound ?? from.x
            performance.playback.x = from.x + (start-from.x)*fade
            performance.playback.y = from.y
            performance.playback.z = from.z * (1-fade)
        } else {
            performance.playback.y = from.x
            performance.playback.z = 1-fade
        }
        // Hermite velocity offset: carry momentum briefly, then land exactly
        // on the incoming clip. Bound unipolar channels at anatomical limits.
        let coast = Float(transition/Self.velocityStep)*u*(1-u)*(1-u)
        func blend(_ key: KeyPath<CatPerformance, SIMD4<Float>>,
                   low: SIMD4<Float> = .zero, high: SIMD4<Float> = .one) -> SIMD4<Float> {
            let start = interrupted[keyPath: key]
            let delta = start-prior[keyPath: key]
            let value = start + (performance[keyPath: key]-start)*fade + delta*coast
            return value.clamped(lowerBound: low, upperBound: high)
        }
        performance.body = blend(\.body)
        performance.detail = blend(\.detail)
        performance.groom = blend(\.groom, low: SIMD4(0,0,-0.1,-0.45), high: SIMD4(1,1,1.1,0.45))
        performance.follow = blend(\.follow, low: SIMD4(0,-1,-1,-1))
    }

    func active(at now: Double) -> Bool {
        playing != nil || now < fadeStart + transition
    }

    mutating func sample(at now: Double) -> SIMD8<Float> {
        advance(at: now)
        var pose = SIMD8<Float>.zero
        pose[0] = Float(0.5 - 0.5 * cos(now * .pi / 2))
        let fold = performance.follow.y
        pose[1] = -0.20 * fold * (1-performance.body.z)
        pose[2] = 0.26 * fold
        performance.secondary = rig.sample(at: now, pose: pose, performance: performance)
        return pose
    }
}
