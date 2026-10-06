import Foundation

/// Значение после флага: --title T → "T".
func argument(_ flag: String) -> String? {
    let args = CommandLine.arguments
    guard let index = args.firstIndex(of: flag), index + 1 < args.count else { return nil }
    return args[index + 1]
}

func has(_ flag: String) -> Bool {
    CommandLine.arguments.contains(flag)
}
