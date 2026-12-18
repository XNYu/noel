import AppKit

/// The keepsake strip under the tree: one slot per gift day, then a short-lived Undo.
/// Slots draw their state instead of describing it: a date, a parcel, the keepsake,
/// or the keepsake faded with a gold dot once it hangs on the tree.
///
/// Up to five large slots fit at once. Past that the strip scrolls in whole slots, and an end slot
/// with more beyond it draws smaller and fainter, as in Material's multi-browse carousel.
@MainActor
final class GiftTray: NSView {
    enum Kind: Equatable { case locked, wrapped, keepsake, hung }

    struct Slot: Equatable {
        let kind: Kind
        let name: String
        let day: String
        let image: NSImage?
        let detail: String

        static func == (a: Slot, b: Slot) -> Bool {
            a.kind == b.kind && a.name == b.name && a.day == b.day && a.image === b.image && a.detail == b.detail
        }
    }

    private final class SlotElement: NSAccessibilityElement {
        var press: (() -> Void)?
        /// Asked each time, since free spots change without any slot changing.
        var actions: (() -> [NSAccessibilityCustomAction])?
        override func accessibilityCustomActions() -> [NSAccessibilityCustomAction]? { actions?() }
        override func accessibilityPerformPress() -> Bool {
            guard let press else { return false }
            press()
            return true
        }
    }

    static let pad: CGFloat = 6
    static let gap: CGFloat = 6
    private let pine = NSColor(srgbRed: 0.08, green: 0.29, blue: 0.22, alpha: 1)
    private let paper = NSColor(srgbRed: 1, green: 0.965, blue: 0.87, alpha: 1)
    private let well = NSColor(srgbRed: 0.95, green: 0.90, blue: 0.79, alpha: 1)
    private let gold = NSColor(srgbRed: 0.82, green: 0.63, blue: 0.38, alpha: 1)
    private let ink = NSColor(srgbRed: 0.25, green: 0.14, blue: 0.10, alpha: 1)
    private let red = NSColor(srgbRed: 0.70, green: 0.13, blue: 0.12, alpha: 1)

    var slots: [Slot] = [] { didSet { if slots != oldValue { changed() } } }
    var selected: Int? { didSet { if selected != oldValue { changed() } } }
    /// A slot whose keepsake is still flying in from the parcel.
    var landing: Int? { didSet { if landing != oldValue { needsDisplay = true } } }
    var dropTarget = false { didSet { if dropTarget != oldValue { needsDisplay = true } } }
    var showsUndo = false { didSet { if showsUndo != oldValue { changed() } } }
    /// Preferred slot size; the strip shrinks below it only to stay within `limit`.
    var size: CGFloat = 52 { didSet { if size != oldValue { changed() } } }
    /// Preferred width; five minimum-size slots always fit.
    var limit: CGFloat = .greatestFiniteMagnitude { didSet { if limit != oldValue { changed() } } }
    static let minSide: CGFloat = 44
    static let maxVisibleCount = 5
    /// Scroll position in points, in whole slots once settled.
    @objc dynamic var offset: CGFloat = 0 { didSet { if offset != oldValue { scrolled() } } }

    var onClick: ((Int) -> Void)?
    var onCarry: ((Int, CarryPhase, CGPoint) -> Void)?
    var onUndo: (() -> Void)?
    var onHover: ((Bool) -> Void)?
    var actions: ((Int) -> [NSAccessibilityCustomAction])?

    private var press: (slot: Int?, undo: Bool, at: CGPoint)?
    var isPressed: Bool { press != nil }
    private var carrying: Int?
    private var elements: [NSAccessibilityElement] = []

    // MARK: Layout

    /// Width of `count` slots of `side` with room for Undo, which is reserved so slots never jump.
    private static func width(_ count: Int, _ side: CGFloat) -> CGFloat {
        pad * 2 + CGFloat(count) * (side + gap) + (side * 0.72).rounded()
    }

    private var room: CGFloat { max(limit, Self.width(Self.maxVisibleCount, Self.minSide)) }

    /// The slot size actually drawn.
    var side: CGFloat {
        let count = min(max(slots.count, 1), Self.maxVisibleCount)
        var side = size
        while side > Self.minSide && Self.width(count, side) > room { side -= 1 }
        return side
    }

    /// Slots in view at once; fewer than `slots.count` means the strip scrolls.
    var visibleCount: Int {
        min(max(slots.count, 1), Self.maxVisibleCount)
    }

    var scrolls: Bool { visibleCount < slots.count }
    private var pitch: CGFloat { side + Self.gap }
    var maxOffset: CGFloat { CGFloat(max(0, slots.count - visibleCount)) * pitch }
    private var viewport: NSRect {
        NSRect(x: Self.pad, y: Self.pad, width: CGFloat(visibleCount) * pitch - Self.gap, height: side)
    }

    var trayExtent: NSSize {
        let undo = showsUndo ? Self.gap + undoSide : 0
        return NSSize(width: Self.pad * 2 + viewport.width + undo, height: side + Self.pad * 2)
    }

    private var undoSide: CGFloat { (side * 0.72).rounded() }

    /// Where a slot is drawn now, scrolled; it may lie outside the visible strip.
    func slotRect(_ i: Int) -> NSRect {
        NSRect(x: Self.pad + CGFloat(i) * pitch - offset, y: Self.pad, width: side, height: side)
    }

    var undoRect: NSRect {
        NSRect(x: viewport.maxX + Self.gap, y: Self.pad + (side - undoSide) / 2, width: undoSide, height: undoSide)
    }

    /// 1 for a slot shown in full; toward 0 for an end slot with more beyond it.
    func emphasis(_ i: Int) -> CGFloat {
        guard scrolls else { return 1 }
        let rect = slotRect(i), view = viewport
        let left = offset > 0.5 ? (rect.minX - view.minX) / pitch : 1
        let right = offset < maxOffset - 0.5 ? (view.maxX - rect.maxX) / pitch : 1
        return min(1, max(0, min(left, right)))
    }

    func isVisible(_ i: Int) -> Bool { slotRect(i).intersects(viewport) }

    /// Scrolls so the slot sits inside the strip, centered where the ends allow.
    func reveal(_ i: Int, animated: Bool = true) {
        guard scrolls, slots.indices.contains(i) else { return }
        let goal = (CGFloat(i) - CGFloat(visibleCount - 1) / 2).rounded() * pitch
        settle(min(maxOffset, max(0, goal)), animated: animated)
    }

    private func settle(_ goal: CGFloat, animated: Bool) {
        if animated && !NSWorkspace.shared.accessibilityDisplayShouldReduceMotion {
            NSAnimationContext.runAnimationGroup { context in
                context.duration = 0.22
                context.timingFunction = CAMediaTimingFunction(name: .easeOut)
                animator().offset = goal
            }
        } else {
            offset = goal
        }
    }

    override class func defaultAnimation(forKey key: NSAnimatablePropertyKey) -> Any? {
        key == "offset" ? CABasicAnimation() : super.defaultAnimation(forKey: key)
    }

    private func changed() {
        offset = min(offset, maxOffset)
        needsDisplay = true
        rebuildAccessibility()
        scrolled()
    }

    /// Tooltips and accessibility frames follow the scroll.
    private func scrolled() {
        needsDisplay = true
        removeAllToolTips()
        for (i, slot) in slots.enumerated() where isVisible(i) {
            addToolTip(slotRect(i).intersection(viewport), owner: slot.name as NSString, userData: nil)
        }
        if showsUndo { addToolTip(undoRect, owner: "Undo" as NSString, userData: nil) }
        for (i, element) in elements.enumerated() where i < slots.count {
            element.setAccessibilityFrameInParentSpace(slotRect(i))
        }
    }

    // MARK: Drawing

    override func draw(_ dirtyRect: NSRect) {
        let radius = bounds.height / 2
        let pill = NSBezierPath(roundedRect: bounds.insetBy(dx: 0.5, dy: 0.5), xRadius: radius - 0.5, yRadius: radius - 0.5)
        (dropTarget ? well : paper).setFill()
        pill.fill()
        gold.withAlphaComponent(dropTarget ? 1 : 0.8).setStroke()
        pill.lineWidth = dropTarget ? 2 : 1
        pill.stroke()
        NSGraphicsContext.saveGraphicsState()
        // Room for the selection ring; slots scrolled past the ends are cut off there.
        NSBezierPath(rect: viewport.insetBy(dx: scrolls ? -2 : -4, dy: -4)).addClip()
        for (i, slot) in slots.enumerated() where isVisible(i) {
            let t = emphasis(i)
            let full = slotRect(i)
            let scale = 0.68 + 0.32 * t
            let rect = NSRect(x: full.midX - full.width * scale / 2, y: full.midY - full.height * scale / 2,
                              width: full.width * scale, height: full.height * scale)
            let context = NSGraphicsContext.current?.cgContext
            context?.setAlpha(0.45 + 0.55 * t)
            context?.beginTransparencyLayer(auxiliaryInfo: nil)
            draw(slot, in: rect, selected: selected == i, empty: landing == i)
            context?.endTransparencyLayer()
            context?.setAlpha(1)
        }
        NSGraphicsContext.restoreGraphicsState()
        if showsUndo { drawUndo(in: undoRect) }
    }

    private func draw(_ slot: Slot, in rect: NSRect, selected: Bool, empty: Bool) {
        let size = rect.width
        let circle = NSBezierPath(ovalIn: rect)
        if slot.kind == .locked {
            let dashed = NSBezierPath(ovalIn: rect.insetBy(dx: 1, dy: 1))
            dashed.setLineDash([3, 3], count: 2, phase: 0)
            dashed.lineWidth = 1
            ink.withAlphaComponent(0.25).setStroke()
            dashed.stroke()
            let font = NSFont(name: "Baskerville-SemiBold", size: size * 0.38) ?? .systemFont(ofSize: size * 0.38, weight: .semibold)
            let text = NSAttributedString(string: slot.day, attributes: [.font: font, .foregroundColor: ink.withAlphaComponent(0.4)])
            let box = text.size()
            text.draw(at: NSPoint(x: rect.midX - box.width / 2, y: rect.midY - box.height / 2))
            return
        }
        well.setFill()
        circle.fill()
        if selected {
            let ring = NSBezierPath(ovalIn: rect.insetBy(dx: -1.5, dy: -1.5))
            ring.lineWidth = 2.5
            gold.setStroke()
            ring.stroke()
        }
        guard !empty else { return }
        switch slot.kind {
        case .wrapped: drawParcel(in: rect)
        case .keepsake, .hung:
            NSGraphicsContext.saveGraphicsState()
            circle.addClip()
            slot.image?.draw(in: rect.insetBy(dx: size * 0.04, dy: size * 0.04), from: .zero, operation: .sourceOver,
                             fraction: slot.kind == .hung ? 0.38 : 1)
            NSGraphicsContext.restoreGraphicsState()
            if slot.kind == .hung {
                let d = (size * 0.24).rounded()
                let dot = NSBezierPath(ovalIn: NSRect(x: rect.maxX - d - 1, y: rect.minY + 1, width: d, height: d))
                gold.setFill()
                dot.fill()
                dot.lineWidth = 1.5
                paper.setStroke()
                dot.stroke()
            }
        case .locked: break
        }
    }

    private func drawParcel(in r: NSRect) {
        let s = r.width
        let body = NSRect(x: r.midX - s * 0.27, y: r.minY + s * 0.22, width: s * 0.54, height: s * 0.36)
        red.setFill()
        NSBezierPath(roundedRect: body, xRadius: s * 0.04, yRadius: s * 0.04).fill()
        let lid = NSRect(x: body.minX - s * 0.04, y: body.maxY - s * 0.03, width: body.width + s * 0.08, height: s * 0.12)
        red.blended(withFraction: 0.25, of: .black)?.setFill()
        NSBezierPath(roundedRect: lid, xRadius: s * 0.03, yRadius: s * 0.03).fill()
        gold.setFill()
        NSRect(x: r.midX - s * 0.045, y: body.minY, width: s * 0.09, height: lid.maxY - body.minY).fill()
        for side: CGFloat in [-1, 1] {
            let loop = NSBezierPath(ovalIn: NSRect(x: r.midX + (side < 0 ? -s * 0.19 : s * 0.01), y: lid.maxY - s * 0.01,
                                                   width: s * 0.18, height: s * 0.12))
            loop.lineWidth = max(1.5, s * 0.045)
            gold.setStroke()
            loop.stroke()
        }
    }

    private func drawUndo(in rect: NSRect) {
        pine.setFill()
        NSBezierPath(ovalIn: rect).fill()
        let config = NSImage.SymbolConfiguration(pointSize: rect.height * 0.48, weight: .bold)
            .applying(.init(paletteColors: [paper]))
        guard let arrow = NSImage(systemSymbolName: "arrow.uturn.backward", accessibilityDescription: "Undo")?
            .withSymbolConfiguration(config) else { return }
        let box = arrow.size
        arrow.draw(in: NSRect(x: rect.midX - box.width / 2, y: rect.midY - box.height / 2, width: box.width, height: box.height))
    }

    // MARK: Pointer

    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }

    override init(frame: NSRect) {
        super.init(frame: frame)
        // inVisibleRect follows the view's size, so this one area never needs replacing.
        addTrackingArea(NSTrackingArea(rect: .zero, options: [.mouseEnteredAndExited, .activeAlways, .inVisibleRect],
                                       owner: self))
    }

    required init?(coder: NSCoder) { nil }

    override func mouseEntered(with event: NSEvent) { onHover?(true) }
    override func mouseExited(with event: NSEvent) { onHover?(false) }

    private func screen(_ event: NSEvent) -> CGPoint {
        window?.convertPoint(toScreen: event.locationInWindow) ?? NSEvent.mouseLocation
    }

    private func slot(at p: NSPoint) -> Int? {
        guard viewport.insetBy(dx: -Self.gap / 2, dy: -Self.pad).contains(p) else { return nil }
        return slots.indices.first { slotRect($0).insetBy(dx: -Self.gap / 2, dy: -Self.pad).contains(p) }
    }

    private var snap: Timer?

    /// Trackpads and wheels scroll the strip; it settles on whole slots once they stop.
    override func scrollWheel(with event: NSEvent) {
        guard scrolls else { return super.scrollWheel(with: event) }
        let delta = abs(event.scrollingDeltaX) >= abs(event.scrollingDeltaY) ? event.scrollingDeltaX : event.scrollingDeltaY
        snap?.invalidate()
        if !event.hasPreciseScrollingDeltas {
            // A wheel notch moves one slot.
            guard delta != 0 else { return }
            let current = (offset / pitch).rounded()
            settle(min(maxOffset, max(0, (current - (delta > 0 ? 1 : -1)) * pitch)), animated: true)
            return
        }
        offset = min(maxOffset, max(0, offset - delta))
        let timer = Timer(timeInterval: 0.12, repeats: false) { [weak self] _ in
            Task { @MainActor in
                guard let self else { return }
                self.settle((self.offset / self.pitch).rounded() * self.pitch, animated: true)
            }
        }
        RunLoop.main.add(timer, forMode: .common)
        snap = timer
    }

    override func mouseDown(with event: NSEvent) {
        let p = convert(event.locationInWindow, from: nil)
        press = (slot(at: p), showsUndo && undoRect.insetBy(dx: -3, dy: -3).contains(p), screen(event))
        carrying = nil
    }

    override func mouseDragged(with event: NSEvent) {
        guard let press, let i = press.slot, [.keepsake, .hung].contains(slots[i].kind) else { return }
        let pointer = screen(event)
        if carrying == nil {
            guard hypot(pointer.x - press.at.x, pointer.y - press.at.y) > 3 else { return }
            carrying = i
            onCarry?(i, .begin, pointer)
        } else {
            onCarry?(i, .move, pointer)
        }
    }

    override func mouseUp(with event: NSEvent) {
        defer { press = nil; carrying = nil }
        if let i = carrying {
            onCarry?(i, .end, screen(event))
            return
        }
        guard let press else { return }
        if press.undo { onUndo?() } else if let i = press.slot {
            // A shrunken end slot first comes into view.
            if emphasis(i) < 0.99 { reveal(i) } else { onClick?(i) }
        }
    }

    // MARK: Accessibility

    override func isAccessibilityElement() -> Bool { true }
    override func accessibilityRole() -> NSAccessibility.Role? { .group }
    override func accessibilityLabel() -> String? { "Gift Tray" }
    override func accessibilityIdentifier() -> String { "gift-tray" }
    override func accessibilityChildren() -> [Any]? { elements }

    private func rebuildAccessibility() {
        var list: [NSAccessibilityElement] = []
        for (i, slot) in slots.enumerated() {
            let element = SlotElement()
            element.setAccessibilityRole(.button)
            element.setAccessibilityLabel(slot.name)
            element.setAccessibilityValue(slot.detail)
            element.setAccessibilityIdentifier("gift-slot-\(i)")
            element.setAccessibilityParent(self)
            element.setAccessibilityFrameInParentSpace(slotRect(i))
            element.actions = { [weak self] in self?.actions?(i) ?? [] }
            if slot.kind != .locked {
                element.press = { [weak self] in
                    self?.reveal(i)
                    self?.onClick?(i)
                }
            }
            list.append(element)
        }
        if showsUndo {
            let undo = SlotElement()
            undo.setAccessibilityRole(.button)
            undo.setAccessibilityLabel("Undo")
            undo.setAccessibilityIdentifier("gift-undo")
            undo.setAccessibilityParent(self)
            undo.setAccessibilityFrameInParentSpace(undoRect)
            undo.press = { [weak self] in self?.onUndo?() }
            list.append(undo)
        }
        elements = list
        NSAccessibility.post(element: self, notification: .layoutChanged)
    }
}
