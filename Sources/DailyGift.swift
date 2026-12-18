import Foundation

/// Each tray slot owns a distinct design for the lifetime of the collection.
struct DailyGift {
    enum State: Equatable, Codable {
        case unopened, undecided, stored, hung(Int)

        fileprivate var site: Int? {
            if case let .hung(site) = self { return site }
            return nil
        }
    }

    private struct Undo: Codable {
        let item: Int
        let previous: State
    }

    private struct Record: Codable {
        var version: Int
        let zone: TimeZone
        let start: Date
        var highWater: Int?  // Only version 1 used a daily unlock schedule.
        var designs: [Int]?
        var items: [State] = []
        var undo: Undo?

        // Saved layouts are checked with the spacing they were made with.
        func isFree(_ site: Int, excluding item: Int, legacy: Bool = false) -> Bool {
            let valid = BranchSites.anchors.indices
            guard valid.contains(site) else { return false }
            for other in items.indices where other != item {
                guard let occupied = items[other].site else { continue }
                guard valid.contains(occupied), !BranchSites.conflicts(site, occupied, legacy: legacy) else { return false }
            }
            return true
        }

        func validate() throws {
            switch version {
            case 1:
                guard let highWater, (0...3).contains(highWater), items.count == 3,
                      items.dropFirst(highWater + 1).allSatisfy({ $0 == .unopened })
                else { throw CocoaError(.fileReadCorruptFile) }
            case 2:
                guard let designs, designs.count == GiftCatalog.countPerPerson,
                      Set(designs).count == designs.count, designs.allSatisfy(GiftCatalog.names.indices.contains),
                      items.count == designs.count, !items.contains(.unopened)
                else { throw CocoaError(.fileReadCorruptFile) }
            default:
                throw CocoaError(.fileReadCorruptFile)
            }

            for item in items.indices {
                if let site = items[item].site, !isFree(site, excluding: item, legacy: true) {
                    throw CocoaError(.fileReadCorruptFile)
                }
            }

            if let undo {
                guard items.indices.contains(undo.item) else { throw CocoaError(.fileReadCorruptFile) }
                let current = items[undo.item]
                guard current != undo.previous, undo.previous != .unopened,
                      current.site != nil || (current == .stored && undo.previous.site != nil)
                else { throw CocoaError(.fileReadCorruptFile) }
                if let site = undo.previous.site, !isFree(site, excluding: undo.item, legacy: true) {
                    throw CocoaError(.fileReadCorruptFile)
                }
            }
        }

        func save(to file: URL) throws {
            try JSONEncoder().encode(self).write(to: file, options: .atomic)
        }
    }

    private let file: URL
    private var record: Record
    let receivedNewGifts: Bool

    init(file: URL, now: Date, zone: TimeZone = .current) throws {
        self.file = file
        do {
            record = try JSONDecoder().decode(Record.self, from: Data(contentsOf: file))
            try record.validate()
            if record.version == 2 {
                receivedNewGifts = false
                return
            }
        } catch CocoaError.fileReadNoSuchFile {
            record = Record(version: 2, zone: zone, start: now)
        }

        // Preserve all three legacy identities (and their indices for Undo).
        let inherited = Array(record.items.indices)
        let pool = GiftCatalog.names.indices.filter { !inherited.contains($0) }
        record.designs = inherited + pool.shuffled().prefix(GiftCatalog.countPerPerson - inherited.count)
        record.items = record.items.map { $0 == .unopened ? .stored : $0 }
        record.items += Array(repeating: .stored, count: GiftCatalog.countPerPerson - inherited.count)
        record.version = 2
        record.highWater = nil
        try record.validate()
        try record.save(to: file)
        receivedNewGifts = true
    }

    var available: Range<Int> { record.items.indices }
    var slots: [Int?] { record.items.map(\.site) }
    var designs: [Int] { record.designs! } // Required by version 2 validation.
    var canUndo: Bool { record.undo != nil }
    var undoItem: Int? { record.undo?.item }

    func state(of item: Int) -> State { record.items[item] }

    mutating func store(_ item: Int) throws {
        guard available.contains(item) else { return }
        let previous = state(of: item)
        guard previous == .undecided || previous.site != nil else { return }
        try commit {
            if previous.site != nil { $0.undo = Undo(item: item, previous: previous) }
            $0.items[item] = .stored
        }
    }

    func canHang(_ item: Int, at site: Int) -> Bool {
        guard available.contains(item) else { return false }
        let current = state(of: item)
        return current != .unopened && current.site != site && record.isFree(site, excluding: item)
    }

    mutating func hang(_ item: Int, at site: Int) throws {
        guard canHang(item, at: site) else { return }
        try commit {
            $0.undo = Undo(item: item, previous: $0.items[item])
            $0.items[item] = .hung(site)
        }
    }

    mutating func undo() throws {
        guard let undo = record.undo else { return }
        try commit {
            $0.items[undo.item] = undo.previous
            $0.undo = nil
        }
    }

    private mutating func commit(_ update: (inout Record) -> Void) throws {
        var next = record
        update(&next)
        try next.save(to: file)
        record = next
    }
}
