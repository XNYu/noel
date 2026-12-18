import Foundation
import simd

struct SnowParticle {
    var position: SIMD4<Float> // canvas x, y, scene depth, radius
    var style: SIMD4<Float>    // alpha, settled, seed, reserved
}

/// Sample once from the real mesh; every frame is an absolute-time evaluation.
struct SnowSites {
    static let landingCount = 24
    static let fallingCount = 64
    static let count = landingCount + fallingCount
    static let snowfallDuration: Float = 60
    static let meltStart: Float = 90
    static let duration: Float = 110
    let landings: [SIMD4<Float>]

    private struct Triangle {
        let a, b, c, normal: SIMD3<Float>
        let low, high: SIMD2<Float>
        let area: Double

        func height(at p: SIMD2<Float>) -> Float? {
            guard p.x >= low.x, p.y >= low.y, p.x <= high.x, p.y <= high.y else { return nil }
            let v0 = SIMD2(b.x-a.x, b.y-a.y), v1 = SIMD2(c.x-a.x, c.y-a.y)
            let q = p-SIMD2(a.x,a.y)
            let det = v0.x*v1.y-v0.y*v1.x
            guard abs(det) > 0.00001 else { return nil }
            let u = (q.x*v1.y-q.y*v1.x)/det
            let v = (v0.x*q.y-v0.y*q.x)/det
            guard u >= -0.00001, v >= -0.00001, u+v <= 1.00001 else { return nil }
            return a.z+u*(b.z-a.z)+v*(c.z-a.z)
        }
    }

    private struct Cell: Hashable { let x, y: Int }

    private struct ScreenTriangle {
        let a, b, c: SIMD3<Float>

        func depth(at p: SIMD2<Float>) -> Float? {
            let v0 = SIMD2(b.x-a.x,b.y-a.y), v1 = SIMD2(c.x-a.x,c.y-a.y)
            let q = p-SIMD2(a.x,a.y)
            let det = v0.x*v1.y-v0.y*v1.x
            guard abs(det) > 0.00001 else { return nil }
            let u = (q.x*v1.y-q.y*v1.x)/det
            let v = (v0.x*q.y-v0.y*q.x)/det
            guard u >= 0, v >= 0, u+v <= 1 else { return nil }
            return a.z+u*(b.z-a.z)+v*(c.z-a.z)
        }
    }

    private static func camera(_ p: SIMD3<Float>) -> SIMD3<Float> {
        SIMD3(p.x,0.14433*p.y+0.98953*p.z,-0.98953*p.y+0.14433*p.z)
    }

    enum GeometryError: Error { case invalidGeometry, noLandingSurfaces }

    init(vertices: UnsafeRawPointer, vertexCount: Int, indices: UnsafePointer<UInt32>, indexCount: Int) throws {
        guard vertexCount > 0, indexCount > 0, indexCount.isMultiple(of: 3) else {
            throw GeometryError.invalidGeometry
        }
        func vertex(_ index: UInt32) throws -> (SIMD3<Float>, SIMD3<Float>, UInt32) {
            guard index < vertexCount else { throw GeometryError.invalidGeometry }
            let offset = Int(index)*32
            let point = vertices.loadUnaligned(fromByteOffset: offset, as: SIMD4<Float>.self)
            let normal = vertices.loadUnaligned(fromByteOffset: offset+16, as: SIMD4<Float>.self)
            guard point.x.isFinite, point.y.isFinite, point.z.isFinite,
                  normal.x.isFinite, normal.y.isFinite, normal.z.isFinite,
                  abs(point.x) < 10000, abs(point.y) < 10000, abs(point.z) < 10000,
                  let packed = UInt32(exactly: point.w) else { throw GeometryError.invalidGeometry }
            return (SIMD3(point.x,point.y,point.z), SIMD3(normal.x,normal.y,normal.z), packed)
        }
        var triangles: [Triangle] = []
        var cumulative: [Double] = []
        var occluders: [ScreenTriangle] = []
        var cells: [Cell: [Int]] = [:]
        var total = 0.0
        for i in stride(from: 0, to: indexCount, by: 3) {
            let a = try vertex(indices[i]), b = try vertex(indices[i+1]), c = try vertex(indices[i+2])
            let part = a.2 >> 5
            // These authored parts are replaced or positioned elsewhere by the renderer.
            if !(1...15).contains(part) && !(30...37).contains(part) && part < 44 && part != 26 && part != 40 {
                let projection = ScreenTriangle(a:Self.camera(a.0),b:Self.camera(b.0),c:Self.camera(c.0))
                let lowX = Int(floor(min(projection.a.x,min(projection.b.x,projection.c.x))/32))
                let highX = Int(floor(max(projection.a.x,max(projection.b.x,projection.c.x))/32))
                let lowY = Int(floor(min(projection.a.y,min(projection.b.y,projection.c.y))/32))
                let highY = Int(floor(max(projection.a.y,max(projection.b.y,projection.c.y))/32))
                guard highX-lowX <= 64, highY-lowY <= 64 else { throw GeometryError.invalidGeometry }
                let index = occluders.count
                occluders.append(projection)
                for x in lowX...highX { for y in lowY...highY { cells[Cell(x:x,y:y),default:[]].append(index) } }
            }
            guard a.2 & 31 <= 1, b.2 & 31 <= 1, c.2 & 31 <= 1,
                  min(a.0.z,min(b.0.z,c.0.z)) > 260 else { continue }
            var cross = simd_cross(b.0-a.0,c.0-a.0)
            let length = simd_length(cross)
            guard length > 0.0001 else { continue }
            if simd_dot(cross,a.1+b.1+c.1) < 0 { cross = -cross }
            let normal = cross/length
            guard normal.z > 0.28 else { continue }
            let low = SIMD2(min(a.0.x,min(b.0.x,c.0.x)), min(a.0.y,min(b.0.y,c.0.y)))
            let high = SIMD2(max(a.0.x,max(b.0.x,c.0.x)), max(a.0.y,max(b.0.y,c.0.y)))
            let triangle = Triangle(a:a.0,b:b.0,c:c.0,normal:normal,low:low,high:high,area:Double(length)*0.5)
            triangles.append(triangle)
            total += triangle.area
            cumulative.append(total)
        }
        guard !triangles.isEmpty else { throw GeometryError.noLandingSurfaces }
        var state: UInt64 = 0x4e6f656c536e6f77
        func random() -> Float {
            state = state &* 6364136223846793005 &+ 1442695040888963407
            return Float(Double(state >> 32)/4294967296)
        }
        func candidate() -> SIMD3<Float> {
            let target = Double(random())*total
            var lo = 0, hi = cumulative.count-1
            while lo < hi {
                let mid = (lo+hi)/2
                if cumulative[mid] < target { lo = mid+1 } else { hi = mid }
            }
            let triangle = triangles[lo]
            let u = sqrt(random()), v = random()
            var p = triangle.a*(1-u)+triangle.b*(u*(1-v))+triangle.c*(u*v)
            var normal = triangle.normal
            // A flake cannot pass through an upper bough to reach the sampled one.
            for surface in triangles {
                if let height = surface.height(at: SIMD2(p.x,p.y)), height > p.z {
                    p.z = height
                    normal = surface.normal
                }
            }
            p += normal*0.9
            return p
        }
        func visible(_ p: SIMD3<Float>) -> Bool {
            let projected = Self.camera(p)
            let cell = Cell(x:Int(floor(projected.x/32)),y:Int(floor(projected.y/32)))
            for i in cells[cell] ?? [] {
                if let depth = occluders[i].depth(at: SIMD2(projected.x,projected.y)), depth > projected.z+0.5 {
                    return false
                }
            }
            return true
        }
        var points: [SIMD4<Float>] = []
        for i in 0..<Self.landingCount {
            var p = candidate()
            if i < Self.landingCount/2 {
                // Reserve half the shower for real, exposed front boughs. The
                // other half still covers the whole tree when it is rotated.
                for attempt in 0..<1024 {
                    let screen = Self.camera(p)
                    let spacing: Float = attempt < 512 ? 18 : 12
                    let apart = points.allSatisfy {
                        let other = Self.camera(SIMD3($0.x,$0.y,$0.z))
                        return simd_length(SIMD2(screen.x-other.x,screen.y-other.y)) >= spacing
                    }
                    if p.y < -35 && p.z > 320 && apart && visible(p) { break }
                    p = candidate()
                }
            }
            points.append(SIMD4(p.x,p.y,p.z,random()))
        }
        landings = points
    }

    static func accumulation(at time: Float) -> Float {
        guard time > 2, time < duration else { return 0 }
        let growth = sqrt(min(1, (time-2)/50))
        let melt = min(1, max(0, (time-meltStart)/(duration-meltStart)))
        return growth * (1-melt*melt*(3-2*melt))
    }

    func particles(at time: Float, angle: Float) -> [SnowParticle] {
        func noise(_ seed: Float, _ offset: Float) -> Float {
            let value = sin(seed*93.37+offset)*43758.5453
            return value-floor(value)
        }
        let c = cos(angle), s = sin(angle)
        func project(_ p: SIMD3<Float>, radius: Float, alpha: Float, settled: Float, seed: Float) -> SnowParticle {
            let x = p.x*c-p.y*s, y = p.x*s+p.y*c, height = p.z-510
            return SnowParticle(position: SIMD4(341+x,512-0.14433*y-0.98953*height,
                0.5-(-0.98953*y+0.14433*height)/1500,radius), style: SIMD4(alpha,settled,seed,0))
        }
        let cover = Self.accumulation(at: time)
        var particles = landings.map { site in
            let radius = (10+7*noise(site.w,5))*(0.55+cover)
            return project(SIMD3(site.x,site.y,site.z), radius: radius,
                           alpha: cover*0.97, settled: 1, seed: site.w)
        }
        for index in 0..<Self.fallingCount {
            let site = landings[index % landings.count]
            let seed = noise(site.w,Float(index)+10)
            let delay = 1.8*noise(seed,1)
            let fall = 3.2+2.3*noise(seed,2)
            let period = fall+0.2
            let cycle = floor((min(time,Self.snowfallDuration-0.001)-delay)/period)
            let start = delay+max(0,cycle)*period
            let u = (time-start)/fall
            var p = SIMD3(site.x,site.y,site.z)
            var alpha: Float = 0
            if time >= start && start < Self.snowfallDuration && u >= 0 && u < 1 {
                let remaining = 1-u
                p.z += (1120-site.z+140*noise(seed,3))*remaining
                p.x += (12+22*noise(seed,4))*remaining*sin(time*1.7+Float(index))
                p.y -= (8+32*noise(seed,6))*remaining
                alpha = min(1,(time-start)/0.15)*0.94
            }
            particles.append(project(p, radius: 3.5+2.5*noise(seed,5), alpha: alpha, settled: 0, seed: seed))
        }
        return particles
    }
}
