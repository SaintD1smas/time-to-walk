// Interface language of the app. English is the default, Ukrainian is the second language.
//
// How it works: every user-visible string in the code is written as tr("original Ukrainian text"). The Ukrainian text is
// the key. In Ukrainian mode tr returns it unchanged. In English mode tr looks the key up in `english` (L10nEnglish.swift)
// and falls back to the Ukrainian text if a translation is missing (tools/check_l10n.py makes CI fail on a missing one).
// Interpolations \(x) become {0}, {1}, … in the key, so tr("Сидите \(time)") has the key "Сидите {0}".
//
// Language precedence: --lang flag, then the PORA_LANG environment variable, then "language" in settings.json, then English.
// It is chosen once per process, so a change in Settings applies after the app restarts (Settings has a button for that).

import Foundation

enum L10n {
    static let supported: [(code: String, name: String)] = [("en", "English"), ("uk", "Українська")]

    /// "en" or "uk". Can be forced (the self-test checks the Ukrainian texts).
    static var language: String = resolve()

    static func normalize(_ raw: String) -> String? {
        let value = raw.lowercased().replacingOccurrences(of: "_", with: "-")
        if value == "en" || value.hasPrefix("en-") { return "en" }
        if value == "uk" || value == "ua" || value.hasPrefix("uk-") { return "uk" }
        return nil
    }

    private static func resolve() -> String {
        if let flag = argument("--lang"), let code = normalize(flag) { return code }
        if let env = ProcessInfo.processInfo.environment["PORA_LANG"], let code = normalize(env) { return code }
        if let data = try? Data(contentsOf: Paths.settingsFile),
           let object = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
           let saved = object["language"] as? String, let code = normalize(saved) { return code }
        return "en"
    }

    /// The name of the app as macOS shows it (Settings → Privacy lists it by this name).
    static var appName: String {
        (Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String) ?? tr("Час пройтись")
    }

    static var locale: Locale { Locale(identifier: language == "uk" ? "uk_UA" : "en_US") }

    static func render(_ key: String, _ args: [String]) -> String {
        var text = key
        if language != "uk" { text = english[key] ?? key }
        if args.isEmpty { return text }
        for (index, value) in args.enumerated() { text = text.replacingOccurrences(of: "{\(index)}", with: value) }
        return text
    }

    /// Translation of a plain key that is not a literal at the call site (plural forms).
    static func lookup(_ key: String) -> String { render(key, []) }

    /// Picks the word form for n. The forms are Ukrainian keys: one (1), few (2–4), many (5+).
    /// English has two forms: `one` for 1 and `many` for the rest (`few` is not used).
    static func plural(_ n: Int, _ one: String, _ few: String, _ many: String) -> String {
        if language != "uk" { return lookup(abs(n) == 1 ? one : many) }
        let n = abs(n)
        if n % 10 == 1 && n % 100 != 11 { return one }
        if (2...4).contains(n % 10) && !(12...14).contains(n % 100) { return few }
        return many
    }
}

/// A string literal that remembers its interpolations: the key is the text with {0}, {1}, … in their places.
struct Loc: ExpressibleByStringInterpolation {
    let key: String
    let args: [String]

    init(stringLiteral value: String) {
        key = value
        args = []
    }

    init(stringInterpolation: Interpolation) {
        key = stringInterpolation.key
        args = stringInterpolation.args
    }

    struct Interpolation: StringInterpolationProtocol {
        var key = ""
        var args: [String] = []

        init(literalCapacity: Int, interpolationCount: Int) {}

        mutating func appendLiteral(_ literal: String) { key += literal }

        mutating func appendInterpolation<T>(_ value: T) {
            key += "{\(args.count)}"
            args.append("\(value)")
        }
    }
}

/// Translates a literal into the current language.
func tr(_ text: Loc) -> String { L10n.render(text.key, text.args) }
