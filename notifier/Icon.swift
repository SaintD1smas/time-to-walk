// Иконки: значок в строке меню (кольцо сидения с фигуркой) и иконка приложения (--make-icon DIR пишет .iconset).

import AppKit

/// Системный символ нужного цвета (чтобы рисовать его в своих картинках).
func symbolImage(_ name: String, pointSize: CGFloat, color: NSColor, weight: NSFont.Weight = .semibold) -> NSImage? {
    guard let base = NSImage(systemSymbolName: name, accessibilityDescription: nil),
          let sized = base.withSymbolConfiguration(NSImage.SymbolConfiguration(pointSize: pointSize, weight: weight)) else { return nil }
    let result = NSImage(size: sized.size)
    result.lockFocus()
    sized.draw(in: NSRect(origin: .zero, size: sized.size))
    color.set()
    NSRect(origin: .zero, size: sized.size).fill(using: .sourceAtop)
    result.unlockFocus()
    return result
}

/// Что происходит сейчас: значок в строке меню рассказывает об этом формой, цветом и кольцом.
enum MenuMode: String {
    case sitting   // сидите: кольцо копит время до нагадування (обычный шаблонный значок)
    case standing  // встали, идёт перерыв: зелёное кольцо копит отдых
    case overdue   // пора пройтись: оранжевое полное кольцо
    case call      // дзвінок: мовчу
    case paused    // пауза
    case away      // вас нет за столом, таймер не идёт
    case problem   // камера или рушій не работают
    case asleep    // экран погашен или заблокирован: камера закрыта

    var symbol: String {
        switch self {
        case .sitting: return "figure.seated.side"
        case .standing, .overdue: return "figure.walk"
        case .call: return "phone.fill"
        case .paused: return "pause.fill"
        case .away: return "figure.stand"
        case .problem: return "exclamationmark.triangle.fill"
        case .asleep: return "moon.zzz"
        }
    }

    var color: NSColor? {  // nil: обычный шаблонный (macOS красит сама под светлую и тёмную строку меню)
        switch self {
        case .standing: return NSColor(calibratedRed: 0.13, green: 0.62, blue: 0.36, alpha: 1)
        case .overdue: return NSColor(calibratedRed: 0.93, green: 0.36, blue: 0.16, alpha: 1)
        case .call: return NSColor(calibratedRed: 0.52, green: 0.42, blue: 0.90, alpha: 1)
        default: return nil
        }
    }
}

/// Значок в строке меню: кольцо (прогресс) и фигурка внутри, по которой видно, что происходит.
func ringIcon(progress: Double, mode: MenuMode) -> NSImage {
    let size = NSSize(width: 20, height: 18)
    let image = NSImage(size: size, flipped: false) { rect in
        let center = NSPoint(x: rect.midX, y: rect.midY)
        let radius: CGFloat = 7.5
        let ink = mode.color ?? NSColor.black

        if mode != .problem {
            let track = NSBezierPath()
            track.appendArc(withCenter: center, radius: radius, startAngle: 0, endAngle: 360)
            track.lineWidth = 1.8
            ink.withAlphaComponent(mode.color == nil ? 0.3 : 0.35).setStroke()
            track.stroke()

            let fraction = CGFloat(min(1, max(0, progress)))
            if fraction > 0 {
                let arc = NSBezierPath()
                arc.appendArc(withCenter: center, radius: radius, startAngle: 90, endAngle: 90 - 360 * fraction, clockwise: true)
                arc.lineWidth = 1.8
                arc.lineCapStyle = .round
                ink.setStroke()
                arc.stroke()
            }
        }

        let pointSize: CGFloat = mode == .problem ? 12 : (mode == .call || mode == .paused) ? 7.5 : 9
        if let glyph = symbolImage(mode.symbol, pointSize: pointSize, color: ink) {
            let g = glyph.size
            glyph.draw(in: NSRect(x: center.x - g.width / 2, y: center.y - g.height / 2, width: g.width, height: g.height))
        }
        return true
    }
    image.isTemplate = mode.color == nil && mode != .problem
    return image
}

/// Иконка приложения: оранжевый скруглённый квадрат, белое кольцо отсчёта и фигурка внутри. Пишет набор PNG для iconutil.
func renderAppIcon(into directory: String) {
    try? FileManager.default.createDirectory(atPath: directory, withIntermediateDirectories: true)

    func png(pixels: Int) -> Data? {
        guard let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: pixels, pixelsHigh: pixels, bitsPerSample: 8,
                                         samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
                                         bytesPerRow: 0, bitsPerPixel: 0) else { return nil }
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
        let s = CGFloat(pixels)
        let inset = s * 0.098
        let body = NSRect(x: inset, y: inset, width: s - 2 * inset, height: s - 2 * inset)
        let shape = NSBezierPath(roundedRect: body, xRadius: s * 0.225, yRadius: s * 0.225)

        // Тело иконки с мягкой тенью, как у системных.
        NSGraphicsContext.saveGraphicsState()
        let shadow = NSShadow()
        shadow.shadowColor = NSColor(calibratedWhite: 0, alpha: 0.28)
        shadow.shadowBlurRadius = s * 0.025
        shadow.shadowOffset = NSSize(width: 0, height: -s * 0.012)
        shadow.set()
        NSColor(calibratedRed: 0.90, green: 0.30, blue: 0.14, alpha: 1).setFill()
        shape.fill()
        NSGraphicsContext.restoreGraphicsState()

        NSGradient(starting: NSColor(calibratedRed: 1.0, green: 0.66, blue: 0.32, alpha: 1),
                   ending: NSColor(calibratedRed: 0.88, green: 0.27, blue: 0.13, alpha: 1))?.draw(in: shape, angle: -90)
        NSGraphicsContext.saveGraphicsState()
        shape.addClip()  // блик в верхней половине
        NSGradient(starting: NSColor(calibratedWhite: 1, alpha: 0.20), ending: NSColor(calibratedWhite: 1, alpha: 0))?
            .draw(in: NSRect(x: body.minX, y: body.midY, width: body.width, height: body.height / 2), angle: -90)
        NSGraphicsContext.restoreGraphicsState()

        // Кольцо отсчёта, как в строке меню: оно и есть суть приложения (сколько просидели до перерыва).
        let center = NSPoint(x: s / 2, y: s / 2)
        let radius = s * 0.285
        let width = s * 0.07
        let track = NSBezierPath()
        track.appendArc(withCenter: center, radius: radius, startAngle: 0, endAngle: 360)
        track.lineWidth = width
        NSColor(calibratedWhite: 1, alpha: 0.28).setStroke()
        track.stroke()
        let arc = NSBezierPath()
        arc.appendArc(withCenter: center, radius: radius, startAngle: 90, endAngle: 90 - 360 * 0.72, clockwise: true)
        arc.lineWidth = width
        arc.lineCapStyle = .round
        NSColor.white.setStroke()
        arc.stroke()

        if let figure = symbolImage("figure.walk", pointSize: s * 0.30, color: .white, weight: .semibold) {
            let f = figure.size
            figure.draw(in: NSRect(x: (s - f.width) / 2, y: (s - f.height) / 2, width: f.width, height: f.height))
        }
        NSGraphicsContext.restoreGraphicsState()
        return rep.representation(using: .png, properties: [:])
    }

    let sizes: [(String, Int)] = [("icon_16x16", 16), ("icon_16x16@2x", 32), ("icon_32x32", 32), ("icon_32x32@2x", 64),
                                  ("icon_128x128", 128), ("icon_128x128@2x", 256), ("icon_256x256", 256),
                                  ("icon_256x256@2x", 512), ("icon_512x512", 512), ("icon_512x512@2x", 1024)]
    for (name, pixels) in sizes {
        if let data = png(pixels: pixels) {
            try? data.write(to: URL(fileURLWithPath: directory).appendingPathComponent("\(name).png"))
        }
    }
}

/// Для проверки значка без экрана: все состояния в одну картинку (--snapshot-icon FILE).
func snapshotIcons(to path: String) -> Never {
    let states: [(Double, MenuMode)] = [(0.2, .sitting), (0.7, .sitting), (0.4, .standing), (1, .overdue), (0, .call), (0.3, .paused),
                                        (0, .away), (0, .problem)]
    let scale: CGFloat = 6
    let width = CGFloat(states.count) * 34, height: CGFloat = 26
    guard let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(width * scale), pixelsHigh: Int(height * scale),
                                     bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                                     colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0) else { exit(1) }
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    NSGraphicsContext.current?.cgContext.scaleBy(x: scale, y: scale)
    NSColor(white: 0.93, alpha: 1).setFill()
    NSRect(x: 0, y: 0, width: width, height: height).fill()
    for (index, state) in states.enumerated() {
        ringIcon(progress: state.0, mode: state.1)
            .draw(in: NSRect(x: CGFloat(index) * 34 + 7, y: 4, width: 20, height: 18))
    }
    NSGraphicsContext.restoreGraphicsState()
    if let png = rep.representation(using: .png, properties: [:]) { try? png.write(to: URL(fileURLWithPath: path)) }
    exit(0)
}
