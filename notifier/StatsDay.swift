// Подробная статистика за день: окно открывается тихой ссылкой «Докладніше» в поповере и пунктом правого меню.
// Все числа берутся из минутной шкалы дня (stats.json): кадры и содержимое экрана не записываются.

import SwiftUI

extension DayStats {
    /// Сколько минут дня заняло состояние: 1 сидите, 2 не за столом, 3 дзвінок, 4 пауза, 5 сидите понад ліміт.
    func minutes(_ code: UInt8) -> Int { timeline.reduce(0) { $0 + ($1 == code ? 1 : 0) } }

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

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Canvas { context, size in
                guard !hours.isEmpty else { return }
                let slot = size.width / CGFloat(hours.count)
                let barWidth = min(26, slot * 0.62)
                for (index, entry) in hours.enumerated() {
                    var top = size.height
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
    n % 10 == 1 && n % 100 != 11 ? "день" : (2...4).contains(n % 10) && !(12...14).contains(n % 100) ? "дні" : "днів"
}

private func scoreColor(_ score: Int?) -> Color {
    guard let score = score else { return Palette.grey }
    return score >= 80 ? Palette.green : score >= 60 ? Palette.blue : score >= 40 ? Palette.orange : Color(red: 0.84, green: 0.25, blue: 0.22)
}

/// Оценка дня: кольцо с баллом, вывод одной строкой и пояснение, из чего она складывается.
private struct ScoreTile: View {
    let title: String
    let score: Int?
    let note: String

    var body: some View {
        Tile {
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
                    Text(note).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                }
                Spacer(minLength: 0)
            }
        }
    }
}

private struct TipsTile: View {
    let title: String
    let tips: [Tip]

    private func icon(_ kind: Tip.Kind) -> (String, Color) {
        switch kind {
        case .good: return ("checkmark.circle.fill", Palette.green)
        case .warn: return ("arrow.up.circle.fill", Palette.orange)
        case .info: return ("info.circle.fill", Palette.grey)
        }
    }

    var body: some View {
        Tile {
            VStack(alignment: .leading, spacing: 10) {
                Label(title, systemImage: "lightbulb").font(.footnote).foregroundStyle(.secondary)
                ForEach(Array(tips.enumerated()), id: \.offset) { _, tip in
                    HStack(alignment: .top, spacing: 8) {
                        Image(systemName: icon(tip.kind).0).foregroundStyle(icon(tip.kind).1).font(.callout)
                        Text(tip.text).font(.callout).fixedSize(horizontal: false, vertical: true)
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
    @State private var mode = 0
    @State private var history: [DayStats] = []

    init(host: HostModel, pastDays: [DayStats]? = nil, mode: Int = 0) {
        self.host = host
        self.pastDays = pastDays
        _mode = State(initialValue: mode)
    }

    private var limitMin: Double { Settings.load().limit }

    private var dateText: String {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "uk_UA")
        formatter.dateFormat = "d MMMM"
        return formatter.string(from: Date())
    }

    /// Последние семь дней по порядку, сегодняшний из живой статистики.
    private var week: [(label: String, today: Bool, stats: DayStats?, score: Int?)] {
        let calendar = Calendar.current
        let keyFormatter = DateFormatter()
        keyFormatter.dateFormat = "yyyy-MM-dd"
        let labelFormatter = DateFormatter()
        labelFormatter.locale = Locale(identifier: "uk_UA")
        labelFormatter.dateFormat = "EE"
        let known = Dictionary(uniqueKeysWithValues: (pastDays ?? history).map { ($0.day, $0) })
        return (0..<7).reversed().map { back in
            let date = calendar.date(byAdding: .day, value: -back, to: Date()) ?? Date()
            let key = keyFormatter.string(from: date)
            let stats = back == 0 ? host.stats : known[key]
            let score = stats.flatMap { Insights.score(DaySummary($0), limitMin: limitMin) }
            return (labelFormatter.string(from: date), back == 0, stats?.firstMinute == nil ? nil : stats, score)
        }
    }

    var body: some View {
        let stats = host.stats
        ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                HStack(alignment: .firstTextBaseline) {
                    Text(mode == 0 ? "Сьогодні, \(dateText)" : "Тиждень").font(.system(.title3, design: .rounded).weight(.semibold))
                    Spacer()
                    if mode == 0, let first = stats.firstMinute, let last = stats.lastMinute {
                        Text("\(clockOfDay(first)) – \(clockOfDay(last))").font(.callout).foregroundStyle(.secondary).monospacedDigit()
                    }
                }
                Picker("", selection: $mode) {
                    Text("День").tag(0)
                    Text("Тиждень").tag(1)
                }
                .pickerStyle(.segmented)
                .labelsHidden()
                if mode == 0 { dayView(stats) } else { weekView() }
                Text("Зберігаються лише ці числа. Кадри з камери й вміст екрана не записуються.")
                    .font(.caption).foregroundStyle(.secondary).padding(.horizontal, 4)
            }
            .padding(16)
        }
        .frame(width: 460)
        .onAppear { if pastDays == nil { history = History.load() } }
    }

    @ViewBuilder private func dayView(_ stats: DayStats) -> some View {
        let summary = DaySummary(stats)
        let score = Insights.score(summary, limitMin: limitMin)
        ScoreTile(title: Insights.verdict(score).title, score: score,
                  note: score == nil ? "Оцінка з’явиться, коли набереться пів години за столом."
                                     : "Рахується за перервами, часом понад ліміт і найдовшим сидінням без перерви.")
        TipsTile(title: "Що покращити завтра", tips: Insights.dayTips(stats, limitMin: limitMin))
        HStack(spacing: 8) {
            StatTile(icon: "clock", title: "Сидіння", value: spanText(stats.sitting), caption: "за столом")
            StatTile(icon: "figure.walk", title: "Не за столом", value: minutesText(stats.minutes(2)), caption: "перерви й відсутність")
            StatTile(icon: "phone", title: "Дзвінки", value: minutesText(stats.minutes(3)), caption: "нагадування мовчали")
        }
        .fixedSize(horizontal: false, vertical: true)
        HStack(spacing: 8) {
            StatTile(icon: "checkmark.circle", title: "Перерви", value: "\(stats.breaks)", caption: "зараховано")
            StatTile(icon: "timer", title: "Рекорд", value: spanText(stats.longest), caption: "без перерви")
            StatTile(icon: "pause.circle", title: "Пауза", value: minutesText(stats.minutes(4)), caption: "ви її вмикали")
        }
        .fixedSize(horizontal: false, vertical: true)
        Tile {
            VStack(alignment: .leading, spacing: 8) {
                Label("За годинами", systemImage: "chart.bar").font(.footnote).foregroundStyle(.secondary)
                if stats.hourly().isEmpty {
                    Text("Поки що немає даних").font(.callout).foregroundStyle(.secondary)
                } else {
                    HourlyBars(hours: stats.hourly())
                    HStack(spacing: 10) {
                        legend(Palette.blue, "сидіння"); legend(Palette.orange, "понад ліміт"); legend(Palette.green, "не за столом")
                        legend(Palette.violet, "дзвінок"); legend(Palette.grey, "пауза")
                    }
                }
            }
        }
        DayChart(timeline: stats.timeline)
    }

    @ViewBuilder private func weekView() -> some View {
        let days = week
        let rated = days.compactMap { $0.score }
        let withData = days.compactMap { $0.stats }.map(DaySummary.init)
        let average = rated.isEmpty ? nil : Int((Double(rated.reduce(0, +)) / Double(rated.count)).rounded())
        ScoreTile(title: Insights.verdict(average).title, score: average,
                  note: rated.isEmpty ? "Тижневу оцінку видно, щойно набереться хоч один повний день."
                                      : "Середня оцінка за \(rated.count) \(daysWord(rated.count)) із даними.")
        TipsTile(title: "Що покращити на тижні",
                 tips: Insights.weekTips(days.map { ($0.label, $0.stats) }, limitMin: limitMin))
        HStack(spacing: 8) {
            StatTile(icon: "clock", title: "Сидіння", value: minutesText(withData.isEmpty ? 0 : withData.map(\.sittingMin).reduce(0, +) / withData.count),
                     caption: "у середньому на день")
            StatTile(icon: "checkmark.circle", title: "Перерви", value: "\(withData.map(\.breaks).reduce(0, +))", caption: "за тиждень")
            StatTile(icon: "timer", title: "Рекорд", value: minutesText(withData.map(\.longestMin).max() ?? 0), caption: "без перерви")
        }
        .fixedSize(horizontal: false, vertical: true)
        Tile {
            VStack(alignment: .leading, spacing: 8) {
                Label("Сидіння за днями", systemImage: "chart.bar").font(.footnote).foregroundStyle(.secondary)
                WeekBars(days: days)
                HStack(spacing: 10) {
                    legend(Palette.blue, "за столом"); legend(Palette.orange, "понад ліміт")
                    Spacer()
                    Text("точка: оцінка дня").font(.caption2).foregroundStyle(.secondary)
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

    func show(host: HostModel, height: CGFloat? = nil, pastDays: [DayStats]? = nil, mode: Int = 0) {
        window?.close()
        let controller = NSHostingController(rootView: StatsDayView(host: host, pastDays: pastDays, mode: mode))
        let window = NSWindow(contentViewController: controller)
        window.title = "Статистика за день"
        window.styleMask = [.titled, .closable]
        window.isReleasedWhenClosed = false
        let available = (NSScreen.main?.visibleFrame.height ?? 800) - 70
        window.setContentSize(NSSize(width: 460, height: height ?? min(700, available)))
        window.center()
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
        window.makeFirstResponder(nil)
        self.window = window
    }
}

/// Для проверки вёрстки без экрана (--snapshot-stats BASE): образец дня и недели, пишет BASE_day.png и BASE_week.png.
func snapshotStats(to base: String) -> Never {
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
        controller.show(host: host, height: height, pastDays: past, mode: mode)
        RunLoop.current.run(until: Date().addingTimeInterval(0.8))
        guard let window = controller.window, let view = window.contentView,
              let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { exit(1) }
        view.cacheDisplay(in: view.bounds, to: rep)
        if let png = rep.representation(using: .png, properties: [:]) { try? png.write(to: URL(fileURLWithPath: "\(base)_\(name).png")) }
        window.close()
    }
    exit(0)
}
