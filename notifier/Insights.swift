// Оценка дня и недели и советы на завтра. Чистая логика без интерфейса: считает по минутной шкале дня (DayStats)
// и истории прошлых дней (history.json). Проверяется флагом --selftest-insights.

import Foundation

extension Paths {
    static var historyFile: URL { supportDir.appendingPathComponent("history.json") }
}

/// Прошлые дни: при смене суток вчерашний день дописывается сюда, хранится месяц.
enum History {
    static let keepDays = 30

    static func load() -> [DayStats] {
        guard let data = try? Data(contentsOf: Paths.historyFile),
              let days = try? JSONDecoder().decode([DayStats].self, from: data) else { return [] }
        return days
    }

    static func append(_ day: DayStats) {
        guard day.firstMinute != nil else { return }  // пустой день не храним
        var days = load().filter { $0.day != day.day }
        days.append(day)
        days.sort { $0.day < $1.day }
        Paths.ensureFolders()
        if let data = try? JSONEncoder().encode(Array(days.suffix(keepDays))) { try? data.write(to: Paths.historyFile) }
    }
}

/// Итоги дня в минутах.
struct DaySummary {
    let day: String
    let sittingMin: Int   // за столом (в том числе понад ліміт)
    let overdueMin: Int   // из них после нагадування
    let awayMin: Int
    let callMin: Int
    let pausedMin: Int
    let breaks: Int
    let longestMin: Int
    let tracksOverdue: Bool  // в старых днях «понад ліміт» не записывалось: о нём не судим

    init(_ stats: DayStats) {
        day = stats.day
        overdueMin = stats.minutes(5)
        sittingMin = stats.minutes(1) + overdueMin
        awayMin = stats.minutes(2)
        callMin = stats.minutes(3)
        pausedMin = stats.minutes(4)
        breaks = stats.breaks
        longestMin = Int(stats.longest) / 60
        tracksOverdue = stats.version >= 2
    }

    /// Достаточно данных, чтобы оценивать.
    var rated: Bool { sittingMin >= 20 }
}

struct Tip {
    enum Kind { case good, warn, info }
    let kind: Kind
    let text: String
}

enum Insights {
    /// Сколько перерв при таком сидении было бы нормально: одна на каждый лимит.
    static func expectedBreaks(_ d: DaySummary, limitMin: Double) -> Int {
        max(1, Int(Double(d.sittingMin) / max(limitMin, 1)))
    }

    /// 0...100 или nil, если данных мало. Перерви (40%), «понад ліміт» (35%), рекорд без перерви (25%).
    static func score(_ d: DaySummary, limitMin: Double) -> Int? {
        guard d.rated else { return nil }
        let breaksPart = min(1, Double(d.breaks) / Double(expectedBreaks(d, limitMin: limitMin)))
        let longestPart = 1 - min(1, max(0, (Double(d.longestMin) - limitMin) / max(limitMin, 1)))  // вдвое больше лимита: ноль
        if d.tracksOverdue {
            let overduePart = 1 - min(1, Double(d.overdueMin) / max(1, Double(d.sittingMin) * 0.25))  // четверть дня понад ліміт: ноль
            return Int((100 * (0.40 * breaksPart + 0.35 * overduePart + 0.25 * longestPart)).rounded())
        }
        return Int((100 * (0.65 * breaksPart + 0.35 * longestPart)).rounded())  // без данных о «понад ліміт» перераспределяем вес
    }

    static func verdict(_ score: Int?) -> (title: String, kind: Tip.Kind) {
        guard let score = score else { return ("Мало даних", .info) }
        switch score {
        case 80...: return ("Чудово: ви добре рухалися", .good)
        case 60..<80: return ("Добре, але є що підтягнути", .good)
        case 40..<60: return ("Можна краще: багато сиділи", .warn)
        default: return ("Багато відсиджували", .warn)
        }
    }

    /// Час, у який ви найбільше сиділи понад ліміт (година дня і хвилини), якщо це істотно.
    static func worstHour(_ stats: DayStats) -> (hour: Int, minutes: Int)? {
        var best: (hour: Int, minutes: Int)?
        for entry in stats.hourly() {
            let minutes = entry.counts[4]
            if minutes >= 8, minutes > (best?.minutes ?? 0) { best = (entry.hour, minutes) }
        }
        return best
    }

    /// Підказки на завтра: спочатку слабкі місця (до трьох), якщо їх немає, похвала.
    static func dayTips(_ stats: DayStats, limitMin: Double) -> [Tip] {
        let d = DaySummary(stats)
        guard d.rated else {
            return [Tip(kind: .info, text: "Поки що замало даних. Посидіть за комп’ютером хоча б пів години, і я зможу оцінити день.")]
        }
        let expected = expectedBreaks(d, limitMin: limitMin)
        var warns: [Tip] = [], goods: [Tip] = []

        if d.breaks == 0 {
            warns.append(Tip(kind: .warn, text: "Жодної зарахованої перерви за \(spanText(Double(d.sittingMin * 60))) сидіння. Завтра вставайте одразу, як з’явиться картка, і ходіть цілі перерви."))
        } else if d.breaks < expected {
            warns.append(Tip(kind: .warn, text: "Зараховано перерв: \(d.breaks) із приблизно \(expected) бажаних. Додайте ще \(expected - d.breaks)."))
        } else {
            goods.append(Tip(kind: .good, text: "Перерв достатньо: \(d.breaks). Так і тримайте."))
        }

        if d.tracksOverdue {
            if d.overdueMin >= 10 || Double(d.overdueMin) > Double(d.sittingMin) * 0.15 {
                warns.append(Tip(kind: .warn, text: "Понад ліміт ви просиділи \(spanText(Double(d.overdueMin * 60))): картку відкладали. Спробуйте одразу натискати «Іду гуляти»."))
            } else if d.overdueMin == 0 {
                goods.append(Tip(kind: .good, text: "Картку не ігнорували: жодної хвилини понад ліміт."))
            }
            if let worst = worstHour(stats) {
                warns.append(Tip(kind: .warn, text: "Найважча година: \(String(format: "%02d", worst.hour)):00, понад ліміт \(worst.minutes) хв. Заплануйте там коротку прогулянку."))
            }
        }

        if Double(d.longestMin) > limitMin * 1.5 {
            warns.append(Tip(kind: .warn, text: "Рекорд без перерви: \(spanText(Double(d.longestMin * 60))), це в \(String(format: "%.1f", Double(d.longestMin) / limitMin)) раза більше ліміту. Розіб’йте його на дві частини."))
        } else if Double(d.longestMin) <= limitMin {
            goods.append(Tip(kind: .good, text: "Жодного сидіння довше за ліміт."))
        }

        if d.callMin >= 60 || (d.sittingMin > 0 && Double(d.callMin) > Double(d.sittingMin + d.callMin) * 0.25 && d.callMin >= 20) {
            warns.append(Tip(kind: .info, text: "На дзвінках \(spanText(Double(d.callMin * 60))). Якщо можна, розмовляйте стоячи або ходячи: це теж рух."))
        }
        if d.pausedMin >= 30 && Double(d.pausedMin) > Double(d.sittingMin + d.pausedMin) * 0.25 {
            warns.append(Tip(kind: .info, text: "Пауза забрала \(spanText(Double(d.pausedMin * 60))): у цей час нагадувань не було."))
        }

        return Array((warns.isEmpty ? goods : warns).prefix(3))
    }

    /// Підказки по тижню: передається сім днів від найстарішого до сьогодні (nil: даних немає).
    static func weekTips(_ days: [(label: String, stats: DayStats?)], limitMin: Double) -> [Tip] {
        let rated = days.compactMap { entry -> (label: String, summary: DaySummary, score: Int)? in
            guard let stats = entry.stats else { return nil }
            let summary = DaySummary(stats)
            guard let score = score(summary, limitMin: limitMin) else { return nil }
            return (entry.label, summary, score)
        }
        guard rated.count >= 2 else {
            return [Tip(kind: .info, text: "Тиждень ще збирається: оцінених днів \(rated.count). Із двох днів почну порівнювати.")]
        }
        var tips: [Tip] = []
        if let worst = rated.min(by: { $0.score < $1.score }), worst.score < 60 {
            tips.append(Tip(kind: .warn, text: "Найслабший день: \(worst.label), оцінка \(worst.score). Саме на нього заплануйте перерви наперед."))
        }
        let half = rated.count / 2
        let early = rated.prefix(half).map(\.score), late = rated.suffix(half).map(\.score)
        let delta = Int((Double(late.reduce(0, +)) / Double(late.count) - Double(early.reduce(0, +)) / Double(early.count)).rounded())
        if delta >= 8 {
            tips.append(Tip(kind: .good, text: "Тиждень іде вгору: останні дні на \(delta) балів кращі за початок."))
        } else if delta <= -8 {
            tips.append(Tip(kind: .warn, text: "Останні дні гірші за початок тижня на \(-delta) балів. Поверніть звичку вставати за першою карткою."))
        }
        var streak = 0
        for entry in rated.reversed() { if entry.score >= 70 { streak += 1 } else { break } }
        if streak >= 2 { tips.append(Tip(kind: .good, text: "Серія хороших днів: \(streak). Не перериваймо.")) }
        let breaks = rated.map(\.summary.breaks).reduce(0, +), expected = rated.map { expectedBreaks($0.summary, limitMin: limitMin) }.reduce(0, +)
        if breaks < expected {
            tips.append(Tip(kind: .warn, text: "За тиждень зараховано \(breaks) перерв із приблизно \(expected). Додавайте по одній-двом на день."))
        }
        return Array((tips.isEmpty ? [Tip(kind: .good, text: "Тиждень рівний, без провалів. Тримайте темп.")] : tips).prefix(3))
    }
}

// MARK: самопроверка

/// swift-тестов у проекта нет, поэтому чистую логику проверяет этот режим: ./pora-notifier --selftest-insights
func selftestInsights() -> Never {
    var failures = 0
    func check(_ condition: Bool, _ message: String) { if !condition { failures += 1; print("ПРОВАЛ: \(message)") } }
    func day(_ build: (inout [UInt8]) -> Void, breaks: Int, longest: Double, version: Int = 2) -> DayStats {
        var timeline = [UInt8](repeating: 0, count: 1440)
        build(&timeline)
        var stats = DayStats(day: "2026-01-01", breaks: breaks, sitting: 0, longest: longest, timeline: timeline)
        stats.version = version
        return stats
    }
    func fill(_ t: inout [UInt8], _ from: Int, _ to: Int, _ code: UInt8) { for i in from..<to { t[i] = code } }

    let tidy = day({ fill(&$0, 540, 570, 1); fill(&$0, 570, 576, 2); fill(&$0, 576, 606, 1); fill(&$0, 606, 612, 2) }, breaks: 2, longest: 1800)
    check((Insights.score(DaySummary(tidy), limitMin: 30) ?? 0) >= 90, "аккуратный день должен быть в зелёной зоне")

    let lazy = day({ fill(&$0, 540, 600, 1); fill(&$0, 600, 720, 5) }, breaks: 0, longest: 10800)
    check((Insights.score(DaySummary(lazy), limitMin: 30) ?? 100) <= 10, "день без перерв и с долгим сиденьем понад ліміт: почти ноль")
    let lazyTips = Insights.dayTips(lazy, limitMin: 30).map(\.text).joined(separator: " ")
    check(lazyTips.contains("Жодної зарахованої перерви"), "советует вставать за картой")
    check(lazyTips.contains("Найважча година"), "называет самый тяжёлый час")

    let few = day({ fill(&$0, 540, 555, 1) }, breaks: 0, longest: 1200)
    check(Insights.score(DaySummary(few), limitMin: 30) == nil, "меньше 20 минут: оценки нет")
    check(Insights.verdict(nil).title == "Мало даних", "вердикт без данных")

    let legacy = day({ fill(&$0, 540, 640, 1) }, breaks: 1, longest: 3000, version: 1)
    check(!Insights.dayTips(legacy, limitMin: 30).map(\.text).joined().contains("Понад ліміт"), "в старом дне не судим о «понад ліміт»")
    check(Insights.score(DaySummary(legacy), limitMin: 45) != nil, "оценка старого дня считается без «понад ліміт»")

    let week = [("пн", Optional(tidy)), ("вт", Optional(lazy)), ("ср", Optional(tidy)), ("чт", Optional(tidy)), ("пт", Optional(tidy))]
    let tips = Insights.weekTips(week.map { ($0.0, $0.1) }, limitMin: 30)
    check(tips.contains { $0.text.contains("вт") }, "называет слабый день недели")
    check(Insights.weekTips([("пн", nil), ("вт", Optional(tidy))], limitMin: 30).first?.kind == .info, "мало дней: нейтральный совет")

    print(failures == 0 ? "самопроверка Insights: все пройдено" : "самопроверка Insights: провалов \(failures)")
    exit(failures == 0 ? 0 : 1)
}
