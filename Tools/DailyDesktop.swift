import AppKit

// Test executable only. A second process reopens the same ledger after the first exits.
@main @MainActor
struct DailyDesktop {
    static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        let folder = Bundle.main.bundleURL.deletingLastPathComponent()
        let file = folder.appending(path: "daily-\(UUID(uuidString: CommandLine.arguments[1])!).json")
        let restart = CommandLine.arguments.contains("--restart")
        let reduced = CommandLine.arguments.contains("--reduce")
        let filming = CommandLine.arguments.contains("--film")
        let first = ISO8601DateFormatter().date(from: "2026-12-14T03:00:00Z")!
        final class Clock { var day = 0 }
        let clock = Clock()
        if restart { clock.day = 2 }
        UserDefaults.standard.setVolatileDomain(["height":384, "gifts":true, "illustration":false,
            "coat":0, "twinkle":false, "ambientEffects":false], forName: UserDefaults.argumentDomain)
        let desktop: DesktopTree
        do {
            desktop = try DesktopTree(giftFile: file,
                clock: { first.addingTimeInterval(Double(clock.day)*86400) })
        } catch {
            fatalError("Desktop check: \(error)")
        }
        app.delegate = desktop
        Task { @MainActor in
            do {
                try await Task.sleep(for: .seconds(1))
                let host = app.windows.first { $0.contentView is TreeView }!
                let tree = host.contentView as! TreeView
                let model = tree.model!
                let daily = desktop.daily!
                let designs = daily.book.designs
                precondition(Set(designs).count == 15)
                let firstPart = PartIDs.dailyItemPart(designs[0])
                let tray = daily.tray
                let menu = tree.menu!
                desktop.menuNeedsUpdate(menu)
                precondition(menu.items.filter { !$0.isSeparatorItem }.map(\.title) ==
                    ["Gifts", "Cat", "Appearance", "Position", "Quit Noël"])
                let appearance = menu.item(withTitle: "Appearance")!.submenu!
                precondition(appearance.item(withTitle: "3D Model")!.state == .on)
                precondition(appearance.item(withTitle: "Show Gifts")!.state == .on)
                let size = appearance.item(withTitle: "Size")!.submenu!
                precondition(size.item(withTitle: "Medium")!.state == .on)
                let coats = menu.item(withTitle: "Cat")!.submenu!.item(withTitle: "Coat")!.submenu!
                precondition(coats.item(withTitle: "Orange Tabby")!.state == .on)
                func checkMenuActions(_ menu: NSMenu) {
                    for item in menu.items where !item.isSeparatorItem {
                        if let submenu = item.submenu { checkMenuActions(submenu) }
                        else { precondition(item.action != nil, "Missing action: \(item.title)") }
                    }
                }
                checkMenuActions(menu)
                precondition(host.frame.size == CGSize(width:256,height:384))
                model.setLights(false, reduceMotion: reduced)
                @MainActor func hit(_ x: Int, _ y: Int) -> Int {
                    model.part(at: CGPoint(x: Double(x)/0.375, y: Double(y)/0.375))
                }
                @MainActor func send(_ type: NSEvent.EventType, _ window: NSWindow, _ p: CGPoint, count: Int = 1) {
                    window.sendEvent(NSEvent.mouseEvent(with: type, location: p,
                        modifierFlags: [], timestamp: CACurrentMediaTime(), windowNumber: window.windowNumber,
                        context: nil, eventNumber: 0, clickCount: count, pressure: 1)!)
                }
                @MainActor func click(_ x: Int, _ y: Int, count: Int = 1) {
                    send(.leftMouseDown, host, CGPoint(x: x, y: y), count: count)
                    send(.leftMouseUp, host, CGPoint(x: x, y: y), count: count)
                }
                @MainActor func click(_ p: CGPoint) { click(Int(p.x.rounded()), Int(p.y.rounded())) }
                @MainActor func trayClick(_ rect: NSRect) {
                    precondition(daily.trayPanel.isVisible, "Tray hidden")
                    let p = CGPoint(x: rect.midX, y: rect.midY)
                    send(.leftMouseDown, daily.trayPanel, p)
                    send(.leftMouseUp, daily.trayPanel, p)
                }
                // Where a site's keepsake body is on the tree now, in tree window points.
                @MainActor func spot(_ site: Int) -> CGPoint {
                    let p = BranchSites.point(site, angle: model.currentAngle)
                    return CGPoint(x: p.x * tree.bounds.width, y: p.y * tree.bounds.height)
                }
                // The tree's own tracking area delivers these; check it exists, then drive it.
                precondition(tree.trackingAreas.contains {
                    $0.owner === tree && $0.options.contains(.mouseEnteredAndExited) && $0.options.contains(.inVisibleRect)
                }, "No hover tracking on the tree")
                precondition(tray.trackingAreas.contains { $0.owner === tray && $0.options.contains(.mouseEnteredAndExited) },
                             "No hover tracking on the tray")
                @MainActor func hover(_ inside: Bool) {
                    let event = NSEvent.enterExitEvent(with: inside ? .mouseEntered : .mouseExited, location: .zero,
                        modifierFlags: [], timestamp: CACurrentMediaTime(), windowNumber: host.windowNumber,
                        context: nil, eventNumber: 0, trackingNumber: 0, userData: nil)!
                    if inside { tree.mouseEntered(with: event) } else { tree.mouseExited(with: event) }
                }
                @MainActor func onTray(_ p: CGPoint) -> CGPoint {
                    daily.trayPanel.convertPoint(fromScreen: host.convertPoint(toScreen: p))
                }
                @MainActor func onHost(_ rect: NSRect) -> CGPoint {
                    host.convertPoint(fromScreen: daily.trayPanel.convertPoint(toScreen: CGPoint(x: rect.midX, y: rect.midY)))
                }
                @MainActor func grip(_ part: Int, near p: CGPoint) -> CGPoint {
                    for r in 0...14 {
                        for dx in -r...r {
                            for dy in -r...r where max(abs(dx), abs(dy)) == r {
                                let x = Int(p.x) + dx, y = Int(p.y) + dy
                                if hit(x, y) == part { return CGPoint(x: x, y: y) }
                            }
                        }
                    }
                    fatalError("No part \(part) near \(p)")
                }
                @MainActor func element(_ item: Int) -> NSAccessibilityElement {
                    tray.accessibilityChildren()!.compactMap { $0 as? NSAccessibilityElement }
                        .first { $0.accessibilityIdentifier() == "gift-slot-\(item)" }!
                }
                @MainActor func perform(_ item: Int, _ name: String) {
                    let actions = element(item).accessibilityCustomActions() ?? []
                    guard let action = actions.first(where: { $0.name == name }) else {
                        fatalError("Missing \(name): \(actions.map(\.name))")
                    }
                    precondition(action.handler?() == true)
                }
                @MainActor func gifts() -> NSMenu {
                    let menu = tree.menu!
                    desktop.menuNeedsUpdate(menu)
                    return menu.item(withTitle: "Gifts")!.submenu!
                }
                @MainActor func shelf(_ title: String, _ choice: String? = nil) {
                    var sub = gifts()
                    if let choice {
                        sub = sub.item(withTitle: title)!.submenu!
                        sub.performActionForItem(at: sub.indexOfItem(withTitle: choice))
                    } else {
                        sub.performActionForItem(at: sub.indexOfItem(withTitle: title))
                    }
                }
                // The real pointer can rest on the tree; then the tray rightly stays.
                @MainActor func hidden() -> Bool {
                    let pointer = NSEvent.mouseLocation
                    let near = host.frame.union(daily.trayPanel.frame).insetBy(dx: -4, dy: -4).contains(pointer)
                    return near || !daily.trayPanel.isVisible
                }
                @MainActor func shot(_ w: NSWindow, _ name: String) throws {
                    let cg = CGWindowListCreateImage(.null, .optionIncludingWindow, CGWindowID(w.windowNumber),
                                                     [.boundsIgnoreFraming,.nominalResolution])!
                    let data = NSBitmapImageRep(cgImage:cg).representation(using:.png,properties:[:])!
                    try data.write(to: folder.appending(path:"DayFrames/\(name).png"))
                }
                // The tree with its tray and any carried keepsake, on a plain backdrop.
                @MainActor func composite(_ name: String) throws {
                    let windows = [host] + (host.childWindows ?? []).filter { $0.isVisible && $0.alphaValue > 0 }
                    let union = windows.map(\.frame).reduce(host.frame) { $0.union($1) }.insetBy(dx: -18, dy: -18)
                    let scale = host.backingScaleFactor
                    let context = CGContext(data: nil, width: Int(union.width * scale), height: Int(union.height * scale),
                        bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                        bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
                    context.setFillColor(CGColor(srgbRed: 0.17, green: 0.22, blue: 0.29, alpha: 1))
                    context.fill(CGRect(x: 0, y: 0, width: context.width, height: context.height))
                    for w in windows {
                        guard let cg = CGWindowListCreateImage(.null, .optionIncludingWindow, CGWindowID(w.windowNumber),
                                                               [.boundsIgnoreFraming, .bestResolution]) else { continue }
                        context.draw(cg, in: CGRect(x: (w.frame.minX - union.minX) * scale, y: (w.frame.minY - union.minY) * scale,
                                                    width: w.frame.width * scale, height: w.frame.height * scale))
                    }
                    let data = NSBitmapImageRep(cgImage: context.makeImage()!).representation(using: .png, properties: [:])!
                    try data.write(to: folder.appending(path: "DayFrames/\(name)\(reduced ? "-reduced" : "").png"))
                }
                var frame = 0
                @MainActor func hold(_ ticks: Int, turn: Float = 0) async throws {
                    let start = CACurrentMediaTime()
                    for tick in 1...ticks {
                        if turn != 0 { model.turn(by: turn/Float(ticks)) }
                        let delay = start + Double(tick)/24 - CACurrentMediaTime()
                        if delay > 0 { try await Task.sleep(for:.seconds(delay)) }
                        if filming {
                            try shot(host, "\(frame)")
                            if daily.trayPanel.isVisible { try shot(daily.trayPanel, "tray\(frame)") }
                            frame += 1
                        }
                    }
                }
                for _ in 0..<40 where hit(61,27) == 0 { try await Task.sleep(for:.milliseconds(80)) }
                precondition([hit(39,33),hit(61,27),hit(85,21),hit(184,20),hit(214,23)] == [24,25,26,27,28])
                precondition(hit(111,98) == 3 && hit(108,268) == 16)
                if restart {
                    precondition(daily.book.slots.prefix(3) == [0,1,2] && designs.prefix(3).map { model.daily[$0] } == [0,1,2])
                    precondition(hit(128,20) == 43)
                    try shot(host,"restart")
                    shelf("Undo Last Placement")
                    precondition(daily.book.slots.prefix(3) == [0,1,nil] && designs.prefix(3).map { model.daily[$0] } == [0,1,-1])
                    shelf("Show Gift Tray")
                    hover(true)
                    try await hold(6)
                    precondition(tray.slots.prefix(3).map(\.kind) == [.hung, .hung, .keepsake])
                    trayClick(tray.slotRect(2))
                    let automatic = daily.book.slots[2]!
                    precondition(![0, 1, 5].contains(automatic) && daily.selection == nil)
                    trayClick(tray.undoRect)
                    precondition(daily.book.slots[2] == nil)
                    // 1 is taken and 5 is on a neighboring twig too close to it.
                    precondition(BranchSites.conflicts(1, 5))
                    // Dragging toward a blocked spot lands on the nearest free one.
                    let slot = CGPoint(x: tray.slotRect(2).midX, y: tray.slotRect(2).midY)
                    send(.leftMouseDown, daily.trayPanel, slot)
                    send(.leftMouseDragged, daily.trayPanel, CGPoint(x: slot.x, y: slot.y + 8))
                    precondition(daily.isCarrying && daily.selection == nil)
                    precondition(!daily.visibleSpots.isEmpty && daily.visibleSpots.allSatisfy {
                        ![0, 1, 5].contains($0) && daily.book.canHang(2, at: $0)
                            && BranchSites.isFacing($0, angle: model.currentAngle)
                    })
                    send(.leftMouseDragged, daily.trayPanel, onTray(spot(5)))
                    let near = daily.carryTarget!
                    precondition(![1, 5].contains(near) && model.daily[designs[2]] == Float(near) && daily.book.slots[2] == nil)
                    try await hold(8)
                    try composite("Snap")
                    // Back onto the tray: nothing changes.
                    send(.leftMouseDragged, daily.trayPanel, slot)
                    send(.leftMouseUp, daily.trayPanel, slot)
                    precondition(!daily.isCarrying && daily.book.slots[2] == nil && model.daily[designs[2]] == -1)
                    for (face, name) in ["Left", "Back", "Right", "Front"].enumerated().map({ ($0.offset + 1, $0.element) }) {
                        perform(2, (daily.book.slots[2] == nil ? "Hang on " : "Move to ") + name)
                        let site = daily.book.slots[2]!
                        precondition(BranchSites.face(site) == face % 4 && model.daily[designs[2]] == Float(site))
                        try await hold(14)
                        try composite("Side\(face % 4)")
                    }
                    let restored = try DailyGift(file: file, now: first.addingTimeInterval(2*86400))
                    precondition(restored.slots == daily.book.slots && BranchSites.faces[0].contains(restored.slots[2]!))
                    perform(2, "Put Away")
                    precondition(daily.book.state(of: 2) == .stored && model.daily[designs[2]] == -1 && tray.showsUndo)
                    trayClick(tray.undoRect)
                    precondition(daily.book.slots == restored.slots)
                    print("Gift tray: blocked spots, snapping, tray drop, four sides, put away and undo passed")
                    print("Separate-process restore and undo passed")
                    app.terminate(nil)
                    return
                }
                precondition(daily.book.available.count == 15 && hit(128,20) == 43)
                // Every floor gift opens the same tray, including repeated clicks.
                for (part, point) in zip([24, 25, 26, 27, 28, 43],
                                        [CGPoint(x: 39, y: 33), CGPoint(x: 61, y: 27),
                                         CGPoint(x: 85, y: 21), CGPoint(x: 184, y: 20),
                                         CGPoint(x: 214, y: 23), CGPoint(x: 128, y: 20)]) {
                    daily.close()
                    let p = grip(part, near: point)
                    click(p)
                    precondition(daily.trayPanel.isVisible, "Gift box \(part) did not open the tray")
                    click(Int(p.x), Int(p.y), count: 2)
                    precondition(daily.trayPanel.isVisible)
                    try await hold(24)
                }
                for part in PartIDs.giftLids {
                    daily.close()
                    model.tap(part: part)
                    precondition(daily.trayPanel.isVisible, "Gift lid \(part) did not open the tray")
                }
                // One press places a gift; the next press selects it without moving it.
                for item in 0..<3 {
                    let allowed = BranchSites.anchors.indices.filter { daily.book.canHang(item, at: $0) }
                    let facing = allowed.filter { BranchSites.isFacing($0, angle: model.currentAngle) }
                    tray.reveal(item, animated: false)
                    trayClick(tray.slotRect(item))
                    let placed = daily.book.slots[item]!
                    precondition((facing.isEmpty ? allowed : facing).contains(placed))
                    precondition(daily.selection == nil && tray.showsUndo && tray.slots[item].kind == .hung)
                    precondition(model.daily[designs[item]] == Float(placed))
                    let saved = try DailyGift(file: file, now: first)
                    precondition(saved.slots == daily.book.slots)
                    trayClick(tray.slotRect(item))
                    precondition(daily.selection == item && daily.book.slots[item] == placed)
                    try await hold(24)
                    if item == 0 {
                        let target = BranchSites.anchors.indices.first {
                            daily.book.canHang(item, at: $0) && BranchSites.isFacing($0, angle: model.currentAngle)
                        }!
                        let p = grip(firstPart, near: spot(placed))
                        send(.leftMouseDown, host, p)
                        send(.leftMouseDragged, host, CGPoint(x: p.x + 5, y: p.y + 5))
                        send(.leftMouseDragged, host, spot(target))
                        precondition(daily.book.slots[item] == placed && daily.carryTarget == target)
                        send(.leftMouseUp, host, spot(target))
                        precondition(daily.book.slots[item] == target && !daily.isCarrying)
                        let moved = try DailyGift(file: file, now: first)
                        precondition(moved.slots[item] == target)
                    }
                }
                for item in 0..<3 { shelf(GiftCatalog.names[designs[item]], "Put Away") }
                daily.close()
                model.front()
                try await hold(24)
                print("Every gift box opens the tray; clicks place in free visible spots and persist")
                // Keep large targets, with no more than five gifts in one page.
                let strip = GiftTray(frame: .zero)
                strip.size = 52
                strip.limit = 256
                var picked: [Int] = []
                strip.onClick = { picked.append($0) }
                let stand = NSPanel(contentRect: NSRect(x: -4000, y: -4000, width: 10, height: 10),
                                    styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
                stand.contentView = strip
                @MainActor func days(_ n: Int, today: Int = 0) -> [GiftTray.Slot] {
                    (0..<n).map { i in
                        .init(kind: i < today ? .hung : i == today ? .wrapped : .locked, name: "Day \(i + 1)",
                              day: "\(i + 14)", image: nil, detail: "")
                    }
                }
                var last: CGFloat = 52
                for n in 1...30 {
                    strip.slots = days(n)
                    let extent = strip.trayExtent
                    stand.setContentSize(extent)
                    precondition(strip.side >= GiftTray.minSide && strip.side <= last, "Slot grew at \(n)")
                    precondition(n > 4 || strip.side == 52, "Shrunk at \(n)")
                    precondition(extent.width <= 256 || n <= 4)
                    precondition(strip.scrolls == (n > 5), "Scroll threshold at \(n): \(strip.visibleCount)")
                    precondition(strip.visibleCount == min(n, 5) && strip.side >= 44)
                    last = strip.side
                }
                strip.slots = days(24, today: 20)
                stand.setContentSize(strip.trayExtent)
                strip.reveal(23, animated: false)
                let pitch = strip.side + GiftTray.gap
                precondition(strip.isVisible(20) && strip.emphasis(20) == 1 && strip.offset == strip.maxOffset)
                precondition(strip.emphasis(19) < 0.01 && strip.emphasis(23) == 1, "Ends")
                // A precise swipe follows the fingers, then settles on a whole slot.
                strip.reveal(0, animated: false)
                let swipe = CGEvent(scrollWheelEvent2Source: nil, units: .pixel, wheelCount: 2, wheel1: 0, wheel2: -70, wheel3: 0)!
                swipe.setIntegerValueField(.scrollWheelEventIsContinuous, value: 1)
                strip.scrollWheel(with: NSEvent(cgEvent: swipe)!)
                precondition(abs(strip.offset - 70) < 0.5, "Swipe moved \(strip.offset)")
                try await Task.sleep(for: .milliseconds(500))
                precondition(abs(strip.offset - pitch) < 0.5, "Settled at \(strip.offset)")
                // A wheel notch moves one slot.
                let notch = CGEvent(scrollWheelEvent2Source: nil, units: .line, wheelCount: 1, wheel1: -1, wheel2: 0, wheel3: 0)!
                strip.scrollWheel(with: NSEvent(cgEvent: notch)!)
                try await Task.sleep(for: .milliseconds(400))
                precondition(abs(strip.offset - 2 * pitch) < 0.5, "Notch moved to \(strip.offset)")
                // Clicking a full slot picks it; a shrunken end slot only scrolls into view.
                @MainActor func press(_ i: Int) {
                    // Straight to the view: the stand is never ordered on screen.
                    let r = strip.slotRect(i)
                    for type in [NSEvent.EventType.leftMouseDown, .leftMouseUp] {
                        let event = NSEvent.mouseEvent(with: type, location: CGPoint(x: r.midX, y: r.midY), modifierFlags: [],
                            timestamp: CACurrentMediaTime(), windowNumber: stand.windowNumber, context: nil,
                            eventNumber: 0, clickCount: 1, pressure: 1)!
                        if type == .leftMouseDown { strip.mouseDown(with: event) } else { strip.mouseUp(with: event) }
                    }
                }
                press(4)
                precondition(picked == [4])
                press(2)
                precondition(picked == [4], "End slot acted")
                try await Task.sleep(for: .milliseconds(400))
                precondition(strip.offset < 2 * pitch && strip.emphasis(2) == 1)
                // VoiceOver reaches every day, and pressing a hidden one brings it into view.
                let rows = strip.accessibilityChildren()!.compactMap { $0 as? NSAccessibilityElement }
                precondition(rows.count == 24 && !strip.isVisible(20))
                precondition(rows[20].accessibilityPerformPress() && picked.last == 20)
                try await Task.sleep(for: .milliseconds(400))
                precondition(strip.isVisible(20) && rows[20].accessibilityFrame() == stand.convertToScreen(strip.convert(strip.slotRect(20), to: nil)))
                print("Gift tray overflow: minimum 44 pt, maximum five slots, swipe, notch, end slots and VoiceOver passed")
                // Hover only keeps an open tray visible; it never opens a closed tray.
                daily.close()
                hover(true)
                precondition(!daily.trayPanel.isVisible, "Hover opened the gift tray")
                try await Task.sleep(for: .milliseconds(250))
                precondition(!daily.trayPanel.isVisible, "Hover delayed opening the gift tray")
                hover(false)
                shelf("Show Gift Tray")
                hover(true)
                precondition(daily.trayPanel.isVisible && daily.trayPanel.parent === host)
                precondition(tray.slots.count == 15 && tray.slots.allSatisfy { $0.kind == .keepsake && $0.image != nil } && !tray.showsUndo)
                hover(false)
                try await Task.sleep(for: .milliseconds(1500))
                precondition(hidden(), "Tray stayed visible")
                if !daily.trayPanel.isVisible {
                    hover(true)
                    precondition(!daily.trayPanel.isVisible, "Hover reopened the hidden gift tray")
                    hover(false)
                }
                click(61,27)
                precondition(daily.book.state(of:0) == .stored)
                try await hold(filming ? 36 : 6)
                if filming { try shot(host, "parcel") }
                if reduced {
                    model.turn(by:0.3)
                    try await hold(6)
                }
                let px = reduced ? 161 : 128
                precondition(hit(px,20) == 43)
                click(px,20)
                try await Task.sleep(for:.milliseconds(130))
                precondition(hit(px,20) == 43)
                click(px,20,count:2)
                trayClick(tray.slotRect(0))
                precondition(daily.book.slots[0] != nil && daily.selection == nil && daily.trayPanel.isVisible)
                precondition(BranchSites.isFacing(daily.book.slots[0]!, angle: model.currentAngle))
                try await hold(filming ? 27 : 16)
                if reduced { precondition(hit(108,268) != 16, "Parcel retap reset the angle") }
                precondition(tray.landing == nil && tray.slots[0].kind == .hung)
                try composite("Unwrapped")
                trayClick(tray.undoRect)
                precondition(daily.book.state(of: 0) == .stored)
                hover(true)
                model.front()
                try await hold(filming ? 12 : 10)
                // A placed gift can still be selected and moved to a specific spot.
                shelf(GiftCatalog.names[designs[0]], "Hang on Front")
                trayClick(tray.slotRect(0))
                click(spot(3))
                precondition(daily.book.slots[0] == 3 && daily.selection == nil && tray.showsUndo)
                try await hold(filming ? 15 : 5)
                trayClick(tray.undoRect)
                precondition(daily.book.slots[0] == 0)
                shelf(GiftCatalog.names[designs[0]], "Put Away")
                precondition(daily.book.state(of:0) == .stored && model.daily[designs[0]] == -1)
                // Drag from the tray: the tree previews each spot; only the drop saves.
                let slot = CGPoint(x: tray.slotRect(0).midX, y: tray.slotRect(0).midY)
                send(.leftMouseDown, daily.trayPanel, slot)
                send(.leftMouseDragged, daily.trayPanel, CGPoint(x: slot.x, y: slot.y + 8))
                send(.leftMouseDragged, daily.trayPanel, onTray(CGPoint(x: spot(1).x + 8, y: spot(1).y - 6)))
                precondition(daily.carryTarget == 1 && model.daily[designs[0]] == 1 && daily.book.slots[0] == nil)
                try await hold(filming ? 18 : 8)
                try composite("Carry")
                send(.leftMouseDragged, daily.trayPanel, onTray(spot(0)))
                precondition(daily.carryTarget == 0 && model.daily[designs[0]] == 0 && daily.book.slots[0] == nil)
                if !filming {
                    // Both endpoints are outside this strip. Only an actual
                    // intermediate pose on the panel can put the stocking here.
                    var crossed = false
                    for _ in 0..<34 {
                        try await Task.sleep(for: .milliseconds(12))
                        for x in stride(from: 100, through: 180, by: 3) {
                            if stride(from: 155, through: 300, by: 3).contains(where: { hit(x,$0) == firstPart }) {
                                crossed = true
                                break
                            }
                        }
                    }
                    precondition(crossed != reduced, "Unexpected preview motion across the crown")
                }
                send(.leftMouseUp, daily.trayPanel, onTray(spot(0)))
                precondition(daily.book.slots[0] == 0 && !daily.isCarrying)
                try await hold(filming ? 10 : 5)
                // Lift it from the tree and hold at the left edge: the tree turns a quarter.
                let before = model.currentAngle
                let lift = grip(firstPart, near: spot(0))
                send(.leftMouseDown, host, lift)
                send(.leftMouseDragged, host, CGPoint(x: lift.x + 5, y: lift.y + 5))
                precondition(daily.isCarrying && daily.carryTarget == 0)
                send(.leftMouseDragged, host, CGPoint(x: 8, y: 220))
                precondition(daily.carryTarget == nil && model.daily[designs[0]] == -1)
                try await Task.sleep(for: .milliseconds(620))
                send(.leftMouseDragged, host, CGPoint(x: 128, y: 300))
                try await hold(14)
                let turned = (model.currentAngle - before - .pi / 2).remainder(dividingBy: 2 * .pi)
                precondition(abs(turned) < 0.01, "Edge hold did not turn a quarter: \(model.currentAngle)")
                let side = BranchSites.faces[1].first { daily.book.canHang(0, at: $0) }!
                send(.leftMouseDragged, host, spot(side))
                precondition(daily.carryTarget == side)
                send(.leftMouseUp, host, spot(side))
                precondition(daily.book.slots[0] == side)
                try await hold(filming ? 12 : 5)
                // Onto the tray puts it away; Undo brings it back.
                let away = grip(firstPart, near: spot(side))
                send(.leftMouseDown, host, away)
                send(.leftMouseDragged, host, CGPoint(x: away.x + 5, y: away.y - 5))
                send(.leftMouseDragged, host, onHost(tray.slotRect(1)))
                precondition(tray.dropTarget)
                send(.leftMouseUp, host, onHost(tray.slotRect(1)))
                precondition(daily.book.state(of:0) == .stored && model.daily[designs[0]] == -1)
                trayClick(tray.undoRect)
                precondition(daily.book.slots[0] == side)
                // Released away from the tree and tray: nothing changes.
                let stay = grip(firstPart, near: spot(side))
                send(.leftMouseDown, host, stay)
                send(.leftMouseDragged, host, CGPoint(x: stay.x + 5, y: stay.y + 5))
                send(.leftMouseDragged, host, CGPoint(x: 128, y: 640))
                send(.leftMouseUp, host, CGPoint(x: 128, y: 640))
                precondition(daily.book.slots[0] == side && model.daily[designs[0]] == Float(side))
                shelf(GiftCatalog.names[designs[0]], "Move to Front")
                precondition(daily.book.slots[0] == 0)
                try await hold(filming ? 16 : 14)
                for day in 1...2 {
                    clock.day = day
                    daily.refresh()
                    daily.refresh()
                    try await hold(filming ? 16 : 7)
                    precondition(daily.book.designs == designs && hit(128,20) == 43 && tray.slots[day].kind == .keepsake)
                    click(128,20)
                    tray.reveal(day, animated: false)
                    trayClick(tray.slotRect(day))
                    precondition(daily.book.slots[day] != nil && daily.selection == nil)
                    try await hold(filming ? 24 : 16)
                    shelf(GiftCatalog.names[designs[day]], "Put Away")
                    // Explicit VoiceOver placement still chooses a named side.
                    perform(day, "Hang on Front")
                    precondition(daily.book.slots[day] == day)
                    try await hold(filming ? 18 : 6)
                }
                hover(false)
                try await hold(10)
                precondition(daily.book.slots.prefix(3) == [0,1,2] && hit(128,20) == 43)
                precondition(tray.slots.prefix(3).map(\.kind) == [.hung, .hung, .hung])
                try await Task.sleep(for: .milliseconds(1400))
                precondition(hidden(), "Tray stayed visible")
                if filming || reduced { try shot(host, reduced ? "reduced" : "front") }
                precondition([hit(39,33), hit(61,27), hit(85,21), hit(184,20), hit(214,23)] == [24,25,26,27,28])
                if reduced {
                    try await hold(8)
                    try shot(host, "still")
                }
                try await hold(32,turn:-.pi/2)
                try await hold(7)
                if filming { try shot(host, "side") }
                precondition([hit(39,33),hit(61,27),hit(85,21)].contains(43) == false)
                try await hold(32,turn:-.pi/2)
                try await hold(7)
                precondition(hit(111,98) != 3)
                model.front()
                try await hold(24)
                precondition(hit(111,98) == 3 && designs.prefix(3).map { model.daily[$0] } == [0,1,2])
                let snowflake = gifts().item(withTitle: GiftCatalog.names[designs[2]])!
                precondition(snowflake.state == .on)
                shelf(GiftCatalog.names[designs[2]], "Put Away")
                precondition(daily.book.state(of:2) == .stored && model.daily[designs[2]] == -1)
                // Select the automatically placed keepsake; its move spots follow a resize.
                shelf("Show Gift Tray")
                tray.reveal(2, animated: false)
                trayClick(tray.slotRect(2))
                trayClick(tray.slotRect(2))
                precondition(daily.selection == 2 && daily.trayPanel.isVisible && !daily.visibleSpots.isEmpty)
                let home = host.frame
                for frame in [NSRect(x: home.minX, y: home.minY, width: 192, height: 288), home] {
                    let height = frame.height
                    host.setFrame(frame, display: true)
                    daily.position()
                    let rings = (tree.giftLayer.sublayers ?? []).compactMap { $0 as? CAShapeLayer }.map(\.position)
                    precondition(rings.count == daily.visibleSpots.count)
                    for site in daily.visibleSpots {
                        let p = spot(site)
                        precondition(rings.contains { hypot($0.x - p.x, $0.y - p.y) < 1 }, "Stale ring \(site) at \(height)")
                    }
                    precondition(abs(daily.trayPanel.frame.midX - host.frame.midX) < 1 || daily.trayPanel.frame.maxY > host.frame.minY)
                }
                precondition(host.frame == home)
                shelf(GiftCatalog.names[designs[2]], "Put Away")
                // Hiding gifts drops the choice and every way to place one.
                let showGifts = { () -> Void in
                    let menu = tree.menu!
                    desktop.menuNeedsUpdate(menu)
                    let appearance = menu.item(withTitle: "Appearance")!.submenu!
                    appearance.performActionForItem(at: appearance.indexOfItem(withTitle: "Show Gifts"))
                }
                showGifts()
                precondition(!model.gifts && daily.selection == nil && daily.visibleSpots.isEmpty && !daily.trayPanel.isVisible)
                desktop.menuNeedsUpdate(menu)
                precondition(menu.item(withTitle: "Gifts") == nil)
                let entries = NSMenu()
                daily.addEntries(to: entries)
                precondition(entries.items.isEmpty && (element(2).accessibilityCustomActions() ?? []).isEmpty)
                click(spot(2))
                precondition(daily.book.state(of: 2) == .stored && model.daily[designs[2]] == -1)
                showGifts()
                precondition(model.gifts && daily.selection == nil && daily.book.state(of: 2) == .stored)
                // No slot changed, yet VoiceOver sees the actions again.
                precondition(element(2).accessibilityCustomActions()?.contains { $0.name == "Hang on Front" } == true)
                shelf(GiftCatalog.names[designs[2]], "Hang on Front")
                precondition(daily.book.slots.prefix(3) == [0,1,2])
                // A tray pinned from the menu with nothing to choose lets go on the next tap.
                shelf("Show Gift Tray")
                precondition(daily.trayPanel.isVisible && daily.selection == nil)
                let blank = stride(from: 4, through: 40, by: 4).map { CGPoint(x: $0, y: 60) }.first { hit(Int($0.x), Int($0.y)) == 0 }!
                click(blank)
                try await Task.sleep(for: .milliseconds(1500))
                precondition(hidden(), "Pinned tray stayed visible")
                precondition(daily.book.slots.prefix(3) == [0,1,2])
                // The last gift is reachable offscreen by VoiceOver and by the menu.
                let lastGift = 14
                shelf("Show Gift Tray")
                precondition(element(lastGift).accessibilityPerformPress() && daily.book.slots[lastGift] != nil)
                try await hold(8)
                precondition(tray.isVisible(lastGift))
                shelf(GiftCatalog.names[designs[lastGift]], "Put Away")
                perform(lastGift, "Hang on Back")
                precondition(daily.book.slots[lastGift] != nil && tray.slots[lastGift].kind == .hung)
                shelf(GiftCatalog.names[designs[lastGift]], "Put Away")
                precondition(daily.book.slots[lastGift] == nil)
                // The restart scenario exercises the most recent placement on slot 2.
                shelf(GiftCatalog.names[designs[2]], "Put Away")
                shelf(GiftCatalog.names[designs[2]], "Hang on Front")
                print("Desktop passed: 15 gifts, tray scroll, selection, drag, placement, undo and restart")
                app.terminate(nil)
            } catch { fatalError("Desktop check: \(error)") }
        }
        app.run()
    }
}
