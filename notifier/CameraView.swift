// Окно «Що бачить камера»: живой кадр с рамками лиц и двумя пунктирными рамками-ориентирами (граница «за столом» и порог
// «близько»). Кадры приходят от движка только пока окно открыто, показываются здесь и нигде не сохраняются.

import SwiftUI

final class CameraModel: ObservableObject {
    @Published var image: NSImage?
    @Published var boxes: [CGRect] = []  // относительные рамки лиц: x, y, ширина, высота в долях кадра
    @Published var seen = false
    @Published var distance: Int?
    @Published var share = 0.0
    @Published var deskCm = 110.0
    @Published var closeCm = 45.0
    @Published var aspect: CGFloat = 16.0 / 9.0
    @Published var updated = Date.distantPast

    func ingest(_ o: [String: Any]) {
        guard let b64 = o["jpeg"] as? String, let data = Data(base64Encoded: b64), let picture = NSImage(data: data) else { return }
        image = picture
        let width = (o["width"] as? Double) ?? 16, height = (o["height"] as? Double) ?? 9
        aspect = CGFloat(width / max(height, 1))
        boxes = ((o["boxes"] as? [[Double]]) ?? []).filter { $0.count == 4 }.map { CGRect(x: $0[0], y: $0[1], width: $0[2], height: $0[3]) }
        seen = (o["seen"] as? Bool) ?? false
        distance = (o["distance_cm"] as? Double).map { Int($0) }
        share = (o["share"] as? Double) ?? 0
        deskCm = (o["desk_cm"] as? Double) ?? deskCm
        closeCm = (o["close_cm"] as? Double) ?? closeCm
        updated = Date()
    }
}

/// Доля ширины кадра, которую занимает лицо на таком расстоянии (та же формула, что у движка: лицо ~14 см, камера ~63° по горизонтали).
private func faceShare(atCm cm: Double) -> Double {
    14.0 / (cm * 2 * tan(31.5 * Double.pi / 180))
}

struct CameraView: View {
    @ObservedObject var model: CameraModel

    private func dashedBox(width: CGFloat, size: CGSize, center: CGPoint, color: Color, label: String, below: Bool = false) -> some View {
        let w = width * size.width, h = w * 1.3
        return ZStack(alignment: below ? .bottom : .top) {
            RoundedRectangle(cornerRadius: 10).stroke(color, style: StrokeStyle(lineWidth: 1.5, dash: [6, 4]))
                .frame(width: w, height: h)
            Text(label).font(.caption2.weight(.semibold)).foregroundStyle(color).fixedSize().lineLimit(1)
                .padding(.horizontal, 5).padding(.vertical, 1).background(Color.black.opacity(0.55)).cornerRadius(4)
                .offset(y: below ? 9 : -9)
        }
        .frame(width: w, height: h)
        .position(x: center.x, y: center.y)
    }

    private var statusText: (String, Color) {
        if model.boxes.isEmpty { return (tr("Не бачу обличчя"), Palette.orange) }
        if !model.seen { return (tr("Обличчя є, але далі межі столу: це не «за столом»"), Palette.grey) }
        return (tr("Бачу вас за столом"), Palette.green)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            ZStack {
                RoundedRectangle(cornerRadius: 14, style: .continuous).fill(Color.black.opacity(0.9))
                if let image = model.image {
                    GeometryReader { geo in
                        let size = geo.size
                        ZStack {
                            Image(nsImage: image).resizable().scaledToFill().frame(width: size.width, height: size.height).clipped()
                                .scaleEffect(x: -1, y: 1)  // как в зеркале: и рамки ниже считаются зеркально
                            // Рамки рисуем в тех же зеркальных координатах, что и картинка.
                            let face = model.boxes.max(by: { $0.width < $1.width })
                            let center = CGPoint(x: size.width * (face.map { 1 - ($0.midX) } ?? 0.5), y: size.height * (face?.midY ?? 0.5))
                            dashedBox(width: faceShare(atCm: model.deskCm), size: size, center: center, color: .white.opacity(0.85), label: tr("межа столу \(Int(model.deskCm)) см"), below: true)
                            dashedBox(width: faceShare(atCm: model.closeCm), size: size, center: center, color: Color(red: 0.55, green: 0.75, blue: 1), label: tr("близько \(Int(model.closeCm)) см"))
                            ForEach(Array(model.boxes.enumerated()), id: \.offset) { _, box in
                                RoundedRectangle(cornerRadius: 8)
                                    .stroke(model.seen ? Palette.green : Palette.orange, lineWidth: 3)
                                    .frame(width: box.width * size.width, height: box.height * size.height)
                                    .position(x: (1 - box.midX) * size.width, y: box.midY * size.height)
                            }
                        }
                    }
                } else {
                    VStack(spacing: 8) {
                        ProgressView()
                        Text(tr("Чекаю на перший кадр: камера перевіряє раз на 3 секунди")).font(.callout).foregroundStyle(.white.opacity(0.8))
                    }
                }
            }
            .frame(width: 488, height: 488 / model.aspect)  // GeometryReader сам высоты не имеет, поэтому задаём по пропорции кадра
            .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))

            Tile {
                VStack(alignment: .leading, spacing: 8) {
                    HStack(spacing: 8) {
                        Circle().fill(statusText.1).frame(width: 9, height: 9)
                        Text(statusText.0).font(.callout.weight(.semibold))
                        Spacer()
                        TimelineView(.periodic(from: .now, by: 1)) { context in
                            let age = Int(context.date.timeIntervalSince(model.updated))
                            Text(model.image == nil ? "" : tr("кадр \(max(0, age)) с тому")).font(.caption).foregroundStyle(.secondary).monospacedDigit()
                        }
                    }
                    HStack(spacing: 18) {
                        metric(tr("Відстань"), model.distance.map { tr("~\($0) см") } ?? "–")
                        metric(tr("Обличчя в кадрі"), model.share > 0 ? tr("\(Int((model.share * 100).rounded()))% ширини") : "–")
                        metric(tr("Лиць"), "\(model.boxes.count)")
                    }
                    Text(tr("Зелена рамка: що знайшла програма. Біла пунктирна: яким було б обличчя на межі «за столом». Синя: на порозі «близько». Якщо ваша рамка більша за синю, ви надто близько; менша за білу: ви не за столом. Зображення дзеркальне, кадри нікуди не зберігаються."))
                        .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                }
            }
        }
        .padding(16)
        .frame(width: 520)
    }

    private func metric(_ title: String, _ value: String) -> some View {
        VStack(alignment: .leading, spacing: 1) {
            Text(title).font(.caption2).foregroundStyle(.secondary)
            Text(value).font(.callout.weight(.semibold)).monospacedDigit()
        }
    }
}

final class CameraWindow: NSObject, NSWindowDelegate {
    private(set) var window: NSWindow?
    var onClose: (() -> Void)?

    func show(model: CameraModel) {
        window?.close()
        let window = NSWindow(contentViewController: NSHostingController(rootView: CameraView(model: model)))
        window.title = tr("Що бачить камера")
        window.styleMask = [.titled, .closable]
        window.isReleasedWhenClosed = false
        window.delegate = self
        window.center()
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
        self.window = window
    }

    func windowWillClose(_ notification: Notification) { onClose?() }
}

/// Для проверки вёрстки без экрана: рисует окно с придуманным кадром и рамками (--snapshot-camera FILE).
func snapshotCamera(to path: String) -> Never {
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    let size = NSSize(width: 640, height: 360)
    let picture = NSImage(size: size, flipped: false) { rect in
        NSGradient(starting: NSColor(calibratedRed: 0.20, green: 0.24, blue: 0.30, alpha: 1), ending: NSColor(calibratedRed: 0.08, green: 0.10, blue: 0.13, alpha: 1))?.draw(in: rect, angle: -90)
        NSColor(calibratedRed: 0.86, green: 0.66, blue: 0.52, alpha: 1).setFill()
        NSBezierPath(ovalIn: NSRect(x: 100, y: 110, width: 150, height: 190)).fill()  // лицо слева в кадре: проверяет зеркалирование рамок
        return true
    }
    guard let tiff = picture.tiffRepresentation, let rep = NSBitmapImageRep(data: tiff),
          let jpeg = rep.representation(using: .jpeg, properties: [:]) else { exit(1) }
    let model = CameraModel()
    model.ingest(["jpeg": jpeg.base64EncodedString(), "width": 640.0, "height": 360.0,
                  "boxes": [[0.156, 0.14, 0.234, 0.53]], "seen": true, "distance_cm": 78.0, "share": 0.24, "desk_cm": 110.0, "close_cm": 55.0])
    let controller = CameraWindow()
    controller.show(model: model)
    RunLoop.current.run(until: Date().addingTimeInterval(0.8))
    guard let view = controller.window?.contentView, let out = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { exit(1) }
    view.cacheDisplay(in: view.bounds, to: out)
    if let png = out.representation(using: .png, properties: [:]) { try? png.write(to: URL(fileURLWithPath: path)) }
    exit(0)
}
