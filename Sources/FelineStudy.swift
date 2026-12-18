import Foundation
import Metal
import simd

/// Phase-one rig, in Blender units. Forward = -X, hinge axis = +Y, up = +Z.
/// The app owns the topology, local limits and motion; Blender imports this clip.
enum FelineStudy {
    typealias V = SIMD3<Float>
    static let rad = Float.pi / 180
    static let ribs = V(0.68, 0.50, 0.55)
    static let skull = V(0.56, 0.69, 0.49)
    static let rail: ClosedRange<Float> = 0.04...0.12
    static let lateral: Float = 0.415
    struct Box: Codable {
        let id: Int
        let part: String
        var angle: Float
        var center: V
        let size: V
    }
    struct Stage: Codable {
        var center: SIMD2<Float>
        let top: Float
        var profile, rings: [[Float]]
        var boxes: [Box]
        var yaw: Float?

        // Place the study, never the presents. The rigid inverse mapping is
        // world = Rz(-yaw) * (study - center) + (0,0,top).
        mutating func inBodyAxes() throws -> V {
            guard let i = boxes.firstIndex(where: { $0.id == 26 && $0.part == "bow" })
            else { throw StudyError.invalidPose(0, "missing gift 26") }
            let gift = boxes[i].center
            center = SIMD2(1.29, 0.695)
            let turn = atan2(Float(-0.55), -0.835) - atan2(gift.y,gift.x)
            yaw = turn
            for j in boxes.indices {
                let c = boxes[j].center
                boxes[j].center = V(center.x+cos(turn)*c.x-sin(turn)*c.y,
                                    center.y+sin(turn)*c.x+cos(turn)*c.y,c.z-top)
                boxes[j].angle += turn
            }
            for j in profile.indices { profile[j][1] -= top }
            for j in rings.indices { rings[j][1] -= top }
            return boxes[i].center + V(0,0,boxes[i].size.z/2)
        }
    }

    struct Bone: Encodable {
        let name: String
        let parent: Int
        let length, radius, lower, upper: Float
        let vector: V
    }
    struct Volume: Encodable {
        let name: String
        let center, radii: V
    }
    struct Sample: Encodable {
        let angles: [Float]        // signed parent-relative angles, degrees
        let planes: [SIMD2<Float>] // bank and yaw of each hinge plane
        let offsets: [V]          // mounts relative to parent HEAD, in parent axes
        let points: [[V]]         // evaluated Metal endpoints
        let volumes: [Volume]
        let declined: Bool
    }
    struct Clip: Encodable {
        let fps = 120
        let stage: Stage
        let rest: Sample
        let bones: [Bone]
        let frames: [Sample]
        let slide = [rail.lowerBound, rail.upperBound]
        let ribRadii = ribs
    }
    struct Link {
        let head, tail: V
        let pitch: Float
        let plane: SIMD2<Float>
    }
    struct Pose {
        var bones: [Bone] = []
        var links: [Link] = []
        var angles: [Float] = []
        var offsets: [V] = []
        var volumes: [Volume] = []
        var declined = false

        // Offsets are only used at anatomical branches. Every other joint is
        // the tail of the preceding rigid segment, including the glenoid.
        @discardableResult
        mutating func add(_ name: String, _ parent: Int, _ length: Float, _ radius: Float,
                          _ angle: Float, _ limit: ClosedRange<Float>, mount: V? = nil,
                          vector: V? = nil, plane: SIMD2<Float>? = nil) -> Int {
            let origin = parent < 0 ? Link(head: .zero, tail: .zero, pitch: 0, plane:.zero) : links[parent]
            let offset = mount ?? bones[parent].vector
            let axis = vector ?? V(-length,0,0)
            let local = min(limit.upperBound, max(limit.lowerBound, angle))
            let pitch = origin.pitch + local
            let axes = plane ?? origin.plane
            let head = origin.head + rotate(offset, origin.pitch, origin.plane)
            links.append(Link(head: head, tail: head + rotate(axis,pitch,axes), pitch: pitch, plane:axes))
            bones.append(Bone(name: name, parent: parent, length: length, radius: radius,
                              lower: limit.lowerBound, upper: limit.upperBound, vector: axis))
            angles.append(local)
            offsets.append(offset)
            return bones.count - 1
        }

        mutating func volume(_ name: String, _ center: V, _ radii: V) {
            volumes.append(Volume(name: name, center: center, radii: radii))
        }

        mutating func front(_ suffix: String, _ chest: Int, _ blade: Float, _ motion: Motion,
                            _ gift: V, rest: Bool) {
            let side: Float = suffix == ".L" ? -1 : 1
            let x = rail.upperBound - (rail.upperBound-rail.lowerBound)*blade
            let y = side*lateral
            let z = ribs.z * sqrt(1 - pow(x/ribs.x,2) - pow(y/ribs.y,2))
            let scap = add("Scapula"+suffix, chest, 0.53, 0.09, -55+26*blade, -58 ... -27,
                           mount: V(x,y,z))
            let joint = links[scap].tail
            let a: Float = 0.48, b: Float = 0.61
            let fold: ClosedRange<Float> = 34...140
            let active = side < 0 && !rest
            var goal = V(rest ? -0.46 : -0.35,y,0.205)
            if active {
                // Preserve a small flexion reserve. First clear the lip, then
                // descend on an arc; do not shorten the horizontal path early.
                let reserve = fold.lowerBound+2+28*(1-motion.dip)
                let limit = sqrt(a*a+b*b+2*a*b*cos(reserve*rad))
                let toward = SIMD2(gift.x-joint.x,gift.y-joint.y)
                let z = 0.205 + 0.164*motion.lift - 0.442*motion.dip
                let fall = joint.z-z
                let radius = sqrt(max(0,limit*limit-fall*fall))
                let tuck = V(-0.12-0.245*motion.lift,-0.21-0.20*motion.lift,z)
                let beyond = V(simd_normalize(toward)*radius,0)+V(joint.x,joint.y,z)
                goal = tuck+(beyond-tuck)*motion.reach
                declined = motion.dip > 0 && simd_distance(joint,gift) > a+b+0.45
            }
            let d = goal-joint
            let plane = SIMD2(atan2(d.y,-d.z)/rad, Float(0))
            let cosine = (simd_length_squared(d)-a*a-b*b)/(2*a*b)
            let elbow = acos(max(-1,min(1,cosine)))
            let humerus = atan2(-hypot(d.z,d.y),-d.x) - atan2(b*sin(elbow),a+b*cos(elbow))
            let upper = add("UpperArm"+suffix, scap, a, 0.14,
                            humerus/rad-links[scap].pitch, -100 ... -8, plane:plane)
            let lower = add("Forearm"+suffix, upper, b, 0.115, elbow/rad, fold)
            let distal = active ? motion.distal : V(0,-10.34,0)
            let wrist = add("Wrist"+suffix, lower, 0.085, 0.09,
                            distal.x-links[lower].pitch, -65...55,
                            plane:SIMD2(0,active ? 23*motion.reach-17*(1-motion.lift) : 0))
            let palm = add("Metacarpus"+suffix, wrist, 0.195, 0.105,
                           distal.y-distal.x, -35...18)
            let toe = add("Toe"+suffix, palm, 0.17, 0.09, distal.z-distal.y, -40...40)
            volume("Paw"+suffix, links[toe].head, V(0.23,0.23,0.17))
        }

        mutating func hind(_ suffix: String, _ pelvis: Int) {
            let y: Float = suffix == ".L" ? -0.39 : 0.39
            let hip = add("Hip"+suffix, pelvis, 0.51, 0.16, -39, -65 ... -20,
                          mount: V(-bones[pelvis].length,y,0))
            let knee = add("Knee"+suffix, hip, 0.50, 0.115, -122, -140 ... -40)
            let hock = add("Hock"+suffix, knee, 0.075, 0.085, 130, 65...145)
            let pad: Float = 0.15, metatarsal: Float = 0.26
            let slope = (pad-links[hock].tail.z)/metatarsal
            let pitch = asin(min(1,max(-1,slope)))/rad
            let foot = add("Foot"+suffix, hock, metatarsal, 0.08, pitch-links[hock].pitch, 0...40)
            let toe = add("HindToe"+suffix, foot, 0.17, 0.08, -pitch, -25...35)
            volume("Foot"+suffix, links[toe].head, V(0.19,0.15,pad))
        }
    }

    static func rotate(_ p: V, _ degrees: Float, _ plane: SIMD2<Float>) -> V {
        let t = degrees*rad
        let x = cos(t)*p.x+sin(t)*p.z, z = cos(t)*p.z-sin(t)*p.x
        let b = plane.x*rad, a = plane.y*rad
        let y = cos(b)*p.y-sin(b)*z
        return V(cos(a)*x-sin(a)*y,sin(a)*x+cos(a)*y,sin(b)*p.y+cos(b)*z)
    }

    struct Motion {
        let frame: Float
        func step(_ start: Float, _ end: Float) -> Float {
            let t = min(1,max(0,(frame-start)/(end-start)))
            return t*t*t*(10+t*(-15+6*t))
        }
        func span(_ a: Float, _ b: Float, _ c: Float, _ d: Float) -> Float {
            step(a,b)-step(c,d)
        }
        var lift: Float { span(31,51,145,165) }
        var reach: Float { span(47,76,124,150) }
        var dip: Float { span(74,99,105,129) }
        var distal: V {
            let wrist = -18*span(36,49,50,70) - 55*span(73,96,104,125) - 24*span(127,142,143,159)
            let palm = -10.34 - 17*span(39,51,53,72) - 55*span(76,98,106,128) - 22*span(131,145,146,161)
            let toe = -33*span(41,54,56,74) - 76*span(79,101,108,131) - 38*span(134,148,149,164)
            return V(wrist,palm,toe)
        }
    }

    static func pose(frame: Float, gift: V, rest: Bool = false) -> Pose {
        let m = Motion(frame:frame)
        let shift = m.span(8,31,162,177)
        let load = m.span(38,88,111,157)
        let slide = m.span(45,78,123,151)
        let look = m.span(5,38,150,176)
        var p = Pose()
        let root = p.add("Root",-1,0.05,0,0,0...0,mount: V(1.40,0,0.725))
        let pelvis = p.add("Pelvis",root,0.24,0.13,0,0...0)
        let lumbar = p.add("Spine_01",pelvis,0.49,0.14,31-14*load,12...36,plane:SIMD2(0,-4*shift))
        let thoracic = p.add("Spine_02",lumbar,0.49,0.14,
                             -20-2*load-p.links[lumbar].pitch,-55 ... -20,plane:SIMD2(0,-6*shift))
        let chest = p.add("Chest",thoracic,0.56,0.15,-p.links[thoracic].pitch,0...28,plane:SIMD2(-5.5*shift,0))
        let neck = p.add("Neck",chest,0.45,0.19,-8+47*look,-15...50,plane:.zero)
        let head = p.add("Head",neck,0.40,0.15,-p.links[neck].pitch-18*look,-65...15)
        // The neck attaches at the occiput, never at the skull centroid.
        let face = (p.links[head].head+p.links[head].tail)*0.5
        p.volume("Head",face,skull)
        p.volume("Chest",p.links[chest].head,ribs)
        p.volume("Belly",V(0.50,0,0.67),V(1.04,0.80,0.67))
        p.volume("Rump",V(0.97,0,0.60),V(0.57,0.67,0.60))
        for s in [".L",".R"] {
            let sign: Float = s == ".L" ? -1 : 1
            p.volume("Ear"+s,face+rotate(V(0.04,sign*0.44,0.44),p.links[head].pitch,.zero),V(0.15,0.19,0.29))
            p.front(s,chest,s == ".L" ? slide : 0.15*load,m,gift,rest:rest)
            p.hind(s,pelvis)
        }
        // Fixed tail curl for the silhouette study. Its segment frames use
        // a transverse component, unlike the sagittal limb hinges.
        var parent = pelvis
        for i in 1...8 {
            let t = Float(i)/8
            let end = V(1.35+0.32*sin(t*Float.pi)-0.86*t*t,-1.06*t,0.725-0.39*t)
            let delta = end-(i == 1 ? p.links[parent].head : p.links[parent].tail)
            parent = p.add("Tail_0\(i)",parent,simd_length(delta),0.22+0.06*t,0,0...0,
                           mount:i == 1 ? .zero : nil,vector:delta)
        }
        return p
    }

    enum StudyError: Error { case metalUnavailable, invalidPose(Int, String) }

    static func export(to folder: URL) throws {
        var stage = try JSONDecoder().decode(Stage.self,from:Data(contentsOf:folder.appending(path:"world.json")))
        let gift = try stage.inBodyAxes()
        let bind = pose(frame:1,gift:gift,rest:true)
        let poses = (0...720).map { pose(frame:1+Float($0)/4,gift:gift) }
        let bones = poses[0].bones
        let source = try String(contentsOf: Bundle.main.url(forResource:"FelineStudy",withExtension:"metal")
                                ?? Bundle.main.bundleURL.appending(path:"FelineStudy.metal"), encoding:.utf8)
        guard let device = MTLCreateSystemDefaultDevice(),
              let queue = device.makeCommandQueue(), let cmd = queue.makeCommandBuffer(),
              let function = try device.makeLibrary(source:source,options:nil).makeFunction(name:"catSkeleton"),
              let encoder = cmd.makeComputeCommandEncoder() else { throw StudyError.metalUnavailable }
        let pipeline = try device.makeComputePipelineState(function:function)
        typealias Row = SIMD4<Float>
        var count = UInt32(bones.count)
        let spec = bones.flatMap { [Row($0.vector,Float($0.parent)),Row($0.lower,$0.upper,0,0)] }
        let inputs = poses.flatMap { p in bones.indices.flatMap { i in
            [Row(p.offsets[i],p.angles[i]),Row(p.links[i].plane.x,p.links[i].plane.y,0,0)]
        } }
        let bytes = MemoryLayout<Row>.stride
        guard let buffer = device.makeBuffer(bytes:inputs,length:inputs.count*bytes,options:.storageModeShared),
              let result = device.makeBuffer(length:inputs.count*bytes,options:.storageModeShared)
        else { throw StudyError.metalUnavailable }
        encoder.setComputePipelineState(pipeline)
        encoder.setBytes(spec,length:spec.count*bytes,index:0)
        encoder.setBytes(&count,length:MemoryLayout<UInt32>.size,index:1)
        encoder.setBuffer(buffer,offset:0,index:2)
        encoder.setBuffer(result,offset:0,index:3)
        encoder.dispatchThreads(MTLSize(width:poses.count,height:1,depth:1),
                                threadsPerThreadgroup:MTLSize(width:pipeline.threadExecutionWidth,height:1,depth:1))
        encoder.endEncoding()
        cmd.commit()
        cmd.waitUntilCompleted()
        if let error = cmd.error { throw error }
        var frames: [Sample] = []
        let rows = result.contents().bindMemory(to:Row.self,capacity:inputs.count)
        for (f,p) in poses.enumerated() {
            var points: [[V]] = []
            for i in bones.indices {
                let n = 2*(f*bones.count+i)
                let a = rows[n], b = rows[n+1]
                let x = V(a.x,a.y,a.z), y = V(b.x,b.y,b.z)
                guard simd_distance(x,p.links[i].head)<0.00001, simd_distance(y,p.links[i].tail)<0.00001
                else { throw StudyError.invalidPose(f+1,bones[i].name) }
                points.append([x,y])
            }
            frames.append(Sample(angles:p.angles,planes:p.links.map(\.plane),offsets:p.offsets,points:points,
                                 volumes:p.volumes,declined:p.declined))
        }
        let rest = Sample(angles:bind.angles,planes:bind.links.map(\.plane),offsets:bind.offsets,
                          points:bind.links.map { [$0.head,$0.tail] },volumes:bind.volumes,declined:false)
        let data = try JSONEncoder().encode(Clip(stage:stage,rest:rest,bones:bones,frames:frames))
        try data.write(to:folder.appending(path:"runtime.json"),options:.atomic)
        print("Swift / \(device.name): \(bones.count) bones, \(frames.count) frames")
    }
}
