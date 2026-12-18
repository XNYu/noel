import CoreGraphics
import Foundation
import Metal
import MetalKit
import QuartzCore

// Contiguous float4s matching Pose in Model.metal.
struct ScenePose {
    var turn = SIMD4<Float>(0, 0, -1, 0)
    var catA = SIMD4<Float>.zero
    var catB = SIMD4<Float>.zero
    var balls = SIMD4<Float>.zero
    var bells = SIMD4<Float>.zero
    var drag = SIMD4<Float>.zero
    var body: SIMD4<Float>
    var detail: SIMD4<Float>
    var gifts: SIMD4<Float> // visible, hover index, tapped part ID, seconds (-1: static)
    var stretch, groom, curl: SIMD4<Float>
    var daily: SIMD32<Float> = .init(repeating: -1) // Branch index by stable design.
    var swings: SIMD32<Float> = .zero
    var display = SIMD4<Float>.zero // Parcel visibility, isolated portrait part, clockwork glow, gift sway.
    var traveling = SIMD4<Float>.zero
    var follow, paws: SIMD4<Float>
    var secondary: CatSecondary
    var playback = SIMD4<Float>.zero
    var ambience = SIMD4<Float>.zero // Effect kind, elapsed seconds, stable seed, reserved.

    init(angle: Float = 0, key: Float = 0, lights: Float = -1, coat: Coat = .orange,
         cat: SIMD8<Float> = .zero, ornaments: SIMD8<Float> = .zero, drag: SIMD4<Float> = .zero,
         performance: CatPerformance = CatPerformance(), gifts: Bool = true) {
        turn = SIMD4(angle, key, lights, Float(coat.rawValue))
        catA = cat.lowHalf
        catB = cat.highHalf
        balls = ornaments.lowHalf
        bells = ornaments.highHalf
        self.drag = drag
        body = performance.body
        detail = performance.detail
        stretch = performance.stretch
        groom = performance.groom
        curl = performance.curl
        follow = performance.follow
        paws = performance.paws
        secondary = performance.secondary
        playback = performance.playback
        self.gifts = SIMD4(gifts ? 1 : 0, Float(performance.gift), 0, 0)
    }
}

@MainActor
final class ToonRenderer {
    private let queue: MTLCommandQueue
    private let geometry: MTLBuffer
    private let vertexOffset: Int
    private let indexOffset: Int
    private let sceneIndexCount: Int
    private let giftRanges: [Range<Int>]
    private let shadowPass: MTLRenderPipelineState
    private let colourPass: MTLRenderPipelineState
    private let paws: PawsRenderer
    private let pawsShadowPass: MTLRenderPipelineState
    private let pawsColourPass: MTLRenderPipelineState
    private let pawsLinePass: MTLRenderPipelineState
    private let glowPass: MTLComputePipelineState
    private let finishPass: MTLComputePipelineState
    private let depthTest: MTLDepthStencilState
    private let shadow: MTLTexture
    private let depth: MTLTexture
    private let paint: MTLTexture
    private let parts: MTLTexture
    private let illustration: MTLTexture
    private var hitMaps: [MTLBuffer] = []
    private var available: [Int] = []
    private var current: Int?
    private var lastFrame = 0
    private var lastShown = 0
    private var submitted = 0
    private let blur: MTLTexture
    private let snow: SnowSites
    private let emptySnow = Array(repeating: SnowParticle(position: .zero, style: .zero), count: SnowSites.count)
    private let width = 682
    private let height = 1024

    init(resources: URL) throws {
        let file = try Data(contentsOf: resources.appending(path: "Noel.mesh"), options: .mappedIfSafe)
        guard file.count >= 16 else { throw CocoaError(.fileReadCorruptFile) }
        let header = file.withUnsafeBytes { $0.loadUnaligned(as: SIMD4<UInt32>.self) }
        guard header[2] == 18, header[3] == 2 else { throw CocoaError(.fileReadCorruptFile) }
        vertexOffset = 16 + Int(header[2]) * 5 * 16
        indexOffset = vertexOffset + Int(header[0]) * 32
        let sourceCount = Int(header[1])
        guard sourceCount > 0, sourceCount.isMultiple(of: 3), file.count == indexOffset + sourceCount * 4
        else { throw CocoaError(.fileReadCorruptFile) }
        guard let device = MTLCreateSystemDefaultDevice(), let queue = device.makeCommandQueue(),
              file.count <= device.maxBufferLength,
              let buffer = file.withUnsafeBytes({ ptr in
                  ptr.baseAddress.flatMap { device.makeBuffer(bytes: $0, length: file.count, options: .storageModeShared) }
              }) else { throw CocoaError(.fileReadUnknown) }
        geometry = buffer
        self.queue = queue
        let count = try PawsRenderer.filterSceneIndices(in: buffer, vertexOffset: vertexOffset,
                                                       indexOffset: indexOffset, count: sourceCount)
        // The baker appends each design and its thread together. Submit only
        // visible designs to Metal (and only one when rendering a portrait).
        let indices = (buffer.contents() + indexOffset).assumingMemoryBound(to: UInt32.self)
        let vertices = buffer.contents() + vertexOffset
        snow = try SnowSites(vertices: vertices, vertexCount: (indexOffset - vertexOffset) / 32,
                             indices: indices, indexCount: count)
        var starts: [Int] = []
        for i in stride(from: 0, to: count, by: 3) {
            let part = Int(vertices.load(fromByteOffset: Int(indices[i]) * 32 + 12, as: Float.self)) >> 5
            if part == PartIDs.dailyItems.lowerBound + starts.count && PartIDs.isDailyItem(part) {
                starts.append(i)
            }
        }
        guard starts.count == PartIDs.dailyItemCount else { throw CocoaError(.fileReadCorruptFile) }
        sceneIndexCount = starts[0]
        giftRanges = zip(starts, starts.dropFirst() + [count]).map { $0..<$1 }
        paws = try PawsRenderer(device: device, url: resources.appending(path: "Paws.mesh"))
        illustration = try MTKTextureLoader(device: device).newTexture(
            URL: resources.appending(path: "Painted.png"),
            options: [.SRGB: false, .generateMipmaps: true, .origin: MTKTextureLoader.Origin.topLeft])
        let shaders = try device.makeLibrary(URL: resources.appending(path: "Model.metallib"))
        func pipeline(_ vertex: String, _ fragment: String? = nil,
                      constants: MTLFunctionConstantValues? = nil) throws -> MTLRenderPipelineState {
            let descriptor = MTLRenderPipelineDescriptor()
            descriptor.depthAttachmentPixelFormat = .depth32Float
            guard let function = shaders.makeFunction(name: vertex) else { throw CocoaError(.fileReadUnknown) }
            descriptor.vertexFunction = function
            if let fragment {
                descriptor.fragmentFunction = try constants.map { try shaders.makeFunction(name: fragment, constantValues: $0) }
                    ?? shaders.makeFunction(name: fragment)
                guard descriptor.fragmentFunction != nil else { throw CocoaError(.fileReadUnknown) }
                descriptor.colorAttachments[0].pixelFormat = .rgba8Unorm
                descriptor.colorAttachments[1].pixelFormat = .r8Uint
            }
            return try device.makeRenderPipelineState(descriptor: descriptor)
        }
        shadowPass = try pipeline("shadowVertex")
        colourPass = try pipeline("modelVertex", "modelFragment")
        pawsShadowPass = try pipeline("pawsShadow")
        // Only the decal lines' pipeline may discard (Paws.metal pawsLines).
        func lines(_ on: Bool) -> MTLFunctionConstantValues {
            let values = MTLFunctionConstantValues()
            var on = on
            values.setConstantValue(&on, type: .bool, index: 0)
            return values
        }
        pawsColourPass = try pipeline("pawsVertex", "pawsFragment", constants: lines(false))
        pawsLinePass = try pipeline("pawsVertex", "pawsFragment", constants: lines(true))
        let test = MTLDepthStencilDescriptor()
        test.isDepthWriteEnabled = true
        test.depthCompareFunction = .less
        guard let depthTest = device.makeDepthStencilState(descriptor: test),
              let kernel = shaders.makeFunction(name: "finish"),
              let glow = shaders.makeFunction(name: "glowX") else { throw CocoaError(.fileReadUnknown) }
        self.depthTest = depthTest
        finishPass = try device.makeComputePipelineState(function: kernel)
        glowPass = try device.makeComputePipelineState(function: glow)

        func texture(_ format: MTLPixelFormat, _ w: Int, _ h: Int) throws -> MTLTexture {
            let descriptor = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: format, width: w,
                                                                    height: h, mipmapped: false)
            descriptor.usage = [.renderTarget, .shaderRead]
            if format == .r16Float { descriptor.usage = [.shaderWrite, .shaderRead] }
            descriptor.storageMode = .private
            guard let texture = device.makeTexture(descriptor: descriptor) else { throw CocoaError(.fileReadUnknown) }
            return texture
        }
        shadow = try texture(.depth32Float, 1536, 2048)
        depth = try texture(.depth32Float, width * 2, height * 2)
        paint = try texture(.rgba8Unorm, width * 2, height * 2)
        parts = try texture(.r8Uint, width * 2, height * 2)
        blur = try texture(.r16Float, width, height)
    }

    func makeLayer() -> CAMetalLayer {
        let layer = CAMetalLayer()
        layer.device = queue.device
        layer.pixelFormat = .bgra8Unorm
        layer.framebufferOnly = false
        layer.isOpaque = false
        layer.colorspace = CGColorSpace(name: CGColorSpace.sRGB)
        layer.frame = CGRect(x: 0, y: 0, width: width, height: height)
        layer.drawableSize = layer.bounds.size
        layer.minificationFilter = .trilinear
        return layer
    }

    func part(at point: CGPoint) -> Int {
        guard let current, point.x >= 0, point.x < CGFloat(width),
              point.y >= 0, point.y < CGFloat(height) else { return 0 }
        let offset = ((height - 1 - Int(point.y)) / 2) * (width / 2) + Int(point.x) / 2
        return Int(hitMaps[current].contents().load(fromByteOffset: offset, as: UInt8.self))
    }

    private func draw(_ commands: MTLCommandBuffer, shadowOnly: Bool, motion: ScenePose) throws {
        let pass = MTLRenderPassDescriptor()
        pass.depthAttachment.texture = shadowOnly ? shadow : depth
        pass.depthAttachment.loadAction = .clear
        pass.depthAttachment.storeAction = .store
        if !shadowOnly {
            pass.colorAttachments[0].texture = paint
            pass.colorAttachments[0].loadAction = .clear
            pass.colorAttachments[0].storeAction = .store
            pass.colorAttachments[0].clearColor = MTLClearColorMake(0, 0, 0, 0)
            pass.colorAttachments[1].texture = parts
            pass.colorAttachments[1].loadAction = .clear
            pass.colorAttachments[1].storeAction = .store
        }
        guard let encoder = commands.makeRenderCommandEncoder(descriptor: pass) else {
            throw CocoaError(.fileReadUnknown)
        }
        var pose = motion
        encoder.setRenderPipelineState(shadowOnly ? shadowPass : colourPass)
        encoder.setDepthStencilState(depthTest)
        encoder.setVertexBuffer(geometry, offset: vertexOffset, index: 0)
        encoder.setVertexBytes(&pose, length: MemoryLayout<ScenePose>.stride, index: 1)
        BranchSites.anchors.withUnsafeBytes { anchors in
            encoder.setVertexBytes(anchors.baseAddress!, length: anchors.count, index: 2)
        }
        if !shadowOnly {
            encoder.setFragmentTexture(shadow, index: 0)
            encoder.setFragmentTexture(illustration, index: 1)
            encoder.setFragmentBuffer(geometry, offset: 16, index: 0)
            encoder.setFragmentBytes(&pose, length: MemoryLayout<ScenePose>.stride, index: 1)
        }
        func drawRange(_ range: Range<Int>) {
            encoder.drawIndexedPrimitives(type: .triangle, indexCount: range.count, indexType: .uint32,
                                          indexBuffer: geometry, indexBufferOffset: indexOffset + range.lowerBound * 4)
        }
        if pose.display.y > 0 {
            let design = Int(pose.display.y) - PartIDs.dailyItems.lowerBound
            drawRange(giftRanges[design])
        } else {
            drawRange(0..<sceneIndexCount)
            for design in giftRanges.indices where pose.daily[design] != -1 && pose.gifts.x > 0 {
                drawRange(giftRanges[design])
            }
            // Keep the scene's depth state, pose at slot 1 and shadow map at texture 0.
            encoder.setRenderPipelineState(shadowOnly ? pawsShadowPass : pawsColourPass)
            paws.draw(encoder, playback: pose.playback, lines: shadowOnly ? nil : pawsLinePass)
        }
        encoder.endEncoding()
    }

    private func encode(_ input: ScenePose, into target: MTLTexture) throws -> (MTLCommandBuffer, Int) {
        var motion = input
        motion.ambience.w = motion.ambience.x == 1 ? SnowSites.accumulation(at: motion.ambience.y) : 0
        guard let commands = queue.makeCommandBuffer() else { throw CocoaError(.fileReadUnknown) }
        try draw(commands, shadowOnly: true, motion: motion)
        try draw(commands, shadowOnly: false, motion: motion)
        guard let pass = commands.makeComputeCommandEncoder() else { throw CocoaError(.fileReadUnknown) }
        pass.setComputePipelineState(glowPass)
        var clockworkGlow = motion.display.z
        pass.setBytes(&clockworkGlow, length: MemoryLayout<Float>.size, index: 0)
        pass.setTextures([paint, blur], range: 0..<2)
        pass.dispatchThreads(MTLSize(width: width, height: height, depth: 1),
                             threadsPerThreadgroup: MTLSize(width: 16, height: 8, depth: 1))
        pass.setComputePipelineState(finishPass)
        var ambience = motion.ambience
        var treeAngle = motion.turn.x
        pass.setBytes(&ambience, length: MemoryLayout<SIMD4<Float>>.size, index: 3)
        pass.setBytes(&treeAngle, length: MemoryLayout<Float>.size, index: 4)
        let flakes = motion.ambience.x == 1 ? snow.particles(at: motion.ambience.y, angle: motion.turn.x) : emptySnow
        flakes.withUnsafeBytes { bytes in
            pass.setBytes(bytes.baseAddress!, length: bytes.count, index: 5)
        }
        var snowCount = UInt32(flakes.count)
        pass.setBytes(&snowCount, length: MemoryLayout<UInt32>.size, index: 6)
        // Keep the last completed map readable while the GPU draws the next one.
        let slot: Int
        if let free = available.popLast() {
            slot = free
        } else {
            guard let buffer = queue.device.makeBuffer(length: width * height / 4, options: .storageModeShared)
            else { throw CocoaError(.fileReadUnknown) }
            slot = hitMaps.count
            hitMaps.append(buffer)
        }
        pass.setBuffer(hitMaps[slot], offset: 0, index: 0)
        var floor = SIMD4(motion.turn.x, motion.gifts.x * (1 + motion.display.x), motion.gifts.z, motion.gifts.w)
        pass.setBytes(&floor, length: MemoryLayout.size(ofValue: floor), index: 1)
        var center = SIMD4<Float>(-108, -241, 37, 144)
        pass.setBytes(&center, length: MemoryLayout.size(ofValue: center), index: 2)
        pass.setTextures([paint, depth, target, blur, parts], range: 0..<5)
        pass.dispatchThreads(MTLSize(width: width, height: height, depth: 1),
                             threadsPerThreadgroup: MTLSize(width: 16, height: 8, depth: 1))
        pass.endEncoding()
        return (commands, slot)
    }

    private func publish(_ slot: Int, frame: Int) {
        guard frame > lastFrame else { available.append(slot); return }
        if let current { available.append(current) }
        current = slot
        lastFrame = frame
    }

    var needsCompletionFallback: Bool { submitted - lastShown >= 5 }

    func present(_ pose: ScenePose, on drawable: CAMetalDrawable) throws {
        let (commands, slot) = try encode(pose, into: drawable.texture)
        let fallback = needsCompletionFallback
        submitted += 1
        // If the display never supplies timestamps, publish from GPU completion
        // instead. Each slot is owned by exactly one of the two callbacks.
        if fallback {
            commands.addCompletedHandler { [weak self, frame = submitted] buffer in
                let complete = buffer.status == .completed
                Task { @MainActor in
                    if complete { self?.publish(slot, frame: frame) }
                    else { self?.available.append(slot) }
                }
            }
        }
        drawable.addPresentedHandler { [weak self, frame = submitted] image in
            let shown = image.presentedTime > 0
            if fallback && !shown { return }
            Task { @MainActor in
                guard let self else { return }
                if shown { self.lastShown = max(self.lastShown, frame) }
                guard !fallback else { return }
                if shown { self.publish(slot, frame: frame) }
                else { self.available.append(slot) }
            }
        }
        commands.present(drawable)
        commands.commit()
    }

    // One still for the gift card. Never publish its private ID map to the desktop.
    func portrait(item: Int) throws -> CGImage? {
        var pose = ScenePose(gifts: false)
        pose.display.y = Float(PartIDs.dailyItemPart(item))
        return try frame(pose, publishHits: false).cropping(to: CGRect(x: 85, y: 256, width: 512, height: 512))
    }

    // Still images only. Interactive frames never cross back to the CPU.
    func frame(angle: Float, key: Float = 0, lights: Float = -1) throws -> CGImage {
        try frame(ScenePose(angle: angle, key: key, lights: lights))
    }

    func frame(_ pose: ScenePose, publishHits: Bool = true) throws -> CGImage {
        let descriptor = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .rgba8Unorm, width: width,
                                                                 height: height, mipmapped: false)
        descriptor.usage = .shaderWrite
        descriptor.storageMode = .shared
        guard let pixels = queue.device.makeTexture(descriptor: descriptor) else { throw CocoaError(.fileReadUnknown) }
        let (commands, slot) = try encode(pose, into: pixels)
        commands.commit()
        commands.waitUntilCompleted()
        if let error = commands.error { throw error }
        if publishHits {
            submitted += 1
            publish(slot, frame: submitted)
        } else {
            available.append(slot)
        }
        var data = Data(count: width * height * 4)
        data.withUnsafeMutableBytes { raw in
            if let address = raw.baseAddress {
                pixels.getBytes(address, bytesPerRow: width * 4, from: MTLRegionMake2D(0, 0, width, height),
                                mipmapLevel: 0)
            }
        }
        guard let provider = CGDataProvider(data: data as CFData),
              let space = CGColorSpace(name: CGColorSpace.sRGB),
              let image = CGImage(width: width, height: height, bitsPerComponent: 8, bitsPerPixel: 32,
                                  bytesPerRow: width * 4, space: space,
                                  bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue),
                                  provider: provider, decode: nil, shouldInterpolate: true, intent: .defaultIntent)
        else { throw CocoaError(.fileReadUnknown) }
        return image
    }
}
