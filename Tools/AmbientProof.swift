import AppKit

@main @MainActor
struct AmbientProof {
    static func main() throws {
        let root = URL(filePath: FileManager.default.currentDirectoryPath)
        let folder = root.appending(path: "build/AmbientFrames")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let renderer = try ToonRenderer(resources: root.appending(path: "Xmas.app/Contents/Resources"))
        func pixels(_ image: CGImage) -> Data { image.dataProvider!.data! as Data }
        @MainActor func hits() -> [Int] {
            stride(from: 0, to: 1024, by: 8).flatMap { y in
                stride(from: 0, to: 682, by: 8).map { x in renderer.part(at: CGPoint(x: x, y: y)) }
            }
        }
        func save(_ image: CGImage, _ name: String) throws {
            try NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])!
                .write(to: folder.appending(path: "\(name).png"))
        }
        let baseline = try renderer.frame(ScenePose())
        let original = pixels(baseline)
        let picking = hits()
        precondition(AmbientEffect.snow.duration == Double(SnowSites.duration))
        try save(baseline, "idle")
        for effect in AmbientEffect.allCases {
            var pose = ScenePose()
            pose.ambience = SIMD4(Float(effect.rawValue), 0, 0.42, 0)
            let first = try renderer.frame(pose)
            precondition(pixels(first) == original, "Effect must begin without a flash")
            let times: [Float] = effect == .snow ? [3,20,60,90,100] : [1.2,3.5,7.5,11.5]
            for time in times where Double(time) < effect.duration {
                pose.ambience.y = time
                let image = try renderer.frame(pose)
                try save(image, "\(effect)-\(time)")
                precondition(hits() == picking, "Decorative effects must not steal clicks")
            }
            pose.ambience.y = effect == .snow ? 60 : 1.2
            let active = try renderer.frame(pose)
            precondition(pixels(active) != original, "Missing visible effect: \(effect)")
            pose.ambience.y = Float(effect.duration)
            let ended = try renderer.frame(pose)
            precondition(pixels(ended) == original, "Effect did not finish: \(effect)")
        }
        for angle: Float in [0, .pi/2, .pi] {
            var pose = ScenePose(angle: angle)
            pose.ambience = SIMD4(1, 60, 0.42, 0)
            try save(renderer.frame(pose), "snow-angle-\(Int(angle * 180 / .pi))")
        }
        for kind in 0...3 {
            var pose = ScenePose()
            pose.ambience = SIMD4(Float(kind), kind == 1 ? 60 : 1.2, 0.42, 0)
            let began = CACurrentMediaTime()
            for _ in 0..<3 { _ = try renderer.frame(pose, publishHits: false) }
            print("Render plus readback, effect \(kind): \((CACurrentMediaTime()-began)*1000/3) ms")
        }
        print("Ambient rendering passed: all three visible, clean start/end, unchanged hit maps and rotated snow captures")
    }
}
