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
    let longMinutes: Int  // минуты сверх 30 в каждом отрезке сидения без перерыва
    let tracksOverdue: Bool  // в старых днях «понад ліміт» не записывалось: о нём не судим

    init(_ stats: DayStats) {
        day = stats.day
        overdueMin = stats.minutes(5)
        sittingMin = stats.minutes(1) + overdueMin
        awayMin = stats.minutes(2)
        callMin = stats.minutes(3)
        pausedMin = stats.minutes(4)
        breaks = stats.breaks
        let streaks = stats.sittingStreaks()
        longestMin = max(Int(min(stats.longest, stats.maxPlausibleLongest)) / 60, streaks.max() ?? 0)
        longMinutes = streaks.reduce(0) { $0 + max(0, $1 - Insights.bout) }
        tracksOverdue = stats.version >= 2
    }

    /// Достаточно данных, чтобы оценивать.
    var rated: Bool { sittingMin >= 20 }
}

/// Что можно применить одним нажатием прямо из совета.
enum TipAction: Equatable {
    case setLimit(Double)
    case setRemindEvery(Double)

    var label: String {
        switch self {
        case .setLimit(let minutes): return tr("Поставити ліміт \(Int(minutes)) хв")
        case .setRemindEvery(let minutes): return tr("Повторювати кожні \(Int(minutes)) хв")
        }
    }

    var done: String {
        switch self {
        case .setLimit(let minutes): return tr("Ліміт тепер \(Int(minutes)) хв")
        case .setRemindEvery(let minutes): return tr("Повтор кожні \(Int(minutes)) хв")
        }
    }

    func apply(to settings: inout Settings) {
        switch self {
        case .setLimit(let minutes): settings.limit = minutes
        case .setRemindEvery(let minutes): settings.remindEvery = minutes
        }
    }
}

struct Tip {
    enum Kind { case good, warn, info }
    let kind: Kind
    let text: String
    var action: TipAction? = nil
}

/// Одна составляющая оценки: сколько баллов набрано из возможных и пояснение.
struct ScorePart {
    let title: String
    let got: Int
    let max: Int
    let note: String
}

enum Insights {
    /// Опорные числа взяты из исследований, а не придуманы (список источников показывается в окне статистики).
    /// Точного порога «сколько можно сидеть» у ВООЗ нет (2020: сидеть меньше, заменять движением любой интенсивности),
    /// поэтому числа ниже: ориентиры из работ, не медицинская рекомендация.
    static let bout = 30           // минут подряд: короче всего риск у тех, кто сидит отрезками до 30 мин (Diaz 2017, Annals of Internal Medicine)
    static let sittingFine = 360   // минут сидения за день без штрафа: 6 часов (порог 6–8 ч у Patterson 2018, свыше 8 ч у Ekelund 2016, Lancet)
    static let sittingWorst = 600  // минут за день, при которых эта часть оценки обнуляется

    /// Сколько перерв надо при таком сидении: одна на каждые 30 минут (Diaz 2017; Columbia 2023: 5 мин ходьбы каждые 30 мин).
    static func expectedBreaks(_ d: DaySummary) -> Int {
        max(1, d.sittingMin / bout)
    }

    /// Из чего складывается оценка (nil, если данных мало). Вместе 100 баллов:
    /// перерви каждые ~30 минут 40, доля сидения в отрезках дольше 30 минут 35, объём сидения за день 25.
    static func parts(_ d: DaySummary) -> [ScorePart]? {
        guard d.rated else { return nil }
        let expected = expectedBreaks(d)
        let breaksFraction = min(1, Double(d.breaks) / Double(expected))
        let longShare = Double(d.longMinutes) / Double(max(1, d.sittingMin))  // минуты сверх 30 в каждом отрезке
        let longFraction = 1 - min(1, longShare / 0.5)                          // половина сидения в «долгих» хвостах: ноль
        let volumeFraction = 1 - min(1, max(0, Double(d.sittingMin - sittingFine) / Double(sittingWorst - sittingFine)))
        func part(_ title: String, _ weight: Double, _ fraction: Double, _ note: String) -> ScorePart {
            ScorePart(title: title, got: Int((weight * fraction).rounded()), max: Int(weight), note: note)
        }
        return [
            part(tr("Перерви кожні ~30 хв"), 40, breaksFraction, tr("\(d.breaks) із \(expected) бажаних")),
            part(tr("Довгі відрізки сидіння"), 35, longFraction,
                 d.longMinutes == 0 ? tr("жодного відрізка довше 30 хв") : tr("\(spanText(Double(d.longMinutes * 60))) понад 30 хв поспіль, рекорд \(spanText(Double(d.longestMin * 60)))")),
            part(tr("Обсяг сидіння за день"), 25, volumeFraction, tr("\(spanText(Double(d.sittingMin * 60))) за столом, до 6 год без штрафу")),
        ]
    }

    /// 0...100 або nil, якщо даних мало.
    static func score(_ d: DaySummary) -> Int? {
        parts(d).map { $0.map(\.got).reduce(0, +) }
    }

    /// Джерела орієнтирів: показуються під розбором оцінки.
    static let sources: [(title: String, note: String)] = [
        (tr("ВООЗ, 2020"), tr("сидіти менше й замінювати сидіння рухом будь-якої інтенсивності; точного порога немає")),
        (tr("Diaz та ін., 2017, Annals of Internal Medicine"), tr("найнижчий ризик у тих, хто сидить відрізками до 30 хв")),
        (tr("Columbia University, 2023 (11 осіб)"), tr("5 хв ходьби кожні 30 хв: найкращий ефект на цукор і тиск")),
        (tr("Dunstan та ін., 2012, Diabetes Care"), tr("2 хв легкої ходьби кожні 20 хв знижують стрибки глюкози після їжі")),
        (tr("Ekelund та ін., 2016, The Lancet"), tr("понад 8 год сидіння на день пов’язані з вищим ризиком, якщо мало руху")),
        (tr("Buckley та ін., 2015, Br J Sports Med"), tr("офісним працівникам 2–4 год стояння й легкого руху за робочий день")),
    ]

    static func verdict(_ score: Int?) -> (title: String, kind: Tip.Kind) {
        guard let score = score else { return (tr("Мало даних"), .info) }
        switch score {
        case 80...: return (tr("Чудово: ви добре рухалися"), .good)
        case 60..<80: return (tr("Добре, але є що підтягнути"), .good)
        case 40..<60: return (tr("Можна краще: багато сиділи"), .warn)
        default: return (tr("Багато відсиджували"), .warn)
        }
    }

    /// Порівняння з минулими днями одним рядком. past: оцінені дні від старого до нового, без сьогодні.
    static func comparison(score: Int, past: [(day: String, score: Int)], yesterday: String) -> String? {
        guard let last = past.last else { return nil }
        if past.count >= 2, score > past.map(\.score).max()! { return tr("Найкращий день за останній час") }
        let when = last.day == yesterday ? tr("вчора") : tr("в попередній день із даними")
        let delta = score - last.score
        if abs(delta) <= 2 { return tr("Так само, як \(when)") }
        return delta > 0 ? tr("На \(delta) \(pointsWord(delta)) краще, ніж \(when)") : tr("На \(-delta) \(pointsWord(-delta)) гірше, ніж \(when)")
    }

    static func pointsWord(_ n: Int) -> String {
        L10n.plural(n, "бал", "бали", "балів")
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

    /// Поради на завтра: до трьох, слабкі місця першими, але з однією похвалою поруч, щоб не було самих докорів.
    static func dayTips(_ stats: DayStats, settings: Settings) -> [Tip] {
        let limitMin = settings.limit  // лимит напоминаний: сам по себе в оценку не входит, но совет может его ужесточить
        let d = DaySummary(stats)
        guard d.rated else {
            return [Tip(kind: .info, text: tr("Замало даних: оцінка з’явиться після півгодини за столом."))]
        }
        let expected = expectedBreaks(d)
        let shorterLimit: TipAction? = limitMin > 30 ? .setLimit(30) : nil
        var warns: [Tip] = [], goods: [Tip] = []

        if d.breaks == 0 {
            warns.append(Tip(kind: .warn, text: tr("За \(spanText(Double(d.sittingMin * 60))) сидіння жодної перерви. Завтра вставайте одразу, як з’явиться картка."), action: shorterLimit))
        } else if d.breaks < expected {
            warns.append(Tip(kind: .warn, text: tr("Перерв зараховано: \(d.breaks) з ~\(expected). Додайте ще \(expected - d.breaks)."), action: shorterLimit))
        } else {
            goods.append(Tip(kind: .good, text: tr("Перерв достатньо: \(d.breaks). Так тримати.")))
        }

        if d.tracksOverdue {
            if d.overdueMin >= 10 || Double(d.overdueMin) > Double(d.sittingMin) * 0.15 {
                warns.append(Tip(kind: .warn, text: tr("Після нагадування ви ще сиділи \(spanText(Double(d.overdueMin * 60))). Спробуйте одразу натискати «Іду гуляти»."),
                                 action: settings.remindEvery > 3 ? .setRemindEvery(3) : nil))
            } else if d.overdueMin == 0 {
                goods.append(Tip(kind: .good, text: tr("Картку не ігнорували: після нагадування одразу вставали.")))
            }
            if let worst = worstHour(stats) {
                warns.append(Tip(kind: .warn, text: tr("Найважча година: \(String(format: "%02d", worst.hour)):00 (\(worst.minutes) хв після нагадування). Заплануйте тут прогулянку.")))
            }
        }

        if d.longestMin > bout * 3 / 2 {
            warns.append(Tip(kind: .warn, text: tr("Без перерви просиділи \(spanText(Double(d.longestMin * 60))). Краще не довше ~30 хв поспіль."), action: shorterLimit))
        } else if d.longestMin <= bout {
            goods.append(Tip(kind: .good, text: tr("Жодного відрізка довше 30 хв без перерви.")))
        }

        if d.callMin >= 60 || (d.sittingMin > 0 && Double(d.callMin) > Double(d.sittingMin + d.callMin) * 0.25 && d.callMin >= 20) {
            warns.append(Tip(kind: .info, text: tr("На дзвінках \(spanText(Double(d.callMin * 60))): розмовляйте стоячи чи ходячи, це теж рух.")))
        }
        if d.pausedMin >= 30 && Double(d.pausedMin) > Double(d.sittingMin + d.pausedMin) * 0.25 {
            warns.append(Tip(kind: .info, text: tr("Паузи забрали \(spanText(Double(d.pausedMin * 60))): тоді нагадувань не було.")))
        }
        if d.sittingMin > 480 {  // понад 8 годин на день: поріг, за яким ризик росте, якщо мало руху (Ekelund 2016)
            warns.append(Tip(kind: .warn, text: tr("\(spanText(Double(d.sittingMin * 60))) за столом: багато навіть з перервами. Спробуйте завтра закінчити раніше.")))
        }

        let goal = Int(settings.goalBreaks)
        if goal > 0 && d.breaks >= goal {
            goods.insert(Tip(kind: .good, text: tr("Мету виконано: \(d.breaks) з \(goal) перерв.")), at: 0)
        }

        if warns.isEmpty { return Array(goods.prefix(3)) }
        var shown = Array(warns.prefix(2)) + Array(goods.prefix(1))
        if shown.count < 3 { shown += warns.dropFirst(2).prefix(3 - shown.count) }
        return shown
    }

    /// Підказки по тижню: передається сім днів від найстарішого до сьогодні (nil: даних немає).
    static func weekTips(_ days: [(label: String, stats: DayStats?)]) -> [Tip] {
        let rated = days.compactMap { entry -> (label: String, summary: DaySummary, score: Int)? in
            guard let stats = entry.stats else { return nil }
            let summary = DaySummary(stats)
            guard let score = score(summary) else { return nil }
            return (entry.label, summary, score)
        }
        guard rated.count >= 2 else {
            return [Tip(kind: .info, text: tr("Тиждень ще збирається: оцінених днів \(rated.count). Порівняння з’явиться з двох."))]
        }
        var tips: [Tip] = []
        if let worst = rated.min(by: { $0.score < $1.score }), worst.score < 60 {
            tips.append(Tip(kind: .warn, text: tr("Найслабший день: \(worst.label) (оцінка \(worst.score)). Заплануйте на нього перерви наперед.")))
        }
        let half = rated.count / 2
        let early = rated.prefix(half).map(\.score), late = rated.suffix(half).map(\.score)
        let lateAverage = Double(late.reduce(0, +)) / Double(late.count)
        let earlyAverage = Double(early.reduce(0, +)) / Double(early.count)
        let delta = Int((lateAverage - earlyAverage).rounded())
        if delta >= 8 {
            tips.append(Tip(kind: .good, text: tr("Тиждень іде вгору: кінець на \(delta) \(pointsWord(delta)) кращий за початок.")))
        } else if delta <= -8 {
            tips.append(Tip(kind: .warn, text: tr("Кінець тижня на \(-delta) \(pointsWord(-delta)) гірший за початок. Повертайте звичку вставати за першою карткою.")))
        }
        var streak = 0
        for entry in rated.reversed() { if entry.score >= 70 { streak += 1 } else { break } }
        if streak >= 2 { tips.append(Tip(kind: .good, text: tr("Серія хороших днів: \(streak). Так тримати."))) }
        let breaks = rated.map(\.summary.breaks).reduce(0, +), expected = rated.map { expectedBreaks($0.summary) }.reduce(0, +)
        if breaks < expected {
            tips.append(Tip(kind: .warn, text: tr("За тиждень перерв: \(breaks) з ~\(expected). Додавайте по одній-двом на день.")))
        }
        return Array((tips.isEmpty ? [Tip(kind: .good, text: tr("Тиждень рівний, без провалів. Так тримати."))] : tips).prefix(3))
    }

    /// Коротко для баннера: «3 год» вместо «3 год 0 хв».
    static func compactSpan(_ minutes: Int) -> String {
        minutes >= 60 && minutes % 60 == 0 ? tr("\(minutes / 60) год") : spanText(Double(minutes * 60))
    }

    static func breaksWord(_ n: Int) -> String {
        L10n.plural(n, "перерву", "перерви", "перерв")
    }

    /// Вечірній підсумок для сповіщення. Баннер macOS показує лише три рядки тіла й обрізає довгі рядки, тому все коротке:
    /// заголовок з оцінкою, підзаголовок (вердикт і стрілка порівняння з минулим днем), рядок чисел і до двох порад.
    static func summaryNotification(_ stats: DayStats, settings: Settings, past: [(day: String, score: Int)] = [],
                                    yesterday: String = "") -> (title: String, subtitle: String, body: String)? {
        let d = DaySummary(stats)
        guard let score = score(d) else { return nil }
        var subtitle = verdict(score).title
        if let last = past.last {
            let delta = score - last.score
            let when = last.day == yesterday ? tr("вчора") : tr("минулого дня")
            let arrow = delta > 0 ? "↑" : "↓"
            if past.count >= 2, score > past.map(\.score).max()! { subtitle += tr(" · рекорд тижня") }
            else if abs(delta) <= 2 { subtitle += tr(" · як \(when)") }
            else { subtitle += tr(" · \(arrow)\(abs(delta)) проти \(when)") }
        }
        let facts = tr("\(compactSpan(d.sittingMin)) · перерв \(d.breaks)/\(Int(settings.goalBreaks)) · рекорд \(compactSpan(d.longestMin))")
        var lines: [String] = []
        let expected = expectedBreaks(d)
        if d.breaks < expected { lines.append(tr("→ Додайте ще \(expected - d.breaks) \(breaksWord(expected - d.breaks))")) }
        if d.longestMin > bout * 3 / 2 { lines.append(tr("→ Не сидіть довше ~30 хв поспіль")) }
        if d.tracksOverdue && d.overdueMin >= 10 { lines.append(tr("→ Вставайте одразу за карткою")) }
        if d.sittingMin > 480 { lines.append(tr("→ Завтра закінчіть раніше")) }
        if lines.isEmpty { lines = [tr("→ Так тримати")] }
        return (tr("Підсумок дня: \(score) із 100"), subtitle.trimmingCharacters(in: .whitespaces), ([facts] + lines.prefix(2)).joined(separator: "\n"))
    }
}

/// Печатает вечерний итог по настоящим данным (--print-summary): чтобы увидеть его текст, не дожидаясь вечера.
func printSummary() -> Never {
    let past = History.load().filter { $0.day != DayStats.today() }.sorted { $0.day < $1.day }.compactMap { day in
        Insights.score(DaySummary(day)).map { (day.day, $0) }
    }
    guard let text = Insights.summaryNotification(DayStats.load(), settings: Settings.load(), past: past, yesterday: "") else {
        print("мало даних для підсумку")
        exit(1)
    }
    print(text.title); print(text.subtitle); print(text.body)
    exit(0)
}

// MARK: самопроверка

/// swift-тестов у проекта нет, поэтому чистую логику проверяет этот режим: ./pora-notifier --selftest-insights
func selftestInsights() -> Never {
    L10n.language = "uk"  // the checks below look for Ukrainian words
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
    var settings = Settings()
    settings.limit = 30
    settings.goalBreaks = 2

    let tidy = day({ fill(&$0, 540, 570, 1); fill(&$0, 570, 576, 2); fill(&$0, 576, 606, 1); fill(&$0, 606, 612, 2) }, breaks: 2, longest: 1800)
    check((Insights.score(DaySummary(tidy)) ?? 0) >= 90, "аккуратный день должен быть в зелёной зоне")
    check(Insights.dayTips(tidy, settings: settings).contains { $0.text.contains("Мету виконано") }, "цель выполнена: похвала")

    let lazy = day({ fill(&$0, 540, 600, 1); fill(&$0, 600, 720, 5) }, breaks: 0, longest: 10800)
    check((Insights.score(DaySummary(lazy)) ?? 100) <= 25, "день без перерв и с долгим сиденьем понад ліміт: низкая")
    let lazyTips = Insights.dayTips(lazy, settings: settings).map(\.text).joined(separator: " ")
    check(lazyTips.contains("жодної перерви"), "советует вставать за картой")
    check(lazyTips.contains("Найважча година"), "называет самый тяжёлый час")

    // Три части складываются ровно в 100, одинаково для всех дней (старые тоже: «понад ліміт» в оценку не входит).
    let parts = Insights.parts(DaySummary(tidy))
    check(parts?.map(\.max).reduce(0, +) == 100 && parts?.count == 3, "три части по 100 баллов")
    let legacy = day({ fill(&$0, 540, 640, 1) }, breaks: 1, longest: 3000, version: 1)
    check(Insights.parts(DaySummary(legacy))?.count == 3, "старый день оценивается так же")
    // Опорные числа из исследований.
    check(Insights.bout == 30 && Insights.sittingFine == 360, "ориентиры: 30 минут подряд, 6 часов в день")
    check(Insights.expectedBreaks(DaySummary(tidy)) == 2 && Insights.sources.count == 6, "перерва на каждые 30 минут; шесть источников")
    // Долгий хвост считается за каждым отрезком отдельно: 45 минут, перерыв, 45 минут дают 30 минут «хвоста».
    let tails = day({ fill(&$0, 600, 645, 1); fill(&$0, 645, 651, 2); fill(&$0, 651, 696, 1) }, breaks: 1, longest: 0)
    check(DaySummary(tails).longMinutes == 30 && DaySummary(tails).longestMin == 45, "хвосты сверх 30 минут по отрезкам")
    check(!Insights.dayTips(legacy, settings: settings).map(\.text).joined().contains("Понад ліміт"), "в старом дне не судим о «понад ліміт»")

    // Большой объём сидения снижает оценку, даже если всё остальное хорошо.
    let marathon = day({ t in for start in stride(from: 480, to: 1020, by: 30) { fill(&t, start, start + 24, 1); fill(&t, start + 24, start + 30, 2) } }, breaks: 18, longest: 1700)
    let marathonScore = Insights.score(DaySummary(marathon)) ?? 100
    check(marathonScore < 100 && marathonScore >= 80, "девять часов с перерывами: хорошо, но не 100 (\(marathonScore))")

    // Рекорд без перерыва берётся из шкалы дня: перезапуск приложения серию не обрывает, короткие отлучки её не рвут.
    let streak = day({ fill(&$0, 840, 900, 1); fill(&$0, 900, 902, 2); fill(&$0, 902, 960, 1); fill(&$0, 960, 970, 2); fill(&$0, 970, 1000, 1) },
                     breaks: 1, longest: 600)  // движок насчитал лишь 10 минут: перезапускали
    check(DaySummary(streak).longestMin == 118, "серию рвёт только отлучка от пяти минут (\(DaySummary(streak).longestMin))")
    let gap = day({ fill(&$0, 840, 870, 1); fill(&$0, 870, 900, 0); fill(&$0, 900, 930, 1) }, breaks: 0, longest: 0)
    check(DaySummary(gap).longestMin == 30, "пустой отрезок (ноутбук закрыт) тоже перерыв")
    let uninterrupted = day({ fill(&$0, 840, 975, 1) }, breaks: 0, longest: 1380, version: 1)  // как у вас: движок видел 23 минуты, на деле 135
    check((Insights.score(DaySummary(uninterrupted)) ?? 100) <= 25, "два с лишним часа подряд без перерыва: оценка низкая")

    // Ночной сон раздувал рекорд до 10 ч 31: engine sitting_s растёт, пока экран погашен. Рекорд не больше сидения по шкале.
    let overnight = day({ fill(&$0, 507, 512, 1); fill(&$0, 559, 587, 1) }, breaks: 2, longest: 37881.8)
    check(DaySummary(overnight).longestMin == 33, "рекорд не длиннее сидения по шкале (\(DaySummary(overnight).longestMin))")
    func engineState(_ build: (inout EngineState) -> Void) -> EngineState { var s = EngineState(); build(&s); return s }
    check(HostModel.longest(100, engineState { $0.sitting = 37000; $0.suspended = true }, minuteOfDay: 600) == 100, "погасший экран рекорд не растит")
    check(HostModel.longest(100, engineState { $0.sitting = 37000 }, minuteOfDay: 600) == 36000, "рекорд не длиннее прошедшего дня")
    check(HostModel.longest(100, engineState { $0.sitting = 900 }, minuteOfDay: 600) == 900, "обычный рост рекорда")

    let few = day({ fill(&$0, 540, 555, 1) }, breaks: 0, longest: 1200)
    check(Insights.score(DaySummary(few)) == nil, "меньше 20 минут: оценки нет")
    check(Insights.verdict(nil).title == "Мало даних", "вердикт без данных")

    // Совет с кнопкой только если ограничение действительно можно ужесточить.
    var easy = settings; easy.limit = 45
    check(Insights.dayTips(lazy, settings: easy).contains { $0.action == .setLimit(30) }, "при лимите 45 предлагаем 30")
    check(!Insights.dayTips(lazy, settings: settings).contains { $0.action == .setLimit(30) }, "при лимите 30 не предлагаем")
    var applied = easy
    TipAction.setLimit(30).apply(to: &applied)
    check(applied.limit == 30, "действие совета меняет настройку")

    // Хорошее соседство: при трёх слабых местах и одной похвале показываем две слабости и похвалу.
    let mixed = day({ fill(&$0, 540, 570, 1); fill(&$0, 570, 600, 5); fill(&$0, 600, 700, 1) }, breaks: 0, longest: 6000)
    let mixedTips = Insights.dayTips(mixed, settings: settings)
    check(mixedTips.count <= 3, "не больше трёх советов")

    // Сравнение с прошлыми днями.
    check(Insights.comparison(score: 70, past: [], yesterday: "y") == nil, "без истории сравнивать не с чем")
    check(Insights.comparison(score: 80, past: [("a", 60), ("y", 70)], yesterday: "y") == "Найкращий день за останній час", "лучший день")
    check(Insights.comparison(score: 50, past: [("y", 70)], yesterday: "y") == "На 20 балів гірше, ніж вчора", "хуже вчера")
    check(Insights.comparison(score: 71, past: [("x", 70)], yesterday: "y") == "Так само, як в попередній день із даними", "примерно так же")
    check(Insights.pointsWord(1) == "бал" && Insights.pointsWord(3) == "бали" && Insights.pointsWord(11) == "балів", "склонение")

    let notification = Insights.summaryNotification(lazy, settings: settings)
    check(notification?.title.hasPrefix("Підсумок дня:") == true && notification?.body.contains("перерв 0/2") == true
          && notification?.body.contains("→") == true && notification?.subtitle.isEmpty == false, "текст вечернего итога: числа и советы")
    check((notification?.body.split(separator: "\n").count ?? 9) <= 3, "в баннер помещаются три строки")
    let versus = Insights.summaryNotification(lazy, settings: settings, past: [("2025-12-31", 60)], yesterday: "2025-12-31")
    check(versus?.subtitle.contains("↓") == true && versus?.subtitle.contains("вчора") == true, "в подзаголовке стрелка и сравнение со вчера")
    check(Insights.summaryNotification(few, settings: settings) == nil, "без данных итога нет")

    let week = [("пн", Optional(tidy)), ("вт", Optional(lazy)), ("ср", Optional(tidy)), ("чт", Optional(tidy)), ("пт", Optional(tidy))]
    let tips = Insights.weekTips(week.map { ($0.0, $0.1) })
    check(tips.contains { $0.text.contains("вт") }, "называет слабый день недели")
    check(Insights.weekTips([("пн", nil), ("вт", Optional(tidy))]).first?.kind == .info, "мало дней: нейтральный совет")

    // Погасший экран: не пишем минуту (или 6, если висела карточка), сидение не считаем.
    func engine(_ configure: (inout EngineState) -> Void) -> EngineState { var e = EngineState(); configure(&e); return e }
    check(HostModel.timelineCode(engine { $0.camera = true; $0.sitting = 600 }) == 1, "обычное сидение: код 1")
    check(HostModel.timelineCode(engine { $0.camera = true; $0.sitting = 600; $0.overdue = true }) == 5, "сидение понад ліміт: код 5")
    check(HostModel.timelineCode(engine { $0.camera = true; $0.suspended = true; $0.sitting = 600 }) == nil, "погасший экран: минуту не пишем")
    check(HostModel.timelineCode(engine { $0.camera = true; $0.suspended = true; $0.sitting = 600; $0.overdue = true }) == 6, "погасший экран при карточке: код 6")
    check(HostModel.timelineCode(engine { $0.sitting = 600 }) == nil, "камеры нет: минуту не пишем")
    let dodge = day({ fill(&$0, 540, 570, 1); fill(&$0, 570, 590, 6); fill(&$0, 590, 620, 1) }, breaks: 0, longest: 0)
    check(dodge.sittingStreaks() == [60], "код 6 серию сидения не рвёт и в неё не входит: \(dodge.sittingStreaks())")
    let blackout = day({ fill(&$0, 540, 570, 1); fill(&$0, 570, 590, 0); fill(&$0, 590, 620, 1) }, breaks: 0, longest: 0)
    check(blackout.sittingStreaks() == [30, 30], "пустые минуты (экран погас без карточки) серию рвут")
    check(DaySummary(dodge).sittingMin == 60 && dodge.hourly().count == 2, "код 6 не ломает сводку и почасовую раскладку")

    print(failures == 0 ? "самопроверка Insights: все пройдено" : "самопроверка Insights: провалов \(failures)")
    exit(failures == 0 ? 0 : 1)
}
