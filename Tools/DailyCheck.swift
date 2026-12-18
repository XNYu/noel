import Foundation
import Darwin

@main
struct DailyCheck {
    static func main() throws {
        let files = FileManager.default
        let root = URL(fileURLWithPath: CommandLine.arguments[0]).deletingLastPathComponent()
            .appendingPathComponent("DailyCheck-\(UUID().uuidString)", isDirectory: true)
        try files.createDirectory(at: root, withIntermediateDirectories: false)
        defer { try? files.removeItem(at: root) }

        let la = TimeZone(identifier: "America/Los_Angeles")!
        let tokyo = TimeZone(identifier: "Asia/Tokyo")!
        let iso = ISO8601DateFormatter()
        let now = Date()
        let file = root.appendingPathComponent("daily.json")
        var book = try DailyGift(file: file, now: now)
        func checkGrant(_ gift: DailyGift) {
            precondition(gift.available.count == 15 && Set(gift.designs).count == 15)
            precondition(gift.available.allSatisfy { gift.state(of: $0) == .stored })
        }
        checkGrant(book)
        precondition(book.receivedNewGifts)
        var draws = Set([Set(book.designs)])
        for i in 0..<12 {
            let other = try DailyGift(file: root.appendingPathComponent("person-\(i).json"), now: now)
            checkGrant(other)
            draws.insert(Set(other.designs))
        }
        precondition(draws.count > 1)
        let original = book.designs
        try book.hang(14, at: 0)
        try book.hang(13, at: 1)
        precondition(!book.canHang(12, at: 1) && !book.canHang(12, at: 5))
        precondition(!book.canHang(14, at: -1) && !book.canHang(15, at: 0))
        try book.store(14)
        book = try DailyGift(file: file, now: now.addingTimeInterval(-86_400), zone: la)
        precondition(!book.receivedNewGifts && book.designs == original)
        try book.undo()
        precondition(book.slots[14] == 0 && book.slots[13] == 1 && !book.canUndo)

        // A failed write cannot change the active record.
        let backup = root.appendingPathExtension("backup")
        try files.moveItem(at: root, to: backup)
        do { try book.store(14); fatalError("Unexpected save") }
        catch { precondition(book.slots[14] == 0) }
        try files.moveItem(at: backup, to: root)

        let old = root.appendingPathComponent("v1.json")
        let oldBytes = Data(#"{"version":1,"start":0,"zone":{"identifier":"GMT"},"highWater":1,"items":[{"hung":{"_0":3}},{"undecided":{}},{"unopened":{}}],"undo":{"item":0,"previous":{"stored":{}}}}"#.utf8)
        try oldBytes.write(to: old)
        let migrated = try DailyStore.open(file: old, now: now)
        precondition(migrated.recovery == nil)
        var upgraded = migrated.gift
        precondition(upgraded.receivedNewGifts && upgraded.designs.prefix(3) == [0,1,2])
        precondition(upgraded.available.count == 15 && Set(upgraded.designs).count == 15)
        precondition(upgraded.slots[0] == 3 && upgraded.state(of: 2) == .stored)
        try upgraded.undo()
        precondition(upgraded.state(of: 0) == .stored)
        let reopened = try DailyGift(file: old, now: now)
        precondition(!reopened.receivedNewGifts && reopened.designs == upgraded.designs)

        let fullFile = root.appendingPathComponent("full-tree.json")
        var full = try DailyGift(file: fullFile, now: now)
        let sites = [0, 1, 2, 3, 4, 6, 11, 12, 14, 16, 17, 26, 27, 28, 29]
        for (slot, site) in sites.enumerated() { try full.hang(slot, at: site) }
        let loaded = try DailyGift(file: fullFile, now: now)
        precondition(loaded.slots.compactMap { $0 } == sites && loaded.designs == full.designs)

        let good = try Data(contentsOf: file)
        let object = try JSONSerialization.jsonObject(with: good) as! [String: Any]
        var duplicate = object, crowded = object, badUndo = object
        duplicate["designs"] = Array(repeating: 0, count: 15)
        var items = object["items"] as! [Any]
        items[0] = items[14]
        crowded["items"] = items
        badUndo["undo"] = ["item": 13, "previous": ["hung": ["_0": 0]]]
        for invalid in [duplicate, crowded, badUndo] {
            let data = try JSONSerialization.data(withJSONObject: invalid)
            try data.write(to: file)
            do { _ = try DailyGift(file: file, now: now); fatalError("Invalid record accepted") }
            catch { precondition(DailyStore.isCorruption(error)) }
            let untouched = try Data(contentsOf: file)
            precondition(untouched == data)
        }
        print("15 unique gifts per person, persistence, version 1 migration, conflict checks and undo passed")
        try storeChecks(root: root, la: la, tokyo: tokyo, iso: iso)
    }

    static func storeChecks(root: URL, la: TimeZone, tokyo: TimeZone, iso: ISO8601DateFormatter) throws {
        let files = FileManager.default
        let store = root.appendingPathComponent("store", isDirectory: true)
        try files.createDirectory(at: store, withIntermediateDirectories: false)
        let dayOne = iso.date(from: "2026-12-14T03:00:00Z")!   // 12:00 in Tokyo, 19:00 previous day in LA
        let dayTwo = iso.date(from: "2026-12-15T03:00:00Z")!
        let dayThree = iso.date(from: "2026-12-16T03:00:00Z")!
        let migrateNow = dayOne

        // Default location: ~/Library/Application Support/Noël/daily.json
        precondition(DailyStore.defaultDirectory.lastPathComponent == "Noël")
        precondition(DailyStore.defaultFile.lastPathComponent == "daily.json")
        precondition(DailyStore.defaultFile.deletingLastPathComponent().lastPathComponent == "Noël")
        precondition(DailyStore.defaultFile.path.hasSuffix("/Library/Application Support/Noël/daily.json"))
        precondition(DailyStore.legacyFile.lastPathComponent == ".noel-daily.json")

        // Only decode/validation failures count as corruption, never I/O or permission errors.
        do {
            _ = try JSONDecoder().decode([Int].self, from: Data("not-json".utf8))
            fatalError("Malformed JSON decoded")
        } catch {
            precondition(DailyStore.isCorruption(error))
        }
        precondition(!DailyStore.isCorruption(CocoaError(.fileReadNoPermission)))
        precondition(!DailyStore.isCorruption(CocoaError(.fileReadUnknown)))
        precondition(!DailyStore.isCorruption(CocoaError(.fileWriteNoPermission)))

        // 1. Legacy migration: prepare creates the folder, copies the ledger,
        // verifies it, and only then removes the legacy file.
        let legacy = store.appendingPathComponent(".noel-daily.json")
        var legacyGift = try DailyGift(file: legacy, now: migrateNow, zone: tokyo)
        try legacyGift.hang(0, at: 3)
        let legacyBytes = try Data(contentsOf: legacy)
        let migratedFile = store.appendingPathComponent("migrated", isDirectory: true)
            .appendingPathComponent("daily.json")
        let prepared = try DailyStore.prepare(file: migratedFile, legacy: legacy)
        precondition(prepared == migratedFile)
        precondition(files.fileExists(atPath: migratedFile.path))
        precondition(!files.fileExists(atPath: legacy.path))
        let migratedBytes = try Data(contentsOf: migratedFile)
        precondition(migratedBytes == legacyBytes)
        let migrated = try DailyStore.open(file: migratedFile, now: migrateNow)
        precondition(migrated.recovery == nil && migrated.gift.slots[0] == 3 && migrated.gift.designs == legacyGift.designs)
        let reprepared = try DailyStore.prepare(file: migratedFile, legacy: legacy)
        precondition(reprepared == migratedFile)
        let stillMigrated = try Data(contentsOf: migratedFile)
        precondition(stillMigrated == legacyBytes)

        // A corrupt legacy ledger is copied intact; recovery then preserves
        // those original bytes as a timestamped .corrupt backup.
        let corruptLegacy = store.appendingPathComponent("corrupt-legacy.json")
        let corruptLegacyBytes = Data("legacy broken".utf8)
        try corruptLegacyBytes.write(to: corruptLegacy)
        let corruptMigrated = store.appendingPathComponent("corrupt-migrated", isDirectory: true)
            .appendingPathComponent("daily.json")
        _ = try DailyStore.prepare(file: corruptMigrated, legacy: corruptLegacy)
        precondition(!files.fileExists(atPath: corruptLegacy.path))
        let corruptMigratedBytes = try Data(contentsOf: corruptMigrated)
        precondition(corruptMigratedBytes == corruptLegacyBytes)
        let expectedLegacyCorrupt = DailyStore.backupURL(for: corruptMigrated, kind: .corrupt,
                                                         stamp: migrateNow, zone: tokyo)
        let legacyRecovered = try DailyStore.open(file: corruptMigrated, now: migrateNow, zone: tokyo)
        precondition(legacyRecovered.recovery?.backup == expectedLegacyCorrupt)
        let legacyCorruptBackup = try Data(contentsOf: expectedLegacyCorrupt)
        precondition(legacyCorruptBackup == corruptLegacyBytes)
        precondition(legacyRecovered.gift.receivedNewGifts && legacyRecovered.gift.available.count == 15)

        // An existing new ledger wins; a waiting legacy file is left untouched.
        let waitingLegacy = store.appendingPathComponent("waiting-legacy.json")
        let waitingBytes = Data("legacy-in-waiting".utf8)
        try waitingBytes.write(to: waitingLegacy)
        let skipped = try DailyStore.migrateLegacy(from: waitingLegacy, to: migratedFile)
        precondition(!skipped)
        let notOverwritten = try Data(contentsOf: migratedFile)
        precondition(notOverwritten == legacyBytes)
        let waitingAfter = try Data(contentsOf: waitingLegacy)
        precondition(waitingAfter == waitingBytes)

        // A failed migration keeps the legacy bytes. Pointing the destination
        // folder path at a regular file fails even when run as root.
        let blocked = store.appendingPathComponent("blocked", isDirectory: true)
        try Data("not a folder".utf8).write(to: blocked)
        let blockedFile = blocked.appendingPathComponent("daily.json")
        let safeLegacy = store.appendingPathComponent("safe-legacy.json")
        let safeBytes = Data("legacy payload".utf8)
        try safeBytes.write(to: safeLegacy)
        do {
            _ = try DailyStore.prepare(file: blockedFile, legacy: safeLegacy)
            fatalError("Migration unexpectedly succeeded")
        } catch {}
        let safeAfter = try Data(contentsOf: safeLegacy)
        precondition(safeAfter == safeBytes)
        precondition(!files.fileExists(atPath: blockedFile.path))

        if geteuid() != 0 {
            // A copy into a read-only folder fails after folder creation; the
            // legacy file must remain intact.
            let lockedDir = store.appendingPathComponent("locked-migration", isDirectory: true)
            try files.createDirectory(at: lockedDir, withIntermediateDirectories: false)
            let lockedFile = lockedDir.appendingPathComponent("daily.json")
            let lockedLegacy = store.appendingPathComponent("locked-legacy.json")
            try safeBytes.write(to: lockedLegacy)
            try files.setAttributes([.posixPermissions: 0o500], ofItemAtPath: lockedDir.path)
            defer { try? files.setAttributes([.posixPermissions: 0o700], ofItemAtPath: lockedDir.path) }
            do {
                _ = try DailyStore.migrateLegacy(from: lockedLegacy, to: lockedFile)
                fatalError("Migration unexpectedly wrote into a read-only folder")
            } catch {}
            let lockedLegacyAfter = try Data(contentsOf: lockedLegacy)
            precondition(lockedLegacyAfter == safeBytes)
            precondition(!files.fileExists(atPath: lockedFile.path))
        }

        // 2. Corrupt ledger: preserve the original bytes, then start fresh.
        let recoveryDir = store.appendingPathComponent("recovery", isDirectory: true)
        try files.createDirectory(at: recoveryDir, withIntermediateDirectories: false)
        let corruptFile = recoveryDir.appendingPathComponent("daily.json")
        let corruptNow = dayTwo
        let badBytes = Data("{\"version\":1,\"items\":".utf8)
        try badBytes.write(to: corruptFile)
        let expectedCorrupt = DailyStore.backupURL(for: corruptFile, kind: .corrupt,
                                                   stamp: corruptNow, zone: tokyo)
        let recovered = try DailyStore.open(file: corruptFile, now: corruptNow, zone: tokyo)
        precondition(recovered.recovery?.backup == expectedCorrupt)
        precondition(recovered.recovery.map { !$0.reason.isEmpty } == true)
        let corruptBackup = try Data(contentsOf: expectedCorrupt)
        precondition(corruptBackup == badBytes)
        precondition(recovered.gift.receivedNewGifts && recovered.gift.available.count == 15)

        // A second corruption in the same second never overwrites the first backup.
        let secondBad = Data("still not json".utf8)
        try secondBad.write(to: corruptFile)
        let expectedSecond = DailyStore.backupURL(for: corruptFile, kind: .corrupt,
                                                  stamp: corruptNow, zone: tokyo)
        precondition(expectedSecond != expectedCorrupt)
        let recoveredAgain = try DailyStore.open(file: corruptFile, now: corruptNow, zone: tokyo)
        precondition(recoveredAgain.recovery?.backup == expectedSecond)
        let firstStill = try Data(contentsOf: expectedCorrupt)
        let secondBytes = try Data(contentsOf: expectedSecond)
        precondition(firstStill == badBytes && secondBytes == secondBad)
        precondition(recoveredAgain.gift.receivedNewGifts && recoveredAgain.gift.slots.allSatisfy { $0 == nil })

        // Valid JSON that fails record validation is corruption too.
        let invalidDir = store.appendingPathComponent("invalid", isDirectory: true)
        try files.createDirectory(at: invalidDir, withIntermediateDirectories: false)
        let invalidFile = invalidDir.appendingPathComponent("daily.json")
        _ = try DailyGift(file: invalidFile, now: corruptNow, zone: tokyo)
        let validData = try Data(contentsOf: invalidFile)
        var object = try JSONSerialization.jsonObject(with: validData) as! [String: Any]
        object["version"] = 99
        let invalidBytes = try JSONSerialization.data(withJSONObject: object)
        try invalidBytes.write(to: invalidFile)
        let expectedInvalid = DailyStore.backupURL(for: invalidFile, kind: .corrupt,
                                                   stamp: corruptNow, zone: tokyo)
        let invalidOpened = try DailyStore.open(file: invalidFile, now: corruptNow, zone: tokyo)
        precondition(invalidOpened.recovery?.backup == expectedInvalid)
        let invalidBackup = try Data(contentsOf: expectedInvalid)
        precondition(invalidBackup == invalidBytes)
        precondition(invalidOpened.gift.receivedNewGifts && invalidOpened.gift.available.count == 15)

        // 3. Permission/IO failures are surfaced, never swallowed as corruption.
        let ioDir = store.appendingPathComponent("io", isDirectory: true)
        try files.createDirectory(at: ioDir, withIntermediateDirectories: false)
        let folderAtPath = ioDir.appendingPathComponent("folder-not-file")
        try files.createDirectory(at: folderAtPath, withIntermediateDirectories: false)
        do {
            _ = try DailyStore.open(file: folderAtPath, now: corruptNow, zone: tokyo)
            fatalError("A folder was accepted as a ledger")
        } catch {
            precondition(!DailyStore.isCorruption(error))
        }
        let ioEntries = try files.contentsOfDirectory(atPath: ioDir.path)
        precondition(ioEntries == ["folder-not-file"])

        // A missing parent folder fails on the first save; no corrupt backup is made.
        let missingFile = ioDir.appendingPathComponent("missing-folder/daily.json")
        do {
            _ = try DailyStore.open(file: missingFile, now: corruptNow, zone: tokyo)
            fatalError("Ledger saved without a parent folder")
        } catch {
            precondition(!DailyStore.isCorruption(error))
        }
        precondition(!files.fileExists(atPath: missingFile.path))
        let afterMissing = try files.contentsOfDirectory(atPath: ioDir.path)
        precondition(afterMissing == ["folder-not-file"])

        if geteuid() != 0 {
            // An unreadable ledger is a permission error, not corruption.
            let unreadableDir = store.appendingPathComponent("unreadable", isDirectory: true)
            try files.createDirectory(at: unreadableDir, withIntermediateDirectories: false)
            let unreadableFile = unreadableDir.appendingPathComponent("daily.json")
            try Data("saved progress".utf8).write(to: unreadableFile)
            try files.setAttributes([.posixPermissions: 0o000], ofItemAtPath: unreadableFile.path)
            defer { try? files.setAttributes([.posixPermissions: 0o600], ofItemAtPath: unreadableFile.path) }
            do {
                _ = try DailyStore.open(file: unreadableFile, now: corruptNow, zone: tokyo)
                fatalError("Unreadable ledger was treated as corrupt")
            } catch {
                precondition(!DailyStore.isCorruption(error))
            }
            let unreadableEntries = try files.contentsOfDirectory(atPath: unreadableDir.path)
            precondition(unreadableEntries == ["daily.json"])

            // If the backup cannot be written, recovery must fail and keep the
            // original file untouched.
            let lockedRecovery = store.appendingPathComponent("locked-recovery", isDirectory: true)
            try files.createDirectory(at: lockedRecovery, withIntermediateDirectories: false)
            let lockedCorrupt = lockedRecovery.appendingPathComponent("daily.json")
            try badBytes.write(to: lockedCorrupt)
            try files.setAttributes([.posixPermissions: 0o500], ofItemAtPath: lockedRecovery.path)
            defer { try? files.setAttributes([.posixPermissions: 0o700], ofItemAtPath: lockedRecovery.path) }
            do {
                _ = try DailyStore.open(file: lockedCorrupt, now: corruptNow, zone: tokyo)
                fatalError("Corrupt ledger recovered without a writable backup")
            } catch {
                precondition(!DailyStore.isCorruption(error))
            }
            let stillCorrupt = try Data(contentsOf: lockedCorrupt)
            precondition(stillCorrupt == badBytes)
            let lockedEntries = try files.contentsOfDirectory(atPath: lockedRecovery.path)
            precondition(lockedEntries == ["daily.json"])
        }

        // 4. Reset: back up the current ledger to a timestamped .bak, then start
        // a fresh random collection.
        let resetDir = store.appendingPathComponent("reset", isDirectory: true)
        try files.createDirectory(at: resetDir, withIntermediateDirectories: false)
        let resetFile = resetDir.appendingPathComponent("daily.json")
        var before = try DailyGift(file: resetFile, now: dayOne, zone: la)
        precondition(before.receivedNewGifts)
        try before.store(0)
        before = try DailyGift(file: resetFile, now: dayTwo, zone: tokyo)
        precondition(!before.receivedNewGifts)
        try before.hang(1, at: 3)
        let beforeBytes = try Data(contentsOf: resetFile)
        let expectedBak = DailyStore.backupURL(for: resetFile, kind: .reset, stamp: dayThree, zone: tokyo)
        let fresh = try DailyStore.reset(file: resetFile, now: dayThree, zone: tokyo)
        precondition(before.slots[1] == 3)
        let bakBytes = try Data(contentsOf: expectedBak)
        precondition(bakBytes == beforeBytes)
        let restoredBackup = try DailyGift(file: expectedBak, now: dayTwo, zone: la)
        precondition(restoredBackup.designs == before.designs && restoredBackup.slots == before.slots)
        precondition(fresh.receivedNewGifts && fresh.available.count == 15 && !fresh.canUndo)
        let preserved = try DailyGift(file: resetFile, now: dayThree, zone: la)
        precondition(!preserved.receivedNewGifts && preserved.designs == fresh.designs)

        // Reset without a zone argument starts from today's local date, even when
        // the old record pinned another zone.
        let localFile = resetDir.appendingPathComponent("local.json")
        _ = try DailyGift(file: localFile, now: dayThree, zone: tokyo)
        let expectedLocalBak = DailyStore.backupURL(for: localFile, kind: .reset,
                                                    stamp: dayThree, zone: .current)
        let localFresh = try DailyStore.reset(file: localFile, now: dayThree)
        precondition(files.fileExists(atPath: expectedLocalBak.path))
        precondition(localFresh.receivedNewGifts && localFresh.available.count == 15)

        // Reset of a missing ledger starts fresh without making a .bak file.
        let newFile = resetDir.appendingPathComponent("new.json")
        let newFresh = try DailyStore.reset(file: newFile, now: dayThree, zone: tokyo)
        precondition(newFresh.receivedNewGifts && newFresh.available.count == 15)
        let resetBackups = try files.contentsOfDirectory(atPath: resetDir.path).filter { $0.hasSuffix(".bak") }
        precondition(resetBackups.count == 2)
        precondition(resetBackups.contains { $0.hasPrefix("daily-") })
        precondition(resetBackups.contains { $0.hasPrefix("local-") })

        if geteuid() != 0 {
            // If the .bak cannot be written, reset must leave the ledger as it was.
            let resetLockedDir = store.appendingPathComponent("reset-locked", isDirectory: true)
            try files.createDirectory(at: resetLockedDir, withIntermediateDirectories: false)
            let lockedLedger = resetLockedDir.appendingPathComponent("daily.json")
            _ = try DailyGift(file: lockedLedger, now: dayOne, zone: tokyo)
            let lockedBytes = try Data(contentsOf: lockedLedger)
            try files.setAttributes([.posixPermissions: 0o500], ofItemAtPath: resetLockedDir.path)
            defer { try? files.setAttributes([.posixPermissions: 0o700], ofItemAtPath: resetLockedDir.path) }
            do {
                _ = try DailyStore.reset(file: lockedLedger, now: dayThree, zone: tokyo)
                fatalError("Reset unexpectedly succeeded in a read-only folder")
            } catch {}
            let lockedAfter = try Data(contentsOf: lockedLedger)
            precondition(lockedAfter == lockedBytes)
            let lockedBackups = try files.contentsOfDirectory(atPath: resetLockedDir.path).filter { $0.hasSuffix(".bak") }
            precondition(lockedBackups.isEmpty)
        }

        // 5. Normal open/save/undo through DailyStore behaves as before.
        let normalDir = store.appendingPathComponent("normal", isDirectory: true)
        try files.createDirectory(at: normalDir, withIntermediateDirectories: false)
        let normalFile = normalDir.appendingPathComponent("daily.json")
        let normalOpened = try DailyStore.open(file: normalFile, now: dayOne, zone: tokyo)
        precondition(normalOpened.recovery == nil && normalOpened.gift.available.count == 15)
        var normalGift = normalOpened.gift
        try normalGift.hang(0, at: 2)
        let normalSaved = try DailyGift(file: normalFile, now: dayOne)
        precondition(normalSaved.slots[0] == 2 && normalSaved.canUndo)
        try normalGift.undo()
        let normalUndone = try DailyGift(file: normalFile, now: dayOne)
        precondition(normalUndone.state(of: 0) == .stored && !normalUndone.canUndo)
        let normalEntries = try files.contentsOfDirectory(atPath: normalDir.path)
        precondition(normalEntries == ["daily.json"])

        print("DailyStore passed: location, migration safety, corrupt backup/recovery, reset backup, IO errors and normal save/undo")
    }
}
