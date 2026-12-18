import Foundation

enum BranchSites {
    // Stable save IDs. xyz are outer spray vertices in Noel.mesh, w is
    // clearance beyond the next skirt. Never reorder the original four.
    static let anchors: [SIMD4<Float>] = [
        .init(-118.79, -103.38, 715.58, 47), .init(193.05, -128.56, 560.62, 39),
        .init(-245.89, -113.61, 471.59, 18), .init(149.04, -97.36, 712.99, 35),
        .init(-23.62, -218.23, 573.83, 50), .init(212.09, -120.93, 501.48, 50),
        .init(-176.58, 55.86, 702.33, 19), .init(-161.78, -8.06, 738.38, 39),
        .init(-167.71, -71.83, 680.05, 40), .init(-155.13, 143.46, 573.97, 48),
        .init(-263.33, -63.59, 468.50, 19),
        .init(-84.35, 176.01, 601.46, 49), .init(-214.44, 100.79, 519.18, 47),
        .init(-128.47, 81.00, 707.82, 52),
        .init(203.39, 91.04, 447.82, 56), .init(-196.16, 94.97, 577.29, 45),
        .init(134.43, 92.11, 689.16, 55), .init(198.62, 99.88, 562.07, 52),
        .init(190.55, -17.27, 683.99, 19), .init(219.61, 155.74, 462.52, 19),
        .init(175.01, 67.70, 679.56, 31), .init(118.24, 117.68, 720.56, 43),
        .init(225.33, -18.63, 554.93, 49), .init(184.76, -77.35, 587.87, 51),
        .init(156.97, 19.87, 727.16, 48), .init(240.11, 54.70, 469.81, 49),
        .init(248.16, -119.44, 456.89, 19), .init(-218.14, -53.57, 569.54, 46),
        .init(151.36, 206.12, 469.73, 19), .init(11.96, 204.10, 579.94, 35)
    ]
    static let faces = [Array(0..<6) + [26], Array(6..<11) + [27],
                        Array(11..<18) + [28, 29], Array(18..<26)]
    static func face(_ id: Int) -> Int { faces.firstIndex { $0.contains(id) }! }
    static func angle(_ face: Int) -> Float { Float(face) * .pi / 2 }

    /// Keepsakes render larger than modelled; keep in sync with KEEPSAKE_SCALE in Model.metal.
    /// Above about 1.3 the keepsake at site 4 clips a bell or bauble from the side views.
    static let keepsakeScale: Float = 1.3

    struct Spacing { let height, width, outline: Float }
    /// The rule saved layouts were made with. Saved ledgers are still validated with it.
    static let legacySpacing = Spacing(height: 79, width: 80, outline: 66)
    /// New placements leave room for the larger keepsakes (the widest fish is about
    /// 44 wide and the tallest keepsake 50 tall before scaling).
    static let spacing = Spacing(height: 79 + 50 * (keepsakeScale - 1), width: 80 + 44 * (keepsakeScale - 1),
                                 outline: 66 + 44 * (keepsakeScale - 1))

    // Positions are the centers of the hanging bodies, not the string tips:
    // the hook hangs 20 below the anchor and the body center 27 (scaled) below it.
    private static func center(_ id: Int, angle: Float) -> SIMD3<Float> {
        let p = anchors[id]
        let r = hypot(p.x, p.y) + p.w
        let a = atan2(p.x, -p.y) + angle
        return SIMD3(r * sin(a), -r * cos(a), p.z - 20 - 27 * keepsakeScale)
    }

    private static func center(_ id: Int, facing face: Int) -> SIMD3<Float> {
        center(id, angle: angle(face))
    }

    private static func project(_ p: SIMD3<Float>) -> SIMD2<Float> {
        SIMD2(341 + p.x, 512 + (p.z - 510) * 0.98953 + p.y * 0.14433)
    }

    static func point(_ id: Int) -> CGPoint { point(id, angle: angle(face(id))) }

    /// Normalized canvas position (bottom-left origin) at a turntable angle.
    static func point(_ id: Int, angle: Float) -> CGPoint {
        let xy = project(center(id, angle: angle))
        return CGPoint(x: CGFloat(xy.x / 682), y: CGFloat(xy.y / 1024))
    }

    /// Whether a site faces the viewer squarely enough to aim at (within about 72°).
    static func isFacing(_ id: Int, angle: Float) -> Bool {
        let p = anchors[id]
        return cos(atan2(p.x, -p.y) + angle) > 0.3
    }

    static func conflicts(_ a: Int, _ b: Int, legacy: Bool = false) -> Bool {
        let rule = legacy ? legacySpacing : spacing
        // Allow for the widest fish, its thread and the small tap swing.
        let delta = center(a, facing: 0) - center(b, facing: 0)
        if abs(delta.z) < rule.height && hypot(delta.x, delta.y) < rule.width { return true }
        // Also keep the silhouettes apart where both face the viewer.
        return faces.indices.contains { view in
            let p = center(a, facing: view), q = center(b, facing: view)
            let d = project(p) - project(q)
            return p.y < 0 && q.y < 0 && hypot(d.x, d.y) < rule.outline
        }
    }

    // Travel in cylindrical coordinates, including across the back seam.
    static func carry(from p: SIMD4<Float>, to q: SIMD4<Float>, progress t: Float) -> SIMD4<Float> {
        let a = atan2(p.x, -p.y)
        let delta = atan2(q.x, -q.y) - a
        let theta = a + t * atan2(sin(delta), cos(delta))
        let lift = 4 * t * (1 - t)
        let clearance = p.w * (1 - t) + q.w * t
        let radius = min(306 - clearance, hypot(p.x, p.y) * (1 - t) + hypot(q.x, q.y) * t + 66 * lift)
        return SIMD4(radius * sin(theta), -radius * cos(theta),
                     p.z * (1 - t) + q.z * t + 21 * lift, clearance)
    }
}
