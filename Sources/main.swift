import AppKit

if CommandLine.arguments.count == 3 && CommandLine.arguments[1] == "--skeleton-proof" {
    try FelineStudy.export(to: URL(filePath: CommandLine.arguments[2]))
    exit(0)
}

let application = NSApplication.shared
let desktop: DesktopTree
do {
    desktop = try DesktopTree()
} catch {
    // Missing or corrupt artwork previously trapped in DesktopTree.init.
    // Report it readably, then exit non-zero instead of crashing.
    let message = error.localizedDescription
    FileHandle.standardError.write(Data("Could not start Noël: \(message)\n".utf8))
    let alert = NSAlert()
    alert.alertStyle = .critical
    alert.messageText = "Could Not Start Noël"
    alert.informativeText = message
    alert.addButton(withTitle: "Quit")
    application.activate()
    alert.runModal()
    exit(1)
}

if CommandLine.arguments.count == 3 && CommandLine.arguments[1] == "--proof" {
    let folder = URL(filePath: CommandLine.arguments[2])
    for height in [256, 384, 512, 1024] {
        try desktop.exportProof(to: folder.appending(path: "App-\(height).png"), height: height)
    }
} else {
    application.delegate = desktop
    application.run()
}
