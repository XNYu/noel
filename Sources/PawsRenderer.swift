import Foundation
import Metal
import MetalKit

@MainActor
struct PawsRenderer {
    private let geometry: MTLBuffer
    private let drawing: MTLTexture
    private let vertexCount: Int
    private let sampleOffset: Int
    private let indexOffset: Int
    private let indexCount: Int
    private let lineIndexCount: Int
    private let keyframes: [Float]
    private let lastKey: Float

    init(device: MTLDevice, url: URL) throws {
        let file = try Data(contentsOf: url, options: .mappedIfSafe)
        let lookupCount = 661
        let payload = 16 + lookupCount * 4
        guard file.count >= payload else { throw CocoaError(.fileReadCorruptFile) }
        // Both supported macOS architectures read the little-endian file natively.
        let header = file.withUnsafeBytes { $0.loadUnaligned(as: SIMD4<UInt32>.self) }
        let vertices = Int(header.y), indices = Int(header.z), frames = Int(header.w)
        // Counts passed as floats must be exact, and the shader uses uint sample indices.
        guard header.x == 0x31574150, indices > 0, indices.isMultiple(of: 3),
              (1...1 << 24).contains(vertices), (1...1 << 24).contains(frames),
              vertices * frames <= Int(UInt32.max) else { throw CocoaError(.fileReadCorruptFile) }
        let samples = vertices * 16
        let triangles = samples + vertices * frames * 8
        let length = triangles + indices * 4
        guard file.count == payload + length, length <= device.maxBufferLength
        else { throw CocoaError(.fileReadCorruptFile) }

        let maximum = Float(frames - 1)
        let lookup = file.withUnsafeBytes { bytes in
            (0..<lookupCount).map { bytes.loadUnaligned(fromByteOffset: 16 + $0 * 4, as: Float.self) }
        }
        guard lookup.allSatisfy({ (0...maximum).contains($0) }) else { throw CocoaError(.fileReadCorruptFile) }

        // Leave the LUT on the CPU. Starting at metadata keeps both vertex bindings aligned.
        geometry = try file.withUnsafeBytes { bytes in
            for offset in stride(from: payload + triangles, to: bytes.count, by: 4) {
                guard bytes.loadUnaligned(fromByteOffset: offset, as: UInt32.self) < header.y
                else { throw CocoaError(.fileReadCorruptFile) }
            }
            guard let base = bytes.baseAddress,
                  let buffer = device.makeBuffer(bytes: base + payload, length: length)
            else { throw CocoaError(.fileReadUnknown) }
            return buffer
        }
        vertexCount = vertices
        sampleOffset = samples
        indexOffset = triangles
        indexCount = indices
        // The decal lines close the index list; they alone may fade out.
        lineIndexCount = file.withUnsafeBytes { bytes in
            var count = 0
            while count < indices,
                  bytes[payload + Int(bytes.loadUnaligned(fromByteOffset: payload + triangles + (indices - count - 1) * 4,
                                                          as: UInt32.self)) * 16 + 8] == 1 { count += 1 }
            return count - count % 3
        }
        keyframes = lookup
        lastKey = maximum
        // Front.jpg's coat without its ink, for the fur the mesh marks as drawn.
        drawing = try MTKTextureLoader(device: device).newTexture(
            URL: url.deletingLastPathComponent().appending(path: "PawsCoat.png"),
            options: [.SRGB: false, .generateMipmaps: true, .origin: MTKTextureLoader.Origin.topLeft])
    }

    private func keyframe(at sample: Float) -> Float {
        guard sample > 0 else { return keyframes[0] }
        let end = keyframes.count - 1
        guard sample < Float(end) else { return keyframes[end] }
        let i = Int(sample)
        let value = keyframes[i] + (keyframes[i + 1] - keyframes[i]) * (sample - Float(i))
        return min(lastKey, max(0, value))
    }

    /// Draws the cat; with a `lines` pipeline its decal lines draw after it in that one,
    /// which stays set on the encoder.
    func draw(_ encoder: MTLRenderCommandEncoder, playback: SIMD4<Float>, lines: MTLRenderPipelineState? = nil) {
        var blend = SIMD4(keyframe(at: playback.x), keyframe(at: playback.y), playback.z, Float(vertexCount))
        encoder.setVertexBuffer(geometry, offset: 0, index: 0)
        encoder.setVertexBuffer(geometry, offset: sampleOffset, index: 2)
        encoder.setVertexBytes(&blend, length: MemoryLayout.size(ofValue: blend), index: 3)
        encoder.setFragmentTexture(drawing, index: 2)
        let body = lines == nil ? indexCount : indexCount - lineIndexCount
        encoder.drawIndexedPrimitives(type: .triangle, indexCount: body, indexType: .uint32,
                                      indexBuffer: geometry, indexBufferOffset: indexOffset)
        if let lines, lineIndexCount > 0 {
            encoder.setRenderPipelineState(lines)
            encoder.drawIndexedPrimitives(type: .triangle, indexCount: lineIndexCount, indexType: .uint32,
                                          indexBuffer: geometry, indexBufferOffset: indexOffset + body * 4)
        }
    }

    // Compact only the index region of the renderer's shared Noel upload. The source file,
    // palette and vertices stay intact, including the vertex IDs used by the scene shader.
    static func filterSceneIndices(in buffer: MTLBuffer, vertexOffset: Int, indexOffset: Int,
                                   count: Int) throws -> Int {
        let vertices = buffer.contents() + vertexOffset
        let vertexCount = (indexOffset - vertexOffset) / 32
        let indices = (buffer.contents() + indexOffset).bindMemory(to: UInt32.self, capacity: count)
        func part(_ index: UInt32) throws -> Int {
            guard index < vertexCount,
                  let packed = UInt32(exactly: vertices.load(fromByteOffset: Int(index) * 32 + 12, as: Float.self))
            else { throw CocoaError(.fileReadCorruptFile) }
            return Int(packed >> 5)
        }

        let gift = PartIDs.baseGifts.lowerBound + 2
        var kept = 0
        for i in stride(from: 0, to: count, by: 3) {
            let id = try part(indices[i])
            guard try part(indices[i + 1]) == id, try part(indices[i + 2]) == id
            else { throw CocoaError(.fileReadCorruptFile) }
            if PartIDs.isCat(id) || id == gift || id == gift + PartIDs.giftLidOffset { continue }
            indices[kept] = indices[i]
            indices[kept + 1] = indices[i + 1]
            indices[kept + 2] = indices[i + 2]
            kept += 3
        }
        return kept
    }
}
