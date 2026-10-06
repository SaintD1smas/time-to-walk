import Foundation

/// Где приложение хранит свои файлы и где искать движок (Python) проекта.
enum Paths {
    static let supportDir: URL = {
        let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        return base.appendingPathComponent("Час пройтись", isDirectory: true)
    }()
    static let logDir: URL = {
        let base = FileManager.default.urls(for: .libraryDirectory, in: .userDomainMask)[0]
        return base.appendingPathComponent("Logs/Час пройтись", isDirectory: true)
    }()

    static var settingsFile: URL { supportDir.appendingPathComponent("settings.json") }
    static var lockFile: URL { supportDir.appendingPathComponent("host.lock") }
    static var engineLog: URL { logDir.appendingPathComponent("engine.log") }

    /// Папка проекта с движком (sit_reminder.py и .venv). ./notifier/build.sh --install записывает её в Info.plist.
    static var projectDir: URL? {
        (Bundle.main.object(forInfoDictionaryKey: "PoraProjectDir") as? String).map { URL(fileURLWithPath: $0, isDirectory: true) }
    }

    static func ensureFolders() {
        for folder in [supportDir, logDir] {
            try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        }
    }
}
