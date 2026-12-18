import AppKit

@main
struct TurnProof {
    static func main() throws {
        let root = URL(filePath: FileManager.default.currentDirectoryPath)
        let resources = root.appending(path: "Xmas.app/Contents/Resources")
        if CommandLine.arguments.count == 1 || CommandLine.arguments.contains("--contacts") {
            try checkContacts(libraryURL: root.appending(path: "build/CatContacts.metallib"))
            if CommandLine.arguments.contains("--contacts") { return }
        }
        let renderer = try ToonRenderer(resources: resources)
        // Advance the secondary rig too: a seek straight to t has no inertia.
        func snapshot(_ action: CatAction, at t: Double) -> ScenePose {
            var actor = CatMotion(seed: 23)
            actor.perform(action, at: 0)
            for tick in 0..<Int(ceil(t*120)) {
                _ = actor.sample(at: Double(tick)/120)
            }
            let cat = actor.sample(at: t)
            return ScenePose(cat: cat, performance: actor.performance)
        }
        // Sleep has no endpoint; preview one complete breath.
        let breath = CatAction.sleep.duration
        let stills: [(CatAction, Double, String)] = [
            (.sleep, 0, "rest"), (.sleep, breath/2, "sleep"), (.sleep, breath, "exhale"),
            (.yawn, 1.6, "yawn"), (.swish, 2.4, "swish"), (.swish, 4.65, "settle")
        ]
        if CommandLine.arguments.contains("--paws") {
            let folder = root.appending(path: "build/paws/desktop")
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            func capture(_ pose: ScenePose, _ name: String) throws {
                try save(renderer.frame(pose), to: folder.appending(path: "\(name).png"))
            }
            for coat in Coat.allCases { try capture(ScenePose(coat: coat), "coat\(coat.rawValue)") }
            for (action, t, name) in stills {
                try capture(snapshot(action, at: t), name)
            }
            return
        }
        if CommandLine.arguments.contains("--poses") {
            for (action, times) in [(CatAction.sleep,[0.0,1.0,2.0,3.0]), (.yawn,[0.6,1.1,1.6,2.6]),
                                    (.swish,[1.25,2.25,2.75,3.65])] {
                for (i,t) in times.enumerated() {
                    var pose = snapshot(action, at: t)
                    for angle in [0,-42,48,85] {
                        pose.turn.x = Float(angle) * .pi/180
                        let image = try renderer.frame(pose)
                        try save(image, to: root.appending(path: "build/\(action)-\(i)-\(angle).png"))
                    }
                }
            }
            return
        }
        let actions = CommandLine.arguments.contains("--actions")
        let rigDemo = CommandLine.arguments.contains("--rig-demo")
        if actions || rigDemo {
            let region = CGRect(x: 0, y: 624, width: 682, height: 400)
            let fps = CommandLine.arguments.contains("--smooth") ? 60 : 24
            var index = 0
            func clip(_ action: CatAction, angle: Float = 0) throws {
                var actor = CatMotion(seed: 23)
                actor.perform(action, at: 0)
                for tick in 0..<Int(action.duration*Double(fps)) {
                    let cat = actor.sample(at: Double(tick)/Double(fps))
                    let pose = ScenePose(angle: angle, cat: cat, performance: actor.performance)
                    let image = try renderer.frame(pose)
                    guard let crop = image.cropping(to: region) else { throw CocoaError(.fileWriteUnknown) }
                    try save(crop, to: root.appending(path: "build/Action\(index).png"))
                    index += 1
                }
            }
            if actions {
                for action in CatAction.allCases { try clip(action) }
            }
            if rigDemo {
                try clip(.sleep, angle: 0.84)
                try clip(.yawn, angle: -0.36)
                try clip(.swish, angle: 0.48)
            }
            print("Action frames:", index)
            return
        }
        var raisedTail = CGRect.null
        for (action, t, name) in stills {
            let pose = snapshot(action, at: t)
            try save(renderer.frame(pose), to: root.appending(path: "build/\(name).png"))
            if action == .sleep { continue } // verify.py compares the rendered breath.
            // Inspect the visible, depth-tested parts, not just the timing curves.
            var parts = [Int: CGRect]()
            for y in stride(from: 60, through: 390, by: 2) {
                for x in stride(from: 120, through: 560, by: 2) {
                    let id = renderer.part(at: CGPoint(x: x, y: y))
                    parts[id, default: .null] = parts[id, default: .null].union(CGRect(x:x,y:y,width:2,height:2))
                }
            }
            if action == .yawn {
                let mouth = parts[PartIDs.catMouth] ?? .null
                precondition(!mouth.isNull && mouth.height >= 8, "Yawn did not open the mouth")
                continue
            }
            let face = parts[PartIDs.catFace] ?? .null
            let ears = (parts[PartIDs.catLeftEar] ?? .null).union(parts[PartIDs.catRightEar] ?? .null)
            precondition(!ears.isNull && ears.maxY > face.midY + 24, "Head inverted during \(name)")
            let planted = parts[PartIDs.catLeftPaw] ?? .null
            precondition(!planted.isNull && planted.minY > 170 && planted.minY < 211,
                         "Support paw left the lid during \(name): \(planted)")
            let paw = parts[PartIDs.catRightPaw] ?? .null
            precondition(!paw.isNull && paw.intersects(face.insetBy(dx: -8,dy: -12)),
                         "Chin lost contact with the paws")
            let tail = parts[PartIDs.catTail] ?? .null
            precondition(!tail.isNull && tail.width > 100 && tail.height > 90, "Missing draped tail")
            if name == "swish" {
                raisedTail = tail
            } else {
                // The tip hangs down the wall, then flicks up and in.
                precondition(raisedTail.minY > tail.minY + 10 && raisedTail.minX > tail.minX + 5,
                             "Tail did not lift and settle")
            }
        }
        try save(renderer.frame(ScenePose(gifts: false)), to: root.appending(path: "build/NoGifts.png"))
        let boxes = [CGPoint(x:105,y:88), CGPoint(x:162,y:72), CGPoint(x:227,y:55),
                     CGPoint(x:490,y:54), CGPoint(x:570,y:61)]
        for point in boxes { precondition(renderer.part(at: point) == 0) }
        for angle in [0, -27, 90, 180, 35, -65, 360] {
            let image = try renderer.frame(angle: Float(angle) * .pi / 180)
            try save(image, to: root.appending(path: "build/View\(angle).png"))
            if angle == 0 {
                for (index, point) in boxes.enumerated() {
                    precondition(renderer.part(at: point) == 24+index, "Gift hit \(index)")
                }
                for (x, y, part) in [(289,310,16), (463,456,18), (208,625,20),
                                     (221,437,22), (490,595,23), (343,85,0), (12,12,0)] {
                    precondition(renderer.part(at: CGPoint(x: x, y: 1024-y)) == part, "Bad hit: \(x),\(y)")
                }
                precondition(renderer.part(at: CGPoint(x: 246, y: 250)) == PartIDs.catFace)
            }
        }
        // Scan the visible bow and base through the same hit map as the panel.
        func giftBounds() -> [CGRect] {
            var bounds = Array(repeating: CGRect.null, count: boxes.count)
            for y in stride(from: 12, through: 246, by: 2) {
                for x in stride(from: 0, to: 682, by: 2) {
                    let id = renderer.part(at: CGPoint(x:x,y:y))
                    if (24...28).contains(id) {
                        bounds[id-24] = bounds[id-24].union(CGRect(x:x,y:y,width:2,height:2))
                    }
                }
            }
            return bounds
        }
        _ = try renderer.frame(ScenePose())
        let rest = giftBounds()
        for i in boxes.indices {
            var pose = ScenePose()
            pose.gifts.z = Float(i+24)
            pose.gifts.w = 0.11
            try save(renderer.frame(pose), to: root.appending(path: "build/Lid\(i).png"))
            let lifted = giftBounds()
            precondition(lifted[i].maxY > rest[i].maxY+6 && lifted[i].minY == rest[i].minY)
            precondition(lifted[i].maxY < (i == 2 ? 228 : 190) && renderer.part(at: boxes[i]) == 24+i)
            precondition(renderer.part(at: CGPoint(x:246,y:250)) == PartIDs.catFace)
            precondition(renderer.part(at: CGPoint(x:608,y:160)) == 0)
            pose.gifts.w = -1
            _ = try renderer.frame(pose)
            precondition(giftBounds() == rest, "Reduced motion moved a gift")
        }
        print("Five moving lids: fixed bases, shared hits, cat/key separation and static feedback passed")
        try checkDaily(renderer)
        for coat in Coat.allCases {
            let image = try renderer.frame(ScenePose(coat: coat))
            try save(image, to: root.appending(path: "build/Coat\(coat.rawValue).png"))
        }
        var swings = OrnamentMotion()
        swings.tap(0, at: 0.8)
        swings.tap(7, at: 0.8)
        let ornaments = ScenePose(ornaments: swings.sample(at: 0.9))
        try save(renderer.frame(ornaments), to: root.appending(path: "build/Ornaments.png"))
        let fling = ScenePose(drag: SIMD4(31,5,6,4))
        try save(renderer.frame(fling), to: root.appending(path: "build/Fling.png"))
        let wound = try renderer.frame(angle: 0, key: .pi/2, lights: 1)
        try save(wound, to: root.appending(path: "build/Wound.png"))
        if CommandLine.arguments.contains("--spin") {
            for i in 0..<120 {
                let image = try renderer.frame(angle: Float(i)*2 * .pi/120, lights: Float(i)*0.16)
                try save(image, to: root.appending(path: "build/Spin\(i).png"))
            }
        }
    }

    @MainActor
    static func checkDaily(_ renderer: ToonRenderer) throws {
        func ids(_ pose: ScenePose) throws -> [Int] {
            _ = try renderer.frame(pose)
            var map = [Int]()
            for y in stride(from: 0, to: 1024, by: 2) {
                for x in stride(from: 0, to: 682, by: 2) {
                    map.append(renderer.part(at: CGPoint(x: x, y: y)))
                }
            }
            return map
        }
        precondition(BranchSites.faces.flatMap { $0 }.sorted() == Array(BranchSites.anchors.indices))
        for design in 0..<PartIDs.dailyItemCount {
            var pose = ScenePose()
            pose.daily[design] = 0
            let hits = try ids(pose)
            precondition(hits.filter { $0 == PartIDs.dailyItemPart(design) }.count >= 100,
                         "Missing or unpickable gift design \(design)")
        }
        var frontPixels = [Int: Int]()
        for view in BranchSites.faces.indices {
            let angle = BranchSites.angle(view)
            var pose = ScenePose(angle:angle)
            let original = try ids(pose)
            pose.display.x = 1
            let wrapped = try ids(pose)
            precondition(zip(original,wrapped).allSatisfy { $0 == 0 || $0 == $1 })
            if angle == 0 {
                precondition(renderer.part(at:CGPoint(x:341,y:54)) == 43)
            }
            pose.display.x = 0
            for first in BranchSites.anchors.indices {
                // Render three sites per frame, rotating the items through every site.
                for i in 0..<3 { pose.daily[i] = Float((first+i) % BranchSites.anchors.count) }
                let hung = try ids(pose)
                for i in 0..<3 where BranchSites.face(Int(pose.daily[i])) == view {
                    let id = Int(pose.daily[i])
                    let dot = BranchSites.point(id)
                    let pixels = hung.indices.filter { hung[$0] == 44+i }
                    precondition(pixels.count >= 110 && pixels.contains {
                        hypot(CGFloat($0 % 341)*2 - dot.x*682, CGFloat($0 / 341)*2 - dot.y*1024) < 14
                    }, "Unreachable marker \(id) for item \(i)")
                }
                // The upper-left spray sits behind the tree from the right. Only the
                // enlarged keepsake's edge may peek past the silhouette, as the tips
                // can at 180 degrees.
                if let item = (0..<3).first(where: { pose.daily[$0] == 0 }) {
                    let pixels = hung.filter { $0 == 44 + item }.count
                    if view == 0 { frontPixels[item] = pixels }
                    if view == 3 { precondition(pixels * 10 < frontPixels[item]!, "Site 0 visible from the right") }
                }
                precondition(zip(original,hung).allSatisfy { $0 == 0 || $0 == $1 },
                             "Occluded existing hit: angle \(angle), layout \(first)")
            }
        }
        print("Daily parcel, \(BranchSites.anchors.count) branch markers, existing hits and occlusion passed")
    }

    static func save(_ image: CGImage, to url: URL) throws {
        guard let png = NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])
        else { throw CocoaError(.fileWriteUnknown) }
        try png.write(to: url)
    }
}
