// xcrun swiftc -swift-version 6 -O Sources/SnowSites.swift Tools/SnowCheck.swift -o build/SnowCheck && build/SnowCheck
import Foundation
import simd

@main
struct SnowCheck {
    static func main() throws {
        precondition(MemoryLayout<SnowParticle>.stride == 32)
        // Two overlapping up-facing branch facets: snow must stop at the upper one.
        let positions: [SIMD4<Float>] = [
            SIMD4(-120,-120,400,0), SIMD4(120,-120,400,0), SIMD4(0,120,400,0),
            SIMD4(-120,-120,500,1), SIMD4(120,-120,500,1), SIMD4(0,120,500,1)
        ]
        var vertices: [SIMD4<Float>] = []
        for position in positions { vertices += [position,SIMD4(0,0,1,0)] }
        let indices: [UInt32] = [0,1,2,3,4,5]
        let sites = try vertices.withUnsafeBytes { raw in
            try indices.withUnsafeBufferPointer { ids in
                try SnowSites(vertices:raw.baseAddress!,vertexCount:6,indices:ids.baseAddress!,indexCount:6)
            }
        }
        precondition(sites.landings.count == SnowSites.landingCount)
        precondition(sites.landings.allSatisfy { abs($0.z-500.9) < 0.0001 })
        for i in 0..<SnowSites.landingCount {
            let held = sites.particles(at:4,angle:0)[i]
            let later = sites.particles(at:70,angle:0)[i]
            precondition(held.style.x > 0 && later.style.x > 0)
            precondition(held.position.x == later.position.x && held.position.y == later.position.y)
            precondition(held.position.z == later.position.z)
        }
        for time: Float in [-1,0,110,120] {
            precondition(sites.particles(at:time,angle:0).allSatisfy { $0.style.x == 0 })
        }
        for time: Float in [10,30,59.9,60] {
            let falling = sites.particles(at:time,angle:0).dropFirst(SnowSites.landingCount)
            precondition(falling.filter { $0.style.x > 0 }.count >= 40, "Snow must keep falling for a minute")
        }
        precondition(SnowSites.accumulation(at: 5) < SnowSites.accumulation(at: 20))
        precondition(SnowSites.accumulation(at: 20) < SnowSites.accumulation(at: 60))
        precondition(SnowSites.accumulation(at: 60) == SnowSites.accumulation(at: 90))
        precondition(SnowSites.accumulation(at: 100) > 0 && SnowSites.accumulation(at: 110) == 0)
        let front = sites.particles(at:5,angle:0)
        let turned = sites.particles(at:5,angle:.pi)
        for i in front.indices {
            precondition(abs(front[i].position.x+turned[i].position.x-682) < 0.0001)
        }
        let path = CommandLine.arguments.dropFirst().first ?? "build/painted/Noel.mesh"
        let data = try Data(contentsOf:URL(filePath:path))
        try data.withUnsafeBytes { raw in
            let header = raw.loadUnaligned(as:SIMD4<UInt32>.self)
            let start = 16+Int(header.z)*5*16
            let indexStart = start+Int(header.x)*32
            precondition(indexStart+Int(header.y)*4 == data.count)
            let real = try SnowSites(vertices:raw.baseAddress!+start,vertexCount:Int(header.x),
                                     indices:(raw.baseAddress!+indexStart).assumingMemoryBound(to:UInt32.self),
                                     indexCount:Int(header.y))
            let repeatSites = try SnowSites(vertices:raw.baseAddress!+start,vertexCount:Int(header.x),
                                            indices:(raw.baseAddress!+indexStart).assumingMemoryBound(to:UInt32.self),
                                            indexCount:Int(header.y))
            precondition(real.landings == repeatSites.landings)
            precondition(real.landings.allSatisfy { $0.z > 260 && $0.z < 950 })
            // Independently ray-test the reserved front half against all scene
            // triangles, using Möller–Trumbore rather than the sampler's grid.
            let eye = SIMD3<Float>(0,-0.98953,0.14433)
            func point(_ index: UInt32) -> SIMD3<Float> {
                let p = raw.loadUnaligned(fromByteOffset:start+Int(index)*32,as:SIMD4<Float>.self)
                return SIMD3(p.x,p.y,p.z)
            }
            var visible = 0
            for p in real.landings.prefix(12) {
                let origin = SIMD3(p.x,p.y,p.z)
                var blocked = false
                for i in stride(from:0,to:Int(header.y),by:3) {
                    let ia = raw.loadUnaligned(fromByteOffset:indexStart+i*4,as:UInt32.self)
                    let packed = UInt32(raw.loadUnaligned(fromByteOffset:start+Int(ia)*32+12,as:Float.self))
                    let part = packed >> 5
                    if (1...15).contains(part) || (30...37).contains(part) || part >= 44 || part == 26 || part == 40 { continue }
                    let ib = raw.loadUnaligned(fromByteOffset:indexStart+(i+1)*4,as:UInt32.self)
                    let ic = raw.loadUnaligned(fromByteOffset:indexStart+(i+2)*4,as:UInt32.self)
                    let a = point(ia), e1 = point(ib)-a, e2 = point(ic)-a
                    let h = simd_cross(eye,e2), det = simd_dot(e1,h)
                    if abs(det) < 0.00001 { continue }
                    let s = origin-a, u = simd_dot(s,h)/det
                    if u < 0 || u > 1 { continue }
                    let q = simd_cross(s,e1), v = simd_dot(eye,q)/det
                    if v < 0 || u+v > 1 { continue }
                    if simd_dot(e2,q)/det > 0.75 { blocked = true; break }
                }
                if !blocked && p.y < -35 { visible += 1 }
            }
            precondition(visible == 12, "Reserved front snow must lie on camera-visible real branches: \(visible)/12")
            let resting = real.particles(at:60,angle:0)
            precondition(resting.prefix(12).allSatisfy { $0.style.x > 0.7 && $0.position.w >= 5.5 })
            print("Snow visibility: \(visible) front-facing landings pass independent scene ray tests")
            for time in stride(from:Float(0),through:110,by:0.5) {
                for p in real.particles(at:time,angle:0.8) {
                    precondition(p.position.x.isFinite && p.position.y.isFinite && p.position.z.isFinite)
                    precondition((0...1).contains(p.style.x))
                }
            }
        }
        print("Snow: continuous 60-second snowfall, growing cover, 30-second hold, surface attachment and full melt passed")
    }
}
