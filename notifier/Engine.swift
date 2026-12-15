// Движок: sit_reminder.py из проекта, запущенный дочерним процессом с флагами --json --control-stdin.
// Он отдаёт состояние строками JSON (type: state | event) и принимает команды pause [минуты], resume, quit.
// Камеру он открывает от имени этого приложения: разрешение на камеру выдаётся один раз приложению «Час пройтись».

import Foundation

enum EngineError: Error {
    case missing(String)
}

final class Engine {
    var onState: (([String: Any]) -> Void)?
    var onEvent: ((String) -> Void)?
    var onFrame: (([String: Any]) -> Void)?   // кадр для окна «Що бачить камера»
    var onStopped: ((String) -> Void)?   // the engine gave up (for example, no camera): its explanation
    var onExit: ((Int32, Bool) -> Void)?   // код выхода, остановили ли его мы сами

    private var process: Process?
    private var input: FileHandle?
    private var buffer = Data()
    private var stopping = false

    var isRunning: Bool { process?.isRunning ?? false }

    func start(arguments: [String], projectDir: URL, appPath: String) throws {
        let python = projectDir.appendingPathComponent(".venv/bin/python")
        let script = projectDir.appendingPathComponent("sit_reminder.py")
        guard FileManager.default.isExecutableFile(atPath: python.path),
              FileManager.default.fileExists(atPath: script.path) else {
            throw EngineError.missing(projectDir.path)
        }
        let task = Process()
        task.executableURL = python
        task.arguments = [script.path, "--json", "--control-stdin"] + arguments
        task.currentDirectoryURL = projectDir
        var environment = ProcessInfo.processInfo.environment
        environment["PORA_APP"] = appPath          // карточка и сповіщення идут от этого же приложения
        environment["PYTHONUNBUFFERED"] = "1"
        environment["PORA_LANG"] = L10n.language      // the engine, the card and the notifications speak the same language
        task.environment = environment
        let output = Pipe()
        let inbox = Pipe()
        task.standardOutput = output
        task.standardInput = inbox
        task.standardError = Engine.logHandle()
        stopping = false
        buffer = Data()
        output.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let chunk = handle.availableData
            if !chunk.isEmpty { self?.consume(chunk) }
        }
        task.terminationHandler = { [weak self] finished in
            output.fileHandleForReading.readabilityHandler = nil
            guard let self = self else { return }
            let requested = self.stopping
            DispatchQueue.main.async { self.onExit?(finished.terminationStatus, requested) }
        }
        try task.run()
        process = task
        input = inbox.fileHandleForWriting
    }

    func send(_ line: String) {
        guard let data = (line + "\n").data(using: .utf8) else { return }
        try? input?.write(contentsOf: data)
    }

    /// Попросить движок выйти (он закроет карточку и камеру), а если не выйдет за 3 секунды, завершить.
    func stop(completion: (() -> Void)? = nil) {
        guard let task = process, task.isRunning else {
            completion?()
            return
        }
        stopping = true
        send("quit")
        DispatchQueue.global().async {
            let deadline = Date().addingTimeInterval(3)
            while task.isRunning && Date() < deadline { Thread.sleep(forTimeInterval: 0.05) }
            if task.isRunning { task.terminate() }
            DispatchQueue.main.async { completion?() }
        }
    }

    private func consume(_ chunk: Data) {
        buffer.append(chunk)
        while let end = buffer.firstIndex(of: 10) {
            let line = buffer.subdata(in: buffer.startIndex..<end)
            buffer.removeSubrange(buffer.startIndex...end)
            guard let object = (try? JSONSerialization.jsonObject(with: line)) as? [String: Any],
                  let type = object["type"] as? String else { continue }
            DispatchQueue.main.async {
                if type == "state" { self.onState?(object) }
                else if type == "event", let text = object["text"] as? String {
                    if (object["kind"] as? String) == "stopped" { self.onStopped?(text) }
                    self.onEvent?(text)
                }
                else if type == "frame" { self.onFrame?(object) }
            }
        }
    }

    private static func logHandle() -> FileHandle? {
        Paths.ensureFolders()
        let path = Paths.engineLog.path
        if !FileManager.default.fileExists(atPath: path) {
            FileManager.default.createFile(atPath: path, contents: nil)
        }
        guard let handle = FileHandle(forWritingAtPath: path) else { return nil }
        handle.seekToEndOfFile()
        let stamp = ISO8601DateFormatter().string(from: Date())
        handle.write("--- engine start \(stamp) ---\n".data(using: .utf8) ?? Data())
        return handle
    }
}
