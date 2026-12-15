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
    private let cameraWindow = CameraWindow()
    private let cameraModel = CameraModel()
    private let model = HostModel()
    private var popover: NSPopover?
    private var outsideClickMonitor: Any?
    private var settings = Settings.load()

    private let header = NSMenuItem(title: tr("Запускаю…"), action: nil, keyEquivalent: "")
    private let detail = NSMenuItem(title: "", action: nil, keyEquivalent: "")
    private let pauseItem = NSMenuItem(title: tr("Продовжити"), action: #selector(togglePause), keyEquivalent: "")  // видно, только если пауза уже идёт
    private let settingsItem = NSMenuItem(title: tr("Налаштування…"), action: #selector(openSettings), keyEquivalent: ",")
    private let statsItem = NSMenuItem(title: tr("Статистика за день…"), action: #selector(openStats), keyEquivalent: "")
    private let loginItem = NSMenuItem(title: tr("Запускати під час входу"), action: #selector(toggleLogin), keyEquivalent: "")
    private let cameraItem = NSMenuItem(title: tr("Дозволити камеру…"), action: #selector(openCameraSettings), keyEquivalent: "")
    private let logItem = NSMenuItem(title: tr("Показати журнал"), action: #selector(openLog), keyEquivalent: "")
    private let quitItem = NSMenuItem(title: tr("Вийти"), action: #selector(quit), keyEquivalent: "q")

    private var paused = false
    private var lastError = ""
    private var failures = 0
    private var quitting = false
    private var cameraTimer: Timer?
    private var lastDump = ""
    private var settingsApply: DispatchWorkItem?
    private var summaryTimer: Timer?
    private var cameraFrames = 0  // сколько кадров дошло до окна «що бачить камера» (для проверки плавности)
    private weak var openSettingsModel: SettingsModel?
    private var lastCalibrationStatus = ""
    private var engineSuspended = false  // последнее состояние движка: камера закрыта (экран погашен или идёт сон)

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
        engine.onFrame = { [weak self] in self?.cameraModel.ingest($0); self?.cameraFrames += 1 }
        cameraWindow.onClose = { [weak self] in self?.engine.send("camview off") }
        engine.onStopped = { [weak self] text in self?.lastError = text }
        engine.onExit = { [weak self] code, requested in self?.engineExited(code: code, requested: requested) }
        watchScreenAndSleep()
        requestCameraThenStart()
        summaryTimer = Timer.scheduledTimer(withTimeInterval: 60, repeats: true) { [weak self] _ in self?.sendDaySummaryIfDue() }
    }

    // MARK: камера и запуск движка

    /// Камеру приложение просит само, один раз: дочерний движок работает от его имени.
    private func requestCameraThenStart() {
        switch AVCaptureDevice.authorizationStatus(for: .video) {
        case .authorized:
            startEngine()
        case .notDetermined:
            header.title = tr("Чекаю на дозвіл камери…")
            model.problem = tr("Чекаю на ваш дозвіл камери. Натисніть «Дозволити» у вікні macOS.")
            AVCaptureDevice.requestAccess(for: .video) { granted in
                DispatchQueue.main.async { granted ? self.startEngine() : self.cameraDenied() }
            }
        default:
            cameraDenied()
        }
    }

    private func cameraDenied() {
        header.title = tr("Камеру не дозволено")
        detail.title = tr("Системні налаштування → Конфіденційність і безпека → Камера → \(L10n.appName)")
        cameraItem.isHidden = false
        model.problem = tr("Камеру не дозволено. Без неї програма не бачить, чи ви за столом.")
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
            return fail(tr("Не знайдено папку проєкту. Запустіть ./notifier/build.sh --install із неї."))
        }
        do {
            try engine.start(arguments: settings.arguments(), projectDir: dir, appPath: Bundle.main.bundlePath)
            header.title = tr("Запускаю рушій…")
            model.problem = tr("Запускаю рушій…")
            model.problemIsCamera = false
        } catch EngineError.missing(let path) {
            fail(tr("Немає рушія в \(path). Запустіть ./notifier/build.sh --install із папки проєкту."))
        } catch {
            fail(tr("Не вдалося запустити рушій: \(error.localizedDescription)"))
        }
    }

    private func fail(_ message: String) {
        header.title = tr("Не працює")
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
        header.title = tr("Рушій зупинився, перезапуск через \(Int(delay)) с")
        detail.title = lastError.isEmpty ? tr("Код виходу \(code). Подробиці: «Показати журнал»") : lastError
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
        engineSuspended = state.suspended
        applyCalibration(state)
        paused = state.paused

        if state.paused {
            header.title = tr("Пауза") + (state.pausedUntil.map { tr(" до ") + DateFormatter.localizedString(from: $0, dateStyle: .none, timeStyle: .short) } ?? "")
        } else if state.quiet && !state.inCall && state.callLeft != nil {
            header.title = tr("Після дзвінка: тиша ще \(clock(Double(state.callLeft ?? 0)))")
        } else if state.quiet {
            header.title = tr("Дзвінок: мовчу")
        } else if state.standing {
            header.title = tr("Перерва йде: \(clock(state.progress)) із \(clock(state.breakSeconds))")
        } else if state.overdue {
            header.title = tr("Час пройтись! Сидите \(clock(state.sitting ?? 0))")
        } else if let sitting = state.sitting {
            header.title = tr("Сидите \(clock(sitting)) · нагадування за \(clock(state.limit - sitting))")
        } else {
            header.title = tr("Вас немає за столом")
        }

        if !state.camera {
            detail.title = tr("Камера: пауза")
        } else if state.seen {
            detail.title = tr("● Бачу вас за столом") + (state.distance.map { tr(" · ~\($0) см") } ?? "")
        } else if state.typing {
            detail.title = tr("● Бачу, що ви працюєте")
        } else {
            detail.title = tr("○ Не бачу вас")
        }
        pauseItem.isHidden = !paused

        let mode: MenuMode
        var progress = (state.sitting ?? 0) / max(state.limit, 1)
        var title = ""
        if state.suspended {
            mode = .asleep
        } else if state.paused {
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

    /// Где значок на экране (для проверок кликами): x, y сверху слева в координатах Quartz, ширина, высота.
    private func iconFrameText() -> String {
        guard let window = statusItem.button?.window, let primary = NSScreen.screens.first else { return "-" }
        let f = window.frame
        return String(format: "%.0f,%.0f,%.0f,%.0f", f.minX, primary.frame.height - f.maxY, f.width, f.height)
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
                    "stats: breaks=\(stats.breaks) sitting=\(Int(stats.sitting)) longest_min=\(DaySummary(stats).longestMin) score=\(Insights.score(DaySummary(stats)).map(String.init) ?? "-")",
                    "problem: \(model.problem ?? "-")", "icon_frame: \(iconFrameText())", "camera_frames: \(cameraFrames)", "popover: \(popover?.isShown == true ? "open" : "closed")"]
            .joined(separator: "\n") + "\n"
        guard text != lastDump else { return }
        lastDump = text
        try? text.write(to: Paths.logDir.appendingPathComponent("host-state.txt"), atomically: true, encoding: .utf8)
    }

    /// Замер привычной посадки закончился: движок уже поставил порог, запоминаем его и в настройках.
    private func applyCalibration(_ state: EngineState) {
        let status = state.calibration?.status ?? ""
        defer { lastCalibrationStatus = status }
        guard status == "done", lastCalibrationStatus == "running", let result = state.calibration else { return }
        var updated = settings
        updated.closeCm = Double(result.close)
        updated.normalCm = Double(result.normal)
        if let open = openSettingsModel {
            open.settings = updated  // окно открыто: его модель сама сохранит и разошлёт
        } else {
            settingsChanged(updated)
        }
    }

    // MARK: экран и сон: камера не должна гореть, когда она не нужна

    /// Сообщаем движку, что экран гаснет, блокируется или Mac засыпает (он закрывает камеру, и индикатор гаснет), и когда всё снова включилось.
    /// Движок и сам проверяет экран раз в секунду; сообщения нужны, чтобы он успел закрыть камеру до сна, а не после.
    private func watchScreenAndSleep() {
        let workspace = NSWorkspace.shared.notificationCenter
        workspace.addObserver(forName: NSWorkspace.screensDidSleepNotification, object: nil, queue: .main) { [weak self] _ in
            self?.engine.send("suspend")
        }
        // Перед сном ждём, пока движок подтвердит, что камера закрыта (до 4 секунд): сон задерживается, пока этот обработчик не вернётся,
        // иначе камера остаётся открытой и индикатор горит у спящего Mac.
        workspace.addObserver(forName: NSWorkspace.willSleepNotification, object: nil, queue: .main) { [weak self] _ in
            guard let self = self else { return }
            self.engineSuspended = false
            self.engine.send("suspend")
            let deadline = Date().addingTimeInterval(4)
            while !self.engineSuspended && Date() < deadline { RunLoop.current.run(mode: .default, before: Date().addingTimeInterval(0.05)) }
        }
        for name in [NSWorkspace.didWakeNotification, NSWorkspace.screensDidWakeNotification] {
            workspace.addObserver(forName: name, object: nil, queue: .main) { [weak self] _ in self?.engine.send("wake") }
        }
        let distributed = DistributedNotificationCenter.default()
        distributed.addObserver(forName: Notification.Name("com.apple.screenIsLocked"), object: nil, queue: .main) { [weak self] _ in
            self?.engine.send("suspend")
        }
        distributed.addObserver(forName: Notification.Name("com.apple.screenIsUnlocked"), object: nil, queue: .main) { [weak self] _ in
            self?.engine.send("wake")
        }
    }

    // MARK: вечерний итог дня

    /// Раз в день, после выбранного часа: сповіщення с оценкой дня и главным советом. Пока день не набрал данных, ждём.
    private func sendDaySummaryIfDue() {
        guard settings.summaryOn, !quitting else { return }
        guard Calendar.current.component(.hour, from: Date()) >= Int(settings.summaryHour) else { return }
        let today = DayStats.today()
        let sentFile = Paths.supportDir.appendingPathComponent("summary-sent.txt")
        guard (try? String(contentsOf: sentFile, encoding: .utf8)) != today,
              let text = Insights.summaryNotification(model.stats, settings: settings, past: pastScores(), yesterday: dayKey(back: 1)) else { return }
        try? today.write(to: sentFile, atomically: true, encoding: .utf8)
        // Уведомление показывает отдельный запуск этого же приложения через LaunchServices, как и у движка.
        let task = Process()
        task.executableURL = URL(fileURLWithPath: "/usr/bin/open")
        task.arguments = ["-g", "-j", "-n", Bundle.main.bundlePath, "--args", "--title", text.title, "--subtitle", text.subtitle, "--body", text.body]
        try? task.run()
    }

    private func dayKey(back: Int) -> String {
        let formatter = DateFormatter()
        formatter.dateFormat = "yyyy-MM-dd"
        return formatter.string(from: Calendar.current.date(byAdding: .day, value: -back, to: Date()) ?? Date())
    }

    /// Оценки прошлых дней (без сегодня), от старого к новому: для сравнения в итоге.
    private func pastScores() -> [(day: String, score: Int)] {
        History.load().filter { $0.day != DayStats.today() }.sorted { $0.day < $1.day }.compactMap { day in
            Insights.score(DaySummary(day)).map { (day.day, $0) }
        }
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
        popover.contentViewController?.view.window?.makeKey()
        // Сам по себе .transient у приложения без значка в Dock не закрывается кликом в чужое окно: ловим такие клики сами.
        outsideClickMonitor = NSEvent.addGlobalMonitorForEvents(matching: [.leftMouseDown, .rightMouseDown, .otherMouseDown]) { [weak self] _ in
            self?.popover?.performClose(nil)
        }
        self.popover = popover
    }

    func popoverDidClose(_ notification: Notification) {
        popover = nil  // не держим SwiftUI-дерево, пока поповер закрыт
        if let monitor = outsideClickMonitor { NSEvent.removeMonitor(monitor) }
        outsideClickMonitor = nil
    }

    func menuNeedsUpdate(_ menu: NSMenu) {
        loginItem.state = SMAppService.mainApp.status == .enabled ? .on : .off
    }

    @objc private func togglePause() {
        engine.send("resume")
    }

    /// Настройки применяются на лету: пишем файл и шлём движку команды `set …`, таймер сидения не сбрасывается.
    @objc private func openSettings() {
        let settingsModel = SettingsModel(settings: settings, loginEnabled: SMAppService.mainApp.status == .enabled) { [weak self] updated in
            self?.settingsChanged(updated)
        }
        openSettingsModel = settingsModel
        settingsWindow.show(model: settingsModel, host: model, actions: SettingsActions(
            toggleLogin: { [weak self, weak settingsModel] in
                self?.toggleLogin()
                settingsModel?.loginEnabled = SMAppService.mainApp.status == .enabled
            },
            openLog: { [weak self] in self?.openLog() },
            calibrate: { [weak self] in self?.engine.send("calibrate") },
            showCamera: { [weak self] in self?.openCameraView() },
            preview: { [weak self] in
                self?.engine.send("preview")
                // Пока карточка живёт, а потом уходит, система передаёт фокус другому приложению и окно настроек оказывается позади.
                for delay in [0.6, 7.0] {
                    DispatchQueue.main.asyncAfter(deadline: .now() + delay) { self?.settingsWindow.bringForward() }
                }
            },
            relaunch: { [weak self] in self?.relaunch() }))
    }

    private func settingsChanged(_ updated: Settings) {
        settings = updated  // и при перезапуске движка после сбоя возьмутся свежие значения
        model.goal = updated.goalBreaks
        // Изменение пришло не из окна настроек (подсказка в статистике): открытое окно берёт новые значения, иначе его следующая правка их откатит.
        // didSet модели зовёт onChange только при отличии, а здесь они уже равны, так что цикла нет.
        if let open = openSettingsModel, open.settings != updated { open.settings = updated }
        settingsApply?.cancel()
        let work = DispatchWorkItem { [weak self] in
            guard let self = self else { return }
            updated.save()
            for command in updated.commands() { self.engine.send(command) }
        }
        settingsApply = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.4, execute: work)  // ползунок шлёт десятки значений, берём последнее
    }

    @objc private func openCameraView() {
        cameraModel.image = nil
        engine.send("camview on")
        cameraWindow.show(model: cameraModel)
    }

    @objc private func openStats() {
        statsWindow.show(host: model, settings: settings, apply: { [weak self] updated in self?.settingsChanged(updated) })
    }

    @objc private func toggleLogin() {
        let service = SMAppService.mainApp
        do {
            if service.status == .enabled { try service.unregister() } else { try service.register() }
        } catch {
            detail.title = tr("Автозапуск: \(error.localizedDescription)")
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

    /// Applies a changed language: starts a fresh copy of the app a few seconds after this one has stopped its engine and exited.
    private func relaunch() {
        let task = Process()
        task.executableURL = URL(fileURLWithPath: "/bin/sh")
        task.arguments = ["-c", "sleep 5; /usr/bin/open \"$0\"", Bundle.main.bundlePath]
        try? task.run()
        quit()
    }

    @objc private func quit() {
        quitting = true
        model.flush()
        engine.stop { NSApp.terminate(nil) }
    }
}

/// The app has no Dock icon and no visible menu bar, so the standard shortcuts do not exist unless a main menu is
/// installed: without it ⌘W does not close the settings window and ⌘C/⌘V do nothing in text fields.
private func installMainMenu(_ app: NSApplication) {
    let main = NSMenu()
    func submenu(_ title: String, _ items: [NSMenuItem]) {
        let holder = NSMenuItem(title: title, action: nil, keyEquivalent: "")
        let menu = NSMenu(title: title)
        items.forEach(menu.addItem)
        holder.submenu = menu
        main.addItem(holder)
    }
    submenu("", [NSMenuItem(title: tr("Вийти"), action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")])
    submenu("Edit", [
        NSMenuItem(title: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x"),
        NSMenuItem(title: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c"),
        NSMenuItem(title: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v"),
        NSMenuItem(title: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a"),
    ])
    submenu("Window", [
        NSMenuItem(title: "Close", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w"),
        NSMenuItem(title: "Minimize", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m"),
    ])
    app.mainMenu = main
}

func runHost() -> Never {
    Paths.ensureFolders()
    lockDescriptor = open(Paths.lockFile.path, O_CREAT | O_RDWR, 0o644)
    if lockDescriptor < 0 || flock(lockDescriptor, LOCK_EX | LOCK_NB) != 0 { exit(0) }  // уже запущено

    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)  // без значка в Dock: только строка меню
    installMainMenu(app)
    let host = Host()
    host.start()
    app.run()
    withExtendedLifetime(host) {}
    exit(0)
}
