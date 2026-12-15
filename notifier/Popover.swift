// Поповер под значком в строке меню (по клику): кольцо со временем, что видит программа, что делать сейчас,
// быстрые паузы, график дня и числа за сегодня. Правая кнопка по значку показывает обычное меню.
//
// Язык оформления: плитки со скруглением 14 на мягкой подложке, кольцо с градиентом и свечением, один набор цветов
// (синий: спокойно, оранжевый: пора, зелёный: перерыв, фиолетовый: звонок, серый: пауза), цифры с моноширинными знаками.

import SwiftUI

func clockText(_ seconds: Double) -> String {
    let s = max(0, Int(seconds))
    let h = s / 3600, m = (s % 3600) / 60, sec = s % 60
    return h > 0 ? String(format: "%d:%02d:%02d", h, m, sec) : String(format: "%d:%02d", m, sec)
}

/// «52 хв», «4 год 10 хв».
func spanText(_ seconds: Double) -> String {
    let minutes = Int(seconds) / 60
    return minutes >= 60 ? tr("\(minutes / 60) год \(minutes % 60) хв") : tr("\(minutes) хв")
}

enum Palette {
    static let blue = Color(red: 0.25, green: 0.52, blue: 1.0)
    static let orange = Color(red: 0.93, green: 0.40, blue: 0.16)
    static let green = Color(red: 0.18, green: 0.70, blue: 0.42)
    static let violet = Color(red: 0.58, green: 0.50, blue: 0.92)
    static let grey = Color(white: 0.55)
}

/// Состояние движка из его JSON-строки.
struct EngineState {
    var sitting: Double?
    var limit = 2700.0
    var breakSeconds = 300.0
    var overdue = false
    var away: Double?
    var progress = 0.0
    var minAway = 60.0
    var calibration: (status: String, left: Int, normal: Int, close: Int)?  // замер привычной посадки
    var seen = false
    var typing = false
    var quiet = false
    var inCall = false          // микрофон занят сейчас; если quiet и не inCall, идёт тишина после звонка
    var callLeft: Int?          // сколько секунд тишины после звонка осталось
    var paused = false
    var walking = false
    var idea: String?
    var ideaText: String?  // the same idea without the "Idea: " prefix
    var pausedUntil: Date?
    var distance: Int?
    var breaks = 0
    var camera = false
    var suspended = false  // экран погашен или заблокирован: камера закрыта

    /// Вы встали по-настоящему: отлучка уже идёт в зачёт перерыва. Взгляд в сторону на несколько секунд это не считается,
    /// иначе кольцо мигало бы зелёным при каждой потере лица в кадре. Когда пора пройтись, засчитываем с первой секунды.
    var standing: Bool {
        guard let away = away else { return false }
        return overdue || away >= minAway
    }

    init() {}

    init(_ s: [String: Any]) {
        sitting = s["sitting_s"] as? Double
        limit = (s["limit_s"] as? Double) ?? 2700
        breakSeconds = (s["break_s"] as? Double) ?? 300
        overdue = (s["overdue"] as? Bool) ?? false
        away = s["away_s"] as? Double
        progress = (s["progress_s"] as? Double) ?? 0
        minAway = (s["min_away_s"] as? Double) ?? 60
        if let c = s["calibration"] as? [String: Any], let status = c["status"] as? String {
            calibration = (status, Int((c["left"] as? Double) ?? 0), Int((c["normal_cm"] as? Double) ?? 0), Int((c["close_cm"] as? Double) ?? 0))
        }
        seen = (s["seen"] as? Bool) ?? false
        typing = (s["typing"] as? Bool) ?? false
        quiet = (s["quiet"] as? Bool) ?? false
        inCall = (s["in_call"] as? Bool) ?? false
        callLeft = (s["call_left_s"] as? Double).map { Int($0) }
        paused = (s["paused"] as? Bool) ?? false
        walking = (s["walking"] as? Bool) ?? false
        idea = s["idea"] as? String
        ideaText = (s["idea_text"] as? String) ?? idea.map { $0.components(separatedBy: ": ").dropFirst().joined(separator: ": ") }
        pausedUntil = (s["paused_until"] as? Double).map { Date(timeIntervalSince1970: $0) }
        distance = (s["distance_cm"] as? Double).map { Int($0) }
        breaks = Int((s["breaks"] as? Double) ?? 0)
        camera = (s["camera"] as? Bool) ?? false
        suspended = (s["suspended"] as? Bool) ?? false
    }
}

/// Числа и график за день. Кадры и содержимое экрана не записываются, только это.
/// timeline: по байту на минуту суток: 0 нет данных, 1 сидите, 2 вас нет (перерыв), 3 звонок, 4 пауза, 5 сидите понад ліміт, 6 без нагляду (екран погас під час нагадування; нейтрально).
/// version: 2 с кодом 5; в днях версии 1 «понад ліміт» не записывалось.
struct DayStats: Codable {
    var day: String
    var breaks: Int
    var sitting: Double
    var longest: Double
    var timeline: [UInt8]
    var version = 2

    init(day: String = DayStats.today(), breaks: Int = 0, sitting: Double = 0, longest: Double = 0,
         timeline: [UInt8] = [UInt8](repeating: 0, count: 1440)) {
        self.day = day
        self.breaks = breaks
        self.sitting = sitting
        self.longest = longest
        self.timeline = timeline
    }

    /// Терпимо к недостающим ключам: файл прошлой версии не должен обнулять день.
    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        day = try c.decodeIfPresent(String.self, forKey: .day) ?? DayStats.today()
        breaks = try c.decodeIfPresent(Int.self, forKey: .breaks) ?? 0
        sitting = try c.decodeIfPresent(Double.self, forKey: .sitting) ?? 0
        longest = try c.decodeIfPresent(Double.self, forKey: .longest) ?? 0
        let saved = try c.decodeIfPresent([UInt8].self, forKey: .timeline) ?? []
        timeline = saved.count == 1440 ? saved : [UInt8](repeating: 0, count: 1440)
        version = try c.decodeIfPresent(Int.self, forKey: .version) ?? 1
    }

    /// Дольше, чем всего просидено по шкале дня, серия быть не может: всё сверх этого счётчик движка нанёс сном.
    /// В днях версии 1 и без записей шкала не годится как предел.
    var maxPlausibleLongest: Double {
        let sat = timeline.reduce(0) { $0 + ($1 == 1 || $1 == 5 ? 1 : 0) }
        return version >= 2 && sat > 0 ? Double(sat) * 60 : .infinity
    }

    static func today() -> String {
        let formatter = DateFormatter()
        formatter.dateFormat = "yyyy-MM-dd"
        return formatter.string(from: Date())
    }

    static var file: URL { Paths.supportDir.appendingPathComponent("stats.json") }

    static func load() -> DayStats {
        guard let data = try? Data(contentsOf: file), let stats = try? JSONDecoder().decode(DayStats.self, from: data) else { return DayStats() }
        if stats.day != today() {
            History.append(stats)  // вчерашний день уходит в историю для недельной статистики
            return DayStats()
        }
        var fixed = stats
        fixed.longest = min(fixed.longest, fixed.maxPlausibleLongest)  // рекорд, раздутый ночным сном, как раньше записанный
        return fixed
    }

    func save() {
        Paths.ensureFolders()
        if let data = try? JSONEncoder().encode(self) { try? data.write(to: DayStats.file) }
    }
}

final class HostModel: ObservableObject {
    @Published var state = EngineState()
    @Published var goal = Settings.load().goalBreaks  // цель на день: сколько перерв
    @Published var stats = DayStats.load()
    @Published var loginEnabled = false
    @Published var problem: String?
    @Published var problemIsCamera = false

    private var lastTick: Date?
    private var lastBreaks = 0
    private var lastSave = Date.distantPast

    func ingest(_ new: EngineState) {
        let now = Date()
        if stats.day != DayStats.today() {
            History.append(stats)
            stats = DayStats()
            lastBreaks = new.breaks
        }
        if let last = lastTick, new.sitting != nil, !new.standing, !new.paused, !new.suspended {  // погасший экран за сидение не считаем
            stats.sitting += min(now.timeIntervalSince(last), 3)
        }
        lastTick = now
        stats.longest = HostModel.longest(stats.longest, new, minuteOfDay: Calendar.current.component(.hour, from: now) * 60 + Calendar.current.component(.minute, from: now))
        if new.breaks > lastBreaks { stats.breaks += new.breaks - lastBreaks }
        lastBreaks = new.breaks  // после перезапуска движка счётчик начинается с нуля: просто равняемся на него

        if let code = HostModel.timelineCode(new) {
            let calendar = Calendar.current
            let minute = calendar.component(.hour, from: now) * 60 + calendar.component(.minute, from: now)
            stats.timeline[minute] = code
        }

        state = new
        problem = nil
        problemIsCamera = false
        if now.timeIntervalSince(lastSave) > 30 {
            lastSave = now
            stats.save()
        }
    }

    func flush() { stats.save() }

    /// Рекорд сидения без перерыва из счётчика движка. Пока экран погашен, движок ещё не знает, что вас не было
    /// (сон, ночь за KeepingYouAwake): его sitting_s растёт всю ночь, поэтому тёмный экран в рекорд не берём,
    /// а сидеть дольше, чем идёт сегодняшний день, нельзя.
    static func longest(_ current: Double, _ s: EngineState, minuteOfDay: Int) -> Double {
        guard let sitting = s.sitting, !s.suspended else { return current }
        return max(current, min(sitting, Double(minuteOfDay * 60)))
    }

    /// Код минуты для шкалы дня; nil: минуту не записываем (камеры нет, или экран погас и данных нет).
    /// Погасший экран при висящей карточке «пора пройтись»: 6 «без нагляду» (движок такой промежуток в перерыв не зачтёт,
    /// и серию сидения он не рвёт). Без карточки минута остаётся 0, как раньше с закрытым ноутбуком.
    static func timelineCode(_ s: EngineState) -> UInt8? {
        guard s.camera else { return nil }
        if s.suspended { return s.overdue ? 6 : nil }
        return s.paused ? 4 : s.quiet ? 3 : (s.standing || s.sitting == nil) ? 2 : s.overdue ? 5 : 1
    }
}

struct PopoverActions {
    var pause: (Int) -> Void = { _ in }  // минуты
    var resume: () -> Void
    var walk: () -> Void
    var settings: () -> Void
    var stats: () -> Void
    var openCamera: () -> Void
}

// MARK: строительные блоки

/// Плитка: мягкая подложка со скруглением, единая для всех блоков.
struct Tile<Content: View>: View {
    let content: Content
    init(@ViewBuilder _ content: () -> Content) { self.content = content() }

    var body: some View {
        content
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(RoundedRectangle(cornerRadius: 14, style: .continuous).fill(Color.primary.opacity(0.05)))
    }
}

/// Карточка-подсказка к графикам: заголовок (когда), строки «цвет · что · сколько». Сама позиционируется над точкой наведения
/// и не вылезает за края графика.
struct ChartTooltip: View {
    struct Row: Identifiable { let id = UUID(); let color: Color; let name: String; let value: String }
    let title: String
    let rows: [Row]
    static let width: CGFloat = 176

    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            Text(title).font(.system(size: 11, weight: .medium)).foregroundStyle(.secondary).monospacedDigit()
            ForEach(rows) { row in
                HStack(spacing: 7) {
                    Circle().fill(row.color).frame(width: 8, height: 8)
                    Text(row.name).font(.system(size: 12, weight: .medium))
                    Spacer(minLength: 14)
                    Text(row.value).font(.system(size: 12, weight: .semibold, design: .rounded)).monospacedDigit()
                }
            }
        }
        .padding(.horizontal, 11).padding(.vertical, 8)
        .frame(width: ChartTooltip.width, alignment: .leading)
        .fixedSize(horizontal: false, vertical: true)
        .background(
            RoundedRectangle(cornerRadius: 11, style: .continuous)
                .fill(.regularMaterial)
                .overlay(RoundedRectangle(cornerRadius: 11, style: .continuous).strokeBorder(Color.primary.opacity(0.1), lineWidth: 0.5))
                .shadow(color: .black.opacity(0.22), radius: 9, y: 3)
        )
    }
}

/// Слой подсказки над графиком: низ карточки на 8 pt выше верхнего края графика, по горизонтали за курсором, но в пределах графика.
/// Отдельный слой (не внутри зоны наведения), чтобы карточка не двигала и не перекрывала то, на что наведён курсор.
struct TooltipLayer<Tip: View>: View {
    let x: CGFloat
    let tip: Tip

    var body: some View {
        GeometryReader { geo in
            ZStack(alignment: .bottomLeading) {
                tip.offset(x: min(max(x - ChartTooltip.width / 2, 0), max(0, geo.size.width - ChartTooltip.width)), y: -8)
            }
            .frame(width: geo.size.width, height: 0, alignment: .bottomLeading)
        }
        .allowsHitTesting(false)
    }
}

struct TileButtonStyle: ButtonStyle {
    var prominent = false
    var tint = Palette.orange

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.callout.weight(.medium))
            .padding(.vertical, 8)
            .frame(maxWidth: .infinity)
            .foregroundStyle(prominent ? Color.white : Color.primary)
            .background(RoundedRectangle(cornerRadius: 10, style: .continuous)
                .fill(prominent ? tint : Color.primary.opacity(configuration.isPressed ? 0.14 : 0.07)))
            .opacity(configuration.isPressed ? 0.85 : 1)
    }
}

/// Что показывать в кольце.
struct RingDisplay {
    var symbol = "figure.seated.side"
    var big = "—"
    var caption = tr("вас немає за столом")
    var fraction = 0.0
    var color = Palette.grey

    init(_ s: EngineState) {
        let sitting = s.sitting ?? 0
        let ratio = min(1, sitting / max(s.limit, 1))
        if s.suspended {
            symbol = "moon.zzz"
            big = tr("Сон")
            caption = tr("камеру закрито, поки екран вимкнений")
            fraction = ratio
        } else if s.paused {
            symbol = "pause.fill"
            big = tr("Пауза")
            caption = s.pausedUntil.map { tr("до ") + DateFormatter.localizedString(from: $0, dateStyle: .none, timeStyle: .short) } ?? ""
            fraction = ratio
        } else if s.quiet && !s.inCall && s.callLeft != nil {
            symbol = "bell.slash.fill"
            big = tr("Після дзвінка")
            caption = tr("ще \(clockText(Double(s.callLeft ?? 0))) тиші, потім нагадаю")
            fraction = ratio
            color = Palette.violet
        } else if s.quiet {
            symbol = "phone.fill"
            big = tr("Дзвінок")
            caption = tr("мовчу, час іде в сидіння")
            fraction = ratio
            color = Palette.violet
        } else if s.standing {
            symbol = "figure.walk"
            big = clockText(s.progress)
            caption = tr("до зарахування ще \(clockText(max(0, s.breakSeconds - s.progress)))")
            if !s.overdue { caption += tr("\nсидіння на паузі \(clockText(sitting))") }
            fraction = min(1, s.progress / max(s.breakSeconds, 1))
            color = Palette.green
        } else if s.overdue {
            symbol = "figure.walk"
            big = clockText(sitting)
            caption = tr("час пройтись!")
            fraction = 1
            color = Palette.orange
        } else if s.sitting != nil {
            big = clockText(sitting)
            caption = tr("до нагадування \(clockText(max(0, s.limit - sitting)))")
            if s.progress >= s.minAway { caption += tr("\nвідпочинок \(clockText(s.progress)) із \(clockText(s.breakSeconds))") }
            fraction = ratio
            color = Palette.blue
        }
    }
}

struct RingView: View {
    let display: RingDisplay

    var body: some View {
        ZStack {
            Circle().stroke(Color.primary.opacity(0.08), lineWidth: 9)
            Circle()
                .trim(from: 0, to: max(0.001, display.fraction))
                .stroke(AngularGradient(colors: [display.color.opacity(0.45), display.color],
                                        center: .center, startAngle: .degrees(0), endAngle: .degrees(360 * max(0.05, display.fraction))),
                        style: StrokeStyle(lineWidth: 9, lineCap: .round))
                .rotationEffect(.degrees(-90))
                .shadow(color: display.color.opacity(0.35), radius: 6)
                .animation(.easeInOut(duration: 0.4), value: display.fraction)
            VStack(spacing: 3) {
                Image(systemName: display.symbol)
                    .font(.system(size: 17, weight: .semibold))
                    .foregroundStyle(display.color)
                Text(display.big)
                    .font(.system(size: 36, weight: .semibold, design: .rounded))
                    .monospacedDigit()
                    .minimumScaleFactor(0.6)
                Text(display.caption)
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                    .multilineTextAlignment(.center)
                    .padding(.horizontal, 22)
            }
        }
        .frame(width: 176, height: 176)
        .padding(.vertical, 4)
    }
}

struct StatusPill: View {
    let state: EngineState

    private var dot: Color {
        if !state.camera { return Palette.grey }
        if state.standing { return Palette.green }  // вы ушли: это не тревога
        return state.seen || state.typing ? Palette.green : Palette.orange
    }

    private var text: String {
        if !state.camera { return tr("Камера: пауза") }
        if state.standing && !state.seen { return tr("Вас немає за столом") }
        if state.seen { return tr("Бачу вас за столом") + (state.distance.map { tr(" · \($0) см") } ?? "") }
        if state.typing { return tr("Бачу, що ви працюєте") }
        return tr("Не бачу вас")
    }

    var body: some View {
        HStack(spacing: 7) {
            Circle().fill(dot).frame(width: 8, height: 8).shadow(color: dot.opacity(0.6), radius: 3)
            Text(text).font(.callout).monospacedDigit()
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 6)
        .background(Capsule().fill(Color.primary.opacity(0.06)))
    }
}

/// Когда пора пройтись: идея, что сделать.
struct NowTile: View {
    let state: EngineState
    let walk: () -> Void

    var body: some View {
        Tile {
            VStack(alignment: .leading, spacing: 10) {
                HStack(alignment: .top, spacing: 8) {
                    Image(systemName: "lightbulb.fill").foregroundStyle(Palette.orange).font(.callout)
                    Text((state.ideaText ?? tr("пройдіться до кухні й назад.")).capitalizedFirst)
                        .font(.callout)
                        .fixedSize(horizontal: false, vertical: true)
                }
                if state.walking {
                    Label(tr("Прогулянка почалась: відлучки від 5 с зараховуються"), systemImage: "checkmark.circle.fill")
                        .font(.footnote)
                        .foregroundStyle(Palette.green)
                } else {
                    Button { walk() } label: { Label(tr("Іду гуляти"), systemImage: "figure.walk") }
                        .buttonStyle(TileButtonStyle(prominent: true))
                }
            }
        }
    }
}

extension String {
    var capitalizedFirst: String { prefix(1).uppercased() + dropFirst() }
}

/// Паузы из интерфейса убраны (чтобы не было соблазна). Плитка нужна лишь затем, чтобы снять уже идущую паузу.
/// Чип быстрого выбора: мягкая плитка, при наведении подсвечивается синим.
struct ChipStyle: ButtonStyle {
    var tint = Palette.blue
    @State private var hover = false

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 13, weight: .semibold, design: .rounded))
            .foregroundStyle(hover ? tint : Color.primary)
            .frame(maxWidth: .infinity, minHeight: 34)
            .background(RoundedRectangle(cornerRadius: 10, style: .continuous)
                .fill(hover ? tint.opacity(0.14) : Color.primary.opacity(configuration.isPressed ? 0.14 : 0.07)))
            .overlay(RoundedRectangle(cornerRadius: 10, style: .continuous).strokeBorder(hover ? tint.opacity(0.45) : .clear, lineWidth: 1))
            .onHover { hover = $0 }
    }
}

struct PauseTile: View {
    enum Mode { case closed, options, custom }
    let actions: PopoverActions
    var paused = true
    static var previewMode: Mode?  // только для снимков вёрстки
    @State private var mode = PauseTile.previewMode ?? Mode.closed
    @State private var minutes = 20

    /// Минут до конца суток: «до кінця дня».
    private var minutesToMidnight: Int {
        let now = Date()
        return max(1, Int((Calendar.current.startOfDay(for: now).addingTimeInterval(86400).timeIntervalSince(now) / 60).rounded(.up)))
    }

    private func start(_ minutes: Int) {
        mode = .closed
        actions.pause(minutes)
    }

    private var customText: String { minutes >= 60 ? tr("\(minutes / 60) год \(minutes % 60) хв") : tr("\(minutes) хв") }

    /// Заголовок раскрытой плитки: вся строка кнопка, нажатие сворачивает (как «Пауза» в свёрнутом виде), попадать в крестик не нужно.
    private func header(_ title: String) -> some View {
        Button { mode = .closed } label: {
            HStack {
                Label(title, systemImage: "pause.fill").font(.footnote).foregroundStyle(.secondary)
                Spacer()
                Image(systemName: "chevron.up").font(.system(size: 10, weight: .bold)).foregroundStyle(.tertiary)
            }
            .padding(.vertical, 4)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }

    var body: some View {
        Tile {
            if paused {
                Button { actions.resume() } label: { Label(tr("Продовжити"), systemImage: "play.fill") }
                    .buttonStyle(TileButtonStyle(prominent: true, tint: Palette.blue))
            } else {
                switch mode {
                case .closed:
                    Button { mode = .options } label: {
                        HStack {
                            Label(tr("Пауза"), systemImage: "pause.fill").font(.callout.weight(.medium))
                            Spacer()
                            Image(systemName: "chevron.down").font(.system(size: 10, weight: .bold)).foregroundStyle(.tertiary)
                        }
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                case .options:
                    VStack(spacing: 10) {
                        header(tr("Поставити на паузу на…"))
                        LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 8), count: 3), spacing: 8) {
                            Button(tr("5 хв")) { start(5) }
                            Button(tr("15 хв")) { start(15) }
                            Button(tr("30 хв")) { start(30) }
                            Button(tr("1 год")) { start(60) }
                            Button(tr("2 год")) { start(120) }
                            Button(tr("Свій час")) { mode = .custom }
                        }
                        .buttonStyle(ChipStyle())
                        Button { start(minutesToMidnight) } label: { Label(tr("До кінця дня"), systemImage: "moon.stars") }
                            .buttonStyle(ChipStyle(tint: Palette.violet))
                    }
                case .custom:
                    VStack(spacing: 12) {
                        header(tr("Своя пауза"))
                        HStack(spacing: 12) {
                            Button { minutes = max(1, minutes - (minutes > 60 ? 15 : 5)) } label: { Image(systemName: "minus") }
                                .buttonStyle(ChipStyle()).frame(width: 44)
                            Text(customText)
                                .font(.system(size: 22, weight: .semibold, design: .rounded)).monospacedDigit()
                                .frame(maxWidth: .infinity)
                            Button { minutes = min(720, minutes + (minutes >= 60 ? 15 : 5)) } label: { Image(systemName: "plus") }
                                .buttonStyle(ChipStyle()).frame(width: 44)
                        }
                        Button(tr("Почати паузу")) { start(minutes) }
                            .buttonStyle(TileButtonStyle(prominent: true, tint: Palette.blue))
                    }
                }
            }
        }
    }
}

/// Смена за день одной полоской: сидели, ходили, звонки, паузы.
struct DayChart: View {
    static var nowOverride: Int?  // для снимков: «сейчас» в минутах суток, чтобы образец дня выглядел одинаково в любое время
    let timeline: [UInt8]
    var onDetails: (() -> Void)?  // тихая ссылка «Докладніше» к подробной статистике
    @State private var hover: (x: CGFloat, code: UInt8, from: Int, to: Int)?

    private static func color(_ code: UInt8) -> Color {
        switch code {
        case 1: return Palette.blue
        case 2: return Palette.green
        case 3: return Palette.violet
        case 5: return Palette.orange
        default: return Palette.grey
        }
    }

    /// Окно графика в минутах суток: от первой записи до «сейчас», не короче четверти часа. Полоска всегда заполнена до правого края,
    /// а не тонкая полоска в шестичасовой шкале в начале дня.
    private var window: (lo: Int, hi: Int) {
        let calendar = Calendar.current
        let now = DayChart.nowOverride ?? (calendar.component(.hour, from: Date()) * 60 + calendar.component(.minute, from: Date()) + 1)
        let first = timeline.firstIndex(where: { $0 != 0 }) ?? max(0, now - 30)
        let hi = min(1440, now)
        return (max(0, min(first, hi - 15)), hi)
    }

    private func label(_ minute: Int) -> String { String(format: "%02d:%02d", minute / 60 % 24, minute % 60) }

    private static func name(_ code: UInt8) -> String {
        switch code {
        case 1: return tr("Сиділи")
        case 2: return tr("Перерва, не за столом")
        case 3: return tr("Дзвінок")
        case 5: return tr("Сиділи понад ліміт")
        default: return tr("Пауза")
        }
    }

    /// Отрезок одного состояния, на который указывает курсор: границы в минутах суток.
    private func segment(at x: CGFloat, width: CGFloat, range: (lo: Int, hi: Int)) -> (code: UInt8, from: Int, to: Int)? {
        guard timeline.count == 1440, width > 0 else { return nil }
        let minute = range.lo + Int(x / width * CGFloat(range.hi - range.lo))
        guard minute >= range.lo, minute < range.hi, timeline[minute] != 0 else { return nil }
        let code = timeline[minute]
        var from = minute, to = minute + 1
        while from > 0 && timeline[from - 1] == code { from -= 1 }
        while to < 1440 && timeline[to] == code { to += 1 }
        return (code, from, to)
    }

    private func legend(_ color: Color, _ text: String) -> some View {
        HStack(spacing: 4) {
            Circle().fill(color).frame(width: 6, height: 6)
            Text(text).font(.caption2).foregroundStyle(.secondary)
        }
    }

    var body: some View {
        let range = window
        Tile {
            VStack(alignment: .leading, spacing: 7) {
                HStack {
                    Label(tr("День"), systemImage: "chart.bar.xaxis").font(.footnote).foregroundStyle(.secondary)
                    Spacer()
                    if let onDetails = onDetails {
                        Button(action: onDetails) {
                            HStack(spacing: 2) { Text(tr("Докладніше")); Image(systemName: "chevron.right").font(.system(size: 8, weight: .bold)) }
                                .font(.caption2).foregroundStyle(.tertiary)
                        }
                        .buttonStyle(.plain)
                        .help(tr("Статистика за день"))
                    }
                }
                Canvas { context, size in
                    let shape = Path(roundedRect: CGRect(origin: .zero, size: size), cornerRadius: 6)
                    context.fill(shape, with: .color(.primary.opacity(0.07)))
                    guard timeline.count == 1440 else { return }
                    var clipped = context
                    clipped.clip(to: shape)
                    let step = size.width / CGFloat(range.hi - range.lo)
                    var i = range.lo
                    while i < range.hi {
                        let code = timeline[i]
                        var j = i
                        while j < range.hi && timeline[j] == code { j += 1 }
                        if code != 0 {
                            let dimmed = hover.map { !($0.from <= i && j <= $0.to) } ?? false
                            clipped.fill(Path(CGRect(x: CGFloat(i - range.lo) * step, y: 0, width: CGFloat(j - i) * step + 0.5, height: size.height)),
                                         with: .color(DayChart.color(code).opacity(dimmed ? 0.35 : 1)))
                        }
                        i = j
                    }
                }
                .frame(height: 16)
                .overlay(
                    GeometryReader { geo in
                        Color.clear
                            .contentShape(Rectangle())
                            .onContinuousHover { phase in
                                switch phase {
                                case .active(let point):
                                    if let seg = segment(at: point.x, width: geo.size.width, range: range) {
                                        hover = (point.x, seg.code, seg.from, seg.to)
                                    } else { hover = nil }
                                case .ended: hover = nil
                                }
                            }
                    }
                )
                .overlay(alignment: .topLeading) {
                    if let hover = hover {
                        TooltipLayer(x: hover.x, tip: ChartTooltip(
                            title: "\(label(hover.from)) – \(label(hover.to))",
                            rows: [.init(color: DayChart.color(hover.code), name: DayChart.name(hover.code),
                                         value: spanText(Double((hover.to - hover.from) * 60)))]))
                    }
                }
                HStack {
                    Text(label(range.lo))
                    Spacer()
                    Text(label((range.lo + range.hi) / 2))
                    Spacer()
                    Text(tr("зараз"))
                }
                .font(.caption2).foregroundStyle(.secondary).monospacedDigit()
                HStack(spacing: 10) {
                    legend(Palette.blue, tr("сидіння"))
                    legend(Palette.green, tr("перерва"))
                    legend(Palette.violet, tr("дзвінок"))
                    if timeline.contains(5) { legend(Palette.orange, tr("понад ліміт")) }
                }
            }
        }
    }
}

/// Плитка с числом: заголовок (иконка справа, чтобы левый край всех строк совпадал), число и короткое пояснение.
struct StatTile: View {
    let icon: String
    let title: String
    let value: String
    let caption: String

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack {
                Text(title).font(.footnote).foregroundStyle(.secondary).lineLimit(1)
                Spacer(minLength: 4)
                Image(systemName: icon).font(.footnote).foregroundStyle(.secondary)
            }
            Text(value).font(.system(.title3, design: .rounded).weight(.semibold)).monospacedDigit().minimumScaleFactor(0.7).lineLimit(1)
            Text(caption).font(.caption2).foregroundStyle(.secondary).lineLimit(1)
        }
        .padding(10)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 12, style: .continuous).fill(Color.primary.opacity(0.05)))
    }
}

struct StatsTiles: View {
    let stats: DayStats
    var goal = 0.0

    var body: some View {
        HStack(spacing: 8) {
            StatTile(icon: "figure.walk", title: tr("Перерви"), value: "\(stats.breaks)", caption: goal > 0 ? (Double(stats.breaks) >= goal ? tr("мета ✓") : tr("мета: \(Int(goal))")) : tr("зараховано"))
            StatTile(icon: "clock", title: tr("Сидіння"), value: spanText(stats.sitting), caption: tr("за сьогодні"))
            StatTile(icon: "timer", title: tr("Рекорд"), value: spanText(Double(DaySummary(stats).longestMin * 60)), caption: tr("без перерви"))
        }
        .fixedSize(horizontal: false, vertical: true)
    }
}

struct ProblemView: View {
    let text: String
    let showCamera: Bool
    let openCamera: () -> Void

    var body: some View {
        Tile {
            VStack(spacing: 10) {
                Image(systemName: "exclamationmark.triangle.fill").font(.system(size: 30)).foregroundStyle(Palette.orange)
                Text(text).font(.callout).multilineTextAlignment(.center).fixedSize(horizontal: false, vertical: true)
                if showCamera {
                    Button { openCamera() } label: { Label(tr("Відкрити налаштування камери"), systemImage: "camera") }
                        .buttonStyle(TileButtonStyle(prominent: true, tint: Palette.blue))
                }
            }
            .frame(maxWidth: .infinity)
        }
    }
}

struct PopoverView: View {
    @ObservedObject var model: HostModel
    let actions: PopoverActions

    var body: some View {
        VStack(spacing: 12) {
            HStack(spacing: 8) {
                Image(nsImage: NSApp.applicationIconImage).resizable().frame(width: 24, height: 24)
                Text(tr("Час пройтись")).font(.headline)
                Spacer()
                Button { actions.settings() } label: {
                    Image(systemName: "gearshape").imageScale(.large).foregroundStyle(.secondary)
                }
                .buttonStyle(.plain)
                .help(tr("Налаштування"))
            }
            if let problem = model.problem {
                ProblemView(text: problem, showCamera: model.problemIsCamera, openCamera: actions.openCamera)
            } else {
                RingView(display: RingDisplay(model.state))
                StatusPill(state: model.state)
                if model.state.overdue && model.state.away == nil { NowTile(state: model.state, walk: actions.walk) }
                PauseTile(actions: actions, paused: model.state.paused)
            }
            DayChart(timeline: model.stats.timeline, onDetails: actions.stats)
            StatsTiles(stats: model.stats, goal: model.goal)
        }
        .padding(16)
        .frame(width: 320)
        .fixedSize(horizontal: false, vertical: true)
    }
}

/// Для проверки вёрстки без экрана: поповер в нескольких состояниях в PNG (--snapshot-popover BASE → BASE_<имя>.png).
func snapshotPopover(to base: String) -> Never {
    DayChart.nowOverride = 14 * 60 + 31
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    let actions = PopoverActions(resume: {}, walk: {}, settings: {}, stats: {}, openCamera: {})

    func state(_ patch: (inout EngineState) -> Void) -> EngineState {
        var s = EngineState()
        s.camera = true
        patch(&s)
        return s
    }
    // Образец дня: с 9:00 до 14:30 то сидение, то перерывы, один звонок и одна пауза.
    var timeline = [UInt8](repeating: 0, count: 1440)
    func fill(_ from: Int, _ to: Int, _ code: UInt8) { for i in from..<to { timeline[i] = code } }
    fill(9 * 60, 9 * 60 + 52, 1); fill(9 * 60 + 52, 10 * 60 + 2, 2); fill(10 * 60 + 2, 10 * 60 + 50, 1)
    fill(10 * 60 + 50, 10 * 60 + 58, 2); fill(10 * 60 + 58, 11 * 60 + 40, 1); fill(11 * 60 + 40, 12 * 60 + 20, 3)
    fill(12 * 60 + 20, 13 * 60 + 5, 2); fill(13 * 60 + 5, 13 * 60 + 40, 1); fill(13 * 60 + 40, 13 * 60 + 55, 4)
    fill(13 * 60 + 55, 14 * 60 + 30, 1)

    let cases: [(String, EngineState, String?)] = [
        ("sitting", state { $0.sitting = 1932; $0.seen = true; $0.distance = 78 }, nil),
        ("overdue", state { $0.sitting = 2810; $0.overdue = true; $0.seen = true; $0.distance = 80; $0.ideaText = tr("випийте склянку води.") }, nil),
        ("walk", state { $0.sitting = 2900; $0.overdue = true; $0.away = 95; $0.progress = 95 }, nil),
        ("workstand", state { $0.sitting = 1200; $0.away = 95; $0.progress = 95; $0.camera = true }, nil),
        ("credit", state { $0.sitting = 1500; $0.progress = 190; $0.seen = true; $0.distance = 80 }, nil),
        ("glance", state { $0.sitting = 1500; $0.away = 12; $0.progress = 12 }, nil),
        ("shortday", state { $0.sitting = 1200; $0.seen = true; $0.distance = 80 }, nil),
        ("pause_options", state { $0.sitting = 1932; $0.seen = true; $0.distance = 78 }, nil),
        ("pause_custom", state { $0.sitting = 1932; $0.seen = true; $0.distance = 78 }, nil),
        ("paused", state { $0.sitting = 600; $0.paused = true; $0.pausedUntil = Date().addingTimeInterval(3000); $0.typing = true }, nil),
        ("problem", EngineState(), tr("Камеру не дозволено. Без неї програма не бачить, чи ви за столом.")),
    ]
    for (name, engineState, problem) in cases {
        let model = HostModel()
        model.state = engineState
        var shown = timeline
        if name == "shortday" {  // начало дня: данных на двадцать минут
            let calendar = Calendar.current
            let now = calendar.component(.hour, from: Date()) * 60 + calendar.component(.minute, from: Date())
            shown = [UInt8](repeating: 0, count: 1440)
            for i in max(0, now - 20)...now { shown[i] = i == now - 8 ? 2 : 1 }
        }
        model.stats = DayStats(day: DayStats.today(), breaks: 3, sitting: 15000, longest: 3120, timeline: shown)
        model.problem = problem
        model.problemIsCamera = problem != nil
        PauseTile.previewMode = name == "pause_options" ? .options : name == "pause_custom" ? .custom : nil
        let hosting = NSHostingView(rootView: PopoverView(model: model, actions: actions))
        hosting.frame = NSRect(origin: .zero, size: hosting.fittingSize)
        let window = NSWindow(contentRect: hosting.frame, styleMask: [.borderless], backing: .buffered, defer: false)
        window.contentView = hosting
        RunLoop.current.run(until: Date().addingTimeInterval(0.4))
        hosting.layoutSubtreeIfNeeded()
        guard let rep = hosting.bitmapImageRepForCachingDisplay(in: hosting.bounds) else { continue }
        hosting.cacheDisplay(in: hosting.bounds, to: rep)
        if let png = rep.representation(using: .png, properties: [:]) {
            try? png.write(to: URL(fileURLWithPath: "\(base)_\(name).png"))
        }
    }
    exit(0)
}
