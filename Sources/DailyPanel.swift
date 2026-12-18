import AppKit
import QuartzCore

private final class MenuAction: NSObject {
    let run: () -> Void
    init(_ run: @escaping () -> Void) { self.run = run }
    @objc func fire() { run() }
}

/// Daily gifts are placed directly on the desktop tree. The tray under the tree
/// holds the keepsakes; dropping one on a spot saves at once and Undo stays in
/// reach until the tray hides. Dragging snaps to the nearest free spot facing
/// the viewer (a bubble cursor), and holding at a side edge turns the tree.
@MainActor
final class DailyPanel: NSObject, TreeGiftGestures {
    private let tree: TreeView
    private let file: URL
    private let clock: () -> Date
    private(set) var book: DailyGift
    private var recovery: DailyStore.Recovery?
    private var recoveryAlert: NSAlert?
    private static let faceNames = ["Front", "Left", "Back", "Right"]
    private let atlas = Bundle.main.url(forResource: "Noel-Front", withExtension: "png")
        .flatMap { CGImageSourceCreateWithURL($0 as CFURL, nil) }
        .flatMap { CGImageSourceCreateImageAtIndex($0, 0, nil) }
    private var portraits: [Int: NSImage] = [:]

    let tray = GiftTray(frame: .zero)
    let trayPanel = DailyPanel.makePanel("Gift Tray")
    private let ghost = DailyPanel.makePanel("Keepsake")
    private let ghostImage = NSImageView()
    private let edgeHint = CAGradientLayer()
    private var rings: [Int: CAShapeLayer] = [:]

    private struct Carry {
        let item: Int
        let origin: Int?
        var target: Int?
        var overTray = false
        /// A drag that starts in the tray only drops there after leaving it once.
        var leftTray = false
    }
    private var carry: Carry?
    private(set) var selection: Int?
    private var edge = 0
    private var edgeTimer: Timer?
    private var hideTimer: Timer?
    private var hovering = (tree: false, tray: false)
    private var pinned = false
    private var changed = false

    var isCarrying: Bool { carry != nil }
    var isInteracting: Bool { carry != nil || tray.isPressed }
    var carryTarget: Int? { carry?.target }
    var visibleSpots: [Int] { rings.keys.sorted() }

    init(tree: TreeView, file: URL, clock: @escaping () -> Date) throws {
        self.tree = tree
        self.file = file
        self.clock = clock
        // The default ledger lives in Application Support; create its folder and
        // migrate the legacy file beside the app bundle before the first read.
        // Test and preview callers that pass another path use it untouched.
        if file.standardizedFileURL == DailyStore.defaultFile.standardizedFileURL {
            _ = try DailyStore.prepare(file: file)
        }
        let opened = try DailyStore.open(file: file, now: clock())
        book = opened.gift
        recovery = opened.recovery
        super.init()
        trayPanel.contentView = tray
        tray.onClick = { [weak self] in self?.click($0) }
        tray.onCarry = { [weak self] item, phase, screen in self?.carry(item, phase: phase, screen: screen) }
        tray.onUndo = { [weak self] in self?.undo() }
        tray.onHover = { [weak self] inside in self?.hover(tray: inside) }
        tray.actions = { [weak self] item in
            self?.actions(for: item).map { title, run in
                NSAccessibilityCustomAction(name: title) { run(); return true }
            } ?? []
        }
        ghost.ignoresMouseEvents = true
        ghost.hasShadow = false
        ghostImage.imageScaling = .scaleProportionallyUpOrDown
        ghost.contentView = ghostImage
        edgeHint.opacity = 0
        tree.giftLayer.addSublayer(edgeHint)
        tree.gifts = self
        connect()
        if recovery != nil {
            // Report after launch so a backed-up corrupt ledger never blocks startup.
            DispatchQueue.main.async { [weak self] in self?.announceRecovery() }
        }
        if book.receivedNewGifts || CommandLine.arguments.contains("--gifts") {
            // Order the accessory panel after AppKit finishes launch window ordering.
            DispatchQueue.main.async { [weak self] in self?.showTrayFromMenu() }
        }
    }

    private static func makePanel(_ title: String) -> NSPanel {
        let panel = NSPanel(contentRect: NSRect(x: 0, y: 0, width: 10, height: 10),
                            styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: true)
        panel.title = title
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = true
        panel.hidesOnDeactivate = false
        panel.animationBehavior = .none
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        return panel
    }

    private var reduce: Bool { tree.model?.reducesMotion ?? NSWorkspace.shared.accessibilityDisplayShouldReduceMotion }
    private var pointer = CGPoint.zero

    func modelChanged() { connect() }

    func connect() {
        close()
        tree.model?.onParcel = { [weak self] in self?.showTrayFromMenu() }
        tree.model?.onAngle = { [weak self] _ in self?.angleChanged() }
    }

    /// Saved slots, with a carried keepsake shown where it would land.
    private var layout: SIMD32<Float> {
        var layout = SIMD32<Float>(repeating: -1)
        for (i, slot) in book.slots.enumerated() {
            if let slot { layout[book.designs[i]] = Float(slot) }
        }
        if let carry { layout[book.designs[carry.item]] = carry.target.map(Float.init) ?? -1 }
        return layout
    }

    func refresh() { update() }

    private func update() {
        tree.model?.decorate(layout)
        updateTray()
        updateRings()
    }

    private func portrait(_ item: Int) -> NSImage? {
        let design = book.designs[item]
        if let cached = portraits[design] { return cached }
        let image: CGImage?
        if let number = GiftCatalog.atlasNumbers[design], let atlas {
            let index = number - 1
            image = atlas.cropping(to: CGRect(x: index % 5 * 256, y: index / 5 * 256, width: 256, height: 256))
        } else {
            image = try? tree.model?.portrait(design)
        }
        guard let image else { return nil }
        let portrait = NSImage(cgImage: image, size: NSSize(width: 112, height: 112))
        portraits[design] = portrait
        return portrait
    }

    // MARK: Menu

    func addEntries(to menu: NSMenu) {
        guard showsGifts else { return }
        func add(_ title: String, to menu: NSMenu, _ run: @escaping () -> Void) {
            let action = MenuAction(run)
            let entry = menu.addItem(withTitle: title, action: #selector(MenuAction.fire), keyEquivalent: "")
            entry.target = action
            entry.representedObject = action
        }
        add("Show Gift Tray", to: menu) { [weak self] in self?.showTrayFromMenu() }
        menu.addItem(.separator())
        let start = menu.items.count
        for i in book.available {
            let choices = actions(for: i)
            guard !choices.isEmpty else { continue }
            let entry = menu.addItem(withTitle: GiftCatalog.names[book.designs[i]], action: nil, keyEquivalent: "")
            entry.state = book.slots[i] != nil ? .on : .off
            entry.submenu = NSMenu(title: GiftCatalog.names[book.designs[i]])
            for (title, run) in choices { add(title, to: entry.submenu!, run) }
        }
        if menu.items.count > start { menu.addItem(.separator()) }
        if book.canUndo {
            menu.addItem(withTitle: "Undo Last Placement", action: #selector(undo), keyEquivalent: "").target = self
        }
        menu.addItem(withTitle: "Reset Gift Progress…", action: #selector(resetProgress), keyEquivalent: "").target = self
    }

    /// Menu and VoiceOver paths: the first free spot on each side, or put away.
    private func actions(for item: Int) -> [(String, () -> Void)] {
        guard showsGifts, book.available.contains(item) else { return [] }
        let hung = book.slots[item]
        var list: [(String, () -> Void)] = []
        for (face, name) in Self.faceNames.enumerated() where hung.map(BranchSites.face) != face {
            guard let site = BranchSites.faces[face].first(where: { book.canHang(item, at: $0) }) else { continue }
            list.append(((hung == nil ? "Hang on " : "Move to ") + name, { [weak self] in
                self?.place(item, at: site, turn: true)
            }))
        }
        if hung != nil {
            list.append(("Put Away", { [weak self] in
                self?.commit { try $0.store(item) }
            }))
        }
        return list
    }

    @objc private func showTrayFromMenu() {
        guard showsGifts else { return }
        pinned = true
        showTray()

    }

    // MARK: Tray

    func position() {
        guard let host = tree.window, let area = host.screen?.visibleFrame else { return }
        let height = host.frame.height
        tray.size = min(64, max(52, (height * 0.12).rounded()))
        tray.limit = host.frame.width
        let size = tray.trayExtent
        let centeredX = max(area.minX, min(area.maxX - size.width, (host.frame.midX - size.width / 2).rounded()))
        var origin = CGPoint(x: centeredX, y: host.frame.minY - size.height - 2)
        if origin.y < area.minY {
            // No room below: sit beside the base, on whichever side has room.
            let left = host.frame.minX - size.width - 4
            let x = left >= area.minX ? left : host.frame.maxX + 4
            origin = x + size.width <= area.maxX ? CGPoint(x: x, y: host.frame.minY + (height * 0.06).rounded())
                                                 : CGPoint(x: origin.x, y: host.frame.minY + 4)
        }
        trayPanel.setFrame(NSRect(origin: origin, size: size), display: trayPanel.isVisible)
        // Child windows keep the level they were added with; follow the tree.
        trayPanel.level = host.level
        ghost.level = host.level
        updateRings()
    }

    private func updateTray() {
        tray.slots = book.available.map { i in
            let state = book.state(of: i)
            let kind: GiftTray.Kind
            let detail: String
            switch state {
            case .unopened, .undecided, .stored: kind = .keepsake; detail = "In tray. Click to hang on the tree."
            case .hung(let site): kind = .hung; detail = "On the tree, " + Self.faceNames[BranchSites.face(site)].lowercased()
            }
            return .init(kind: kind, name: GiftCatalog.names[book.designs[i]], day: "",
                         image: portrait(i), detail: detail)
        }
        tray.selected = selection
        tray.showsUndo = changed && book.canUndo
        if tray.trayExtent != trayPanel.frame.size { position() }
    }

    private func showTray() {
        guard let host = tree.window, showsGifts else { return }
        hideTimer?.invalidate()
        update()
        position()
        // Adding a child window orders it in, so fade from clear before that.
        let appearing = !trayPanel.isVisible
        if appearing { trayPanel.alphaValue = reduce ? 1 : 0 }
        if trayPanel.parent == nil { host.addChildWindow(trayPanel, ordered: .above) }
        guard appearing else { return }
        // Bring the slot that needs attention into view when the strip scrolls.
        let waiting = book.available.first { book.state(of: $0) == .undecided || book.state(of: $0) == .stored }
        if let focus = selection ?? waiting ?? book.available.last { tray.reveal(focus, animated: false) }
        trayPanel.orderFront(nil)
        if !reduce {
            NSAnimationContext.runAnimationGroup { context in
                context.duration = 0.16
                trayPanel.animator().alphaValue = 1
            }
        }
    }

    private var showsGifts: Bool { tree.model?.gifts == true }

    /// VoiceOver users reach the tray by navigation, not hover, so it stays put for them.
    private var idle: Bool {
        !hovering.tree && !hovering.tray && carry == nil && selection == nil && !pinned
            && !NSWorkspace.shared.isVoiceOverEnabled
    }

    /// Exit events can be missed when a window moves under the pointer.
    private func syncHover() {
        let pointer = NSEvent.mouseLocation
        if let host = tree.window, !host.frame.contains(pointer) { hovering.tree = false }
        if !trayPanel.frame.contains(pointer) { hovering.tray = false }
    }

    private func scheduleHide() {
        hideTimer?.invalidate()
        syncHover()
        guard idle, trayPanel.isVisible else { return }
        let timer = Timer(timeInterval: 1.2, repeats: false) { [weak self] _ in
            Task { @MainActor in
                guard let self else { return }
                self.syncHover()
                if self.idle { self.hideTray() }
            }
        }
        RunLoop.main.add(timer, forMode: .common)
        hideTimer = timer
    }

    private func hideTray() {
        changed = false
        tray.showsUndo = false
        trayPanel.parent?.removeChildWindow(trayPanel)
        trayPanel.orderOut(nil)
    }

    func hover(tree inside: Bool) {
        hovering.tree = inside
        if inside { hideTimer?.invalidate() } else { leave() }
    }

    private func hover(tray inside: Bool) {
        hovering.tray = inside
        if inside { hideTimer?.invalidate() } else { leave() }
    }

    /// A tray pinned from the menu with nothing chosen lets go once the pointer has visited and left.
    private func leave() {
        if selection == nil { pinned = false }
        scheduleHide()
    }

    private func click(_ item: Int) {
        guard let model = tree.model, showsGifts, book.available.contains(item) else { return }
        if book.slots[item] != nil {
            select(selection == item ? nil : item)
            return
        }
        let free = BranchSites.anchors.indices.filter { book.canHang(item, at: $0) }
        let facing = free.filter { BranchSites.isFacing($0, angle: model.currentAngle) }
        guard let site = (facing.isEmpty ? free : facing).randomElement() else {
            select(item)
            return
        }
        place(item, at: site, turn: facing.isEmpty)
        tray.reveal(item)
    }

    private func select(_ item: Int?) {
        selection = item
        if item == nil { pinned = false }
        update()
        if let item { tray.reveal(item) }
        if item == nil { scheduleHide() } else { showTray() }
    }

    // MARK: Placing

    private func canvas(_ site: Int, _ angle: Float) -> CGPoint {
        let p = BranchSites.point(site, angle: angle)
        return CGPoint(x: p.x * TreeView.canvas.width, y: p.y * TreeView.canvas.height)
    }

    private func distance(_ a: CGPoint, _ b: CGPoint) -> CGFloat { hypot(a.x - b.x, a.y - b.y) }

    /// Free spots facing the viewer. While carrying, the keepsake's own spot counts too.
    private func candidates(for item: Int, origin: Int?) -> [Int] {
        guard let angle = tree.model?.currentAngle else { return [] }
        return BranchSites.anchors.indices.filter { site in
            BranchSites.isFacing(site, angle: angle) && (site == origin || book.canHang(item, at: site))
        }
    }

    private func nearest(_ p: CGPoint, item: Int, origin: Int?, within radius: CGFloat) -> Int? {
        guard let angle = tree.model?.currentAngle else { return nil }
        return candidates(for: item, origin: origin)
            .map { ($0, distance(canvas($0, angle), p)) }
            .filter { $0.1 < radius }
            .min { $0.1 < $1.1 }?.0
    }

    private func treePoint(_ screen: CGPoint) -> CGPoint? {
        guard let host = tree.window else { return nil }
        return tree.convert(host.convertPoint(fromScreen: screen), from: nil)
    }

    private func canvasPoint(_ local: CGPoint) -> CGPoint {
        let scale = TreeView.canvas.height / tree.bounds.height
        return CGPoint(x: local.x * scale, y: local.y * scale)
    }

    func carryItem(for part: Int) -> Int? {
        guard tree.model?.gifts == true, carry == nil else { return nil }
        let item: Int
        if PartIDs.dailyItems.contains(part) { item = part - PartIDs.dailyItems.lowerBound }
        else if PartIDs.dailyThreads.contains(part) { item = part - PartIDs.dailyThreads.lowerBound }
        else { return nil }
        guard let slot = book.designs.firstIndex(of: item), book.slots[slot] != nil else { return nil }
        return slot
    }

    func carry(_ item: Int, phase: CarryPhase, screen: CGPoint) {
        tree.model?.prepareInteraction()
        switch phase {
        case .begin: beginCarry(item, at: screen)
        case .move: moveCarry(to: screen)
        case .end: endCarry(at: screen)
        }
    }

    private func beginCarry(_ item: Int, at screen: CGPoint) {
        guard tree.model != nil, book.available.contains(item), book.state(of: item) != .unopened else { return }
        selection = nil
        carry = Carry(item: item, origin: book.slots[item])
        showTray()
        ghostImage.image = portrait(item)
        let side = tray.size * 1.4
        ghost.setContentSize(NSSize(width: side, height: side))
        if let host = tree.window {
            ghost.level = host.level
            if ghost.parent == nil { host.addChildWindow(ghost, ordered: .above) }
        }
        ghost.alphaValue = 0
        ghost.orderFront(nil)
        moveCarry(to: screen)
    }

    private func moveCarry(to screen: CGPoint) {
        guard var current = carry, let local = treePoint(screen) else { return }
        pointer = screen
        current.overTray = trayPanel.isVisible && trayPanel.frame.insetBy(dx: -6, dy: -6).contains(screen)
        if !current.overTray { current.leftTray = true }
        let p = canvasPoint(local)
        let side = current.overTray ? 0 : edgeSide(local)
        // An edge means "turn", so it never snaps; elsewhere the nearest free spot wins.
        let onTree = side == 0 && tree.bounds.insetBy(dx: -24, dy: -24).contains(local) && p.y > 200
        current.target = current.overTray || !onTree ? nil
            : nearest(p, item: current.item, origin: current.origin, within: 260)
        carry = current
        tray.dropTarget = current.overTray && current.leftTray && current.origin != nil
        if side != edge { setEdge(side) }
        // Only the preview and rings move while carrying; the tray's slots stay as they are.
        tree.model?.decorate(layout)
        updateRings()
        // Over a spot, the tree shows the keepsake itself; elsewhere it follows the pointer.
        let frame = ghost.frame
        ghost.setFrameOrigin(CGPoint(x: screen.x - frame.width / 2, y: screen.y - frame.height * 0.8))
        ghost.alphaValue = current.target == nil ? 1 : 0
    }

    private func endCarry(at screen: CGPoint) {
        moveCarry(to: screen)
        guard let done = carry else { return }
        carry = nil
        setEdge(0)
        tray.dropTarget = false
        hideGhost()
        if done.overTray {
            if done.origin != nil && done.leftTray { commit { try $0.store(done.item) } } else { update() }
        } else if let target = done.target, target != done.origin {
            place(done.item, at: target, turn: false)
        } else {
            update()
        }
        scheduleHide()
    }

    private func hideGhost() {
        ghost.alphaValue = 0
        ghost.parent?.removeChildWindow(ghost)
        ghost.orderOut(nil)
    }

    func pick(at canvasPoint: CGPoint) -> Bool {
        guard showsGifts, let item = selection else {
            // Any other tap on the tree releases a tray pinned from the menu.
            if pinned { pinned = false; scheduleHide() }
            return false
        }
        let scale = TreeView.canvas.height / tree.bounds.height
        guard let site = nearest(canvasPoint, item: item, origin: nil, within: max(60, ringSide * scale)) else {
            select(nil)
            return false
        }
        place(item, at: site, turn: false)
        return true
    }

    private func place(_ item: Int, at site: Int, turn: Bool) {
        commit { try $0.hang(item, at: site) }
        if turn { tree.model?.showFace(BranchSites.face(site)) }
    }

    private func commit(_ change: (inout DailyGift) throws -> Void) {
        let before = book.available.map(book.state(of:))
        do {
            try change(&book)
            if book.available.map(book.state(of:)) != before { changed = true }
        } catch {
            report(error)
        }
        selection = nil
        pinned = false
        update()
        scheduleHide()
    }

    @objc func undo() {
        commit { try $0.undo() }
    }

    // MARK: Spots and edges

    private var ringSide: CGFloat { max(14, (tree.bounds.height * 0.05).rounded()) }

    private func angleChanged() {
        // Spots move with the tree, so a held keepsake re-snaps as it turns.
        if carry != nil { moveCarry(to: pointer) } else { updateRings() }
    }

    private func updateRings() {
        let item = carry?.item ?? selection
        guard let item, let model = tree.model, model.gifts else {
            if !rings.isEmpty { tree.model?.redraw() }
            rings.values.forEach { $0.removeFromSuperlayer() }
            rings = [:]
            return
        }
        let origin = carry?.origin
        let sites = Set(candidates(for: item, origin: origin))
        if sites != Set(rings.keys) { model.redraw() }
        for (site, ring) in rings where !sites.contains(site) {
            ring.removeFromSuperlayer()
            rings[site] = nil
        }
        let scale = tree.bounds.height / TreeView.canvas.height
        let side = ringSide
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        for site in sites {
            let ring = rings[site] ?? {
                let ring = CAShapeLayer()
                ring.strokeColor = NSColor(srgbRed: 0.86, green: 0.66, blue: 0.30, alpha: 1).cgColor
                ring.fillColor = NSColor(srgbRed: 1, green: 0.965, blue: 0.87, alpha: 0.55).cgColor
                ring.lineWidth = 1.5
                ring.shadowColor = NSColor.black.cgColor
                ring.shadowOpacity = 0.25
                ring.shadowRadius = 2
                ring.shadowOffset = .zero
                tree.giftLayer.addSublayer(ring)
                rings[site] = ring
                return ring
            }()
            ring.bounds = CGRect(x: 0, y: 0, width: side, height: side)
            ring.path = CGPath(ellipseIn: ring.bounds.insetBy(dx: 1.5, dy: 1.5), transform: nil)
            let p = canvas(site, model.currentAngle)
            ring.position = CGPoint(x: p.x * scale, y: p.y * scale)
            // The 3D preview stands in for the ring it snapped to.
            ring.opacity = carry?.target == site ? 0 : (site == origin ? 0.5 : 1)
        }
        CATransaction.commit()
    }

    private func edgeSide(_ local: CGPoint) -> Int {
        let w = tree.bounds.width, h = tree.bounds.height
        guard local.y > 0.22 * h, local.y < 0.94 * h else { return 0 }
        // Positive angles bring the left side forward.
        if local.x < 0.1 * w && local.x > -60 { return 1 }
        if local.x > 0.9 * w && local.x < w + 60 { return -1 }
        return 0
    }

    private func setEdge(_ side: Int) {
        edge = side
        edgeTimer?.invalidate()
        edgeTimer = nil
        edgeHint.removeAllAnimations()
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        edgeHint.opacity = 0
        CATransaction.commit()
        tree.model?.redraw()
        guard side != 0 else { return }
        let w = tree.bounds.width, h = tree.bounds.height
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        edgeHint.frame = CGRect(x: side > 0 ? 0 : w * 0.86, y: h * 0.22, width: w * 0.14, height: h * 0.72)
        edgeHint.cornerRadius = w * 0.07
        let glow = NSColor(srgbRed: 1, green: 0.82, blue: 0.42, alpha: 1)
        edgeHint.colors = [glow.withAlphaComponent(0.6).cgColor, glow.withAlphaComponent(0).cgColor]
        edgeHint.startPoint = CGPoint(x: side > 0 ? 0 : 1, y: 0.5)
        edgeHint.endPoint = CGPoint(x: side > 0 ? 1 : 0, y: 0.5)
        edgeHint.opacity = 1
        CATransaction.commit()
        if !reduce {
            let fill = CABasicAnimation(keyPath: "opacity")
            fill.fromValue = 0
            fill.toValue = 1
            fill.duration = 0.45
            edgeHint.add(fill, forKey: "hold")
        }
        armEdge(after: 0.45)
    }

    private func armEdge(after delay: TimeInterval) {
        let timer = Timer(timeInterval: delay, repeats: false) { [weak self] _ in
            Task { @MainActor in self?.edgeFired() }
        }
        RunLoop.main.add(timer, forMode: .common)
        edgeTimer = timer
    }

    private func edgeFired() {
        guard carry != nil, edge != 0 else { return }
        tree.model?.spin(by: Float(edge) * .pi / 2)
        // Keep stepping while the keepsake stays at the edge.
        armEdge(after: 0.9)
    }

    // MARK: Lifecycle

    @objc func close() {
        carry = nil
        selection = nil
        pinned = false
        tray.landing = nil
        tray.dropTarget = false
        setEdge(0)
        hideGhost()
        hideTimer?.invalidate()
        hideTray()
        update()
    }

    @objc private func resetProgress() {
        let alert = NSAlert()
        alert.alertStyle = .warning
        alert.messageText = "Reset Gift Progress?"
        alert.informativeText = "Your current history will be backed up to a dated .bak file. Your tree placements will be cleared and you’ll receive 15 randomly selected gifts."
        alert.addButton(withTitle: "Reset")
        alert.addButton(withTitle: "Cancel")
        guard alert.runModal() == .alertFirstButtonReturn else { return }
        do {
            book = try DailyStore.reset(file: file, now: clock(), zone: .current)
        } catch {
            report(error, message: "Could not reset gift progress. Please try again.")
            return
        }
        close()
        refresh()
    }

    private func announceRecovery() {
        guard let recovery else { return }
        self.recovery = nil
        let alert = NSAlert()
        alert.alertStyle = .informational
        alert.messageText = "Gift History Backed Up"
        alert.informativeText = "Your previous gift history could not be read. A backup is saved at:\n\(recovery.backup.path)\n\nYour new collection of 15 gifts is ready."
        alert.addButton(withTitle: "OK")
        if let window = tree.window {
            recoveryAlert = alert
            alert.beginSheetModal(for: window) { [weak self] _ in self?.recoveryAlert = nil }
        } else {
            alert.runModal()
        }
    }

    private func report(_ error: Error, message: String = "Could not save this change. Please try again.") {
        let alert = NSAlert(error: error)
        alert.messageText = message
        alert.runModal()
    }
}
