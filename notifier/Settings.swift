// Настройки приложения: хранятся в ~/Library/Application Support/Час пройтись/settings.json,
// превращаются в флаги движка (sit_reminder.py) и правятся в окне «Налаштування».

import SwiftUI

struct Settings: Codable, Equatable {
    var limit = 45.0        // сколько минут можно сидеть подряд
    var breakMin = 5.0      // сколько минут нужно ходить
    var remindEvery = 5.0   // как часто повторять нагадування
    var afterCall = 2.0     // сколько мовчати після дзвінка
    var deskCm = 130.0      // дальше этого расстояния до камеры вы не за столом
    var growAfter = 10.0    // через сколько минут игнорирования карточка растёт, 0: не расти
    var showCard = true
    var detectCalls = true
    var screen = "cursor"   // cursor: где курсор, main: основной

    init() {}

    /// Терпимо к недостающим ключам: старый файл настроек не должен ломать новую версию.
    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        let d = Settings()
        limit = try c.decodeIfPresent(Double.self, forKey: .limit) ?? d.limit
        breakMin = try c.decodeIfPresent(Double.self, forKey: .breakMin) ?? d.breakMin
        remindEvery = try c.decodeIfPresent(Double.self, forKey: .remindEvery) ?? d.remindEvery
        afterCall = try c.decodeIfPresent(Double.self, forKey: .afterCall) ?? d.afterCall
        deskCm = try c.decodeIfPresent(Double.self, forKey: .deskCm) ?? d.deskCm
        growAfter = try c.decodeIfPresent(Double.self, forKey: .growAfter) ?? d.growAfter
        showCard = try c.decodeIfPresent(Bool.self, forKey: .showCard) ?? d.showCard
        detectCalls = try c.decodeIfPresent(Bool.self, forKey: .detectCalls) ?? d.detectCalls
        screen = try c.decodeIfPresent(String.self, forKey: .screen) ?? d.screen
    }

    static func load() -> Settings {
        guard let data = try? Data(contentsOf: Paths.settingsFile),
              let settings = try? JSONDecoder().decode(Settings.self, from: data) else { return Settings() }
        return settings
    }

    func save() {
        Paths.ensureFolders()
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        if let data = try? encoder.encode(self) { try? data.write(to: Paths.settingsFile) }
    }

    /// Команды работающему движку: настройки применяются на лету, таймер сидения не сбрасывается.
    func commands() -> [String] {
        func g(_ value: Double) -> String { String(format: "%g", value) }
        return ["set limit \(g(limit))", "set break_min \(g(breakMin))", "set remind_every \(g(remindEvery))",
                "set after_call \(g(afterCall))", "set desk_cm \(g(deskCm))", "set grow_after \(g(growAfter))",
                "set card \(showCard ? 1 : 0)", "set screen \(screen)", "set detect_calls \(detectCalls ? 1 : 0)"]
    }

    /// Флаги движка при запуске.
    func arguments() -> [String] {
        func g(_ value: Double) -> String { String(format: "%g", value) }
        var args = ["--limit", g(limit), "--break-min", g(breakMin), "--remind-every", g(remindEvery),
                    "--after-call", g(afterCall), "--desk-cm", g(deskCm), "--grow-after", g(growAfter),
                    "--screen", screen]
        if !showCard { args.append("--no-card") }
        if !detectCalls { args.append("--no-call-detect") }
        return args
    }
}

final class SettingsModel: ObservableObject {
    @Published var settings: Settings { didSet { if settings != oldValue { onChange(settings) } } }
    @Published var loginEnabled: Bool
    let onChange: (Settings) -> Void

    init(settings: Settings, loginEnabled: Bool, onChange: @escaping (Settings) -> Void) {
        self.settings = settings
        self.loginEnabled = loginEnabled
        self.onChange = onChange
    }
}

struct SettingsActions {
    var toggleLogin: () -> Void
    var openLog: () -> Void
    var preview: () -> Void
}

// MARK: детали окна

/// Значение с кнопками − и +: точное число без прицеливания мышью. Ноль может показываться словом («не росте»).
private struct StepperPill: View {
    @Binding var value: Double
    let range: ClosedRange<Double>
    let step: Double
    let unit: String
    var zeroText: String?

    private func button(_ symbol: String, enabled: Bool, _ action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Image(systemName: symbol).font(.system(size: 12, weight: .bold)).frame(width: 40, height: 32).contentShape(Rectangle())  // нажимается вся площадка, а не только штрих
        }
        .buttonStyle(.plain)
        .opacity(enabled ? 1 : 0.3)
        .disabled(!enabled)
    }

    var body: some View {
        HStack(spacing: 0) {
            button("minus", enabled: value > range.lowerBound) { value = max(range.lowerBound, value - step) }
            Text(value == 0 && zeroText != nil ? zeroText! : "\(Int(value)) \(unit)")
                .font(.callout.weight(.semibold))
                .monospacedDigit()
                .frame(minWidth: 64)
            button("plus", enabled: value < range.upperBound) { value = min(range.upperBound, value + step) }
        }
        .background(Capsule().fill(Color.primary.opacity(0.07)))
    }
}

/// Частые значения одним нажатием.
private struct ChipRow: View {
    let options: [Double]
    @Binding var value: Double
    let unit: String

    var body: some View {
        HStack(spacing: 6) {
            ForEach(options, id: \.self) { option in
                let selected = value == option
                Button { value = option } label: {
                    Text("\(Int(option)) \(unit)")
                        .font(.callout.weight(.medium))
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 7)
                        .contentShape(Rectangle())
                        .foregroundStyle(selected ? Color.white : Color.primary)
                        .background(RoundedRectangle(cornerRadius: 8, style: .continuous)
                            .fill(selected ? Palette.blue : Color.primary.opacity(0.07)))
                }
                .buttonStyle(.plain)
            }
        }
    }
}

/// Строка настройки: название, пояснение, справа элемент управления.
private struct SettingRow<Trailing: View>: View {
    let title: String
    let detail: String
    let trailing: Trailing

    init(_ title: String, _ detail: String, @ViewBuilder trailing: () -> Trailing) {
        self.title = title
        self.detail = detail
        self.trailing = trailing()
    }

    var body: some View {
        HStack(spacing: 12) {
            VStack(alignment: .leading, spacing: 2) {
                Text(title)
                Text(detail).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 8)
            trailing
        }
    }
}

private struct SettingsGroup<Content: View>: View {
    let title: String
    let icon: String
    let content: Content

    init(_ title: String, icon: String, @ViewBuilder content: () -> Content) {
        self.title = title
        self.icon = icon
        self.content = content()
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Label(title, systemImage: icon).font(.footnote.weight(.semibold)).foregroundStyle(.secondary).padding(.leading, 4)
            Tile { VStack(alignment: .leading, spacing: 11) { content } }
        }
    }
}

private struct Rule: View {
    var body: some View { Divider().opacity(0.6) }
}

/// Граница «вы за столом» на шкале расстояния: тянется мышью, а синяя метка показывает, где вы сейчас по камере.
private struct DistanceGauge: View {
    @Binding var value: Double
    let current: Int?
    private let lo = 40.0, hi = 250.0

    var body: some View {
        GeometryReader { geo in
            let width = geo.size.width
            let x: (Double) -> CGFloat = { CGFloat(($0 - lo) / (hi - lo)) * width }
            ZStack(alignment: .leading) {
                Capsule().fill(Color.primary.opacity(0.08)).frame(height: 10)
                Capsule().fill(LinearGradient(colors: [Palette.green.opacity(0.55), Palette.green], startPoint: .leading, endPoint: .trailing))
                    .frame(width: max(10, x(value)), height: 10)
                if let current = current {
                    Capsule().fill(Palette.blue).frame(width: 5, height: 20)
                        .overlay(Capsule().stroke(Color.white.opacity(0.9), lineWidth: 1.5))
                        .offset(x: x(min(hi, max(lo, Double(current)))) - 2.5)
                }
                Circle().fill(Color.white).frame(width: 22, height: 22)
                    .overlay(Circle().stroke(Palette.green, lineWidth: 3))
                    .shadow(color: .black.opacity(0.18), radius: 2, y: 1)
                    .offset(x: x(value) - 11)
            }
            .frame(height: 24)
            .contentShape(Rectangle())
            .gesture(DragGesture(minimumDistance: 0).onChanged { drag in
                let cm = lo + Double(drag.location.x / max(width, 1)) * (hi - lo)
                value = min(hi, max(lo, (cm / 10).rounded() * 10))
            })
        }
        .frame(height: 24)
    }
}

struct SettingsView: View {
    @ObservedObject var model: SettingsModel
    @ObservedObject var host: HostModel
    let actions: SettingsActions

    private var distanceLine: (text: String, color: Color) {
        guard host.state.camera else { return ("Камера зараз не працює: відстань невідома", Palette.grey) }
        guard let now = host.state.distance else { return ("Не бачу вас: станьте перед камерою, щоб побачити відстань", Palette.grey) }
        return Double(now) <= model.settings.deskCm
            ? ("Зараз ~\(now) см: ви за столом", Palette.green)
            : ("Зараз ~\(now) см: це вже далі за межу, не за столом", Palette.orange)
    }

    var body: some View {
        ScrollView {
            VStack(spacing: 14) {
                SettingsGroup("Нагадування", icon: "bell") {
                    SettingRow("Сидіти без перерви", "Після цього часу з’явиться картка") {
                        StepperPill(value: $model.settings.limit, range: 5...180, step: 5, unit: "хв")
                    }
                    ChipRow(options: [30, 45, 60, 90], value: $model.settings.limit, unit: "хв")
                    Rule()
                    SettingRow("Довжина перерви", "Стільки ходити, щоб вона зарахувалась") {
                        StepperPill(value: $model.settings.breakMin, range: 1...30, step: 1, unit: "хв")
                    }
                    ChipRow(options: [3, 5, 10, 15], value: $model.settings.breakMin, unit: "хв")
                    Rule()
                    SettingRow("Нагадувати знову", "Якщо картку ігнорують, повтор і звук кожні") {
                        StepperPill(value: $model.settings.remindEvery, range: 1...30, step: 1, unit: "хв")
                    }
                }
                SettingsGroup("Картка", icon: "rectangle.on.rectangle") {
                    SettingRow("Показувати картку", "Оранжева, поверх вікон, поки ви не підете") {
                        Toggle("", isOn: $model.settings.showCard).labelsHidden().toggleStyle(.switch)
                    }
                    Rule()
                    SettingRow("Екран", "Де вона з’являється") {
                        Picker("", selection: $model.settings.screen) {
                            Text("Де курсор").tag("cursor")
                            Text("Основний").tag("main")
                        }
                        .pickerStyle(.segmented)
                        .labelsHidden()
                        .frame(width: 190)
                    }
                    Rule()
                    SettingRow("Росте, якщо ігнорувати", "Стає більшою через стільки хвилин") {
                        StepperPill(value: $model.settings.growAfter, range: 0...60, step: 5, unit: "хв", zeroText: "не росте")
                    }
                    Button { actions.preview() } label: { Label("Показати, як це виглядає", systemImage: "eye") }
                        .buttonStyle(TileButtonStyle(prominent: true, tint: Palette.orange))
                }
                SettingsGroup("Камера і дзвінки", icon: "camera") {
                    SettingRow("Межа столу", "Ближче цієї відстані ви вважаєтесь за столом") {
                        Text("\(Int(model.settings.deskCm)) см").font(.callout.weight(.semibold)).monospacedDigit()
                    }
                    DistanceGauge(value: $model.settings.deskCm, current: host.state.camera ? host.state.distance : nil)
                    HStack(spacing: 6) {
                        Circle().fill(distanceLine.color).frame(width: 7, height: 7)
                        Text(distanceLine.text).font(.caption).foregroundStyle(.secondary)
                    }
                    Rule()
                    SettingRow("Мовчати під час дзвінків", "Якщо мікрофон зайнятий, нагадування чекає") {
                        Toggle("", isOn: $model.settings.detectCalls).labelsHidden().toggleStyle(.switch)
                    }
                    Rule()
                    SettingRow("Тиша після дзвінка", "Ще стільки не турбувати після розмови") {
                        StepperPill(value: $model.settings.afterCall, range: 0...15, step: 1, unit: "хв", zeroText: "вимк.")
                    }
                }
                SettingsGroup("Програма", icon: "gearshape") {
                    SettingRow("Запускати під час входу", "Значок з’являтиметься в рядку меню сам") {
                        Toggle("", isOn: Binding(get: { model.loginEnabled }, set: { _ in actions.toggleLogin() }))
                            .labelsHidden().toggleStyle(.switch)
                    }
                }
                HStack(spacing: 18) {
                    Button { actions.openLog() } label: { Label("Журнал", systemImage: "doc.text") }
                    Button { model.settings = Settings() } label: { Label("Типові значення", systemImage: "arrow.counterclockwise") }
                    Spacer()
                    Text("Зміни діють одразу").foregroundStyle(.secondary)
                }
                .buttonStyle(.plain)
                .font(.caption)
                .padding(.horizontal, 4)
            }
            .padding(16)
        }
        .frame(width: 460)
    }
}

final class SettingsWindow {
    private(set) var window: NSWindow?

    /// Вернуть окно наверх, не отбирая фокус у того, с чем человек работает.
    func bringForward() {
        if let window = window, window.isVisible { window.orderFrontRegardless() }
    }

    func show(model: SettingsModel, host: HostModel, actions: SettingsActions, height: CGFloat? = nil) {
        window?.close()
        let controller = NSHostingController(rootView: SettingsView(model: model, host: host, actions: actions))
        let window = NSWindow(contentViewController: controller)
        window.title = "Налаштування"
        window.styleMask = [.titled, .closable]
        window.isReleasedWhenClosed = false
        // Весь список ~890 пт; на низком экране окно ниже, и список прокручивается.
        let available = (NSScreen.main?.visibleFrame.height ?? 800) - 70
        window.setContentSize(NSSize(width: 460, height: height ?? min(890, available)))
        window.center()
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
        window.makeFirstResponder(nil)  // без кольца фокуса на первом элементе
        window.level = .floating  // небольшое окно настроек не прячется за другими, когда приложение теряет фокус (после пробной карточки)
        self.window = window
    }
}

/// Для проверки вёрстки без экрана: открывает настоящее окно настроек (высокое, чтобы всё поместилось) и рисует в PNG.
func snapshotSettings(to path: String) -> Never {
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    let controller = SettingsWindow()
    let host = HostModel()
    var state = EngineState()
    state.camera = true
    state.distance = 78
    host.state = state
    controller.show(model: SettingsModel(settings: Settings(), loginEnabled: true, onChange: { _ in }), host: host,
                    actions: SettingsActions(toggleLogin: {}, openLog: {}, preview: {}), height: 1060)
    RunLoop.current.run(until: Date().addingTimeInterval(0.8))  // дать SwiftUI дорисоваться
    guard let window = controller.window, let view = window.contentView else { exit(1) }
    print("окно настроек: \(Int(window.frame.width))x\(Int(window.frame.height)) pt, содержимое \(Int(view.bounds.width))x\(Int(view.bounds.height))")
    guard let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { exit(1) }
    view.cacheDisplay(in: view.bounds, to: rep)
    if let png = rep.representation(using: .png, properties: [:]) { try? png.write(to: URL(fileURLWithPath: path)) }
    exit(0)
}
