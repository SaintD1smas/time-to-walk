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

    /// The engine folder (sit_reminder.py and .venv). ./notifier/build.sh --install writes the project folder into Info.plist;
    /// a downloaded release has no such key and uses ~/Library/Application Support/Час пройтись/engine, which Install.command fills.
    static var projectDir: URL {
        if let path = Bundle.main.object(forInfoDictionaryKey: "PoraProjectDir") as? String {
            return URL(fileURLWithPath: path, isDirectory: true)
        }
        return supportDir.appendingPathComponent("engine", isDirectory: true)
    }

    static func ensureFolders() {
        for folder in [supportDir, logDir] {
            try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        }
    }
}
