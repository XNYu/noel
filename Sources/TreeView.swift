import AppKit

enum CarryPhase { case begin, move, end }

/// Gift gestures on the tree itself: lifting a hung keepsake and tapping a spot.
@MainActor
protocol TreeGiftGestures: AnyObject {
    var isInteracting: Bool { get }
    /// The keepsake a pressed part lifts, or nil when it cannot be carried.
    func carryItem(for part: Int) -> Int?
    func carry(_ item: Int, phase: CarryPhase, screen: CGPoint)
    /// A plain click while a keepsake is chosen. True when it placed the keepsake.
    func pick(at canvas: CGPoint) -> Bool
    func hover(tree inside: Bool)
    /// The 3D model was created or removed, including after a renderer failure.
    func modelChanged()
}

@MainActor
final class TreeView: NSView {
    static let canvas = CGSize(width: 682, height: 1024)
    // The source art uses a top-left origin. Core Animation uses bottom-left.
    private let keyFrame = CGRect(x: 552, y: 102, width: 72, height: 102)
    private let painting = CALayer()
    private let original: CGImage
    private(set) var model: Turntable?
    private let key = CALayer()
    private let cutout = CAShapeLayer()
    private var bulbs: [CAGradientLayer] = []
    private var press: CGPoint?
    private var origin = CGPoint.zero
    private var dragging = false
    private var turning = false
    private var pressedPart = 0
    private var previousPointer = CGPoint.zero
    private var lifted: Int?
    private var liftStart = CGPoint.zero
    private var carrying = false
    var onWind: (() -> Void)?
    var onDrop: (() -> Void)?
    weak var gifts: TreeGiftGestures?
    /// Screen location of the last release, where a tapped parcel was.
    private(set) var lastRelease = CGPoint.zero
    /// View-space overlay for spot rings and edge hints, above the rendered tree.
    let giftLayer = CALayer()

    private struct AccessibilityState: Equatable {
        let hasModel: Bool
        let reduceMotion: Bool
    }
    private var lastAccessibilityState: AccessibilityState?

    init(image: CGImage, lights: [[Int]]) {
        original = image
        super.init(frame: CGRect(origin: .zero, size: Self.canvas))
        layer = CALayer()
        wantsLayer = true
        painting.bounds = bounds
        painting.contents = image
        painting.minificationFilter = .trilinear
        layer?.addSublayer(painting)
        giftLayer.frame = bounds
        layer?.addSublayer(giftLayer)

        let path = CGMutablePath()
        path.addRect(bounds)
        path.addRect(keyFrame)
        cutout.path = path
        cutout.fillRule = .evenOdd
        cutout.frame = bounds
        key.contents = image.cropping(to: CGRect(x: keyFrame.minX, y: bounds.height - keyFrame.maxY,
                                                width: keyFrame.width, height: keyFrame.height))
        key.frame = keyFrame
        for spot in lights {
            addLight(at: CGPoint(x: CGFloat(spot[0]), y: bounds.height - CGFloat(spot[1])))
        }
        // inVisibleRect follows the view's size, so this one area never needs replacing.
        addTrackingArea(NSTrackingArea(rect: .zero, options: [.mouseEnteredAndExited, .activeAlways, .inVisibleRect],
                                       owner: self))
        setAccessibilityElement(true)
        setAccessibilityRole(.button)
        setAccessibilityIdentifier("noel-tree")
        lastAccessibilityState = accessibilityState()
        NSWorkspace.shared.notificationCenter.addObserver(
            self, selector: #selector(accessibilityDisplayOptionsChanged),
            name: NSWorkspace.accessibilityDisplayOptionsDidChangeNotification, object: nil)
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) { nil }

    deinit {
        NSWorkspace.shared.notificationCenter.removeObserver(self)
    }

    func showModel(_ enabled: Bool, preview: Bool = false) {
        defer {
            updateAccessibilityState()
            gifts?.modelChanged()
        }
        model?.stop()
        model = nil
        painting.mask = nil
        key.removeFromSuperlayer()
        bulbs.forEach { $0.removeAllAnimations() }
        window?.invalidateCursorRects(for: self)
        guard enabled, let resources = Bundle.main.resourceURL else {
            painting.contents = original
            return
        }
        do {
            let turntable = try Turntable(layer: painting, resources: resources)
            model = turntable
            turntable.interactionHeld = { [weak self] in
                self?.press != nil || self?.gifts?.isInteracting == true
            }
            turntable.onFailure = { [weak self] error in
                self?.showModel(false)
                NSAlert(error: error).runModal()
            }
            turntable.front(preview: preview)
        } catch {
            painting.contents = original
            NSAlert(error: error).runModal()
        }
    }

    override func accessibilityPerformPress() -> Bool {
        performWind()
        return true
    }

    override func accessibilityLabel() -> String? {
        if model != nil {
            return reduceMotion ? "Noël Christmas tree, 3D model, rotatable, reduced motion"
                                : "Noël Christmas tree, 3D model, rotatable"
        }
        return reduceMotion ? "Noël Christmas tree, illustration, not rotatable, reduced motion"
                            : "Noël Christmas tree, illustration, not rotatable"
    }

    override func accessibilityValue() -> Any? {
        model != nil ? "3D Model" : "Illustration"
    }

    override func accessibilityHelp() -> String? {
        if model != nil {
            if reduceMotion {
                return "Click a gift to interact. Drag the crown to rotate or the base to move. Reduce Motion is on: clockwork, cat, and ornament animations are off. Front View is still available."
            }
            return "Click the cat for a yawn, tail swish, or more sleep. Click the clockwork for warm lights, a full turn, or swaying gifts. Drag the crown to rotate or the base to move. Custom actions choose a specific cat animation or return to the front."
        }
        if reduceMotion {
            return "Illustration mode: drag to move. Reduce Motion is on, so clockwork animation is off. The crown cannot rotate."
        }
        return "Illustration mode: click to wind the clockwork or drag to move. The crown cannot rotate. A custom action also winds the clockwork."
    }

    // Custom actions only cover operations the view can currently perform, so
    // VoiceOver users hear an accurate list for model/illustration mode and
    // for Reduce Motion. The mouse and press paths are unchanged.
    override func accessibilityCustomActions() -> [NSAccessibilityCustomAction]? {
        var actions: [NSAccessibilityCustomAction] = []
        if !reduceMotion {
            actions.append(NSAccessibilityCustomAction(name: "Wind Clockwork") { [weak self] in
                guard let self else { return false }
                self.performWind()
                return true
            })
        }
        if model != nil {
            actions.append(NSAccessibilityCustomAction(name: "Front View") { [weak self] in
                guard let self, let model = self.model else { return false }
                model.front()
                return true
            })
            if !reduceMotion {
                for action in CatAction.allCases {
                    actions.append(NSAccessibilityCustomAction(name: "Cat: \(action.title)") { [weak self] in
                        guard let self, let model = self.model, !self.reduceMotion else { return false }
                        model.perform(action)
                        return true
                    })
                }
                for effect in AmbientEffect.allCases {
                    actions.append(NSAccessibilityCustomAction(name: "Effect: \(effect.title)") { [weak self] in
                        guard let self, let model = self.model, !self.reduceMotion else { return false }
                        model.playAmbient(effect)
                        return true
                    })
                }
            }
        }
        return actions
    }

    private var reduceMotion: Bool {
        NSWorkspace.shared.accessibilityDisplayShouldReduceMotion
    }

    private func accessibilityState() -> AccessibilityState {
        AccessibilityState(hasModel: model != nil, reduceMotion: reduceMotion)
    }

    private func updateAccessibilityState() {
        let state = accessibilityState()
        guard state != lastAccessibilityState else { return }
        lastAccessibilityState = state
        // Label, help, value and available custom actions are derived from the
        // current model and Reduce Motion setting; let VoiceOver refresh them.
        NSAccessibility.post(element: self, notification: .layoutChanged)
        NSAccessibility.post(element: self, notification: .valueChanged)
    }

    @objc private func accessibilityDisplayOptionsChanged() {
        updateAccessibilityState()
    }

    private func performWind() {
        if let onWind { onWind() } else { wind() }
    }

    override func layout() {
        super.layout()
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        painting.position = CGPoint(x: bounds.midX, y: bounds.midY)
        painting.setAffineTransform(CGAffineTransform(scaleX: bounds.width / Self.canvas.width,
                                                      y: bounds.height / Self.canvas.height))
        giftLayer.frame = bounds
        CATransaction.commit()
    }

    override func mouseEntered(with event: NSEvent) { gifts?.hover(tree: true) }
    override func mouseExited(with event: NSEvent) { gifts?.hover(tree: false) }

    private func addLight(at point: CGPoint) {
        let light = CAGradientLayer()
        light.type = .radial
        light.bounds = CGRect(x: 0, y: 0, width: 74, height: 74)
        light.position = point
        light.startPoint = CGPoint(x: 0.5, y: 0.5)
        light.endPoint = CGPoint(x: 1, y: 1)
        light.colors = [
            NSColor(srgbRed: 1, green: 1, blue: 0.88, alpha: 1).cgColor,
            NSColor(srgbRed: 1, green: 0.76, blue: 0.18, alpha: 0.51).cgColor,
            NSColor(srgbRed: 1, green: 0.58, blue: 0.08, alpha: 0).cgColor
        ]
        light.locations = [0, 0.35, 1]
        light.opacity = 0
        painting.addSublayer(light)
        bulbs.append(light)
    }

    func illuminate(continuous: Bool) {
        if let model {
            model.setLights(continuous)
            return
        }
        let reduce = NSWorkspace.shared.accessibilityDisplayShouldReduceMotion
        let start = CACurrentMediaTime()
        for (index, bulb) in bulbs.enumerated() {
            bulb.removeAnimation(forKey: "glow")
            guard !reduce, continuous else { continue }
            let pulse = CAKeyframeAnimation(keyPath: "opacity")
            pulse.values = [0, 0.12, 0.85, 0.29, 0]
            pulse.calculationMode = .cubic
            pulse.duration = 6.3
            pulse.beginTime = start + Double(index) * pulse.duration / Double(bulbs.count)
            pulse.repeatCount = .infinity
            bulb.add(pulse, forKey: "glow")
        }
    }

    func wind() {
        if let model { model.wind(); return }
        guard !NSWorkspace.shared.accessibilityDisplayShouldReduceMotion,
              key.superlayer == nil, let layer else { return }
        // Cut the handle out only during its rotation. At rest the tree is a
        // single texture, avoiding any filtering seam at the brass spindle.
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        CATransaction.setCompletionBlock { [weak self] in
            MainActor.assumeIsolated {
                self?.painting.mask = nil
                self?.key.removeFromSuperlayer()
            }
        }
        painting.mask = cutout
        let scale = bounds.height / Self.canvas.height
        key.setAffineTransform(.identity)
        key.frame = keyFrame.applying(CGAffineTransform(scaleX: scale, y: scale))
        layer.addSublayer(key)
        let turn = CAKeyframeAnimation(keyPath: "transform.scale.y")
        turn.values = [1, 0.15, -1, -0.15, 1, 0.97, 1]
        turn.keyTimes = [0, 0.22, 0.45, 0.66, 0.88, 0.95, 1]
        turn.calculationMode = .cubic
        turn.duration = 0.91
        key.add(turn, forKey: "turn")
        CATransaction.commit()
    }

    private func artworkPoint(_ event: NSEvent) -> CGPoint {
        let point = convert(event.locationInWindow, from: nil)
        let scale = Self.canvas.height / bounds.height
        return CGPoint(x: point.x * scale, y: point.y * scale)
    }

    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }

    override func mouseDown(with event: NSEvent) {
        guard let window else { return }
        // A double-click on any gift box should keep the tray open.
        if event.clickCount > 1 && PartIDs.isGiftBox(pressedPart) { return }
        previousPointer = NSEvent.mouseLocation
        press = previousPointer
        origin = window.frame.origin
        dragging = false
        let p = artworkPoint(event)
        pressedPart = model?.part(at: p) ?? 0
        carrying = false
        lifted = event.modifierFlags.contains(.option) ? nil : gifts?.carryItem(for: pressedPart)
        liftStart = window.convertPoint(toScreen: event.locationInWindow)
        turning = lifted == nil && model != nil && p.y > 211 && !event.modifierFlags.contains(.option)
        if !turning && lifted == nil { model?.beginMove() }
        if event.clickCount == 1 { model?.prepareInteraction() }
    }

    override func mouseDragged(with event: NSEvent) {
        guard let press else { return }
        // A carried keepsake follows the event; the window stays put meanwhile.
        if let lifted, let window {
            let pointer = window.convertPoint(toScreen: event.locationInWindow)
            guard carrying || hypot(pointer.x - liftStart.x, pointer.y - liftStart.y) > 3 else { return }
            dragging = true
            gifts?.carry(lifted, phase: carrying ? .move : .begin, screen: pointer)
            carrying = true
            return
        }
        let pointer = NSEvent.mouseLocation
        let dx = pointer.x - press.x
        let dy = pointer.y - press.y
        guard dragging || hypot(dx, dy) > 3 else { return }
        dragging = true
        if turning, let model {
            model.turn(by: Float(dx / bounds.width) * .pi)
            self.press = pointer
            return
        }
        model?.move(by: CGPoint(x: pointer.x - previousPointer.x, y: pointer.y - previousPointer.y))
        previousPointer = pointer
        window?.setFrameOrigin(CGPoint(x: origin.x + dx, y: origin.y + dy))
    }

    override func mouseUp(with event: NSEvent) {
        guard press != nil else { return }
        press = nil
        let point = artworkPoint(event)
        defer { lifted = nil; carrying = false }
        if let window { lastRelease = window.convertPoint(toScreen: event.locationInWindow) }
        if let lifted, carrying {
            gifts?.carry(lifted, phase: .end, screen: lastRelease)
            return
        }
        if !turning && lifted == nil { model?.endMove() }
        if dragging {
            if !turning && lifted == nil { onDrop?() }
        } else if gifts?.pick(at: point) == true {
            return
        } else if pressedPart != 0 {
            model?.tap(part: pressedPart)
        } else if model?.hitsKey(point) ?? keyFrame.insetBy(dx: -20, dy: -10).contains(point) {
            performWind()
        } else if event.clickCount == 2 {
            model?.front()
        }
    }

    override func resetCursorRects() {
        addCursorRect(bounds, cursor: .openHand)
        let scale = bounds.height / Self.canvas.height
        if model != nil {
            addCursorRect(CGRect(x: 0, y: 211 * scale, width: bounds.width, height: bounds.height - 211 * scale),
                          cursor: .resizeLeftRight)
            return
        }
        addCursorRect(keyFrame.insetBy(dx: -20, dy: -10)
            .applying(CGAffineTransform(scaleX: scale, y: scale)), cursor: .pointingHand)
    }
}
