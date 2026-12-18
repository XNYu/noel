import AppKit

/// Exercise the real Appearance menu, host visibility, and Metal display link.
@main @MainActor
struct EffectsDesktop {
    static func main() throws {
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        UserDefaults.standard.setVolatileDomain(["height":384, "gifts":true, "illustration":false,
            "coat":0, "twinkle":false, "ambientEffects":false], forName: UserDefaults.argumentDomain)
        let folder = URL(filePath: FileManager.default.currentDirectoryPath).appending(path: "build/EffectsFrames")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let desktop = try DesktopTree(giftFile: folder.appending(path: "gifts-\(UUID().uuidString).json"))
        app.delegate = desktop
        Task { @MainActor in
            do {
                try await Task.sleep(for: .seconds(1))
                let host = app.windows.first { $0.contentView is TreeView }!
                let tree = host.contentView as! TreeView
                let model = tree.model!
                for _ in 0..<80 {
                    if PartIDs.isCat(model.part(at: CGPoint(x:246,y:250))) { break }
                    try await Task.sleep(for:.milliseconds(100))
                }
                precondition(PartIDs.isCat(model.part(at: CGPoint(x:246,y:250))), "Tree must be drawn before measuring an effect")
                try await Task.sleep(for:.milliseconds(300))
                desktop.daily?.close()
                let menu = tree.menu!
                desktop.menuNeedsUpdate(menu)
                let effects = menu.item(withTitle: "Appearance")!.submenu!.item(withTitle: "Effects")!.submenu!
                precondition(effects.item(withTitle: "Automatic")!.state == .off)
                @MainActor func capture(_ name: String) throws -> CGImage {
                    guard let image = CGWindowListCreateImage(.null, .optionIncludingWindow,
                        CGWindowID(host.windowNumber), [.boundsIgnoreFraming,.nominalResolution])
                    else { throw CocoaError(.fileReadUnknown) }
                    try NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])!
                        .write(to: folder.appending(path: "\(name).png"))
                    return image
                }
                @MainActor func changed(_ before: CGImage, _ after: CGImage, top: Bool) -> Int {
                    let a = NSBitmapImageRep(cgImage: before), b = NSBitmapImageRep(cgImage: after)
                    let low = top ? 0 : Int(Double(a.pixelsHigh)*0.2)
                    let high = Int(Double(a.pixelsHigh)*(top ? 0.28 : 0.72))
                    var count = 0
                    for y in low..<high {
                        for x in 0..<a.pixelsWide {
                            let p = a.colorAt(x:x,y:y)!.usingColorSpace(.deviceRGB)!
                            let q = b.colorAt(x:x,y:y)!.usingColorSpace(.deviceRGB)!
                            if max(abs(p.redComponent-q.redComponent),
                                   max(abs(p.greenComponent-q.greenComponent),
                                       abs(p.blueComponent-q.blueComponent))) > 0.12 { count += 1 }
                        }
                    }
                    return count
                }
                for effect in [AmbientEffect.starlight, .fireflies, .snow] {
                    model.setLights(false, reduceMotion:true)
                    try await Task.sleep(for:.milliseconds(180))
                    let before = try capture("\(effect)-before")
                    model.setLights(false, reduceMotion:false)
                    effects.performActionForItem(at:effects.indexOfItem(withTitle:effect.title))
                    try await Task.sleep(for:.milliseconds(effect == .starlight ? 1200 : 3500))
                    let after = try capture("\(effect)-active")
                    let delta = changed(before,after,top:effect == .starlight)
                    print("Real menu / \(effect.title), changed pixels at 384pt: \(delta)")
                    precondition(delta > 100, "Menu preview is not visibly reaching the desktop")
                }
                model.setLights(false, reduceMotion:true)
                try await Task.sleep(for:.milliseconds(180))
                print("Desktop effects: real menu dispatch, visible previews, and Reduce Motion reset passed")
                fflush(stdout)
                app.terminate(nil)
            } catch {
                print("Desktop effects: \(error)")
                fflush(stdout)
                exit(1)
            }
        }
        app.run()
    }
}
