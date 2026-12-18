import AppKit

@MainActor
final class Turntable: NSObject, @preconcurrency CAMetalDisplayLinkDelegate {
    enum WindEffect: Int, CaseIterable { case lights, spin, gifts }

    private let renderer: ToonRenderer
    private let surface: CAMetalLayer
    private let link: CAMetalDisplayLink
    private static let rotating = CAFrameRateRange(minimum: 60, maximum: 120, preferred: 120)
    private static let idle = CAFrameRateRange(minimum: 10, maximum: 15, preferred: 12)
    private static let ambientRate = CAFrameRateRange(minimum: 30, maximum: 30, preferred: 30)
    // Ambient breathing still ticks under Low Power Mode, just less often.
    private static let lowPowerIdle = CAFrameRateRange(minimum: 6, maximum: 8, preferred: 6)
    private var cat = CatMotion()
    private var ambient = AmbientEffects()
    private var giftTap: (part: Int, start: Double)?
    var gifts = UserDefaults.standard.bool(forKey: "gifts") {
        didSet {
            if !gifts { giftTap = nil }
            requestFrame()
        }
    }
    private var ornaments = OrnamentMotion()
    private var drag = DragMotion()
    private var reduce = NSWorkspace.shared.accessibilityDisplayShouldReduceMotion
    var coat = Coat(rawValue: UserDefaults.standard.integer(forKey: "coat")) ?? .orange {
        didSet { requestFrame() }
    }
    private var angle: Float = 0
    private var start: Double?
    private var duration = 0.0
    private var windEffect = WindEffect.lights
    var chooseReaction: () -> Int = { Int.random(in: 0..<3) }
    private var twinkle = false
    private var fastUntil = 0.0
    private var suspended = false
    private var lowPower = false
    private var returning: (target: Float, delta: Float, start: Double?, duration: Double)?
    private var revision: UInt = 0
    private var previewStart: Double?
    var onFailure: ((Error) -> Void)?
    var onParcel: (() -> Void)?
    /// Called on the display tick whenever the drawn angle changes.
    var onAngle: ((Float) -> Void)?
    var interactionHeld: () -> Bool = { false }
    private var reportedAngle = Float.nan
    var currentAngle: Float { angle }
    var reducesMotion: Bool { reduce }
    var automaticEffects: Bool {
        get { ambient.automatic }
        set { ambient.setAutomatic(newValue); requestFrame() }
    }
    private(set) var daily = SIMD32<Float>(repeating: -1)
    private var transfer: (item: Int, from: SIMD4<Float>, start: Double?)?
    private var movingAnchor = SIMD4<Float>.zero

    func decorate(_ layout: SIMD32<Float>) {
        guard layout != daily else { return }
        ambient.interact(at: CACurrentMediaTime())
        for item in 0..<PartIDs.dailyItemCount where daily[item] != layout[item] {
            if !reduce && daily[item] >= 0 && layout[item] >= 0 {
                // A quick second swap starts from the last displayed pose.
                if transfer?.item != item {
                    movingAnchor = BranchSites.anchors[Int(daily[item])]
                }
                transfer = (item, movingAnchor, nil)
            } else if transfer?.item == item {
                transfer = nil
            }
        }
        daily = layout
        requestFrame()
    }

    func portrait(_ item: Int) throws -> CGImage? { try renderer.portrait(item: item) }

    /// Present a fresh frame after the host changes layers above the model.
    /// A paused Reduce Motion link would otherwise keep showing an older drawable.
    func redraw() { requestFrame() }

    init(layer: CALayer, resources: URL) throws {
        renderer = try ToonRenderer(resources: resources)
        surface = renderer.makeLayer()
        link = CAMetalDisplayLink(metalLayer: surface)
        super.init()
        ambient.setAutomatic(UserDefaults.standard.object(forKey: "ambientEffects") as? Bool ?? true)
        layer.contents = nil
        layer.addSublayer(surface)
        link.delegate = self
        link.isPaused = true
        link.add(to: .main, forMode: .common)
    }

    func stop() {
        revision &+= 1
        link.invalidate()
        surface.removeFromSuperlayer()
    }

    /// Host-driven energy state. While suspended (screens asleep, session
    /// locked/inactive, app hidden, or panel occluded) no frames are rendered
    /// and the display link stays paused. Resuming asks for a fresh frame.
    func setSuspended(_ suspended: Bool) {
        guard self.suspended != suspended else { return }
        self.suspended = suspended
        ambient.reset()
        if suspended {
            link.isPaused = true
        } else {
            requestFrame()
        }
    }

    /// Low Power Mode only lowers the ambient idle frame rate; moving frames,
    /// the breathing lights and reduce-motion pausing behave as before.
    func setLowPower(_ lowPower: Bool) {
        // The next display-link callback (or the next requestFrame after a
        // pause) picks up the new ambient range. Do not wake the link for it.
        self.lowPower = lowPower
    }

    func front(preview: Bool = false) {
        showFace(0, preview: preview)
    }

    func showFace(_ face: Int, preview: Bool = false) {
        show(angle: BranchSites.angle(face), preview: preview)
    }

    /// Spring-loaded quarter turns while carrying a keepsake. Repeats chain
    /// from the pending target so a held edge keeps stepping evenly.
    func spin(by radians: Float) {
        let base = returning?.target ?? angle
        show(angle: (base + radians).remainder(dividingBy: 2 * .pi))
    }

    private func show(angle target: Float, preview: Bool = false) {
        if returning?.target == target && !preview && !reduce { return }
        ambient.interact(at: CACurrentMediaTime())
        previewStart = nil
        returning = nil
        let shortest = atan2(sin(angle - target), cos(angle - target))
        if preview || reduce || abs(shortest) < 0.001 {
            angle = target
            if preview && !reduce { previewStart = CACurrentMediaTime() }
        } else {
            returning = (target, shortest, nil, 0.23 + 0.14 * Double(abs(shortest)))
        }
        requestFrame()
    }

    func prepareInteraction() {
        ambient.interact(at: CACurrentMediaTime())
        guard !reduce else { return }
        cat.interacted(at: CACurrentMediaTime())
        // Wake the display link on the first press, before a drag or double-click.
        fastUntil = CACurrentMediaTime() + NSEvent.doubleClickInterval + 0.1
        requestFrame()
    }

    func turn(by radians: Float) {
        ambient.interact(at: CACurrentMediaTime())
        cat.interacted(at: CACurrentMediaTime())
        previewStart = nil
        returning = nil
        angle = (angle + radians).truncatingRemainder(dividingBy: 2 * .pi)
        fastUntil = CACurrentMediaTime() + 0.12
        requestFrame()
    }

    func setLights(_ lights: Bool, reduceMotion: Bool = NSWorkspace.shared.accessibilityDisplayShouldReduceMotion) {
        if reduce != reduceMotion { giftTap = nil }
        reduce = reduceMotion
        twinkle = lights && !reduce
        if reduce {
            ambient.reset()
            transfer = nil
            fastUntil = 0
            duration = 0
            start = nil
            cat = CatMotion()
            ornaments = OrnamentMotion()
            drag = DragMotion()
            if returning != nil || previewStart != nil { angle = returning?.target ?? 0 }
            previewStart = nil
            returning = nil
        }
        requestFrame()
    }

    func wind() {
        guard !reduce, duration == 0 else { return }
        ambient.interact(at: CACurrentMediaTime())
        windEffect = WindEffect.allCases[chooseReaction()]
        start = nil
        duration = 3
        if windEffect == .spin {
            previewStart = nil
            returning = (angle, -2 * .pi, nil, duration)
        }
        requestFrame()
    }

    func part(at p: CGPoint) -> Int { renderer.part(at: p) }

    func perform(_ action: CatAction) {
        guard !reduce else { return }
        ambient.interact(at: CACurrentMediaTime())
        cat.perform(action, at: CACurrentMediaTime())
        requestFrame()
    }

    func playAmbient(_ effect: AmbientEffect) {
        guard !reduce, !suspended else { return }
        ambient.play(effect)
        requestFrame()
    }

    func tap(part: Int) {
        let now = CACurrentMediaTime()
        ambient.interact(at: now)
        switch part {
        case _ where gifts && PartIDs.isGiftBox(part):
            onParcel?()
            guard part != PartIDs.parcel, giftTap == nil else { return }
            let box = PartIDs.giftLids.contains(part) ? part - PartIDs.giftLidOffset : part
            giftTap = (box, now)
            if reduce {
                // Two still frames, not an animation or a polling timer.
                DispatchQueue.main.asyncAfter(deadline: .now()+0.6) { [weak self] in
                    guard let self, self.giftTap?.start == now else { return }
                    self.giftTap = nil
                    self.requestFrame()
                }
            }
        case _ where reduce: return
        case PartIDs.catBody, PartIDs.catAppendages:
            guard !cat.active(at: now) else { return }
            let action = CatAction.allCases[chooseReaction()]
            if action != .sleep { cat.perform(action, at: now) }
        case PartIDs.ornaments: ornaments.tap(part - PartIDs.ornaments.lowerBound, at: now)
        case PartIDs.dailyItems:
            let index = part - PartIDs.dailyItems.lowerBound
            guard daily[index] >= 0 else { return }
            ornaments.tapDaily(index, at: now)
        default: return
        }
        requestFrame()
    }

    func beginMove() {
        ambient.interact(at: CACurrentMediaTime())
        drag.begin(at: CACurrentMediaTime())
    }

    func move(by delta: CGPoint) {
        guard !reduce else { return }
        let now = CACurrentMediaTime()
        ambient.interact(at: now)
        cat.interacted(at: now)
        _ = drag.move(by: delta, at: now)
        requestFrame()
    }

    func endMove() { drag.end(at: CACurrentMediaTime()) }

    func hitsKey(_ p: CGPoint) -> Bool {
        let x = 341 + 267 * cos(angle)
        let y = 512 - 360 * 0.98953 + 267 * sin(angle) * 0.14433
        return sin(angle) < 0.56 && abs(p.x - CGFloat(x)) < 44 && abs(p.y - CGFloat(y)) < 56
    }

    private func pose(at now: Double) -> ScenePose {
        // Menu dismissal or a paused display link must not consume the turn.
        if duration > 0 && start == nil {
            start = now
            if windEffect == .gifts {
                for item in 0..<PartIDs.dailyItemCount where daily[item] >= 0 {
                    ornaments.tapDaily(item, at: now)
                }
            }
        }
        let elapsed = max(0, now - (start ?? now))
        if let reset = returning {
            // Start on a display tick, not at the click: waking from idle can
            // take several refreshes and must not skip the beginning of the arc.
            let first = reset.start ?? now
            returning?.start = first
            let t = Float(min(1, max(0, (now - first) / reset.duration)))
            angle = reset.target + reset.delta * (1 - t*t*(3 - 2*t))
            if t >= 1 {
                returning = nil
                fastUntil = now + 0.12
            }
        }
        if let previewStart {
            let u = min(1, (now - previewStart) / 4)
            angle = Float(-0.61 * sin(2 * .pi * u) * sin(.pi * u))
            if u >= 1 { self.previewStart = nil; angle = 0 }
        }
        if elapsed >= duration { duration = 0 }
        let winding = min(1, elapsed / 1.6)
        let key = duration > 0 && winding < 1 ? Float(4 * .pi * winding * (2 - winding)) : 0
        let pulse = twinkle || (duration > 0 && windEffect == .lights)
            ? Float(now.truncatingRemainder(dividingBy: 2 * .pi)) : -1
        let expression: SIMD8<Float> = reduce ? .zero : cat.sample(at: now)
        var scene = ScenePose(angle: angle, key: key, lights: pulse, coat: coat, cat: expression,
                              ornaments: ornaments.sample(at: now), drag: drag.sample(at: now),
                              performance: cat.performance, gifts: gifts)
        scene.daily = daily
        scene.display.x = 1
        if duration > 0 {
            switch windEffect {
            case .lights:
                scene.display.z = Float(min(1, elapsed / 0.2) * min(1, (duration - elapsed) / 1.2))
            case .spin: break
            case .gifts:
                scene.display.w = Float(sin(12 * elapsed) * exp(-1.3 * elapsed) * min(1, duration - elapsed))
            }
        }
        if let move = transfer {
            let start = move.start ?? now
            transfer?.start = start
            let t = Float(min(1, max(0, (now - start) / 0.32)))
            if t < 1 {
                let u = t*t*(3 - 2*t)
                let target = BranchSites.anchors[Int(daily[move.item])]
                movingAnchor = BranchSites.carry(from: move.from, to: target, progress: u)
                scene.daily[move.item] = -2 // Transient anchor, never a saved slot.
                scene.traveling = movingAnchor
            } else {
                transfer = nil
            }
        }
        scene.swings = ornaments.dailyAngles(at: now)
        if let tap = giftTap {
            let age = max(0, now-tap.start)
            if !reduce && age >= 0.46 {
                giftTap = nil
            } else {
                scene.gifts.z = Float(tap.part)
                scene.gifts.w = reduce ? -1 : Float(age)
            }
        }
        let idle = duration == 0 && returning == nil && previewStart == nil && transfer == nil
            && now >= fastUntil && !interactionHeld() && !cat.active(at: now)
            && !ornaments.active(at: now) && !drag.active(at: now)
        scene.ambience = ambient.sample(at: now, allowed: !reduce, idle: idle)
        return scene
    }

    private func requestFrame() {
        revision &+= 1
        // Input may change state while the panel is hidden; keep it for the
        // resume frame instead of waking the display link.
        guard !suspended else { return }
        if link.preferredFrameRateRange != Self.rotating {
            link.preferredFrameRateRange = Self.rotating
        }
        if link.isPaused { link.isPaused = false }
    }

    func metalDisplayLink(_ link: CAMetalDisplayLink, needsUpdate update: CAMetalDisplayLink.Update) {
        if suspended {
            // A callback may already be in flight when the host suspends us.
            link.isPaused = true
            return
        }
        let now = update.targetPresentationTimestamp
        let motion = pose(at: now)
        if angle != reportedAngle {
            reportedAngle = angle
            onAngle?(angle)
        }
        let moving = duration > 0 || previewStart != nil || returning != nil || transfer != nil || now < fastUntil
            || (!reduce && giftTap != nil) || cat.active(at: now) || ornaments.active(at: now) || drag.active(at: now)
            || motion.secondary != CatSecondary()
        if !moving && reduce {
            // Pausing inside this callback can discard the only frame of a
            // reset. Wait until it reaches the screen, unless input resumed.
            let submitted = revision
            let fallback = renderer.needsCompletionFallback
            update.drawable.addPresentedHandler { [weak self] drawable in
                guard drawable.presentedTime > 0 || fallback else { return }
                Task { @MainActor in
                    guard let self, self.revision == submitted else { return }
                    self.link.isPaused = true
                }
            }
        }
        do {
            try renderer.present(motion, on: update.drawable)
        } catch {
            link.isPaused = true
            onFailure?(error)
            return
        }
        // Keep tracking at display speed across gaps between pointer events.
        if !reduce {
            let rate = moving ? Self.rotating : motion.ambience.x > 0 ? Self.ambientRate
                : (lowPower ? Self.lowPowerIdle : Self.idle)
            if link.preferredFrameRateRange != rate { link.preferredFrameRateRange = rate }
        }
    }
}
