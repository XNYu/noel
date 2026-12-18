import Foundation

/// Locates, migrates, backs up and recovers the daily gift ledger.
///
/// `DailyGift` remains the low-level ledger type that throws on corrupt input.
/// `DailyStore` adds the file-location policy and the explicit recovery paths
/// used by the app: legacy migration, corrupt-file backup, and reset backup.
enum DailyStore {
    static let folderName = "Noël"
    static let fileName = "daily.json"
    static let legacyName = ".noel-daily.json"

    /// Backup files keep the ledger's stem plus a timestamp and a kind suffix.
    enum BackupKind: String {
        case corrupt
        case reset = "bak"
    }

    struct Recovery: Equatable {
        let backup: URL
        let reason: String
    }

    struct Opened {
        let gift: DailyGift
        let recovery: Recovery?
    }

    /// ~/Library/Application Support/Noël/
    static var defaultDirectory: URL {
        let support = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first
            ?? FileManager.default.homeDirectoryForCurrentUser
                .appendingPathComponent("Library", isDirectory: true)
                .appendingPathComponent("Application Support", isDirectory: true)
        return support.appendingPathComponent(folderName, isDirectory: true)
    }

    /// Stable progress file: ~/Library/Application Support/Noël/daily.json
    static var defaultFile: URL {
        defaultDirectory.appendingPathComponent(fileName)
    }

    /// Legacy hidden progress file beside the app bundle.
    static var legacyFile: URL {
        Bundle.main.bundleURL.deletingLastPathComponent().appendingPathComponent(legacyName)
    }

    /// Creates the progress directory and migrates a legacy ledger when the new
    /// file is absent. Returns the resolved progress file.
    @discardableResult
    static func prepare(file: URL = defaultFile, legacy: URL = legacyFile) throws -> URL {
        try FileManager.default.createDirectory(at: file.deletingLastPathComponent(),
                                                withIntermediateDirectories: true)
        if !FileManager.default.fileExists(atPath: file.path),
           FileManager.default.fileExists(atPath: legacy.path) {
            _ = try migrateLegacy(from: legacy, to: file)
        }
        return file
    }

    /// Copies legacy bytes to the new location, verifies the copy, and only then
    /// removes the legacy file. Returns true when the legacy file was migrated.
    @discardableResult
    static func migrateLegacy(from legacy: URL, to file: URL) throws -> Bool {
        let files = FileManager.default
        guard files.fileExists(atPath: legacy.path), !files.fileExists(atPath: file.path) else { return false }
        try files.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
        let data = try Data(contentsOf: legacy)
        try writeVerified(data, to: file)
        // The new file is readable and identical; a failed cleanup is harmless
        // because migration only runs while the destination is absent.
        try? files.removeItem(at: legacy)
        return true
    }

    /// Opens the ledger, recovering automatically when its contents cannot be
    /// decoded or validated. Permission and other I/O failures are rethrown.
    static func open(file: URL, now: Date, zone: TimeZone = .current) throws -> Opened {
        do {
            return Opened(gift: try DailyGift(file: file, now: now, zone: zone), recovery: nil)
        } catch {
            guard isCorruption(error) else { throw error }
            let backup = try backup(file: file, kind: .corrupt, stamp: now, zone: zone)
            // Only discard the unreadable ledger after its backup is on disk.
            try FileManager.default.removeItem(at: file)
            let gift = try DailyGift(file: file, now: now, zone: zone)
            return Opened(gift: gift, recovery: Recovery(backup: backup, reason: error.localizedDescription))
        }
    }

    /// Backs up the current ledger as a timestamped `.bak` file and starts a
    /// fresh collection of random keepsakes.
    static func reset(file: URL, now: Date, zone: TimeZone = .current) throws -> DailyGift {
        let files = FileManager.default
        try files.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
        if files.fileExists(atPath: file.path) {
            _ = try backup(file: file, kind: .reset, stamp: now, zone: zone)
            // Remove the old ledger only after its backup has been verified.
            try files.removeItem(at: file)
        }
        return try DailyGift(file: file, now: now, zone: zone)
    }

    /// True only for undecodable or invalid ledger contents, never for
    /// permission or other file-system errors.
    static func isCorruption(_ error: Error) -> Bool {
        if error is DecodingError { return true }
        let error = error as NSError
        return error.domain == NSCocoaErrorDomain && error.code == CocoaError.fileReadCorruptFile.rawValue
    }

    /// Writes a verified copy of `file` beside it, without overwriting earlier backups.
    @discardableResult
    static func backup(file: URL, kind: BackupKind, stamp: Date, zone: TimeZone = .current) throws -> URL {
        let data = try Data(contentsOf: file)
        let destination = backupURL(for: file, kind: kind, stamp: stamp, zone: zone)
        try writeVerified(data, to: destination)
        return destination
    }

    /// Timestamped backup path in the ledger's directory. Collisions get a
    /// numeric suffix so older evidence is never overwritten.
    static func backupURL(for file: URL, kind: BackupKind, stamp: Date, zone: TimeZone = .current) -> URL {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.calendar = Calendar(identifier: .gregorian)
        formatter.timeZone = zone
        formatter.dateFormat = "yyyyMMdd-HHmmss"
        let directory = file.deletingLastPathComponent()
        let stem = file.deletingPathExtension().lastPathComponent
        let base = "\(stem)-\(formatter.string(from: stamp))"
        var candidate = directory.appendingPathComponent("\(base).\(kind.rawValue)")
        var suffix = 2
        while FileManager.default.fileExists(atPath: candidate.path) {
            candidate = directory.appendingPathComponent("\(base)-\(suffix).\(kind.rawValue)")
            suffix += 1
        }
        return candidate
    }

    private static func writeVerified(_ data: Data, to file: URL) throws {
        try data.write(to: file, options: .atomic)
        guard try Data(contentsOf: file) == data else { throw CocoaError(.fileWriteUnknown) }
    }
}
