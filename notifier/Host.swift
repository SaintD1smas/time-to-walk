// Приложение в строке меню: значок с кольцом сидения и минутами. Клик открывает поповер (Popover.swift), правая кнопка
// обычное меню. Само ничего не считает: запускает движок проекта (Engine.swift), показывает его состояние и шлёт команды.
// Карточка и сповіщення рисуются тем же приложением в других режимах (Card.swift, Notify.swift).

import AppKit
import AVFoundation
import ServiceManagement
import SwiftUI

private var lockDescriptor: Int32 = -1  // держит блокировку, пока приложение живёт: второй экземпляр сразу выходит

private func clock(_ seconds: Double) -> String { clockText(seconds) }

final class Host: NSObject, NSMenuDelegate, NSPopoverDelegate {
    private let statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
    private let menu = NSMenu()
    private let engine = Engine()
    private let settingsWindow = SettingsWindow()
    private let statsWindow = StatsWindow()
    private let model = HostModel()
    private var popover: NSPopover?
    private var settings = Settings.load()

    private let header = NSMenuItem(title: "Запускаю…", action: nil, keyEquivalent: "")
    private let detail = NSMenuItem(title: "", action: nil, keyEquivalent: "")
    private let pauseItem = NSMenuItem(title: "Пауза на годину", action: #selector(togglePause), keyEquivalent: "")
    private let settingsItem = NSMenuItem(title: "Налаштування…", action: #selector(openSettings), keyEquivalent: ",")
    private let statsItem = NSMenuItem(title: "Статистика за день…", action: #selector(openStats), keyEquivalent: "")
    private let loginItem = NSMenuItem(title: "Запускати під час входу", action: #selector(toggleLogin), keyEquivalent: "")
    private let cameraItem = NSMenuItem(title: "Дозволити камеру…", action: #selector(openCameraSettings), keyEquivalent: "")
    private let logItem = NSMenuItem(title: "Показати журнал", action: #selector(openLog), keyEquivalent: "")
    private let quitItem = NSMenuItem(title: "Вийти", action: #selector(quit), keyEquivalent: "q")

    private var paused = false
    private var lastError = ""
    private var failures = 0
    private var quitting = false
    private var cameraTimer: Timer?
    private var lastDump = ""
    private var settingsApply: DispatchWorkItem?

    func start() {
        Paths.ensureFolders()
        for item in [pauseItem, statsItem, settingsItem, loginItem, cameraItem, logItem, quitItem] { item.target = self }
        for item in [header, detail, .separator(), pauseItem, statsItem, settingsItem, .separator(), loginItem, cameraItem, logItem,
                     .separator(), quitItem] { menu.addItem(item) }
        cameraItem.isHidden = true
        menu.delegate = self

        if let button = statusItem.button {
            button.image = ringIcon(progress: 0, mode: .away)
            button.font = NSFont.monospacedDigitSystemFont(ofSize: 12, weight: .medium)  // цифры одной ширины, чуть мельче системных
            button.imagePosition = .imageLeading
            button.target = self
            button.action = #selector(statusClicked)
            button.sendAction(on: [.leftMouseUp, .rightMouseUp])
        }

        engine.onState = { [weak self] in self?.render($0) }
        engine.onEvent = { [weak self] text in if text.hasPrefix("Зупинено") { self?.lastError = text } }
        engine.onExit = { [weak self] code, requested in self?.engineExited(code: code, requested: requested) }
        requestCameraThenStart()
    }

    // MARK: камера и запуск движка

    /// Камеру приложение просит само, один раз: дочерний движок работает от его имени.
    private func requestCameraThenStart() {
        switch AVCaptureDevice.authorizationStatus(for: .video) {
        case .authorized:
            startEngine()
        case .notDetermined:
            header.title = "Чекаю на дозвіл камери…"
            model.problem = "Чекаю на ваш дозвіл камери. Натисніть «Дозволити» у вікні macOS."
            AVCaptureDevice.requestAccess(for: .video) { granted in
                DispatchQueue.main.async { granted ? self.startEngine() : self.cameraDenied() }
            }
        default:
            cameraDenied()
        }
    }

    private func cameraDenied() {
        header.title = "Камеру не дозволено"
        detail.title = "Системні налаштування → Конфіденційність і безпека → Камера → Час пройтись"
        cameraItem.isHidden = false
        model.problem = "Камеру не дозволено. Без неї програма не бачить, чи ви за столом."
        model.problemIsCamera = true
        statusItem.button?.image = ringIcon(progress: 0, mode: .problem)
        dump()
        // Включили камеру в настройках: подхватываем сами, без перезапуска приложения.
        cameraTimer?.invalidate()
        cameraTimer = Timer.scheduledTimer(withTimeInterval: 3, repeats: true) { [weak self] timer in
            if AVCaptureDevice.authorizationStatus(for: .video) == .authorized {
                timer.invalidate()
                self?.startEngine()
            }
        }
    }

    private func startEngine() {
        cameraItem.isHidden = true
        guard let dir = Paths.projectDir else {
            return fail("Не знайдено папку проєкту. Запустіть ./notifier/build.sh --install із неї.")
        }
        do {
            try engine.start(arguments: settings.arguments(), projectDir: dir, appPath: Bundle.main.bundlePath)
            header.title = "Запускаю рушій…"
            model.problem = "Запускаю рушій…"
            model.problemIsCamera = false
        } catch EngineError.missing(let path) {
            fail("Немає рушія в \(path). Запустіть ./notifier/build.sh --install із папки проєкту.")
        } catch {
            fail("Не вдалося запустити рушій: \(error.localizedDescription)")
        }
    }

    private func fail(_ message: String) {
        header.title = "Не працює"
        detail.title = message
        model.problem = message
        model.problemIsCamera = false
        statusItem.button?.image = ringIcon(progress: 0, mode: .problem)
        dump()
    }

    private func engineExited(code: Int32, requested: Bool) {
        if requested || quitting { return }
        failures += 1
        let delay = min(60.0, 5.0 * pow(2.0, Double(failures - 1)))
        header.title = "Рушій зупинився, перезапуск через \(Int(delay)) с"
        detail.title = lastError.isEmpty ? "Код виходу \(code). Подробиці: «Показати журнал»" : lastError
        model.problem = header.title + ". " + detail.title
        model.problemIsCamera = false
        statusItem.button?.title = ""
        statusItem.button?.image = ringIcon(progress: 0, mode: .problem)
        DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self] in
            if let self = self, !self.quitting, !self.engine.isRunning { self.startEngine() }
        }
        dump()
    }

    // MARK: что показывать

    private func render(_ s: [String: Any]) {
        failures = 0
        lastError = ""
        let state = EngineState(s)
        model.ingest(state)
        paused = state.paused

        if state.paused {
            header.title = "Пауза" + (state.pausedUntil.map { " до " + DateFormatter.localizedString(from: $0, dateStyle: .none, timeStyle: .short) } ?? "")
        } else if state.quiet {
            header.title = "Дзвінок: мовчу"
        } else if state.standing {
            header.title = "Перерва йде: \(clock(state.progress)) із \(clock(state.breakSeconds))"
        } else if state.overdue {
            header.title = "Час пройтись! Сидите \(clock(state.sitting ?? 0))"
        } else if let sitting = state.sitting {
            header.title = "Сидите \(clock(sitting)) · нагадування за \(clock(state.limit - sitting))"
        } else {
            header.title = "Вас немає за столом"
        }

        if !state.camera {
            detail.title = "Камера: пауза"
        } else if state.seen {
            detail.title = "● Бачу вас за столом" + (state.distance.map { " · ~\($0) см" } ?? "")
        } else if state.typing {
            detail.title = "● Бачу, що ви працюєте"
        } else {
            detail.title = "○ Не бачу вас"
        }
        pauseItem.title = paused ? "Продовжити" : "Пауза на годину"

        let mode: MenuMode
        var progress = (state.sitting ?? 0) / max(state.limit, 1)
        var title = ""
        if state.paused {
            mode = .paused
        } else if !state.camera {
            mode = .problem
        } else if state.quiet {
            mode = .call
        } else if state.standing {
            mode = .standing
            progress = state.progress / max(state.breakSeconds, 1)
            title = clock(state.progress)
        } else if state.overdue {
            mode = .overdue
            progress = 1
            title = "!"
        } else if let sitting = state.sitting {
            mode = .sitting
            title = "\(Int(sitting) / 60)"  // без запаса под вторую цифру: значок компактный, один сдвиг на десятой минуте
        } else {
            mode = .away
        }
        statusItem.button?.title = title
        statusItem.button?.image = ringIcon(progress: progress, mode: mode)
        dump(icon: String(format: "mode=%@ progress=%.2f", mode.rawValue, min(1, progress)))
    }

    /// Что сейчас написано в меню и на значке: файл host-state.txt рядом с журналом (пишется, только когда текст меняется).
    private func dump(icon: String = "") {
        let login: String
        switch SMAppService.mainApp.status {
        case .enabled: login = "увімкнено"
        case .requiresApproval: login = "потрібне схвалення в Системних налаштуваннях → Загальні → Елементи входу"
        case .notRegistered: login = "вимкнено"
        case .notFound: login = "застосунок не знайдено"
        @unknown default: login = "невідомо"
        }
        let stats = model.stats
        let text = ["header: \(header.title)", "detail: \(detail.title)", "pause: \(pauseItem.title)",
                    "title: \(statusItem.button?.title ?? "")", "icon: \(icon)", "login: \(login)",
                    "stats: breaks=\(stats.breaks) sitting=\(Int(stats.sitting)) longest=\(Int(stats.longest))",
                    "problem: \(model.problem ?? "-")", "popover: \(popover?.isShown == true ? "open" : "closed")"]
            .joined(separator: "\n") + "\n"
        guard text != lastDump else { return }
        lastDump = text
        try? text.write(to: Paths.logDir.appendingPathComponent("host-state.txt"), atomically: true, encoding: .utf8)
    }

    // MARK: поповер и меню

    @objc private func statusClicked() {
        if NSApp.currentEvent?.type == .rightMouseUp {
            statusItem.menu = menu  // обычное меню по правой кнопке
            statusItem.button?.performClick(nil)
            statusItem.menu = nil
        } else {
            togglePopover()
        }
    }

    private func togglePopover() {
        if let popover = popover, popover.isShown {
            popover.performClose(nil)
            return
        }
        guard let button = statusItem.button else { return }
        model.loginEnabled = SMAppService.mainApp.status == .enabled
        let actions = PopoverActions(
            pause: { [weak self] minutes in self?.engine.send("pause \(minutes)") },
            resume: { [weak self] in self?.engine.send("resume") },
            walk: { [weak self] in self?.engine.send("walk") },
            settings: { [weak self] in self?.popover?.performClose(nil); self?.openSettings() },
            stats: { [weak self] in self?.popover?.performClose(nil); self?.openStats() },
            openCamera: { [weak self] in self?.openCameraSettings() })
        let popover = NSPopover()
        popover.behavior = .transient  // закрывается кликом в другое место
        popover.delegate = self
        popover.contentViewController = NSHostingController(rootView: PopoverView(model: model, actions: actions))
        popover.show(relativeTo: button.bounds, of: button, preferredEdge: .minY)
        NSApp.activate(ignoringOtherApps: true)
        self.popover = popover
    }

    func popoverDidClose(_ notification: Notification) {
        popover = nil  // не держим SwiftUI-дерево, пока поповер закрыт
    }

    func menuNeedsUpdate(_ menu: NSMenu) {
        loginItem.state = SMAppService.mainApp.status == .enabled ? .on : .off
    }

    @objc private func togglePause() {
        engine.send(paused ? "resume" : "pause 60")
    }

    /// Настройки применяются на лету: пишем файл и шлём движку команды `set …`, таймер сидения не сбрасывается.
    @objc private func openSettings() {
        let settingsModel = SettingsModel(settings: settings, loginEnabled: SMAppService.mainApp.status == .enabled) { [weak self] updated in
            self?.settingsChanged(updated)
        }
        settingsWindow.show(model: settingsModel, host: model, actions: SettingsActions(
            toggleLogin: { [weak self, weak settingsModel] in
                self?.toggleLogin()
                settingsModel?.loginEnabled = SMAppService.mainApp.status == .enabled
            },
            openLog: { [weak self] in self?.openLog() },
            preview: { [weak self] in
                self?.engine.send("preview")
                // Пока карточка живёт, а потом уходит, система передаёт фокус другому приложению и окно настроек оказывается позади.
                for delay in [0.6, 7.0] {
                    DispatchQueue.main.asyncAfter(deadline: .now() + delay) { self?.settingsWindow.bringForward() }
                }
            }))
    }

    private func settingsChanged(_ updated: Settings) {
        settings = updated  // и при перезапуске движка после сбоя возьмутся свежие значения
        settingsApply?.cancel()
        let work = DispatchWorkItem { [weak self] in
            guard let self = self else { return }
            updated.save()
            for command in updated.commands() { self.engine.send(command) }
        }
        settingsApply = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.4, execute: work)  // ползунок шлёт десятки значений, берём последнее
    }

    @objc private func openStats() {
        statsWindow.show(host: model)
    }

    @objc private func toggleLogin() {
        let service = SMAppService.mainApp
        do {
            if service.status == .enabled { try service.unregister() } else { try service.register() }
        } catch {
            detail.title = "Автозапуск: \(error.localizedDescription)"
        }
    }

    @objc private func openCameraSettings() {
        if let url = URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_Camera") {
            NSWorkspace.shared.open(url)
        }
    }

    @objc private func openLog() {
        NSWorkspace.shared.open(Paths.engineLog)
    }

    @objc private func quit() {
        quitting = true
        model.flush()
        engine.stop { NSApp.terminate(nil) }
    }
}

func runHost() -> Never {
    Paths.ensureFolders()
    lockDescriptor = open(Paths.lockFile.path, O_CREAT | O_RDWR, 0o644)
    if lockDescriptor < 0 || flock(lockDescriptor, LOCK_EX | LOCK_NB) != 0 { exit(0) }  // уже запущено

    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)  // без значка в Dock: только строка меню
    let host = Host()
    host.start()
    app.run()
    withExtendedLifetime(host) {}
    exit(0)
}
