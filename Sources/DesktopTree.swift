import AppKit
import CoreGraphics

let defaultDailyGiftFile = DailyStore.defaultFile

/// Readable startup failures for the artwork bundled in `Xmas.app`.
enum DesktopTreeError: LocalizedError {
    case missingResource(String)
    case unreadableResource(String)
    case corruptResource(String)

    var errorDescription: String? {
        switch self {
        case let .missingResource(name):
            return "\(name) is missing. Please reinstall or rebuild Noël."
        case let .unreadableResource(name):
            return "Could not read \(name). Please reinstall or rebuild Noël."
        case let .corruptResource(name):
            return "\(name) is invalid or damaged. Please reinstall or rebuild Noël."
        }
    }
}

/// Holds a non-Sendable notification token so the main-actor delegate's
/// nonisolated `deinit` can still unregister the block-based Low Power
/// observer without touching non-Sendable storage directly.
private final class PowerObserverToken: @unchecked Sendable {
    var value: NSObjectProtocol?
}

@MainActor
final class DesktopTree: NSObject, NSApplicationDelegate, NSMenuDelegate {
    private let panel = NSPanel(contentRect: .zero, styleMask: [.borderless, .nonactivatingPanel],
                                backing: .buffered, defer: false)
    private let preferences = UserDefaults.standard
    private let tree: TreeView
    private var status: NSStatusItem?
    private(set) var daily: DailyPanel?
    private let giftFile: URL
    private let clock: () -> Date
    private let sizes = [256, 384, 512]
    // Energy state shared with the renderer. The Turntable is created later,
    // so the host caches these flags and pushes them whenever a model appears.
    private var screensAsleep = false
    private var systemSleeping = false
    private var sessionInactive = false
    private var screenLocked = false
    private var appHidden = false
    private var panelOccluded = false
    private var lowPower = false
    private var powerObserversRegistered = false
    private let lowPowerToken = PowerObserverToken()

    init(giftFile: URL = defaultDailyGiftFile,
         clock: @escaping () -> Date = Date.init) throws {
        self.giftFile = giftFile
        self.clock = clock
        guard let url = Bundle.main.url(forResource: "Tree", withExtension: "png") else {
            throw DesktopTreeError.missingResource("Tree.png")
        }
        guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
              let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
            throw DesktopTreeError.unreadableResource("Tree.png")
        }
        guard let bulbs = Bundle.main.url(forResource: "Bulbs", withExtension: "plist") else {
            throw DesktopTreeError.missingResource("Bulbs.plist")
        }
        let data: Data
        do {
            data = try Data(contentsOf: bulbs)
        } catch {
            throw DesktopTreeError.unreadableResource("Bulbs.plist")
        }
        let lights: [[Int]]
        do {
            lights = try PropertyListDecoder().decode([[Int]].self, from: data)
        } catch {
            throw DesktopTreeError.corruptResource("Bulbs.plist")
        }
        // TreeView indexes each light as [x, y]; reject malformed maps here
        // rather than trapping during view construction.
        guard lights.allSatisfy({ $0.count >= 2 }) else {
            throw DesktopTreeError.corruptResource("Bulbs.plist")
        }
        tree = TreeView(image: image, lights: lights)
        super.init()
        preferences.register(defaults: ["height": 384, "floating": true, "gifts": true, "ambientEffects": true])
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = false
        panel.hidesOnDeactivate = false
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        panel.contentView = tree
        panel.title = Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String ?? "Noël"
        tree.onWind = { [weak self] in self?.tree.wind() }
        tree.onDrop = { [weak self] in self?.place() }
        updateLevel()
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        registerPowerObservers()
        let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        item.button?.image = NSImage(systemSymbolName: "tree.fill", accessibilityDescription: "Noël Christmas Tree")
        item.button?.toolTip = panel.title
        let menu = NSMenu()
        menu.delegate = self
        item.menu = menu
        tree.menu = menu
        status = item
        place(restoring: true)
        tree.showModel(!preferences.bool(forKey: "illustration"))
        if CommandLine.arguments.contains("--show") { reveal() }
        panel.orderFrontRegardless()
        updateLights()
        applyPowerState()
        refreshOcclusionSoon()
        do {
            daily = try DailyPanel(tree: tree, file: giftFile, clock: clock)
        } catch {
            let alert = NSAlert(error: error)
            alert.messageText = "Gift history is unavailable. You can still use the tree."
            alert.runModal()
        }
        NSWorkspace.shared.notificationCenter.addObserver(
            self, selector: #selector(didWake), name: NSWorkspace.didWakeNotification, object: nil)
        NSWorkspace.shared.notificationCenter.addObserver(
            self, selector: #selector(updateLights),
            name: NSWorkspace.accessibilityDisplayOptionsDidChangeNotification, object: nil)
    }

    func applicationWillTerminate(_ notification: Notification) {
        unregisterPowerObservers()
    }

    func applicationDidChangeScreenParameters(_ notification: Notification) {
        place()
        refreshOcclusionSoon()
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        reveal()
        tree.model?.front()
        return true
    }

    @objc private func reveal() {
        let pointer = NSEvent.mouseLocation
        if let area = NSScreen.screens.first(where: { $0.frame.contains(pointer) })?.visibleFrame {
            panel.setFrameOrigin(CGPoint(x: area.midX - panel.frame.width / 2,
                                         y: area.midY - panel.frame.height / 2))
        }
        // Respect the stored "Always on Top" preference instead of
        // forcing floating; the menu check and restart use the same setting.
        updateLevel()
        panel.orderFrontRegardless()
        daily?.position()
        applyPowerState()
        refreshOcclusionSoon()
    }

    private func place(restoring: Bool = false, reset: Bool = false) {
        let stored = preferences.string(forKey: "origin")
        let position = restoring ? stored.map(NSPointFromString) : panel.frame.origin
        let height = CGFloat(preferences.integer(forKey: "height"))
        let size = CGSize(width: height * TreeView.canvas.width / TreeView.canvas.height, height: height)
        let center = position.map { CGPoint(x: $0.x + size.width / 2, y: $0.y + size.height / 2) }
        let screen = NSScreen.screens.first { screen in
            !reset && center.map { screen.frame.contains($0) } == true
        }
        guard let area = (screen ?? NSScreen.main)?.visibleFrame else { return }
        let right = area.maxX - size.width
        let top = area.maxY - size.height
        let point: CGPoint
        if let position, screen != nil {
            point = CGPoint(x: max(area.minX, min(right, position.x)),
                            y: max(area.minY, min(top, position.y)))
        } else {
            point = CGPoint(x: right - 32, y: area.minY + 20)
        }
        panel.setFrame(CGRect(origin: point, size: size), display: true)
        daily?.position()
        if !restoring { preferences.set(NSStringFromPoint(point), forKey: "origin") }
    }

    func menuNeedsUpdate(_ menu: NSMenu) {
        menu.removeAllItems()
        @discardableResult
        func add(_ title: String, to menu: NSMenu, _ action: Selector, checked: Bool = false) -> NSMenuItem {
            let item = menu.addItem(withTitle: title, action: action, keyEquivalent: "")
            item.target = self
            item.state = checked ? .on : .off
            return item
        }
        func group(_ title: String) -> NSMenu {
            let submenu = NSMenu(title: title)
            menu.addItem(withTitle: title, action: nil, keyEquivalent: "").submenu = submenu
            return submenu
        }
        if let model = tree.model {
            if let daily, model.gifts { daily.addEntries(to: group("Gifts")) }
            let cat = group("Cat")
            if !NSWorkspace.shared.accessibilityDisplayShouldReduceMotion {
                for action in CatAction.allCases {
                    add(action.title, to: cat, #selector(preview(_:))).tag = action.rawValue
                }
                cat.addItem(.separator())
            }
            let coats = NSMenu(title: "Coat")
            for coat in Coat.allCases {
                let item = coats.addItem(withTitle: coat.title, action: #selector(changeCoat(_:)), keyEquivalent: "")
                item.target = self
                item.tag = coat.rawValue
                item.state = model.coat == coat ? .on : .off
            }
            cat.addItem(withTitle: coats.title, action: nil, keyEquivalent: "").submenu = coats
        }
        let appearance = group("Appearance")
        add("3D Model", to: appearance, #selector(toggleModel), checked: tree.model != nil)
        if let model = tree.model {
            add("Show Gifts", to: appearance, #selector(toggleGifts), checked: model.gifts)
        }
        add("Breathing Lights", to: appearance, #selector(toggleLights), checked: preferences.bool(forKey: "twinkle"))
        if let model = tree.model {
            let effects = NSMenu(title: "Effects")
            add("Automatic", to: effects, #selector(toggleEffects), checked: model.automaticEffects)
            if !NSWorkspace.shared.accessibilityDisplayShouldReduceMotion {
                effects.addItem(.separator())
                for effect in AmbientEffect.allCases {
                    add(effect.title, to: effects, #selector(previewEffect(_:))).tag = effect.rawValue
                }
            }
            appearance.addItem(withTitle: effects.title, action: nil, keyEquivalent: "").submenu = effects
        }
        if !NSWorkspace.shared.accessibilityDisplayShouldReduceMotion {
            add("Wind Clockwork", to: appearance, #selector(wind))
        }
        appearance.addItem(.separator())
        let size = NSMenu(title: "Size")
        for (height, label) in zip(sizes, ["Small", "Medium", "Large"]) {
            let selected = height == preferences.integer(forKey: "height")
            add(label, to: size, #selector(resize(_:)), checked: selected).tag = height
        }
        appearance.addItem(withTitle: size.title, action: nil, keyEquivalent: "").submenu = size
        let position = group("Position")
        add("Always on Top", to: position, #selector(toggleLevel), checked: panel.level == .floating)
        position.addItem(.separator())
        add("Center on Screen", to: position, #selector(reveal))
        add("Reset Position", to: position, #selector(resetPosition))
        if tree.model != nil { add("Front View", to: position, #selector(front)) }
        menu.addItem(.separator())
        menu.addItem(withTitle: "Quit \(panel.title)", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
    }

    @objc private func toggleModel() {
        tree.showModel(tree.model == nil, preview: true)
        preferences.set(tree.model == nil, forKey: "illustration")
        updateLights()
        // A model created later must receive the host's cached power state.
        applyPowerState()
    }

    @objc private func front() {
        tree.model?.front()
    }

    @objc private func wind() { tree.wind() }

    @objc private func toggleEffects() {
        guard let model = tree.model else { return }
        model.automaticEffects.toggle()
        preferences.set(model.automaticEffects, forKey: "ambientEffects")
    }

    @objc private func previewEffect(_ item: NSMenuItem) {
        if let effect = AmbientEffect(rawValue: item.tag) { tree.model?.playAmbient(effect) }
    }

    @objc private func didWake() {
        daily?.refresh()
        tree.model?.perform(.yawn)
    }

    @objc private func toggleGifts() {
        guard let model = tree.model else { return }
        model.gifts.toggle()
        preferences.set(model.gifts, forKey: "gifts")
        if !model.gifts { daily?.close() }
    }

    @objc private func preview(_ item: NSMenuItem) {
        if let action = CatAction(rawValue: item.tag) { tree.model?.perform(action) }
    }

    @objc private func changeCoat(_ item: NSMenuItem) {
        guard let coat = Coat(rawValue: item.tag) else { return }
        tree.model?.coat = coat
        preferences.set(coat.rawValue, forKey: "coat")
    }

    @objc private func updateLights() {
        tree.illuminate(continuous: preferences.bool(forKey: "twinkle"))
    }

    @objc private func toggleLights() {
        preferences.set(!preferences.bool(forKey: "twinkle"), forKey: "twinkle")
        updateLights()
    }

    private func updateLevel() {
        panel.level = preferences.bool(forKey: "floating") ? .floating :
            NSWindow.Level(rawValue: Int(CGWindowLevelForKey(.desktopIconWindow)) + 1)
    }

    @objc private func toggleLevel() {
        preferences.set(panel.level != .floating, forKey: "floating")
        updateLevel()
        panel.orderFrontRegardless()
        daily?.position()
        applyPowerState()
        refreshOcclusionSoon()
    }

    @objc private func resize(_ item: NSMenuItem) {
        preferences.set(item.tag, forKey: "height")
        place()
    }

    @objc private func resetPosition() {
        place(reset: true)
    }

    // MARK: - Energy state

    /// True when the desktop ornament cannot be seen or should not draw.
    private var powerSuspended: Bool {
        screensAsleep || systemSleeping || sessionInactive || screenLocked || appHidden || panelOccluded
    }

    private func registerPowerObservers() {
        guard !powerObserversRegistered else { return }
        powerObserversRegistered = true
        // Capture the current environment first so a model created later (or a
        // panel that becomes visible later) starts from the right state.
        lowPower = ProcessInfo.processInfo.isLowPowerModeEnabled
        appHidden = NSApplication.shared.isHidden
        screensAsleep = Self.anyScreenAsleep()
        let session = Self.currentSessionState()
        sessionInactive = session.inactive
        screenLocked = session.locked

        let workspace = NSWorkspace.shared.notificationCenter
        workspace.addObserver(self, selector: #selector(screensSlept),
                              name: NSWorkspace.screensDidSleepNotification, object: nil)
        workspace.addObserver(self, selector: #selector(screensWoke),
                              name: NSWorkspace.screensDidWakeNotification, object: nil)
        workspace.addObserver(self, selector: #selector(systemWillSleep),
                              name: NSWorkspace.willSleepNotification, object: nil)
        workspace.addObserver(self, selector: #selector(systemDidWake),
                              name: NSWorkspace.didWakeNotification, object: nil)
        workspace.addObserver(self, selector: #selector(sessionResigned),
                              name: NSWorkspace.sessionDidResignActiveNotification, object: nil)
        workspace.addObserver(self, selector: #selector(sessionBecameActive),
                              name: NSWorkspace.sessionDidBecomeActiveNotification, object: nil)

        let center = NotificationCenter.default
        center.addObserver(self, selector: #selector(appDidHide),
                           name: NSApplication.didHideNotification, object: nil)
        center.addObserver(self, selector: #selector(appDidUnhide),
                           name: NSApplication.didUnhideNotification, object: nil)
        center.addObserver(self, selector: #selector(panelOcclusionChanged),
                           name: NSWindow.didChangeOcclusionStateNotification, object: panel)
        // Low Power Mode notifications arrive on the global dispatch queue;
        // hop to the main queue and then to the main actor.
        lowPowerToken.value = center.addObserver(forName: .NSProcessInfoPowerStateDidChange,
                                                 object: nil, queue: .main) { [weak self] _ in
            Task { @MainActor in self?.lowPowerDidChange() }
        }

        // Screen lock is separate from session activation on modern macOS.
        // Distributed notifications are delivered on the main thread.
        let distributed = DistributedNotificationCenter.default()
        distributed.addObserver(self, selector: #selector(screenDidLock),
                                name: Notification.Name("com.apple.screenIsLocked"), object: nil)
        distributed.addObserver(self, selector: #selector(screenDidUnlock),
                                name: Notification.Name("com.apple.screenIsUnlocked"), object: nil)
    }

    private func unregisterPowerObservers() {
        guard powerObserversRegistered else { return }
        powerObserversRegistered = false
        NSWorkspace.shared.notificationCenter.removeObserver(self)
        NotificationCenter.default.removeObserver(self)
        DistributedNotificationCenter.default().removeObserver(self)
        if let token = lowPowerToken.value {
            NotificationCenter.default.removeObserver(token)
            lowPowerToken.value = nil
        }
    }

    /// Push the cached host state to the current model, if one exists.
    private func applyPowerState() {
        guard let model = tree.model else { return }
        model.setLowPower(lowPower)
        model.setSuspended(powerSuspended)
    }

    private func updateOcclusion() {
        // Before the panel is ordered in there is nothing to occlude; app
        // hiding is tracked separately by `appHidden`.
        panelOccluded = panel.isVisible && !panel.occlusionState.contains(.visible)
        applyPowerState()
    }

    /// Re-check occlusion after the window server has had time to report it.
    /// `occlusionState` can still be empty for a few tenths of a second after
    /// `orderFront`, so checking on the next run-loop turn would briefly
    /// suspend a panel that is actually visible.
    private func refreshOcclusionSoon() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { [weak self] in
            self?.updateOcclusion()
        }
    }

    private static func anyScreenAsleep() -> Bool {
        let screens = NSScreen.screens
        guard !screens.isEmpty else { return true }
        return screens.contains { screen in
            guard let number = screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber else {
                return false
            }
            return CGDisplayIsAsleep(CGDirectDisplayID(number.uint32Value)) != 0
        }
    }

    private static func currentSessionState() -> (inactive: Bool, locked: Bool) {
        guard let info = CGSessionCopyCurrentDictionary() as? [String: Any] else { return (false, false) }
        // The on-console flag is the documented way to spot a background
        // session (fast user switching). The lock key is best-effort initial
        // state; live lock/unlock events come from the distributed center.
        let onConsole = (info["kCGSSessionOnConsoleKey"] as? NSNumber)?.boolValue ?? true
        let locked = (info["CGSSessionScreenIsLocked"] as? NSNumber)?.boolValue ?? false
        return (!onConsole, locked)
    }

    @objc private func screensSlept() {
        screensAsleep = true
        applyPowerState()
    }

    @objc private func screensWoke() {
        screensAsleep = false
        applyPowerState()
        refreshOcclusionSoon()
    }

    @objc private func systemWillSleep() {
        systemSleeping = true
        applyPowerState()
    }

    @objc private func systemDidWake() {
        systemSleeping = false
        applyPowerState()
        refreshOcclusionSoon()
    }

    @objc private func sessionResigned() {
        sessionInactive = true
        applyPowerState()
    }

    @objc private func sessionBecameActive() {
        sessionInactive = false
        applyPowerState()
        refreshOcclusionSoon()
    }

    @objc private func appDidHide() {
        appHidden = true
        applyPowerState()
    }

    @objc private func appDidUnhide() {
        appHidden = false
        applyPowerState()
        refreshOcclusionSoon()
    }

    @objc private func panelOcclusionChanged() {
        updateOcclusion()
    }

    private func lowPowerDidChange() {
        lowPower = ProcessInfo.processInfo.isLowPowerModeEnabled
        applyPowerState()
    }

    @objc private func screenDidLock() {
        screenLocked = true
        applyPowerState()
    }

    @objc private func screenDidUnlock() {
        screenLocked = false
        applyPowerState()
        refreshOcclusionSoon()
    }

    deinit {
        NSWorkspace.shared.notificationCenter.removeObserver(self)
        NotificationCenter.default.removeObserver(self)
        DistributedNotificationCenter.default().removeObserver(self)
        if let token = lowPowerToken.value {
            NotificationCenter.default.removeObserver(token)
        }
    }

    func exportProof(to url: URL, height: Int) throws {
        let width = Int((CGFloat(height) * TreeView.canvas.width / TreeView.canvas.height).rounded())
        panel.setContentSize(CGSize(width: width, height: height))
        tree.layoutSubtreeIfNeeded()
        guard let layer = tree.layer,
              let space = CGColorSpace(name: CGColorSpace.sRGB),
              let canvas = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8,
                                     bytesPerRow: 0, space: space,
                                     bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)
        else { throw CocoaError(.fileWriteUnknown) }
        layer.render(in: canvas)
        guard let image = canvas.makeImage(),
              let png = NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])
        else { throw CocoaError(.fileWriteUnknown) }
        try png.write(to: url)
    }
}
