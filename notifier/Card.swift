// Режим --card: карточка поверх окон в углу экрана. Без кнопки закрытия, не забирает клавиатуру и клики,
// не попадает в запись и показ экрана. При наведении курсора становится почти прозрачной.
//
// Запуск: pora-notifier --card  (stdin должен остаться открытым; процесс живёт, пока его кормят)
// В stdin по строке JSON на сообщение, все поля необязательные:
//   {"title": "...", "body": "...", "idea": "...", "status": "...", "progress": 0.4, "scale": 1.2,
//    "mode": "alert" | "walk" | "done" | "near", "chime": true}
//   status: строка о том, что программа сейчас видит (вас за столом или нет); progress: null прячет полосу;
//   scale: во сколько раз крупнее (карточку, которую игнорируют, делают больше); chime: один раз сыграть звук;
//   mode: alert оранжевая, walk зелёная («вы встали, идёт перерыв»), done зелёная и закрывается через 3 с,
//   near синяя («вы близко к экрану»), спокойная и закрывается сама через 8 с;
//   {"quit": true}: закрыть сразу.
// Карточка закрывается сама, если stdin закрыт (программа завершилась) или 2 минуты не было ни одной строки
// (программа зависла): иначе её нечем было бы убрать.
// Одна карточка на один экран (--screen cursor: тот, где курсор, и она переходит за курсором, если он больше 3 секунд
// на другом экране; --screen main: всегда основной).
// Для проверки внешнего вида: --snapshot FILE рисует карточку в PNG и выходит
// (--title, --body, --idea, --status, --progress, --scale, --mode).

import AppKit

private let cardWidth: CGFloat = 320
private let padding: CGFloat = 14
private let topOffset: CGFloat = 96   // ниже зоны, где macOS рисует баннеры уведомлений других приложений
private let rightMargin: CGFloat = 16
private let silenceLimit: TimeInterval = 120
private let doneSeconds: TimeInterval = 3
private let nearSeconds: TimeInterval = 8
// Оттенки подобраны так, чтобы белый текст читался (контраст не ниже ~4.5:1) и карточка при этом оставалась заметной.
private let alertTop = NSColor(calibratedRed: 0.87, green: 0.34, blue: 0.13, alpha: 0.98)
private let alertBottom = NSColor(calibratedRed: 0.75, green: 0.24, blue: 0.08, alpha: 0.98)
private let greenTop = NSColor(calibratedRed: 0.16, green: 0.56, blue: 0.35, alpha: 0.98)
private let greenBottom = NSColor(calibratedRed: 0.09, green: 0.43, blue: 0.26, alpha: 0.98)
private let nearTop = NSColor(calibratedRed: 0.20, green: 0.42, blue: 0.80, alpha: 0.98)
private let nearBottom = NSColor(calibratedRed: 0.12, green: 0.31, blue: 0.66, alpha: 0.98)
private var chimeSound: NSSound?  // держим ссылку, пока звук играет

private struct CardState {
    var title = tr("Час пройтись")
    var body = ""
    var idea = ""
    var status = ""
    var progress: Double? = nil
    var scale: CGFloat = 1
    var mode = "alert"
}

private final class CardBackground: NSView {
    var top = alertTop { didSet { needsDisplay = true } }
    var bottom = alertBottom { didSet { needsDisplay = true } }
    var radius: CGFloat = 16 { didSet { needsDisplay = true } }
    var glyphRect = NSRect.zero { didSet { needsDisplay = true } }   // бейдж с фигуркой слева от заголовка
    var glyphName = "figure.walk" { didSet { needsDisplay = true } }
    var chipRect: NSRect? { didSet { needsDisplay = true } }          // подложка под строкой с идеей
    override var isFlipped: Bool { true }

    override func draw(_ dirtyRect: NSRect) {
        let path = NSBezierPath(roundedRect: bounds.insetBy(dx: 1, dy: 1), xRadius: radius, yRadius: radius)
        NSGradient(starting: top, ending: bottom)?.draw(in: path, angle: -90)
        NSColor.white.withAlphaComponent(0.22).setStroke()  // тонкий светлый кант: карточка выглядит объёмной, а не плоской
        path.lineWidth = 1
        path.stroke()

        if !glyphRect.isEmpty {
            NSColor.white.withAlphaComponent(0.22).setFill()
            NSBezierPath(ovalIn: glyphRect).fill()
            if let symbol = symbolImage(glyphName, pointSize: glyphRect.height * 0.5, color: .white) {
                let s = symbol.size
                symbol.draw(in: NSRect(x: glyphRect.midX - s.width / 2, y: glyphRect.midY - s.height / 2, width: s.width, height: s.height),
                            from: .zero, operation: .sourceOver, fraction: 1, respectFlipped: true, hints: nil)
            }
        }
        if let chip = chipRect {
            NSColor.white.withAlphaComponent(0.16).setFill()
            NSBezierPath(roundedRect: chip, xRadius: 9, yRadius: 9).fill()
        }
    }
}

private final class BarView: NSView {
    var value: Double? { didSet { needsDisplay = true; isHidden = (value == nil) } }
    override var isFlipped: Bool { true }
    override func draw(_ dirtyRect: NSRect) {
        guard let value = value else { return }
        let radius = bounds.height / 2
        NSColor.white.withAlphaComponent(0.3).setFill()
        NSBezierPath(roundedRect: bounds, xRadius: radius, yRadius: radius).fill()
        var filled = bounds
        filled.size.width = max(bounds.height, bounds.width * CGFloat(min(1, max(0, value))))
        NSColor.white.setFill()
        NSBezierPath(roundedRect: filled, xRadius: radius, yRadius: radius).fill()
    }
}

private func makeLabel(alpha: CGFloat) -> NSTextField {
    let label = NSTextField(wrappingLabelWithString: "")
    label.textColor = NSColor.white.withAlphaComponent(alpha)
    label.isSelectable = false
    label.drawsBackground = false
    label.isBezeled = false
    label.maximumNumberOfLines = 0
    return label
}

/// Число и единица измерения, короткие слова и частицы не должны отрываться переносом строки: «ще 1 / хвилину», «хоча / б».
private func glued(_ text: String) -> String {
    text.replacingOccurrences(of: #"(\d) (?=\p{L})"#, with: "$1\u{00A0}", options: .regularExpression)
        .replacingOccurrences(of: #"(?<=\s)(\p{L}{1,2}) (?=\p{L})"#, with: "$1\u{00A0}", options: .regularExpression)  // «в», «до», «ви» не остаются в конце строки
        .replacingOccurrences(of: #" (?=(б|би|ж|же)(\s|\p{P}|$))"#, with: "\u{00A0}", options: .regularExpression)  // частицы «б», «ж» держатся за предыдущим словом
}

private func height(of label: NSTextField, width: CGFloat) -> CGFloat {
    guard !label.stringValue.isEmpty, let cell = label.cell else { return 0 }
    return ceil(cell.cellSize(forBounds: NSRect(x: 0, y: 0, width: width, height: CGFloat.greatestFiniteMagnitude)).height)
}

/// Одна карточка на один экран.
private final class CardPanel {
    var screen: NSScreen
    let panel: NSPanel
    let background = CardBackground()
    let title = makeLabel(alpha: 1)
    let body = makeLabel(alpha: 0.97)
    let idea = makeLabel(alpha: 0.9)
    let status = makeLabel(alpha: 0.97)
    let bar = BarView()
    private var shown = false

    init(screen: NSScreen) {
        self.screen = screen
        panel = NSPanel(contentRect: NSRect(x: 0, y: 0, width: cardWidth, height: 120),
                        styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        panel.level = .screenSaver
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = true
        panel.ignoresMouseEvents = true   // клики проходят насквозь: работе не мешает, но и смахнуть её нельзя
        panel.sharingType = .none         // не попадает в запись и показ экрана
        panel.isReleasedWhenClosed = false
        panel.contentView = background
        for view in [title, body, idea, status, bar] as [NSView] { background.addSubview(view) }
        bar.isHidden = true
    }

    func apply(_ state: CardState, reveal: Bool = true) {
        let k = state.scale
        let width = cardWidth * k
        let pad = padding * k
        // Цифры моноширинные: таймер не «дрожит», когда меняются значения.
        title.font = NSFont.systemFont(ofSize: 17 * k, weight: .bold)
        body.font = NSFont.monospacedDigitSystemFont(ofSize: 13.5 * k, weight: .medium)
        idea.font = NSFont.systemFont(ofSize: 12 * k, weight: .regular)
        status.font = NSFont.monospacedDigitSystemFont(ofSize: 12 * k, weight: .semibold)

        title.stringValue = glued(state.title)
        body.stringValue = glued(state.body)
        idea.stringValue = glued(state.idea)
        status.stringValue = glued(state.status)
        bar.value = state.progress
        switch state.mode {
        case "alert": background.top = alertTop; background.bottom = alertBottom; background.glyphName = "figure.walk"
        case "near": background.top = nearTop; background.bottom = nearBottom; background.glyphName = "eye"
        case "done": background.top = greenTop; background.bottom = greenBottom; background.glyphName = "checkmark"
        default: background.top = greenTop; background.bottom = greenBottom; background.glyphName = "figure.walk"
        }
        background.radius = 16 * k

        let inner = width - 2 * pad
        let badge = 30 * k
        var y = pad
        background.glyphRect = NSRect(x: pad, y: y, width: badge, height: badge)
        let titleWidth = inner - badge - 10 * k
        let titleHeight = height(of: title, width: titleWidth)
        title.frame = NSRect(x: pad + badge + 10 * k, y: y + (badge - titleHeight) / 2, width: titleWidth, height: titleHeight)
        y += badge + 10 * k
        let bodyHeight = height(of: body, width: inner)
        body.frame = NSRect(x: pad, y: y, width: inner, height: bodyHeight)
        y += bodyHeight + 9 * k
        let ideaPad = 9 * k
        let ideaHeight = height(of: idea, width: inner - 2 * ideaPad)
        if ideaHeight > 0 {
            background.chipRect = NSRect(x: pad, y: y, width: inner, height: ideaHeight + 2 * 6 * k)
            idea.frame = NSRect(x: pad + ideaPad, y: y + 6 * k, width: inner - 2 * ideaPad, height: ideaHeight)
            y += ideaHeight + 12 * k + 10 * k
        } else {
            background.chipRect = nil
        }
        if state.progress != nil {
            bar.frame = NSRect(x: pad, y: y, width: inner, height: 8 * k)
            y += 8 * k + 10 * k
        }
        let statusHeight = height(of: status, width: inner)
        status.frame = NSRect(x: pad, y: y, width: inner, height: statusHeight)
        y += statusHeight
        let total = y + pad

        background.frame = NSRect(x: 0, y: 0, width: width, height: total)
        let area = screen.visibleFrame
        panel.setFrame(NSRect(x: area.maxX - width - rightMargin, y: area.maxY - topOffset - total,
                              width: width, height: total), display: true)
        if reveal && !shown {
            shown = true
            panel.orderFrontRegardless()
        }
    }
}

private final class CardController {
    var state = CardState()
    var panel: CardPanel?
    var screenMode = "cursor"
    var lastMessage = Date()
    private var closing = false
    private var pendingScreen: NSScreen?
    private var pendingSince = Date()

    private func screenUnderCursor() -> NSScreen {
        let mouse = NSEvent.mouseLocation
        return NSScreen.screens.first { NSMouseInRect(mouse, $0.frame, false) } ?? NSScreen.screens[0]
    }

    /// NSScreen.screens[0] это экран с меню (основной), а не тот, где последнее окно.
    private func chosenScreen() -> NSScreen {
        screenMode == "main" ? NSScreen.screens[0] : screenUnderCursor()
    }

    func rebuild(reveal: Bool = true) {
        panel?.panel.orderOut(nil)
        guard !NSScreen.screens.isEmpty else { return }
        panel = CardPanel(screen: chosenScreen())
        panel?.apply(state, reveal: reveal)
    }

    /// Карточка идёт за курсором, но не прыгает при случайном движении мыши: на другой экран только после 3 секунд.
    func followCursor() {
        guard screenMode == "cursor", let panel = panel, !NSScreen.screens.isEmpty else { return }
        let target = screenUnderCursor()
        if target == panel.screen {
            pendingScreen = nil
            return
        }
        if pendingScreen != target {
            pendingScreen = target
            pendingSince = Date()
        } else if Date().timeIntervalSince(pendingSince) >= 3 {
            pendingScreen = nil
            panel.screen = target
            panel.apply(state)
        }
    }

    func handle(_ line: Data) {
        guard let object = (try? JSONSerialization.jsonObject(with: line)) as? [String: Any] else { return }
        lastMessage = Date()
        if object["quit"] as? Bool == true { exit(0) }
        if let value = object["title"] as? String { state.title = value }
        if let value = object["body"] as? String { state.body = value }
        if let value = object["idea"] as? String { state.idea = value }
        if let value = object["status"] as? String { state.status = value }
        if let value = object["scale"] as? Double { state.scale = CGFloat(min(3, max(0.5, value))) }
        if object.keys.contains("progress") { state.progress = object["progress"] as? Double }
        if let mode = object["mode"] as? String {
            state.mode = mode
            if (mode == "done" || mode == "near") && !closing {
                closing = true
                DispatchQueue.main.asyncAfter(deadline: .now() + (mode == "near" ? nearSeconds : doneSeconds)) { exit(0) }
            }
        }
        if object["chime"] as? Bool == true {
            chimeSound = NSSound(named: NSSound.Name("Glass"))
            chimeSound?.play()
        }
        panel?.apply(state)
    }
}

private func writeSnapshot(of card: CardPanel, to path: String) {
    let view = card.background
    guard let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { return }
    view.cacheDisplay(in: view.bounds, to: rep)
    if let png = rep.representation(using: .png, properties: [:]) {
        try? png.write(to: URL(fileURLWithPath: path))
    }
}

func runCard() -> Never {
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    let controller = CardController()

    if let title = argument("--title") { controller.state.title = title }
    if let body = argument("--body") { controller.state.body = body }
    if let idea = argument("--idea") { controller.state.idea = idea }
    if let status = argument("--status") { controller.state.status = status }
    if let progress = argument("--progress"), let value = Double(progress) { controller.state.progress = value }
    if let scale = argument("--scale"), let value = Double(scale) { controller.state.scale = CGFloat(value) }
    if let mode = argument("--mode") { controller.state.mode = mode }
    controller.screenMode = argument("--screen") ?? "cursor"

    if let file = argument("--snapshot") {
        controller.rebuild(reveal: false)
        if let panel = controller.panel { writeSnapshot(of: panel, to: file) }
        exit(0)
    }
    controller.rebuild()

    NotificationCenter.default.addObserver(forName: NSApplication.didChangeScreenParametersNotification,
                                           object: nil, queue: .main) { _ in controller.rebuild() }

    var pending = Data()
    FileHandle.standardInput.readabilityHandler = { handle in
        let chunk = handle.availableData
        if chunk.isEmpty { exit(0) }  // программа закрыла поток или завершилась: карточка исчезает
        pending.append(chunk)
        while let end = pending.firstIndex(of: 10) {
            let line = pending.subdata(in: pending.startIndex..<end)
            pending.removeSubrange(pending.startIndex...end)
            DispatchQueue.main.async { controller.handle(line) }
        }
    }

    // Курсор рядом с карточкой: она почти исчезает, чтобы не закрывать то, что под ней.
    Timer.scheduledTimer(withTimeInterval: 0.05, repeats: true) { _ in
        guard let card = controller.panel else { return }
        let hovering = card.panel.frame.insetBy(dx: -12, dy: -12).contains(NSEvent.mouseLocation)
        let target: CGFloat = hovering ? 0.12 : 1
        card.panel.alphaValue += (target - card.panel.alphaValue) * 0.4
    }
    Timer.scheduledTimer(withTimeInterval: 0.5, repeats: true) { _ in controller.followCursor() }
    Timer.scheduledTimer(withTimeInterval: 5, repeats: true) { _ in
        if Date().timeIntervalSince(controller.lastMessage) > silenceLimit { exit(0) }
    }

    app.run()
    exit(0)
}
