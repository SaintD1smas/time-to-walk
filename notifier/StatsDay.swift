// Подробная статистика за день: окно открывается тихой ссылкой «Докладніше» в поповере и пунктом правого меню.
// Все числа берутся из минутной шкалы дня (stats.json): кадры и содержимое экрана не записываются.

import SwiftUI

extension DayStats {
    /// Сколько минут дня заняло состояние: 1 сидите, 2 не за столом, 3 дзвінок, 4 пауза, 5 сидите понад ліміт.
    func minutes(_ code: UInt8) -> Int { timeline.reduce(0) { $0 + ($1 == code ? 1 : 0) } }

    /// Отрезки сидения без перерыва, минуты каждого: считаются по шкале дня, а не по счётчику движка (тот обнуляется
    /// при каждом перезапуске приложения). Перерыв здесь: от breakMin минут подряд «не за столом» или без данных
    /// (ноутбук закрыт); более короткие отлучки отрезок не рвут, но и в него не входят.
    func sittingStreaks(breakMin: Int = 5) -> [Int] {
        guard let first = firstMinute, let last = lastMinute else { return [] }
        var streaks: [Int] = [], current = 0, rest = 0
        for minute in first...last {
            if timeline[minute] == 6 { continue }  // без нагляду: ни сидение, ни отдых
            if timeline[minute] == 0 || timeline[minute] == 2 {
                rest += 1
            } else {
                if rest >= breakMin, current > 0 { streaks.append(current); current = 0 }
                rest = 0
                current += 1
            }
        }
        if current > 0 { streaks.append(current) }
        return streaks
    }

    var firstMinute: Int? { timeline.firstIndex(where: { $0 != 0 }) }
    var lastMinute: Int? { timeline.lastIndex(where: { $0 != 0 }) }

    /// Минуты каждого состояния по часам: от первого часа с данными до последнего.
    func hourly() -> [(hour: Int, counts: [Int])] {
        guard let first = firstMinute, let last = lastMinute else { return [] }
        return (first / 60...last / 60).map { hour in
            var counts = [0, 0, 0, 0, 0]
            for minute in hour * 60..<(hour + 1) * 60 where timeline[minute] >= 1 && timeline[minute] <= 5 { counts[Int(timeline[minute]) - 1] += 1 }
            return (hour, counts)
        }
    }
}

private func clockOfDay(_ minute: Int) -> String { String(format: "%02d:%02d", minute / 60, minute % 60) }

private func minutesText(_ minutes: Int) -> String { spanText(Double(minutes * 60)) }

/// Столбики по часам: сколько минут каждого часа вы сидели, были не за столом, на дзвінку и на паузе.
private struct HourlyBars: View {
    let hours: [(hour: Int, counts: [Int])]
    private let colors: [Color] = [Palette.blue, Palette.green, Palette.violet, Palette.grey, Palette.orange]
    private let order = [0, 4, 1, 2, 3]  // снизу вверх: сидите, понад ліміт, не за столом, дзвінок, пауза
    private let names = [tr("Сиділи"), tr("Не за столом"), tr("Дзвінок"), tr("Пауза"), tr("Понад ліміт")]
    @State private var hovered: Int?
    @State private var hoverX: CGFloat = 0

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Canvas { context, size in
                guard !hours.isEmpty else { return }
                let slot = size.width / CGFloat(hours.count)
                let barWidth = min(26, slot * 0.62)
                for (index, entry) in hours.enumerated() {
                    var top = size.height
                    if hovered == index {
                        let column = CGRect(x: slot * CGFloat(index) + 2, y: 0, width: slot - 4, height: size.height)
                        context.fill(Path(roundedRect: column, cornerRadius: 6), with: .color(.primary.opacity(0.06)))
                    }
                    for code in order where entry.counts[code] > 0 {
                        let count = entry.counts[code]
                        let height = size.height * CGFloat(count) / 60
                        top -= height
                        let rect = CGRect(x: slot * CGFloat(index) + (slot - barWidth) / 2, y: top, width: barWidth, height: height)
                        context.fill(Path(roundedRect: rect, cornerRadius: 2), with: .color(colors[code]))
                    }
                }
            }
            .frame(height: 96)
            .overlay(
                GeometryReader { geo in
                    Color.clear
                        .contentShape(Rectangle())
                        .onContinuousHover { phase in
                            switch phase {
                            case .active(let point):
                                let index = Int(point.x / (geo.size.width / CGFloat(max(1, hours.count))))
                                hovered = hours.indices.contains(index) ? index : nil
                                hoverX = point.x
                            case .ended: hovered = nil
                            }
                        }
                }
            )
            .overlay(alignment: .topLeading) {
                if let index = hovered, hours.indices.contains(index) {
                    TooltipLayer(x: hoverX, tip: ChartTooltip(
                        title: String(format: "%02d:00 – %02d:00", hours[index].hour, hours[index].hour + 1),
                        rows: order.filter { hours[index].counts[$0] > 0 }.map {
                            .init(color: colors[$0], name: names[$0], value: minutesText(hours[index].counts[$0]))
                        }))
                }
            }
            HStack(spacing: 0) {
                ForEach(hours, id: \.hour) { entry in
                    Text(String(format: "%02d", entry.hour)).frame(maxWidth: .infinity)
                }
            }
            .font(.caption2).foregroundStyle(.secondary).monospacedDigit()
        }
    }
}

/// 1 день, 2 дні, 5 днів.
private func daysWord(_ n: Int) -> String {
    L10n.plural(n, "день", "дні", "днів")
}

private func scoreColor(_ score: Int?) -> Color {
    guard let score = score else { return Palette.grey }
    return score >= 80 ? Palette.green : score >= 60 ? Palette.blue : score >= 40 ? Palette.orange : Color(red: 0.84, green: 0.25, blue: 0.22)
}

/// Оценка дня: кольцо с баллом, вывод, сравнение с прошлыми днями; по нажатию раскрывается, из чего она сложилась.
private struct ScoreTile: View {
    let title: String
    let score: Int?
    let note: String
    var comparison: String?
    var parts: [ScorePart] = []
    @State private var showSources = false
    @State private var expanded = ProcessInfo.processInfo.environment["PORA_SNAPSHOT_EXPAND"] != nil  // для снимков вёрстки

    var body: some View {
        Tile {
            VStack(alignment: .leading, spacing: 12) {
                HStack(spacing: 14) {
                    ZStack {
                        Circle().stroke(Color.primary.opacity(0.08), lineWidth: 7)
                        Circle().trim(from: 0, to: CGFloat(score ?? 0) / 100)
                            .stroke(scoreColor(score), style: StrokeStyle(lineWidth: 7, lineCap: .round))
                            .rotationEffect(.degrees(-90))
                        Text(score.map(String.init) ?? "–").font(.system(size: 24, weight: .semibold, design: .rounded)).monospacedDigit()
                    }
                    .frame(width: 68, height: 68)
                    VStack(alignment: .leading, spacing: 4) {
                        Text(title).font(.callout.weight(.semibold)).fixedSize(horizontal: false, vertical: true)
                        if let comparison = comparison {
                            Text(comparison).font(.caption.weight(.medium)).foregroundStyle(scoreColor(score)).fixedSize(horizontal: false, vertical: true)
                        }
                        Text(note).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                    }
                    Spacer(minLength: 0)
                    if !parts.isEmpty {
                        Image(systemName: expanded ? "chevron.up" : "chevron.down").font(.footnote).foregroundStyle(.tertiary)
                    }
                }
                if expanded {
                    VStack(spacing: 9) {
                        ForEach(Array(parts.enumerated()), id: \.offset) { _, part in
                            VStack(alignment: .leading, spacing: 4) {
                                HStack {
                                    Text(part.title).font(.callout)
                                    Spacer()
                                    Text(tr("\(part.got) з \(part.max)")).font(.callout.weight(.semibold)).monospacedDigit()
                                }
                                GeometryReader { geo in
                                    ZStack(alignment: .leading) {
                                        Capsule().fill(Color.primary.opacity(0.08))
                                        Capsule().fill(scoreColor(part.max == 0 ? nil : part.got * 100 / part.max))
                                            .frame(width: geo.size.width * CGFloat(part.got) / CGFloat(max(1, part.max)))
                                    }
                                }
                                .frame(height: 5)
                                Text(part.note).font(.caption).foregroundStyle(.secondary)
                            }
                        }
                    }
                    Button { withAnimation(.easeInOut(duration: 0.2)) { showSources.toggle() } } label: {
                        HStack(spacing: 4) {
                            Text(tr("На чому це засновано")).font(.caption.weight(.semibold))
                            Image(systemName: showSources ? "chevron.up" : "chevron.down").font(.system(size: 8, weight: .bold))
                            Spacer()
                        }
                        .foregroundStyle(.secondary)
                    }
                    .buttonStyle(.plain)
                    if showSources {
                        VStack(alignment: .leading, spacing: 5) {
                            ForEach(Array(Insights.sources.enumerated()), id: \.offset) { _, source in
                                (Text(source.title + ": ").font(.caption2.weight(.semibold)) + Text(source.note).font(.caption2))
                                    .foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                            }
                            Text(tr("Орієнтири з досліджень, а не медична порада.")).font(.caption2).foregroundStyle(.tertiary)
                        }
                    }
                }
            }
        }
        .contentShape(Rectangle())
        .onTapGesture { if !parts.isEmpty { withAnimation(.easeInOut(duration: 0.2)) { expanded.toggle() } } }
        .help(parts.isEmpty ? "" : tr("Показати, з чого складається оцінка"))
    }
}

/// Поради; у деяких є кнопка, яка одразу змінює налаштування.
private struct TipsTile: View {
    let title: String
    let tips: [Tip]
    var apply: ((TipAction) -> Void)?
    @State private var applied: Set<String> = []

    private func icon(_ kind: Tip.Kind) -> (String, Color) {
        switch kind {
        case .good: return ("checkmark.circle.fill", Palette.green)
        case .warn: return ("arrow.up.circle.fill", Palette.orange)
        case .info: return ("info.circle.fill", Palette.grey)
        }
    }

    var body: some View {
        Tile {
            VStack(alignment: .leading, spacing: 12) {
                Label(title, systemImage: "lightbulb").font(.footnote).foregroundStyle(.secondary)
                ForEach(Array(tips.enumerated()), id: \.offset) { _, tip in
                    VStack(alignment: .leading, spacing: 7) {
                        HStack(alignment: .top, spacing: 8) {
                            Image(systemName: icon(tip.kind).0).foregroundStyle(icon(tip.kind).1).font(.callout)
                            Text(tip.text).font(.callout).fixedSize(horizontal: false, vertical: true)
                        }
                        if let action = tip.action, let apply = apply {
                            let done = applied.contains(action.label)
                            Button {
                                apply(action)
                                applied.insert(action.label)
                            } label: {
                                Label(done ? action.done : action.label, systemImage: done ? "checkmark" : "wand.and.stars")
                                    .font(.caption.weight(.semibold))
                                    .padding(.horizontal, 10).padding(.vertical, 5)
                                    .foregroundStyle(done ? Palette.green : Color.white)
                                    .background(Capsule().fill(done ? Palette.green.opacity(0.14) : Palette.blue))
                            }
                            .buttonStyle(.plain)
                            .disabled(done)
                            .padding(.leading, 26)
                        }
                    }
                }
            }
        }
    }
}

/// Семь дней: высота столбика это время за столом, оранжевая часть понад ліміт; под днём точка цвета оценки.
private struct WeekBars: View {
    let days: [(label: String, today: Bool, stats: DayStats?, score: Int?)]

    var body: some View {
        let summaries = days.map { $0.stats.map(DaySummary.init) }
        let peak = max(60, summaries.compactMap { $0?.sittingMin }.max() ?? 0)
        VStack(spacing: 6) {
            Canvas { context, size in
                let slot = size.width / CGFloat(days.count)
                let barWidth = min(30, slot * 0.6)
                for (index, summary) in summaries.enumerated() {
                    let x = slot * CGFloat(index) + (slot - barWidth) / 2
                    guard let summary = summary else {
                        context.fill(Path(roundedRect: CGRect(x: x, y: size.height - 4, width: barWidth, height: 4), cornerRadius: 2),
                                     with: .color(.primary.opacity(0.1)))
                        continue
                    }
                    let calm = size.height * CGFloat(summary.sittingMin - summary.overdueMin) / CGFloat(peak)
                    let over = size.height * CGFloat(summary.overdueMin) / CGFloat(peak)
                    context.fill(Path(roundedRect: CGRect(x: x, y: size.height - calm, width: barWidth, height: max(calm, 2)), cornerRadius: 3),
                                 with: .color(Palette.blue))
                    if over > 0 {
                        context.fill(Path(roundedRect: CGRect(x: x, y: size.height - calm - over, width: barWidth, height: over), cornerRadius: 3),
                                     with: .color(Palette.orange))
                    }
                }
            }
            .frame(height: 110)
            HStack(spacing: 0) {
                ForEach(Array(days.enumerated()), id: \.offset) { _, day in
                    VStack(spacing: 3) {
                        Text(day.label).font(.caption2.weight(day.today ? .bold : .regular)).foregroundStyle(day.today ? Color.primary : Color.secondary)
                        Circle().fill(scoreColor(day.score)).frame(width: 6, height: 6).opacity(day.score == nil ? 0.25 : 1)
                    }
                    .frame(maxWidth: .infinity)
                }
            }
        }
    }
}

struct StatsDayView: View {
    @ObservedObject var host: HostModel
    var pastDays: [DayStats]?  // для снимка; обычно история читается из файла
    var apply: ((Settings) -> Void)?  // применить совет: настройки сохраняются и уходят в движок
    @State private var settings = Settings.load()
    @State private var mode = 0
    @State private var history: [DayStats] = []

    init(host: HostModel, pastDays: [DayStats]? = nil, mode: Int = 0, settings: Settings = Settings.load(), apply: ((Settings) -> Void)? = nil) {
        self.host = host
        self.pastDays = pastDays
        self.apply = apply
        _settings = State(initialValue: settings)
        _mode = State(initialValue: mode)
    }

    private var dateText: String {
        let formatter = DateFormatter()
        formatter.locale = L10n.locale
        formatter.dateFormat = "d MMMM"
        return formatter.string(from: Date())
    }

    /// Последние семь дней по порядку, сегодняшний из живой статистики.
    private var week: [(label: String, today: Bool, stats: DayStats?, score: Int?)] {
        let calendar = Calendar.current
        let keyFormatter = DateFormatter()
        keyFormatter.dateFormat = "yyyy-MM-dd"
        let labelFormatter = DateFormatter()
        labelFormatter.locale = L10n.locale
        labelFormatter.dateFormat = "EE"
        let known = Dictionary(uniqueKeysWithValues: (pastDays ?? history).map { ($0.day, $0) })
        return (0..<7).reversed().map { back in
            let date = calendar.date(byAdding: .day, value: -back, to: Date()) ?? Date()
            let key = keyFormatter.string(from: date)
            let stats = back == 0 ? host.stats : known[key]
            let score = stats.flatMap { Insights.score(DaySummary($0)) }
            return (labelFormatter.string(from: date), back == 0, stats?.firstMinute == nil ? nil : stats, score)
        }
    }

    var body: some View {
        let stats = host.stats
        ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                HStack(alignment: .firstTextBaseline) {
                    Text(mode == 0 ? tr("Сьогодні, \(dateText)") : tr("Тиждень")).font(.system(.title3, design: .rounded).weight(.semibold))
                    Spacer()
                    if mode == 0, let first = stats.firstMinute, let last = stats.lastMinute {
                        Text("\(clockOfDay(first)) – \(clockOfDay(last))").font(.callout).foregroundStyle(.secondary).monospacedDigit()
                    }
                }
                Picker("", selection: $mode) {
                    Text(tr("День")).tag(0)
                    Text(tr("Тиждень")).tag(1)
                }
                .pickerStyle(.segmented)
                .labelsHidden()
                if mode == 0 { dayView(stats) } else { weekView() }
                Text(tr("Зберігаються лише ці числа. Кадри з камери й вміст екрана не записуються."))
                    .font(.caption).foregroundStyle(.secondary).padding(.horizontal, 4)
            }
            .padding(16)
        }
        .frame(width: 460)
        .onAppear { if pastDays == nil { history = History.load() } }
    }

    @ViewBuilder private func dayView(_ stats: DayStats) -> some View {
        let summary = DaySummary(stats)
        let score = Insights.score(summary)
        ScoreTile(title: Insights.verdict(score).title, score: score,
                  note: score == nil ? tr("Оцінка з’явиться, коли набереться пів години за столом.") : tr("Торкніться, щоб побачити, з чого вона складається."),
                  comparison: score.flatMap { Insights.comparison(score: $0, past: pastScores(), yesterday: dayKey(back: 1)) },
                  parts: Insights.parts(summary) ?? [])
        TipsTile(title: tr("Що покращити завтра"), tips: Insights.dayTips(stats, settings: settings), apply: apply == nil ? nil : { action in
            var updated = settings
            action.apply(to: &updated)
            settings = updated
            apply?(updated)
        })
        goalTile(stats)
        HStack(spacing: 8) {
            StatTile(icon: "clock", title: tr("Сидіння"), value: spanText(stats.sitting), caption: tr("за столом"))
            StatTile(icon: "figure.walk", title: tr("Не за столом"), value: minutesText(stats.minutes(2)), caption: tr("перерви й відсутність"))
            StatTile(icon: "phone", title: tr("Дзвінки"), value: minutesText(stats.minutes(3)), caption: tr("нагадування мовчали"))
        }
        .fixedSize(horizontal: false, vertical: true)
        HStack(spacing: 8) {
            StatTile(icon: "checkmark.circle", title: tr("Перерви"), value: "\(stats.breaks)", caption: tr("зараховано"))
            StatTile(icon: "timer", title: tr("Рекорд"), value: minutesText(DaySummary(stats).longestMin), caption: tr("без перерви"))
            if stats.minutes(4) > 0 { StatTile(icon: "pause.circle", title: tr("Пауза"), value: minutesText(stats.minutes(4)), caption: tr("була ввімкнена")) }
        }
        .fixedSize(horizontal: false, vertical: true)
        Tile {
            VStack(alignment: .leading, spacing: 8) {
                Label(tr("За годинами"), systemImage: "chart.bar").font(.footnote).foregroundStyle(.secondary)
                if stats.hourly().isEmpty {
                    Text(tr("Поки що немає даних")).font(.callout).foregroundStyle(.secondary)
                } else {
                    HourlyBars(hours: stats.hourly())
                    HStack(spacing: 10) {
                        legend(Palette.blue, tr("сидіння")); legend(Palette.orange, tr("понад ліміт")); legend(Palette.green, tr("не за столом"))
                        legend(Palette.violet, tr("дзвінок")); legend(Palette.grey, tr("пауза"))
                    }
                }
            }
        }
        DayChart(timeline: stats.timeline)
    }

    private func dayKey(back: Int) -> String {
        let formatter = DateFormatter()
        formatter.dateFormat = "yyyy-MM-dd"
        return formatter.string(from: Calendar.current.date(byAdding: .day, value: -back, to: Date()) ?? Date())
    }

    /// Оцінки минулих днів (без сьогодні) від старого до нового, для порівняння.
    private func pastScores() -> [(day: String, score: Int)] {
        let today = DayStats.today()
        return (pastDays ?? history).filter { $0.day != today }.sorted { $0.day < $1.day }.compactMap { day in
            Insights.score(DaySummary(day)).map { (day.day, $0) }
        }
    }

    /// Мета на день: сколько перерв из желаемого уже есть.
    @ViewBuilder private func goalTile(_ stats: DayStats) -> some View {
        let goal = Int(settings.goalBreaks)
        let done = min(stats.breaks, goal)
        Tile {
            VStack(alignment: .leading, spacing: 8) {
                HStack {
                    Label(tr("Мета на день"), systemImage: "flag.checkered").font(.footnote).foregroundStyle(.secondary)
                    Spacer()
                    Text(stats.breaks >= goal ? tr("виконано") : tr("ще \(goal - stats.breaks)")).font(.caption.weight(.semibold))
                        .foregroundStyle(stats.breaks >= goal ? Palette.green : Color.secondary)
                }
                HStack(spacing: 5) {
                    ForEach(0..<max(goal, 1), id: \.self) { index in
                        Capsule().fill(index < done ? Palette.green : Color.primary.opacity(0.1)).frame(height: 8)
                    }
                }
                Text(tr("Перерв зараховано: \(stats.breaks) із \(goal). Змінити мету можна в налаштуваннях.")).font(.caption).foregroundStyle(.secondary)
            }
        }
    }

    @ViewBuilder private func weekView() -> some View {
        let days = week
        let rated = days.compactMap { $0.score }
        let withData = days.compactMap { $0.stats }.map(DaySummary.init)
        let average = rated.isEmpty ? nil : Int((Double(rated.reduce(0, +)) / Double(rated.count)).rounded())
        ScoreTile(title: Insights.verdict(average).title, score: average,
                  note: rated.isEmpty ? tr("Тижневу оцінку видно, щойно набереться хоч один повний день.")
                                      : tr("Середня оцінка за \(rated.count) \(daysWord(rated.count)) із даними."))
        TipsTile(title: tr("Що покращити на тижні"),
                 tips: Insights.weekTips(days.map { ($0.label, $0.stats) }))
        HStack(spacing: 8) {
            StatTile(icon: "clock", title: tr("Сидіння"), value: minutesText(withData.isEmpty ? 0 : withData.map(\.sittingMin).reduce(0, +) / withData.count),
                     caption: tr("у середньому на день"))
            StatTile(icon: "checkmark.circle", title: tr("Перерви"), value: "\(withData.map(\.breaks).reduce(0, +))", caption: tr("за тиждень"))
            StatTile(icon: "timer", title: tr("Рекорд"), value: minutesText(withData.map(\.longestMin).max() ?? 0), caption: tr("без перерви"))
        }
        .fixedSize(horizontal: false, vertical: true)
        Tile {
            VStack(alignment: .leading, spacing: 8) {
                Label(tr("Сидіння за днями"), systemImage: "chart.bar").font(.footnote).foregroundStyle(.secondary)
                WeekBars(days: days)
                HStack(spacing: 10) {
                    legend(Palette.blue, tr("за столом")); legend(Palette.orange, tr("понад ліміт"))
                    Spacer()
                    Text(tr("точка: оцінка дня")).font(.caption2).foregroundStyle(.secondary)
                }
            }
        }
    }

    private func legend(_ color: Color, _ text: String) -> some View {
        HStack(spacing: 4) {
            Circle().fill(color).frame(width: 6, height: 6)
            Text(text).font(.caption2).foregroundStyle(.secondary)
        }
    }
}

final class StatsWindow {
    private(set) var window: NSWindow?

    func show(host: HostModel, height: CGFloat? = nil, pastDays: [DayStats]? = nil, mode: Int = 0, settings: Settings = Settings.load(),
              apply: ((Settings) -> Void)? = nil) {
        window?.close()
        let controller = NSHostingController(rootView: StatsDayView(host: host, pastDays: pastDays, mode: mode, settings: settings, apply: apply))
        let window = NSWindow(contentViewController: controller)
        window.title = tr("Статистика за день")
        window.styleMask = [.titled, .closable]
        window.isReleasedWhenClosed = false
        let available = (NSScreen.main?.visibleFrame.height ?? 800) - 70
        window.setContentSize(NSSize(width: 460, height: height ?? min(820, available)))
        window.center()
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
        window.makeFirstResponder(nil)
        self.window = window
    }
}

/// Для проверки вёрстки без экрана (--snapshot-stats BASE): образец дня и недели, пишет BASE_day.png и BASE_week.png.
func snapshotStats(to base: String) -> Never {
    DayChart.nowOverride = 15 * 60 + 11
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    func sample(_ day: String, _ spec: [(Int, Int, UInt8)], breaks: Int, longest: Double) -> DayStats {
        var timeline = [UInt8](repeating: 0, count: 1440)
        for (from, to, code) in spec { for i in from..<to { timeline[i] = code } }
        return DayStats(day: day, breaks: breaks, sitting: 0, longest: longest, timeline: timeline)
    }
    let today = sample(DayStats.today(), [(545, 592, 1), (592, 602, 2), (602, 650, 1), (650, 658, 2), (658, 700, 5), (700, 740, 3),
                                          (740, 785, 2), (785, 820, 1), (820, 835, 4), (835, 870, 1), (870, 910, 5)], breaks: 3, longest: 3120)
    let formatter = DateFormatter()
    formatter.dateFormat = "yyyy-MM-dd"
    func ago(_ n: Int) -> String { formatter.string(from: Calendar.current.date(byAdding: .day, value: -n, to: Date()) ?? Date()) }
    let past = [
        sample(ago(1), [(540, 600, 1), (600, 606, 2), (606, 666, 1), (666, 672, 2), (672, 720, 1), (720, 780, 2), (780, 840, 1)], breaks: 3, longest: 3600),
        sample(ago(2), [(540, 720, 5), (720, 780, 2), (780, 960, 1)], breaks: 1, longest: 10800),
        sample(ago(4), [(560, 620, 1), (620, 626, 2), (626, 680, 1), (680, 686, 2), (686, 740, 1)], breaks: 2, longest: 3240),
        sample(ago(5), [(600, 690, 1), (690, 700, 2), (700, 760, 1)], breaks: 1, longest: 5400),
    ]
    let host = HostModel()
    host.stats = today
    for (name, mode, height) in [("day", 0, CGFloat(1050)), ("week", 1, CGFloat(820))] {
        let controller = StatsWindow()
        controller.show(host: host, height: height, pastDays: past, mode: mode, settings: Settings(), apply: { _ in })
        RunLoop.current.run(until: Date().addingTimeInterval(0.8))
        guard let window = controller.window, let view = window.contentView,
              let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { exit(1) }
        view.cacheDisplay(in: view.bounds, to: rep)
        if let png = rep.representation(using: .png, properties: [:]) { try? png.write(to: URL(fileURLWithPath: "\(base)_\(name).png")) }
        window.close()
    }
    exit(0)
}
