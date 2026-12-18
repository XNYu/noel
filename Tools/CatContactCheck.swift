import Foundation
import Metal
import simd

extension TurnProof {
    // Probe the actual skinning shader, before camera rotation. A front-view
    // silhouette alone can't tell a paw on the far side from one inside wood.
    @MainActor
    static func checkContacts(libraryURL: URL) throws {
        var poses = [ScenePose]()
        var ranges = [(String, Range<Int>)]()
        for action in CatAction.allCases {
            let first = poses.count
            var actor = CatMotion(seed: 23)
            actor.perform(action, at: 0)
            for tick in 0...Int(action.duration*120) {
                let cat = actor.sample(at: Double(tick)/120)
                poses.append(ScenePose(cat: cat, performance: actor.performance))
            }
            ranges.append(("\(action)", first..<poses.count))
        }
        let first = poses.count
        var actor = CatMotion(seed: 23)
        actor.perform(.swish, at: 0)
        for tick in 0...480 {
            let time = Double(tick)/120
            if tick == 210 { actor.perform(.sleep, at: time) }
            let cat = actor.sample(at: time)
            poses.append(ScenePose(cat: cat, performance: actor.performance))
        }
        ranges.append(("swish-to-sleep", first..<poses.count))
        let device = MTLCreateSystemDefaultDevice()!
        let library = try device.makeLibrary(URL: libraryURL)
        let pipeline = try device.makeComputePipelineState(function: library.makeFunction(name: "contacts")!)
        let queue = device.makeCommandQueue()!
        let commands = queue.makeCommandBuffer()!
        let encoder = commands.makeComputeCommandEncoder()!
        let input = device.makeBuffer(bytes: poses, length: poses.count * MemoryLayout<ScenePose>.stride)!
        let output = device.makeBuffer(length: poses.count * 7 * MemoryLayout<SIMD4<Float>>.stride)!
        encoder.setComputePipelineState(pipeline)
        encoder.setBuffer(input, offset: 0, index: 0)
        encoder.setBuffer(output, offset: 0, index: 1)
        encoder.dispatchThreads(MTLSize(width: poses.count, height: 1, depth: 1),
                                threadsPerThreadgroup: MTLSize(width: 32, height: 1, depth: 1))
        encoder.endEncoding()
        commands.commit()
        commands.waitUntilCompleted()
        if let error = commands.error { throw error }
        defer { withExtendedLifetime(output) {} }
        let data = output.contents().assumingMemoryBound(to: SIMD4<Float>.self)
        var worst = SIMD4<Float>(repeating: .infinity)
        var peak: Float = 0, peakElbow: Float = 0
        for (name, frames) in ranges {
            var clearance = SIMD4<Float>(repeating: 999)
            var step: Float = 0
            for i in frames {
                let a = data[7*i], c = data[7*i+2]
                guard (0..<7).allSatisfy({ j in
                    let v = data[7*i+j]
                    return v.x.isFinite && v.y.isFinite && v.z.isFinite && v.w.isFinite
                }) else {
                    throw ContactFailure(message: "\(name) non-finite pose at \(i-frames.lowerBound)")
                }
                guard c.w < 0.05 else { throw ContactFailure(message: "\(name) bone/ring error \(c.w)") }
                if c.y < -0.001 {
                    throw ContactFailure(message: "\(name) limb/lid clearance \(c.y) frame \(i-frames.lowerBound)")
                }
                clearance = simd_min(clearance, SIMD4(a.w,c.x,c.y,c.z))
                if i > frames.lowerBound {
                    for j in 0...1 {
                        let d = data[7*i+j] - data[7*(i-1)+j]
                        step = max(step,length(SIMD3(d.x,d.y,d.z)))
                    }
                    for j in 3...6 {
                        let delta = data[7*i+j]-data[7*(i-1)+j]
                        let d = length(SIMD3(delta.x,delta.y,delta.z))
                        guard d < 7 else {
                            throw ContactFailure(message: "\(name) elbow \(j-3) step \(d) frame \(i-frames.lowerBound)")
                        }
                        peakElbow = max(peakElbow,d)
                    }
                }
            }
            guard clearance.x >= -1, clearance.y >= 0.96, clearance.w >= -1,
                  step < 4 else {
                throw ContactFailure(message: "\(name) paw/lid, paw pair, arm/lid, tail/lid: \(clearance), step: \(step)")
            }
            worst = simd_min(worst,clearance)
            peak = max(peak,step)
        }
        print("Cat: \(poses.count) poses at 120 Hz, min paw/lid, paw pair, arm/lid, tail/lid:", worst,
              "peak paw/elbow step:", peak, peakElbow)
    }

    private struct ContactFailure: Error {
        let message: String
    }
}
