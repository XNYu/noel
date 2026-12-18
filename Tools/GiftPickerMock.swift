import AppKit

// Standalone design study. No DailyGift file or desktop preferences.
@main @MainActor
private final class GiftPickerMock: NSView {
    private let renderer: ToonRenderer
    private var gifts = ["红袜", "金色小鱼", "银雪花"]
    private var pictures: [NSImage] = []
    private var hung: [Int?] = [nil, nil, nil]
    private var filter = 0
    private let shelf = CGRect(x: 12, y: 16, width: 216, height: 416)
    private var offset: CGFloat = 0
    private var thumbGrab: CGFloat?
    private var rowHeight: CGFloat { shelf.height / 4 }
    private var many: Bool { gifts.count > 3 }
    private var filtered: [Int] {
        gifts.indices.filter { filter == 0 || (filter == 1 ? hung[$0] == nil : hung[$0] != nil) }
    }
    private var contentHeight: CGFloat { CGFloat((filtered.count + 1) / 2) * rowHeight }
    private var limit: CGFloat { max(0, contentHeight - shelf.height) }
    private var thumb: CGRect {
        let height = shelf.height * shelf.height / max(shelf.height, contentHeight)
        let travel = (shelf.height - height) * offset / max(limit, 1)
        return CGRect(x: 234, y: shelf.maxY - height - travel, width: 4, height: height)
    }
    private var selected: Int?
    private var trial: Int?
    private var face = 0
    private var tree: NSImage?
    private var pointer: CGPoint?
    private var pressed: Target?
    private var dragging = false

    private let paper = NSColor(srgbRed: 1, green: 0.985, blue: 0.949, alpha: 1)
    private let mist = NSColor(srgbRed: 0.884, green: 0.926, blue: 0.89, alpha: 1)
    private let pine = NSColor(srgbRed: 0.07, green: 0.26, blue: 0.21, alpha: 1)
    private let soft = NSColor(srgbRed: 0.32, green: 0.39, blue: 0.34, alpha: 1)
    private let gold = NSColor(srgbRed: 0.99, green: 0.8, blue: 0.36, alpha: 1)
    private let stage = CGRect(x: 248, y: 0, width: 424, height: 544)
    private let scene = CGRect(x: 311.48, y: 73, width: 297.04, height: 446)
    private let confirm = CGRect(x: 488, y: 18, width: 144, height: 40)
    private let cancel = CGRect(x: 405, y: 18, width: 73, height: 40)
    private let takeBack = CGRect(x: 525, y: 18, width: 76, height: 40)
    private let sides = ["正面", "左侧", "背面", "右侧"]

    private enum Target: Equatable {
        case gift(Int), site(Int), turn(Int), confirm, cancel, remove, close
        case filter(Int), scroll
    }

    private init(root: URL) throws {
        renderer = try ToonRenderer(resources: root.appending(path: "Xmas.app/Contents/Resources"))
        super.init(frame: CGRect(x: 0, y: 0, width: 672, height: 544))
        if !CommandLine.arguments.contains("--three") {
            try loadAlbum(root.appending(path: "Art/AssetKit"))
        } else {
            for i in gifts.indices {
                guard let cg = try renderer.portrait(item: i) else { throw CocoaError(.fileReadCorruptFile) }
                pictures.append(NSImage(cgImage: cg, size: CGSize(width: 112, height: 112)))
            }
        }
        addTrackingArea(NSTrackingArea(rect: .zero, options: [.activeAlways, .inVisibleRect, .mouseMoved,
            .mouseEnteredAndExited, .enabledDuringMouseDrag], owner: self, userInfo: nil))
        try render()
    }

    required init?(coder: NSCoder) { fatalError() }

    private func loadAlbum(_ folder: URL) throws {
        let data = try Data(contentsOf: folder.appending(path: "Noel-Front.png"))
        guard let atlas = NSBitmapImageRep(data: data)?.cgImage
        else { throw CocoaError(.fileReadCorruptFile) }
        let csv = try String(contentsOf: folder.appending(path: "Noel-Schedule.csv"), encoding: .utf8)
        var names = [Int: String]()
        for cell in csv.split(whereSeparator: { $0 == "," || $0.isNewline }) where cell.first == "N" {
            let entry = cell.split(separator: " ", maxSplits: 1)
            if entry.count == 2, let number = Int(entry[0].dropFirst()) { names[number] = String(entry[1]) }
        }
        gifts = []
        for i in 0..<30 {
            let tile = CGRect(x: i % 5 * 256, y: i / 5 * 256, width: 256, height: 256)
            guard let name = names[i + 1], let image = atlas.cropping(to: tile) else {
                throw CocoaError(.fileReadCorruptFile)
            }
            gifts.append(name)
            pictures.append(NSImage(cgImage: image, size: tile.size))
        }
        hung = Array(repeating: nil, count: gifts.count)
    }

    private func render() throws {
        var pose = ScenePose(angle: BranchSites.angle(face))
        for i in hung.indices where !many {
            if let id = i == selected ? trial ?? hung[i] : hung[i] { pose.daily[i] = Float(id) }
        }
        tree = NSImage(cgImage: try renderer.frame(pose, publishHits: false), size: scene.size)
        needsDisplay = true
    }

    private func free(_ id: Int, for item: Int) -> Bool {
        !hung.indices.contains { i in
            i != item && hung[i].map { BranchSites.conflicts(id, $0) } == true
        }
    }

    private func point(_ id: Int) -> CGPoint {
        let p = BranchSites.point(id)
        return CGPoint(x: scene.minX + p.x * scene.width, y: scene.minY + p.y * scene.height)
    }

    private func cell(_ i: Int) -> CGPoint {
        CGPoint(x: shelf.minX + (CGFloat(i % 2) + 0.5) * shelf.width / 2,
                y: shelf.maxY - CGFloat(i / 2) * rowHeight - 38 + offset)
    }
    private func tab(_ i: Int) -> CGPoint { CGPoint(x: 50 + i * 74, y: 460) }
    private func arrow(_ d: Int) -> CGPoint { CGPoint(x: 460 + d * 178, y: 291) }

    private func scroll(to value: CGFloat) {
        offset = min(limit, max(0, value))
        needsDisplay = true
    }

    override func scrollWheel(with event: NSEvent) {
        guard let window else { return }
        let location = event.window == nil ? window.convertPoint(fromScreen: event.locationInWindow) : event.locationInWindow
        let p = convert(location, from: nil)
        guard bounds.contains(p), p.x < stage.minX, !dragging, thumbGrab == nil else { return }
        pointer = p
        scroll(to: offset - event.scrollingDeltaY * (event.hasPreciseScrollingDeltas ? 1 : rowHeight / 3))
    }

    private func square(_ point: CGPoint, _ size: CGFloat) -> CGRect {
        CGRect(x: point.x - size / 2, y: point.y - size / 2, width: size, height: size)
    }

    private func target(_ p: CGPoint) -> Target? {
        if square(CGPoint(x: 644, y: 516), 38).contains(p) { return .close }
        if p.x < stage.minX {
            for i in 0..<3 where abs(tab(i).x - p.x) < 35 && abs(tab(i).y - p.y) < 19 { return .filter(i) }
            if limit > 0 && abs(p.x - thumb.midX) < 8 && (shelf.minY...shelf.maxY).contains(p.y) {
                return .scroll
            }
            if shelf.contains(p) {
                let row = Int((shelf.maxY + offset - p.y) / rowHeight)
                let index = 2 * row + (p.x < shelf.midX ? 0 : 1)
                let items = filtered
                if items.indices.contains(index) { return .gift(items[index]) }
            }
            return nil
        }
        if trial != nil {
            if confirm.contains(p) { return .confirm }
            if cancel.contains(p) { return .cancel }
        } else {
            if let selected, hung[selected] != nil, takeBack.contains(p) { return .remove }
            for d in [-1, 1] where square(arrow(d), 44).contains(p) {
                return .turn(d)
            }
        }
        guard let selected, scene.contains(p) else { return nil }
        func distance(_ id: Int) -> CGFloat { hypot(point(id).x - p.x, point(id).y - p.y) }
        // Test the nearest point before filtering, so blocked drops never skip to a neighbor.
        guard let id = BranchSites.faces[face].min(by: { distance($0) < distance($1) }),
              distance(id) <= (dragging ? 21 : 14), free(id, for: selected),
              trial == nil || dragging || id == trial else { return nil }
        return .site(id)
    }

    private func act(_ action: Target) {
        let previousFace = face
        switch action {
        case .scroll: return
        case .filter(let index):
            guard filter != index else { return }
            filter = index
            scroll(to: 0)
            return
        case .gift(let i):
            trial = nil
            selected = selected == i ? nil : i
            if selected != nil, let site = hung[i] { face = BranchSites.face(site) }
        case .site(let id):
            guard let selected, free(id, for: selected), hung[selected] != id else { return }
            trial = id
        case .turn(let direction): face = (face + 4 + direction) % 4
        case .confirm:
            guard let selected, let trial, free(trial, for: selected) else { return }
            hung[selected] = trial
            self.selected = nil
            self.trial = nil
        case .cancel: trial = nil
        case .remove:
            guard let selected else { return }
            hung[selected] = nil
            self.selected = nil
        case .close: NSApp.terminate(nil); return
        }
        scroll(to: offset)
        if many && previousFace == face { return }
        do { try render() } catch { NSAlert(error: error).runModal() }
    }

    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    override func mouseMoved(with event: NSEvent) {
        let p = convert(event.locationInWindow, from: nil)
        pointer = bounds.contains(p) ? p : nil
        (dragging ? NSCursor.closedHand : target(p) == nil ? .arrow : .pointingHand).set()
        needsDisplay = true
    }
    override func mouseExited(with event: NSEvent) { pointer = nil; needsDisplay = true }
    override func mouseDown(with event: NSEvent) {
        mouseMoved(with: event)
        pressed = pointer.flatMap(target)
        if pressed == .scroll, let pointer {
            thumbGrab = thumb.insetBy(dx: -6, dy: 0).contains(pointer) ? pointer.y - thumb.midY : 0
            mouseDragged(with: event)
            return
        }
        if pressed == nil, let pointer, pointer.y > 490 { window?.performDrag(with: event) }
    }
    override func mouseDragged(with event: NSEvent) {
        if let thumbGrab {
            let y = convert(event.locationInWindow, from: nil).y - thumbGrab
            scroll(to: (shelf.maxY - thumb.height / 2 - y) * contentHeight / shelf.height)
            return
        }
        if !dragging {
            switch pressed {
            case .gift(let i):
                if selected != i { trial = nil }
                selected = i
                if !many { try? render() }
            case .site(let id) where id == trial || id == selected.flatMap({ hung[$0] }): break
            default: return
            }
            dragging = true
        }
        mouseMoved(with: event)
    }
    override func mouseUp(with event: NSEvent) {
        thumbGrab = nil
        let drop = target(convert(event.locationInWindow, from: nil))
        let wasDragging = dragging
        dragging = false
        if let drop {
            if wasDragging {
                if case .site = drop { act(drop) }
            } else if pressed == drop { act(drop) }
        }
        pressed = nil
        mouseMoved(with: event)
    }

    private func text(_ value: String, _ x: CGFloat, _ y: CGFloat, _ font: NSFont, _ color: NSColor) {
        let attrs: [NSAttributedString.Key: Any] = [.font: font, .foregroundColor: color]
        let size = (value as NSString).size(withAttributes: attrs)
        (value as NSString).draw(at: CGPoint(x: x - size.width/2, y: y - size.height/2), withAttributes: attrs)
    }

    private func symbol(_ name: String, _ x: CGFloat, _ y: CGFloat, _ size: CGFloat, _ color: NSColor) {
        let configuration = NSImage.SymbolConfiguration(pointSize: size, weight: .medium)
            .applying(.init(hierarchicalColor: color))
        guard let image = NSImage(systemSymbolName: name, accessibilityDescription: nil)?
            .withSymbolConfiguration(configuration) else { return }
        image.draw(at: CGPoint(x: x - image.size.width/2, y: y - image.size.height/2),
                   from: .zero, operation: .sourceOver, fraction: 1)
    }

    private func circle(_ p: CGPoint, _ width: CGFloat, _ fill: NSColor, edge: NSColor? = nil) {
        let path = NSBezierPath(ovalIn: square(p, width))
        fill.setFill()
        path.fill()
        if let edge { edge.setStroke(); path.lineWidth = 1.5; path.stroke() }
    }

    private func drawShelf(_ hot: Target?) {
        paper.setFill()
        CGRect(x: 0, y: 0, width: stage.minX, height: bounds.height).fill()
        text("我的礼物", 72, 506, NSFont(name: "Songti SC Bold", size: 24) ?? .systemFont(ofSize: 23), pine)
        let count = hung.compactMap { $0 }.count
        let labels = ["全部 \(gifts.count)", "未挂 \(gifts.count - count)", "已挂 \(count)"]
        soft.withAlphaComponent(0.15).setFill()
        CGRect(x: 20, y: 440, width: 206, height: 1).fill()
        for (i, label) in labels.enumerated() {
            let p = tab(i)
            let active = i == filter
            text(label, p.x, p.y, .systemFont(ofSize: 13, weight: active ? .semibold : .regular),
                 active || hot == .filter(i) ? pine : soft)
            if active {
                pine.setFill()
                NSBezierPath(roundedRect: CGRect(x: p.x-19, y: 440, width: 38, height: 2), xRadius: 1, yRadius: 1).fill()
            }
        }
        if limit > 0 {
            pine.withAlphaComponent(0.07).setFill()
            NSBezierPath(roundedRect: CGRect(x: thumb.minX, y: shelf.minY, width: thumb.width, height: shelf.height),
                         xRadius: 2, yRadius: 2).fill()
            pine.withAlphaComponent(hot == .scroll || thumbGrab != nil ? 0.75 : 0.36).setFill()
            NSBezierPath(roundedRect: thumb, xRadius: 2, yRadius: 2).fill()
        }
        NSGraphicsContext.saveGraphicsState()
        defer { NSGraphicsContext.restoreGraphicsState() }
        NSBezierPath(rect: shelf).addClip()
        let items = filtered
        for (slot, item) in items.enumerated() {
            let p = cell(slot)
            guard square(p, 104).intersects(shelf) else { continue }
            let active = selected == item
            if hot == .gift(item) || active { circle(p, 67, mist, edge: active ? pine : nil) }
            pictures[item].draw(in: square(p, 66))
            if hung[item] != nil { symbol("checkmark.circle.fill", p.x + 25, p.y - 20, 15, pine) }
            text(gifts[item], p.x, p.y - 43, .systemFont(ofSize: 13, weight: active ? .semibold : .regular),
                 active ? pine : soft)
        }
        if items.isEmpty {
            text(filter == 2 ? "还没有挂上礼物" : "礼物都挂好了", shelf.midX, shelf.midY, .systemFont(ofSize: 14), soft)
        }
    }

    override func draw(_ dirtyRect: NSRect) {
        NSGraphicsContext.current?.imageInterpolation = .high
        NSBezierPath(roundedRect: bounds, xRadius: 22, yRadius: 22).addClip()
        let hot = pointer.flatMap(target)
        mist.setFill()
        bounds.fill()
        let snow = NSBezierPath()
        snow.move(to: stage.origin)
        snow.line(to: CGPoint(x: stage.minX, y: 103))
        snow.curve(to: CGPoint(x: stage.maxX, y: 103), controlPoint1: CGPoint(x: 360, y: 151),
                   controlPoint2: CGPoint(x: 560, y: 151))
        snow.line(to: CGPoint(x: stage.maxX, y: 0))
        paper.setFill()
        snow.fill()
        drawShelf(hot)
        text("Noël", 298, 510, NSFont(name: "Baskerville-Italic", size: 25) ?? .systemFont(ofSize: 22), pine)
        symbol("xmark", 644, 516, 14, hot == .close ? pine : soft)
        for (x,y,s) in [(344,412,11), (568,457,13), (608,372,7), (297,211,8)] {
            symbol("sparkle", CGFloat(x), CGFloat(y), CGFloat(s), .white)
        }
        tree?.draw(in: scene)
        // The large-collection mock uses the kit's front sprites on the chosen
        // face only. It never assigns new mesh IDs to the three-gift app.
        if many {
            for item in gifts.indices {
                guard let id = item == selected ? trial ?? hung[item] : hung[item],
                      BranchSites.face(id) == face else { continue }
                pictures[item].draw(in: square(point(id), 31))
            }
        }
        if trial == nil {
            for d in [-1, 1] {
                let p = arrow(d)
                if hot == .turn(d) { circle(p, 35, paper) }
                symbol(d < 0 ? "chevron.left" : "chevron.right", p.x, p.y, 17, pine)
            }
        }
        if let selected {
            for site in BranchSites.faces[face] where free(site, for: selected) {
                let p = point(site)
                if site == (trial ?? hung[selected]) {
                    circle(p, 32, .clear, edge: gold)
                } else if trial == nil || dragging {
                    let focus = hot == .site(site)
                    circle(p, focus ? 22 : 16, focus ? gold : paper, edge: pine)
                    symbol("plus", p.x, p.y, focus ? 12 : 9, pine)
                }
            }
        }
        if let selected, trial != nil {
            text(gifts[selected], 339, 38, .systemFont(ofSize: 15, weight: .medium), pine)
            text("取消", cancel.midX, cancel.midY, .systemFont(ofSize: 14), soft)
            (hot == .confirm ? pine.withAlphaComponent(0.88) : pine).setFill()
            NSBezierPath(roundedRect: confirm, xRadius: 9, yRadius: 9).fill()
            text("就挂这里", confirm.midX, confirm.midY, .systemFont(ofSize: 15, weight: .semibold), paper)
        } else if let selected {
            let hasSite = BranchSites.faces[face].contains { free($0, for: selected) && hung[selected] != $0 }
            let hint = hasSite ? "选择挂点" : "此面已满"
            let placed = hung[selected] != nil
            text("\(gifts[selected]) · \(hint)", placed ? 406 : stage.midX, 38, .systemFont(ofSize: 14), pine)
            if placed { text("收回", takeBack.midX, takeBack.midY, .systemFont(ofSize: 14, weight: .semibold), pine) }
        } else {
            text(sides[face], stage.midX, 38, .systemFont(ofSize: 14, weight: .medium), soft)
        }
        if dragging, let selected, var p = pointer {
            if case .site(let site) = hot { p = point(site) }
            pictures[selected].draw(in: square(p, 44), from: .zero, operation: .sourceOver, fraction: 0.9)
        }
    }

    private func proof(_ folder: URL) throws {
        func capture(_ name: String) throws {
            let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(bounds.width*2), pixelsHigh: Int(bounds.height*2),
                                           bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true,
                                           isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
            bitmap.size = bounds.size
            cacheDisplay(in: bounds, to: bitmap)
            try bitmap.representation(using: .png, properties: [:])!.write(to: folder.appending(path: name + ".png"))
        }
        func send(_ type: NSEvent.EventType, _ p: CGPoint) {
            window!.sendEvent(NSEvent.mouseEvent(with: type, location: p, modifierFlags: [],
                timestamp: CACurrentMediaTime(), windowNumber: window!.windowNumber, context: nil,
                eventNumber: 1, clickCount: 1, pressure: 1)!)
        }
        func press(_ p: CGPoint, to end: CGPoint? = nil) {
            send(.leftMouseDown, p)
            if let end { send(.leftMouseDragged, end) }
            send(.leftMouseUp, end ?? p)
            pointer = nil
        }
        func wheel(_ delta: Int32, at p: CGPoint) {
            let event = CGEvent(scrollWheelEvent2Source: nil, units: .pixel, wheelCount: 1,
                                wheel1: delta, wheel2: 0, wheel3: 0)!
            let screen = window!.convertPoint(toScreen: p)
            event.location = CGPoint(x: screen.x, y: NSScreen.screens[0].frame.maxY - screen.y)
            scrollWheel(with: NSEvent(cgEvent: event)!)
            pointer = nil
        }
        let ok = CGPoint(x: confirm.midX, y: confirm.midY)
        if many {
            try capture("GiftScroll")
            let original = tree
            precondition(gifts.indices.filter { shelf.contains(cell($0)) } == Array(0..<8))
            wheel(-104, at: point(1))
            precondition(offset == 0)
            wheel(-104, at: cell(2))
            precondition(offset > 0 && tree === original && face == 0)
            wheel(300, at: CGPoint(x: 70, y: 240))
            precondition(offset == 0)
            for row in 0...11 {
                scroll(to: CGFloat(row) * rowHeight)
                for slot in 0..<8 {
                    let i = 2 * row + slot
                    precondition(target(cell(i)) == .gift(i))
                }
            }
            try capture("GiftScrollEnd")
            press(cell(29))
            precondition(selected == 29 && offset == limit)
            press(CGPoint(x: thumb.midX, y: thumb.midY), to: CGPoint(x: 236, y: 434))
            precondition(offset == 0 && selected == 29 && tree === original)
            press(cell(0))
        } else { press(cell(0)) }
        precondition(selected == 0)
        press(point(1))
        precondition(trial == 1 && hung[0] == nil)
        press(ok)
        precondition(hung[0] == 1 && selected == nil)
        if many {
            scroll(to: 8 * rowHeight)
            press(cell(20))
            try capture("GiftScrollChoose")
            press(cell(20), to: point(4))
            precondition(trial == 4 && hung[20] == nil)
            try capture("GiftScrollTry")
            press(ok)
            precondition(offset == 8 * rowHeight && hung[20] == 4)
            press(tab(1))
            precondition(filtered.count == 28 && offset == 0)
            press(tab(2))
            precondition(filtered == [0, 20])
            press(cell(1))
            press(CGPoint(x: takeBack.midX, y: takeBack.midY))
            precondition(filtered == [0])
            press(tab(0))
        }
        for p in [point(1), point(5), CGPoint(x: 20, y: 150)] {
            press(cell(1), to: p)
            precondition(trial == nil && hung[1] == nil)
        }
        press(cell(1), to: point(4))
        precondition(trial == 4)
        press(CGPoint(x: cancel.midX, y: cancel.midY))
        precondition(trial == nil && hung[1] == nil)
        for _ in 0..<4 {
            press(arrow(1))
            for id in BranchSites.faces[face] {
                precondition((target(point(id)) != nil) == free(id, for: 1))
            }
        }
        press(cell(0))
        press(CGPoint(x: takeBack.midX, y: takeBack.midY))
        precondition(hung.allSatisfy { $0 == nil } && face == 0)
        print("Picker: \(gifts.count) gifts, scroll bounds, selection, drop, conflicts, four faces and removal passed")
    }

    static func main() throws {
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        let root = URL(filePath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
        let picker = try GiftPickerMock(root: root)
        let panel = NSPanel(contentRect: picker.bounds, styleMask: [.borderless, .nonactivatingPanel],
                            backing: .buffered, defer: false)
        panel.title = "Noël · 礼物试挂 Mock"
        panel.backgroundColor = .clear
        panel.isOpaque = false
        panel.hasShadow = true
        panel.hidesOnDeactivate = false
        panel.acceptsMouseMovedEvents = true
        panel.level = .floating
        panel.contentView = picker
        panel.center()
        panel.orderFrontRegardless()
        if CommandLine.arguments.contains("--proof") {
            try picker.proof(root.appending(path: "Preview"))
        } else {
            withExtendedLifetime(panel) { app.run() }
        }
    }
}
