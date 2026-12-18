import AppKit

/// Check mouse-triggered feedback in the presented pixels and GPU hit map.
@main @MainActor
struct ClockworkCheck {
    static func main() throws {
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        UserDefaults.standard.setVolatileDomain(["gifts": true, "coat": 0, "ambientEffects": false],
                                                forName: UserDefaults.argumentDomain)
        let imageURL = Bundle.main.url(forResource: "Tree", withExtension: "png")!
        let source = CGImageSourceCreateWithURL(imageURL as CFURL, nil)!
        let tree = TreeView(image: CGImageSourceCreateImageAtIndex(source, 0, nil)!, lights: [])
        let panel = NSPanel(contentRect: NSRect(x: 80, y: 80, width: 341, height: 512),
                            styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.level = .floating
        panel.contentView = tree
        panel.orderFrontRegardless()
        tree.showModel(true)
        let model = tree.model!
        let folder = URL(filePath: FileManager.default.currentDirectoryPath)
            .appending(path: "build/clockwork-check")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        Task { @MainActor in
            do {
                try await Task.sleep(for: .seconds(1))
                model.setLights(false, reduceMotion: true)
                try await Task.sleep(for: .milliseconds(150))
                @MainActor func capture(_ name: String) throws -> CGImage {
                    guard let image = CGWindowListCreateImage(.null, .optionIncludingWindow,
                        CGWindowID(panel.windowNumber), [.boundsIgnoreFraming, .nominalResolution])
                    else { throw CocoaError(.fileReadUnknown) }
                    try NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])!
                        .write(to: folder.appending(path: "\(name).png"))
                    return image
                }
                @MainActor func keyPixels(_ image: CGImage) -> Data {
                    let scale = CGFloat(image.height)/TreeView.canvas.height
                    let crop = CGRect(x: 565*scale, y: 814*scale, width: 80*scale, height: 102*scale)
                    return NSBitmapImageRep(cgImage: image.cropping(to: crop)!)
                        .representation(using: .png, properties: [:])!
                }
                @MainActor func lamps(_ image: CGImage) -> CGImage {
                    let scale = CGFloat(image.height)/TreeView.canvas.height
                    return image.cropping(to: CGRect(x: 60*scale, y: 210*scale,
                                                    width: 560*scale, height: 420*scale))!
                }
                @MainActor func brighterPixels(_ a: CGImage, _ b: CGImage) -> Int {
                    let before = NSBitmapImageRep(cgImage: lamps(a))
                    let after = NSBitmapImageRep(cgImage: lamps(b))
                    var count = 0
                    for y in 0..<before.pixelsHigh {
                        for x in 0..<before.pixelsWide {
                            let a = before.colorAt(x: x, y: y)!.usingColorSpace(.deviceRGB)!
                            let b = after.colorAt(x: x, y: y)!.usingColorSpace(.deviceRGB)!
                            if b.redComponent - a.redComponent > 0.12 { count += 1 }
                        }
                    }
                    return count
                }
                @MainActor func click(_ point: CGPoint) {
                    for type in [NSEvent.EventType.leftMouseDown, .leftMouseUp] {
                        let event = NSEvent.mouseEvent(with: type,
                            location: CGPoint(x: point.x/2, y: point.y/2), modifierFlags: [],
                            timestamp: CACurrentMediaTime(), windowNumber: panel.windowNumber,
                            context: nil, eventNumber: 0, clickCount: 1, pressure: 1)!
                        panel.sendEvent(event)
                        precondition(model.interactionHeld() == (type == .leftMouseDown))
                    }
                }
                @MainActor func mouthPixels() -> Int {
                    var count = 0
                    for y in stride(from: 190, through: 330, by: 2) {
                        for x in stride(from: 170, through: 350, by: 2) {
                            if model.part(at: CGPoint(x: x, y: y)) == PartIDs.catMouth { count += 1 }
                        }
                    }
                    return count
                }
                @MainActor func partBounds(_ part: Int) -> CGRect {
                    var bounds = CGRect.null
                    for y in stride(from: 0, to: 1024, by: 2) {
                        for x in stride(from: 0, to: 682, by: 2) {
                            if model.part(at: CGPoint(x: x, y: y)) == part {
                                bounds = bounds.union(CGRect(x: x, y: y, width: 2, height: 2))
                            }
                        }
                    }
                    return bounds
                }
                let rest = try capture("rest")
                let sleepingMouth = mouthPixels()
                let face = CGPoint(x: 246, y: 250)
                precondition(PartIDs.isCat(model.part(at: face)), "Click must hit the visible cat")
                model.setLights(false, reduceMotion: false)
                model.chooseReaction = { CatAction.yawn.rawValue }
                click(face)
                try await Task.sleep(for: .milliseconds(1500))
                _ = try capture("cat-click")
                let yawning = mouthPixels() > sleepingMouth + 5
                print("Mouse click opens the cat's mouth: \(yawning)")
                var repeatedDraws = 0
                model.chooseReaction = { repeatedDraws += 1; return CatAction.swish.rawValue }
                click(face)
                click(face)
                click(face)
                try await Task.sleep(for: .milliseconds(150))
                let noInterruption = repeatedDraws == 0 && mouthPixels() > sleepingMouth + 5
                print("Repeated clicks neither redraw nor interrupt the ongoing action: \(noInterruption)")
                try await Task.sleep(for: .milliseconds(2200))
                let asleep = mouthPixels() == sleepingMouth
                print("Cat returns to sleep: \(asleep)")
                model.chooseReaction = { CatAction.sleep.rawValue }
                click(face)
                try await Task.sleep(for: .milliseconds(150))
                let idleClick = mouthPixels() == sleepingMouth
                print("Idle no-op remains asleep: \(idleClick)")
                let tail = partBounds(PartIDs.catTail)
                model.chooseReaction = { CatAction.swish.rawValue }
                click(face)
                try await Task.sleep(for: .milliseconds(2400))
                _ = try capture("cat-tail")
                let swishing = partBounds(PartIDs.catTail) != tail && mouthPixels() == sleepingMouth
                print("Tail reaction moves the tail without yawning: \(swishing)")
                try await Task.sleep(for: .milliseconds(2800))
                // A slow menu dismissal or main-thread stall must not consume the animation.
                model.chooseReaction = { Turntable.WindEffect.lights.rawValue }
                click(CGPoint(x: 608, y: 160))
                usleep(1_100_000)
                var windChanged = false
                for index in 0..<4 {
                    try await Task.sleep(for: .milliseconds(130))
                    windChanged = try keyPixels(capture("wind-\(index)")) != keyPixels(rest) || windChanged
                }
                print("Wind survives delayed first frame: \(windChanged)")
                try await Task.sleep(for: .milliseconds(650))
                let windGlow = try capture("wind-glow")
                let brighter = brighterPixels(rest, windGlow)
                let visibleGlow = brighter > 400
                print("Warm light feedback: \(brighter) brighter pixels, passed: \(visibleGlow)")
                try await Task.sleep(for: .seconds(2))
                let settled = try capture("wind-settled")
                let faded = NSBitmapImageRep(cgImage: lamps(rest)).representation(using: .png, properties: [:]) ==
                    NSBitmapImageRep(cgImage: lamps(settled)).representation(using: .png, properties: [:])
                print("Warm light fades back to idle: \(faded)")
                model.setLights(true, reduceMotion: false)
                try await Task.sleep(for: .milliseconds(150))
                let breathing = try capture("breathing-rest")
                click(CGPoint(x: 608, y: 160))
                try await Task.sleep(for: .milliseconds(400))
                let visibleWhileBreathing = brighterPixels(breathing, try capture("breathing-wind")) > 400
                print("Wind feedback with breathing lights on: \(visibleWhileBreathing)")
                try await Task.sleep(for: .milliseconds(2800))
                model.setLights(false, reduceMotion: false)
                let angle = model.currentAngle
                model.chooseReaction = { Turntable.WindEffect.spin.rawValue }
                click(CGPoint(x: 608, y: 160))
                try await Task.sleep(for: .milliseconds(900))
                _ = try capture("wind-spin")
                let spinning = abs(model.currentAngle - angle) > 1
                try await Task.sleep(for: .milliseconds(2300))
                let returned = abs(model.currentAngle - angle) < 0.001
                print("Tree spins and returns to the starting view: \(spinning && returned)")
                var layout = SIMD32<Float>(repeating: -1)
                layout[0] = 0
                model.decorate(layout)
                try await Task.sleep(for: .milliseconds(150))
                let hanging = partBounds(PartIDs.dailyStocking)
                let box = partBounds(PartIDs.baseGifts.lowerBound)
                precondition(!hanging.isNull && !box.isNull, "Gift test needs visible hung and base gifts")
                model.chooseReaction = { Turntable.WindEffect.gifts.rawValue }
                click(CGPoint(x: 608, y: 160))
                try await Task.sleep(for: .milliseconds(170))
                _ = try capture("wind-gifts")
                let rocking = partBounds(PartIDs.baseGifts.lowerBound) != box
                    && partBounds(PartIDs.dailyStocking) != hanging
                print("Both the base gifts and hanging keepsake sway: \(rocking)")
                model.setLights(false, reduceMotion: true)
                try await Task.sleep(for: .milliseconds(150))
                let reduced = try capture("reduced-rest")
                click(CGPoint(x: 608, y: 160))
                click(face)
                _ = tree.accessibilityPerformPress()
                try await Task.sleep(for: .milliseconds(400))
                let reducedAfter = try capture("reduced-click")
                let reducedStable = keyPixels(reducedAfter) == keyPixels(reduced) && mouthPixels() == sleepingMouth
                print("Reduce Motion stays still: \(reducedStable)")
                model.automaticEffects = false
                model.setLights(false, reduceMotion: false)
                model.playAmbient(.snow)
                try await Task.sleep(for: .milliseconds(4600))
                let snow = try capture("snow-live")
                let snowVisible = brighterPixels(reducedAfter, snow) > 5
                print("Manual snowfall renders with Automatic disabled: \(snowVisible)")
                model.setLights(false, reduceMotion: true)
                model.playAmbient(.starlight)
                try await Task.sleep(for: .milliseconds(200))
                let stopped = try capture("snow-stopped")
                let effectsStopped = NSBitmapImageRep(cgImage: lamps(stopped)).representation(using: .png, properties: [:]) ==
                    NSBitmapImageRep(cgImage: lamps(reducedAfter)).representation(using: .png, properties: [:])
                print("Reduce Motion clears snow and prevents previews: \(effectsStopped)")
                tree.showModel(false)
                panel.close()
                fflush(stdout)
                exit(windChanged && yawning && noInterruption && asleep && idleClick && swishing && visibleGlow && faded
                    && visibleWhileBreathing && spinning && returned && rocking && reducedStable && snowVisible && effectsStopped ? 0 : 1)
            } catch {
                print("Clockwork check: \(error)")
                fflush(stdout)
                exit(1)
            }
        }
        app.run()
    }
}
